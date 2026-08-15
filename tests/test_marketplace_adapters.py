import json
import unittest

from watcher.marketplace_adapters import bonanza_search, offerup_search, poshmark_post
from watcher.providers import DIRECT_SEARCH


class MarketplaceAdapterTests(unittest.TestCase):
    def test_all_requested_sources_are_registered(self):
        expected = {"shopgoodwill.com", "keh.com", "bhphotovideo.com", "adorama.com",
                    "mpb.com", "govdeals.com", "hibid.com", "estatesales.net", "reddit.com"}
        self.assertTrue(expected.issubset(DIRECT_SEARCH))
    def test_offerup_next_data(self):
        payload = {"props":{"items":[{"listingId":"abc","title":"Epson V600","price":"150",
                   "flags":["SHIPPING_ENABLED"],"image":{"url":"https://img"}}]}}
        page = '<script id="__NEXT_DATA__">' + json.dumps(payload) + '</script>'
        item = offerup_search(page, "https://offerup.com/search")[0]
        self.assertEqual(item["price"], 150)
        self.assertTrue(item["ships"])
        self.assertEqual(item["url"], "https://offerup.com/item/detail/abc")

    def test_bonanza_card_price_and_shipping(self):
        page = """<div class='search_result_item order_1'>
          <div class='item_title'><a href='/listings/Epson-V600/123'>Epson V600 scanner</a></div>
          <span class='money-whole'>149</span><span class='money-decimal'>50</span>
          <div class='free_shipping'></div></div>"""
        item = bonanza_search(page, "https://www.bonanza.com/search")[0]
        self.assertEqual(item["price"], 149.50)
        self.assertTrue(item["ships"])

    def test_poshmark_live_shape_and_sold_status(self):
        item = poshmark_post({"id":"1","title":"Epson V600","price_amount":{"val":"125",
            "currency_code":"USD"},"inventory":{"status":"sold_out"}}, "https://poshmark/1")
        self.assertEqual(item["price"], 125)
        self.assertFalse(item["available"])


if __name__ == "__main__":
    unittest.main()
