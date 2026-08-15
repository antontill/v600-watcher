import unittest
from unittest.mock import Mock, patch

from watcher.providers import WebDiscovery, price_from_text


class WebDiscoveryTests(unittest.TestCase):
    def cfg(self):
        return type("Config", (), {"enable_web": True, "web_domains": ("mercari.com",)})()

    def test_extracts_explicit_prices_from_titles(self):
        self.assertEqual(price_from_text("Epson V600 scanner $175"), 175)
        self.assertEqual(price_from_text("Epson V600 — 150 dollars"), 150)
        self.assertEqual(price_from_text("Epson V600 USD 149.99"), 149.99)
        self.assertEqual(price_from_text("Epson V600 asking: 180 OBO"), 180)
        self.assertEqual(price_from_text("Epson V600 scanner - 165 firm"), 165)
        self.assertIsNone(price_from_text("Epson Perfection V600 scanner"))

    @patch("watcher.providers.requests.get")
    def test_reports_search_engine_ignoring_domain(self, get):
        get.return_value = Mock(
            text='<h3><a href="https://epson.com/v600">Epson V600</a></h3>'
        )
        get.return_value.raise_for_status.return_value = None
        with self.assertRaisesRegex(RuntimeError, "none belonged"):
            list(WebDiscovery(self.cfg()).search())

    @patch("watcher.providers.WebDiscovery._inspect")
    @patch("watcher.providers.requests.get")
    def test_keeps_on_domain_result(self, get, inspect):
        get.return_value = Mock(
            text='<h3><a href="https://r.search.yahoo.com/x/RU=https%3A%2F%2Fwww.mercari.com%2Fus%2Fitem%2F123%2F/RK=2/">Epson <b>V600</b></a></h3>'
        )
        get.return_value.raise_for_status.return_value = None
        inspect.return_value = object()
        self.assertEqual(len(list(WebDiscovery(self.cfg()).search())), 1)

    def test_validates_listing_paths_not_category_pages(self):
        self.assertTrue(WebDiscovery._listing_url("offerup.com", "https://offerup.com/item/detail/abc"))
        self.assertFalse(WebDiscovery._listing_url("offerup.com", "https://offerup.com/explore/scanners"))
        self.assertTrue(WebDiscovery._listing_url("etsy.com", "https://www.etsy.com/listing/123/a-v600"))
        self.assertTrue(WebDiscovery._listing_url("shopgoodwill.com", "https://shopgoodwill.com/item/123"))
        self.assertTrue(WebDiscovery._listing_url("hibid.com", "https://hibid.com/lot/123/epson-v600"))
        self.assertTrue(WebDiscovery._listing_url("reddit.com", "https://www.reddit.com/r/photomarket/comments/abc/epson_v600/"))

    @patch("watcher.providers.requests.get")
    def test_search_card_price_is_extracted(self, get):
        get.return_value = Mock(status_code=403, content=b"", text="")
        item = WebDiscovery(self.cfg())._inspect(
            "mercari.com", "Epson V600 scanner $250", "https://www.mercari.com/us/item/1/")
        self.assertEqual(item.item_price, 250)

    @patch("watcher.providers.requests.get")
    def test_generic_adapter_keeps_v600_and_nearest_price(self, get):
        get.return_value = Mock(text='''<div>$999 <a href="/lot/1/random">Other item</a></div>
          <div><a href="/lot/2/epson-v600">Epson V600 scanner</a> <b>$149.00</b></div>''')
        get.return_value.raise_for_status.return_value = None
        rows = WebDiscovery._direct_results("hibid.com")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][2]["price"], 149)

    @patch("watcher.providers.WebDiscovery._inspect")
    @patch("watcher.providers.requests.get")
    def test_falls_back_when_primary_search_fails(self, get, inspect):
        failed = Mock()
        failed.raise_for_status.side_effect = RuntimeError("rate limited")
        fallback = Mock(text='<a class="result__a" href="https://www.mercari.com/us/item/123/">Epson V600</a>')
        fallback.raise_for_status.return_value = None
        get.side_effect = [failed, fallback]
        inspect.return_value = object()
        self.assertEqual(len(list(WebDiscovery(self.cfg()).search())), 1)


if __name__ == "__main__":
    unittest.main()
