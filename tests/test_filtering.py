import unittest
from watcher.filtering import eligible
from watcher.models import Listing


class FilterTests(unittest.TestCase):
    def item(self, **kw):
        data=dict(provider="x",external_id="1",title="Epson Perfection V600 Photo Scanner",url="x",item_price=150,shipping_price=20,condition="Used - working",fixed_price=True,ships=True)
        data.update(kw); return Listing(**data)
    def test_accepts_verified_match(self): self.assertTrue(eligible(self.item(),200)[0])
    def test_rejects_exact_limit(self): self.assertFalse(eligible(self.item(item_price=180),200)[0])
    def test_rejects_parts(self): self.assertFalse(eligible(self.item(title="Epson V600 scanner for parts"),200)[0])
    def test_rejects_accessories_and_sold_items(self):
        self.assertFalse(eligible(self.item(title="24V power adapter charger for Epson V600 scanner"),200,allow_unverified=True)[0])
        self.assertFalse(eligible(self.item(title="Printer USB data cable for Epson V600"),200,allow_unverified=True)[0])
        self.assertFalse(eligible(self.item(condition="sold out"),200,allow_unverified=True)[0])
    def test_rejects_auction(self): self.assertFalse(eligible(self.item(fixed_price=False),200)[0])
    def test_rejects_unknown_shipping(self): self.assertFalse(eligible(self.item(shipping_price=None),200)[0])
    def test_discovery_allows_unknown_shipping_only_when_explicit(self):
        item=self.item(shipping_price=None); item.evidence="verified_price"; item.costs_complete=False
        self.assertTrue(eligible(item,200,allow_unverified=True)[0])
        self.assertFalse(eligible(item,200)[0])
    def test_discovery_rejects_unknown_item_price(self): self.assertFalse(eligible(self.item(item_price=None,shipping_price=None),200,allow_unverified=True)[0])
    def test_discovery_rejects_known_over_limit(self): self.assertFalse(eligible(self.item(item_price=201,shipping_price=None),200,allow_unverified=True)[0])
    def test_model_variants(self): self.assertTrue(eligible(self.item(title="EPSON V-600 flatbed scanner"),200)[0])

if __name__ == "__main__": unittest.main()
