import base64
import hashlib
import html
import json
import logging
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
import requests
from .models import Listing

LOG = logging.getLogger(__name__)
UA = "V600-Watcher/1.0 (personal shopping alert; contact configured by operator)"


class Ebay:
    name = "eBay"
    def __init__(self, cfg):
        self.cfg, self.token, self.expires = cfg, "", 0

    def enabled(self):
        return bool(self.cfg.ebay_client_id and self.cfg.ebay_client_secret)

    def _token(self):
        if self.token and time.time() < self.expires - 60:
            return self.token
        auth = base64.b64encode(f"{self.cfg.ebay_client_id}:{self.cfg.ebay_client_secret}".encode()).decode()
        r = requests.post("https://api.ebay.com/identity/v1/oauth2/token",
            headers={"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"},
            data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"}, timeout=20)
        r.raise_for_status()
        data = r.json(); self.token = data["access_token"]; self.expires = time.time() + data["expires_in"]
        return self.token

    def search(self):
        filters = "buyingOptions:{FIXED_PRICE},priceCurrency:USD,price:[0..200],deliveryCountry:US"
        if self.cfg.ship_zip:
            filters += f",deliveryPostalCode:{self.cfg.ship_zip}"
        ctx = f"contextualLocation=country%3DUS%2Czip%3D{urllib.parse.quote(self.cfg.ship_zip)}"
        r = requests.get("https://api.ebay.com/buy/browse/v1/item_summary/search",
            params={"q": 'Epson "V600" scanner', "limit": 100, "filter": filters, "sort": "newlyListed"},
            headers={"Authorization": f"Bearer {self._token()}", "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
                     "X-EBAY-C-ENDUSERCTX": ctx, "User-Agent": UA}, timeout=30)
        r.raise_for_status()
        for x in r.json().get("itemSummaries", []):
            shipping = x.get("shippingOptions") or []
            costs = [float(s["shippingCost"]["value"]) for s in shipping if s.get("shippingCost", {}).get("value") is not None]
            yield Listing("eBay", x["itemId"], x.get("title", ""), x.get("itemWebUrl", ""),
                float(x["price"]["value"]) if x.get("price") else None, min(costs) if costs else None,
                x.get("price", {}).get("currency", "USD"), x.get("condition", "unknown"),
                "FIXED_PRICE" in x.get("buyingOptions", []), bool(shipping), "verified",
                x.get("image", {}).get("imageUrl", ""))


class Etsy:
    name = "Etsy"
    def __init__(self, cfg): self.cfg = cfg
    def enabled(self): return self.cfg.etsy_enabled and bool(self.cfg.etsy_api_key)
    def search(self):
        r = requests.get("https://openapi.etsy.com/v3/application/listings/active",
            params={"keywords": "Epson V600 scanner", "max_price": self.cfg.max_total, "currency": "USD",
                    "buyer_country": "US", "sort_on": "created", "sort_order": "desc", "limit": 100},
            headers={"x-api-key": self.cfg.etsy_api_key, "User-Agent": UA}, timeout=30)
        r.raise_for_status()
        for x in r.json().get("results", []):
            money = x.get("price") or {}; divisor = money.get("divisor", 100) or 100
            # Etsy's search response does not guarantee destination shipping cost.
            yield Listing("Etsy", str(x["listing_id"]), x.get("title", ""), x.get("url", ""),
                float(money.get("amount", 0)) / divisor, None, money.get("currency_code", "USD"),
                "used", True, True, "needs shipping review")


class WebDiscovery:
    """Broad discovery without site-specific scraping; verifies public Product JSON-LD when possible."""
    name = "Web discovery"
    def __init__(self, cfg): self.cfg = cfg
    def enabled(self): return self.cfg.enable_web

    def search(self):
        for domain in self.cfg.web_domains:
            # Keep the query broad: shipping is verified on the listing itself.
            # Search engines sometimes ignore site: filters, so results are also
            # domain-checked below before they enter the database.
            brand = domain.split(".")[0].replace("www", "")
            q = f'site:{domain} "Epson V600" scanner {brand}'
            try:
                r = requests.get("https://www.bing.com/search", params={"q": q, "format": "rss"},
                                 headers={"User-Agent": UA}, timeout=20)
                r.raise_for_status()
                root = ET.fromstring(r.text)
                for node in root.findall(".//item")[:10]:
                    url = node.findtext("link", ""); title = html.unescape(node.findtext("title", ""))
                    if domain.split("/")[0] not in urllib.parse.urlparse(url).netloc:
                        continue
                    yield self._inspect(domain, title, url)
            except Exception as exc:
                LOG.warning("web discovery failed for %s: %s", domain, exc)

    def _inspect(self, domain, title, url):
        item = Listing(domain, hashlib.sha256(url.encode()).hexdigest()[:24], title, url,
                       None, None, condition="unknown", confidence="discovery only")
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=15, allow_redirects=True)
            if r.status_code != 200 or len(r.content) > 4_000_000: return item
            scripts = re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', r.text, re.I | re.S)
            for raw in scripts:
                try: objects = json.loads(html.unescape(raw))
                except Exception: continue
                stack = objects if isinstance(objects, list) else [objects]
                for obj in stack:
                    if not isinstance(obj, dict): continue
                    if obj.get("@type") != "Product": continue
                    offer = obj.get("offers", {}); offer = offer[0] if isinstance(offer, list) and offer else offer
                    if not isinstance(offer, dict): continue
                    price = offer.get("price") or offer.get("lowPrice")
                    item.title = obj.get("name", item.title)
                    item.item_price = float(str(price).replace(",", "")) if price is not None else None
                    item.currency = offer.get("priceCurrency", "USD")
                    item.fixed_price = item.item_price is not None
                    item.condition = str(obj.get("itemCondition", "used")).rsplit("/", 1)[-1]
                    item.confidence = "price verified; shipping needs review"
                    item.image_url = obj.get("image", "") if isinstance(obj.get("image", ""), str) else ""
                    # Never guess shipping cost or eligibility.
                    return item
        except Exception as exc:
            LOG.debug("could not inspect %s: %s", url, exc)
        return item


def providers(cfg):
    return [Ebay(cfg), Etsy(cfg), WebDiscovery(cfg)]
