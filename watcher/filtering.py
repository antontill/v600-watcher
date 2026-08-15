import re
from .models import Listing

MODEL = re.compile(r"\b(?:epson\s+)?(?:perfection\s+)?v[- ]?600\b", re.I)
BAD = re.compile(r"\b(for parts|parts only|not work(?:ing)?|broken|untested|as[ -]is|repair|sold(?: out)?|out of stock|power cord only|manual only|holder only|tray only|power adapter charger for|ac adapter scanner power supply|usb printer cable lead for|(?:usb )?data cable for|dust cover for)\b", re.I)


def eligible(item: Listing, max_total: float, allow_unverified: bool = False) -> tuple[bool, str]:
    # Only complete, destination-aware totals may trigger email. Price-only and
    # discovery records remain visible for manual review.
    allow_unverified = allow_unverified and item.evidence == "verified_price"
    if not MODEL.search(item.title):
        return False, "wrong model"
    if BAD.search(f"{item.title} {item.condition} {item.description}"):
        return False, "not working/parts"
    if not item.fixed_price and not allow_unverified:
        return False, "not fixed price"
    if not item.ships and not allow_unverified:
        return False, "shipping not confirmed"
    if item.currency != "USD":
        return False, "not USD"
    if item.evidence != "verified_total" and not allow_unverified:
        return False, "total requires manual review"
    if item.evidence == "discovery_only" or (allow_unverified and item.item_price is None):
        return False, "item price unknown"
    if item.total is None and not allow_unverified:
        return False, "delivered total unknown"
    # For discovery-only sources, reject a known item price over the limit but
    # allow unknown shipping/price so the user can manually verify the lead.
    comparison = item.total if item.total is not None else item.item_price
    if comparison is not None and comparison >= max_total:
        return False, "total is not under limit"
    return True, "manual review" if allow_unverified and item.total is None else "match"
