import os
import tempfile
import unittest
from unittest.mock import patch
from watcher.config import Config
from watcher.mailer import test_connection
from watcher.models import Listing
from watcher.storage import Store


class IntegrationTests(unittest.TestCase):
    def test_store_persists_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(os.path.join(d,"x.db")); x=Listing("eBay","1","Epson V600","https://x",100,10,fixed_price=True,ships=True)
            self.assertTrue(s.save(x,True)); self.assertFalse(s.save(x,True)); self.assertEqual(len(s.recent()),1)
    def test_provider_diagnostics(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(os.path.join(d,"x.db")); s.provider_run(1,"eBay",False); s.provider_run(2,"eBay",True,3)
            self.assertEqual(s.provider_status()[0]["seen"],3)
    def test_tax_limit(self):
        with patch.dict(os.environ,{"MAX_TOTAL_PRICE":"200","ESTIMATED_TAX_RATE":"0.10"}):
            c=Config(); self.assertAlmostEqual(c.pre_tax_limit,181.818,places=2)
    def test_email_requires_configuration(self):
        class C: smtp_host=""; alert_email=""; kuma_db=""
        with self.assertRaisesRegex(ValueError,"No SMTP"): test_connection(C())
