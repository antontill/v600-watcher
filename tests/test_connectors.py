import json
import unittest
from unittest.mock import Mock, patch

from watcher.connectors import SITES, SiteConnector
from watcher.filtering import eligible


class ConnectorTests(unittest.TestCase):
    def cfg(self, domains=("publicsurplus.com",)):
        return type("Config", (), {"enable_web": True, "web_domains": domains})()

    def connector(self, domain):
        return SiteConnector(self.cfg((domain,)), next(x for x in SITES if x.domain == domain))

    def test_priority_sites_have_independent_specs(self):
        domains = {x.domain for x in SITES}
        self.assertTrue({"publicsurplus.com", "allsurplus.com", "usedphotopro.com",
                         "proxibid.com", "liveauctioneers.com", "propertyroom.com",
                         "gearfocus.com"}.issubset(domains))

    def test_publicsurplus_path_is_strict(self):
        c = self.connector("publicsurplus.com")
        self.assertTrue(c.matches("https://www.publicsurplus.com/sms/x/auction/view?auc=1"))
        self.assertFalse(c.matches("https://www.publicsurplus.com/sms/browse/home"))

    @patch("watcher.connectors.requests.get")
    def test_jsonld_produces_verified_price_not_verified_total(self, get):
        payload = {"@type":"Product", "name":"Epson V600 scanner",
                   "offers":{"price":"125", "priceCurrency":"USD", "availability":"InStock"}}
        get.return_value = Mock(text='<script type="application/ld+json">'+json.dumps(payload)+'</script>')
        get.return_value.raise_for_status.return_value = None
        item = self.connector("usedphotopro.com").inspect(
            "https://usedphotopro.com/products/epson-v600", "Epson V600")
        self.assertEqual(item.item_price, 125)
        self.assertEqual(item.evidence, "verified_price")
        self.assertIsNone(item.total)
        self.assertFalse(eligible(item, 180)[0])

    def test_discovery_only_never_alerts(self):
        item = self.connector("gearfocus.com").inspect(
            "https://gearfocus.com/product/epson-v600", "Epson V600 scanner")
        self.assertFalse(eligible(item, 180)[0])

    def test_fees_are_in_known_total(self):
        item = self.connector("publicsurplus.com").inspect(
            "https://publicsurplus.com/auction/view", "Epson V600 $100")
        item.shipping_price = 20; item.buyer_premium = 10; item.mandatory_fees = 5; item.costs_complete = True
        self.assertEqual(item.total, 135)

    @patch("watcher.connectors.requests.get")
    def test_empty_fallback_is_success_not_primary_error(self, get):
        failed = Mock(); failed.raise_for_status.side_effect = RuntimeError("primary failed")
        empty = Mock(text=""); empty.raise_for_status.return_value = None
        get.side_effect = [failed, empty]
        self.assertEqual(self.connector("publicsurplus.com")._indexed_results(), [])

    @patch("watcher.connectors.SiteConnector.inspect")
    @patch("watcher.connectors.SiteConnector._direct_results")
    def test_scoped_card_price_overrides_wrong_page_price(self, direct, inspect):
        direct.return_value=[("https://bonanza.com/listings/v600/1","Epson V600",{"price":700,"ships":True,"shipping":0.0})]
        wrong=self.connector("bonanza.com").inspect.return_value if False else None
        from watcher.models import Listing
        inspect.return_value=Listing("bonanza.com","1","Epson V600","https://x",100,None,evidence="verified_price",costs_complete=False)
        item=list(self.connector("bonanza.com").search())[0]
        self.assertEqual(item.item_price,700)
        self.assertFalse(eligible(item,181)[0])

    @patch("watcher.connectors.SiteConnector._indexed_results", return_value=[])
    @patch("watcher.connectors.SiteConnector._direct_results", return_value=[])
    def test_blocked_direct_and_empty_fallback_is_error(self, _direct, _indexed):
        c=self.connector("allsurplus.com"); c.direct_errors=["timeout"]
        # search resets errors, so simulate what _direct_results records.
        _direct.side_effect=lambda: (c.direct_errors.append("timeout") or [])
        with self.assertRaisesRegex(RuntimeError,"fallback was empty"): list(c.search())


if __name__ == "__main__": unittest.main()
