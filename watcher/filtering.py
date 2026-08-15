import re
from .models import Listing

MODEL = re.compile(r"\b(?:epson\s+)?(?:perfection\s+)?v[- ]?600\b", re.I)
BAD = re.compile(r"\b(for parts|parts only|not work(?:ing)?|broken|untested|as[ -]is|repair|power cord only|manual only|holder only|tray only)\b", re.I)


def eligible(item: Listing, max_total: float) -> tuple[bool, str]:
    if not MODEL.search(item.title):
        return False, "wrong model"
    if BAD.search(f"{item.title} {item.condition}"):
        return False, "not working/parts"
    if not item.fixed_price:
        return False, "not fixed price"
    if not item.ships:
        return False, "shipping not confirmed"
    if item.currency != "USD":
        return False, "not USD"
    if item.total is None:
        return False, "delivered total unknown"
    if item.total >= max_total:
        return False, "total is not under limit"
    return True, "match"

