from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class Listing:
    provider: str
    external_id: str
    title: str
    url: str
    item_price: Optional[float]
    shipping_price: Optional[float]
    currency: str = "USD"
    condition: str = "unknown"
    fixed_price: bool = False
    ships: bool = False
    confidence: str = "verified"
    image_url: str = ""
    buyer_premium: Optional[float] = None
    mandatory_fees: Optional[float] = None
    location: str = ""
    ends_at: str = ""
    sale_type: str = "fixed"
    evidence: str = "verified_total"
    description: str = ""
    costs_complete: bool = True

    @property
    def total(self) -> Optional[float]:
        if not self.costs_complete or self.item_price is None or self.shipping_price is None:
            return None
        if self.buyer_premium is None and self.mandatory_fees is None:
            extras = 0
        else:
            extras = (self.buyer_premium or 0) + (self.mandatory_fees or 0)
        return round(self.item_price + self.shipping_price + extras, 2)

    def as_dict(self):
        d = asdict(self)
        d["total"] = self.total
        return d
