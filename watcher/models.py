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

    @property
    def total(self) -> Optional[float]:
        if self.item_price is None or self.shipping_price is None:
            return None
        return round(self.item_price + self.shipping_price, 2)

    def as_dict(self):
        d = asdict(self)
        d["total"] = self.total
        return d

