import os
import tempfile
import unittest
from unittest.mock import patch
from watcher.config import Config
from watcher.app import Watcher
from watcher.mailer import test_connection
from watcher.models import Listing
from watcher.storage import Store


class IntegrationTests(unittest.TestCase):
    def test_store_persists_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(os.path.join(d,"x.db")); x=Listing("eBay","1","Epson V600","https://x",100,10,fixed_price=True,ships=True)
            self.assertTrue(s.save(x,True))
            self.assertTrue(s.save(x,True), "unalerted listings must be retried")
            s.mark_alerted([x])
            self.assertFalse(s.save(x,True), "alerted listings must be deduplicated")
            self.assertEqual(len(s.recent()),1)

    def test_rejected_listing_can_become_eligible(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(os.path.join(d,"x.db")); x=Listing("eBay","1","Epson V600","https://x",100,None,fixed_price=True,ships=False)
            self.assertFalse(s.save(x,False))
            x.shipping_price=10; x.ships=True
            self.assertTrue(s.save(x,True))

    @patch("watcher.app.send", return_value=False)
    @patch("watcher.app.providers")
    def test_failed_email_is_retried_not_marked_alerted(self, provider_factory, _send):
        item=Listing("eBay","1","Epson V600","https://x",100,10,fixed_price=True,ships=True)
        provider=type("Provider", (), {"name":"eBay", "enabled":lambda self: True,
                                      "search":lambda self: iter([item])})()
        provider_factory.return_value=[provider]
        cfg=type("Config", (), {"pre_tax_limit":200, "interval_minutes":180})()
        with tempfile.TemporaryDirectory() as d:
            s=Store(os.path.join(d,"x.db")); Watcher(cfg,s).check()
            self.assertFalse(s.recent()[0]["alerted"])
            self.assertTrue(s.save(item,True))
            self.assertIn("Email:", s.last_run()[3])
    def test_provider_diagnostics(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(os.path.join(d,"x.db")); s.provider_run(1,"eBay",False); s.provider_run(2,"eBay",True,3)
            self.assertEqual(s.provider_status()[0]["seen"],3)
    def test_tax_limit(self):
        with patch.dict(os.environ,{"MAX_TOTAL_PRICE":"123","ESTIMATED_TAX_RATE":"0.10"}):
            c=Config(); self.assertAlmostEqual(c.max_total,123); self.assertAlmostEqual(c.pre_tax_limit,111.818,places=2)
    def test_provider_alias_migration_retires_stale_match(self):
        with tempfile.TemporaryDirectory() as d:
            path=os.path.join(d,"x.db"); s=Store(path)
            x=Listing("Bonanza","1","Epson V600","https://x",100,0,fixed_price=True,ships=True)
            s.save(x,True)
            s=Store(path); row=s.recent()[0]
            self.assertEqual(row["provider"],"bonanza.com"); self.assertFalse(row["eligible"])
    def test_email_requires_configuration(self):
        class C: smtp_host=""; alert_email=""; kuma_db=""
        with self.assertRaisesRegex(ValueError,"No SMTP"): test_connection(C())
