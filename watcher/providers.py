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
from .connectors import site_connectors
from .filtering import MODEL

LOG = logging.getLogger(__name__)
UA = "V600-Watcher/1.0 (personal shopping alert; contact configured by operator)"
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36"
LISTING_PATHS = {
    "mercari.com": r"/us/item/",
    "offerup.com": r"/item/detail/",
    "craigslist.org": r"/d/",
    "facebook.com/marketplace": r"/marketplace/item/",
    "poshmark.com": r"/listing/",
    "bonanza.com": r"/(?:listings|listing)/",
    "nextdoor.com": r"/for_sale_and_free/",
    "ebay.com": r"/itm/",
    "etsy.com": r"/listing/",
    "shopgoodwill.com": r"/item/",
    "keh.com": r"/shop/",
    "bhphotovideo.com": r"/c/product/",
    "adorama.com": r"/[^/]+\.html$",
    "mpb.com": r"/product/",
    "govdeals.com": r"/asset/",
    "hibid.com": r"/lot/",
    "estatesales.net": r"/marketplace/items?/",
    "reddit.com": r"/r/photomarket/comments/",
}
SEARCH_PATHS = {
    "mercari.com": "/us/item/", "offerup.com": "/item/detail/",
    "craigslist.org": "", "facebook.com/marketplace": "/marketplace/item/",
    "poshmark.com": "/listing/", "bonanza.com": "/listings/",
    "nextdoor.com": "/for_sale_and_free/", "ebay.com": "/itm/",
    "etsy.com": "/listing/",
    "shopgoodwill.com": "/item/", "keh.com": "/shop/",
    "bhphotovideo.com": "/c/product/", "adorama.com": "/",
    "mpb.com": "/product/", "govdeals.com": "/asset/",
    "hibid.com": "/lot/", "estatesales.net": "/marketplace/item/",
    "reddit.com": "/r/photomarket/comments/",
}
DIRECT_SEARCH = {
    "offerup.com": "https://offerup.com/search?q=epson%20v600",
    "craigslist.org": "https://losangeles.craigslist.org/search/sss?query=epson%20v600",
    "poshmark.com": "https://poshmark.com/search?query=epson%20v600&type=listings",
    "bonanza.com": "https://www.bonanza.com/items/search?q%5Bsearch_term%5D=epson+v600",
    "shopgoodwill.com": "https://shopgoodwill.com/categories/listing?st=epson%20v600",
    "keh.com": "https://www.keh.com/shop/catalogsearch/result/?q=epson%20v600",
    "bhphotovideo.com": "https://www.bhphotovideo.com/c/search?q=epson%20v600&sts=ma",
    "adorama.com": "https://www.adorama.com/l/?searchinfo=epson%20v600",
    "mpb.com": "https://www.mpb.com/en-us/search?q=epson%20v600",
    "govdeals.com": "https://www.govdeals.com/search?kWord=epson%20v600",
    "hibid.com": "https://hibid.com/lots?search=epson%20v600",
    "estatesales.net": "https://www.estatesales.net/marketplace?search=epson%20v600",
    "reddit.com": "https://www.reddit.com/r/photomarket/search/?q=epson%20v600&restrict_sr=1&sort=new",
}
AUCTION_DOMAINS = {"shopgoodwill.com", "govdeals.com", "hibid.com", "estatesales.net"}


def price_from_text(text):
    """Extract an explicitly labeled USD price without mistaking V600 for $600."""
    patterns = (
        r"\$\s*([0-9][0-9,]*(?:\.\d{1,2})?)",
        r"\bUSD\s*\$?\s*([0-9][0-9,]*(?:\.\d{1,2})?)\b",
        r"\b([0-9][0-9,]*(?:\.\d{1,2})?)\s*(?:US\s*)?dollars?\b",
        r"\b(?:price|asking|listed(?:\s+at)?|obo)\s*[:\-]?\s*\$?\s*([0-9][0-9,]*(?:\.\d{1,2})?)\b",
        r"\bV[- ]?600\b.*?(?:[-–—|]\s*|for\s+)([0-9]{2,4}(?:\.\d{1,2})?)(?:\s*(?:obo|firm))?\s*$",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            return float(match.group(1).replace(",", ""))
    return None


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
        raw_results = 0
        on_domain = 0
        failures = []
        for index, domain in enumerate(self.cfg.web_domains):
            if index:
                time.sleep(2)
            # Keep the query broad: shipping is verified on the listing itself.
            # Search engines sometimes ignore site: filters, so results are also
            # domain-checked below before they enter the database.
            host = domain.split("/")[0]
            q = f'site:{host}{SEARCH_PATHS.get(domain, "")} "Epson V600" scanner'
            try:
                direct = self._direct_results(domain)
                if direct:
                    for url, title, metadata in direct:
                        raw_results += 1
                        on_domain += 1
                        item = self._inspect(domain, title, url)
                        if item.item_price is None: item.item_price = metadata.get("price")
                        if not item.image_url: item.image_url = metadata.get("image", "")
                        if item.condition == "unknown": item.condition = metadata.get("condition", "unknown")
                        if metadata.get("ships"):
                            item.ships = True
                            item.shipping_price = 0.0
                        if domain in AUCTION_DOMAINS:
                            item.confidence = "current auction price; final price and shipping require review"
                        yield item
                    continue
                used_fallback = False
                try:
                    results = self._search_results(q)
                except Exception as primary_exc:
                    LOG.warning("Yahoo discovery failed for %s: %s; trying DuckDuckGo", domain, primary_exc)
                    results = self._search_results(q, duckduckgo=True)
                    used_fallback = True
                matched = 0
                for raw_url, raw_title in results:
                    raw_results += 1
                    url = self._result_url(raw_url)
                    title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
                    if not self._listing_url(domain, url):
                        continue
                    matched += 1
                    on_domain += 1
                    yield self._inspect(domain, title, url)
                if not matched and not used_fallback:
                    # Yahoo can ignore site: filters. DuckDuckGo is a useful
                    # per-domain fallback but is not queried unless needed.
                    for raw_url, raw_title in self._search_results(q, duckduckgo=True):
                        raw_results += 1
                        url = self._result_url(raw_url)
                        title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
                        if not self._listing_url(domain, url):
                            continue
                        on_domain += 1
                        yield self._inspect(domain, title, url)
            except Exception as exc:
                LOG.warning("web discovery failed for %s: %s", domain, exc)
                failures.append(f"{domain}: {exc}")
        if failures:
            raise RuntimeError("; ".join(failures))
        if raw_results and not on_domain:
            raise RuntimeError(
                f"search returned {raw_results} results but none belonged to the configured marketplaces"
            )

    @staticmethod
    def _search_results(query, duckduckgo=False):
        if duckduckgo:
            url = "https://html.duckduckgo.com/html/"
            params = {"q": query}
            pattern = r'class=["\']result__a["\'][^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>'
        else:
            url = "https://search.yahoo.com/search"
            params = {"p": query, "n": 30}
            pattern = r'<h3[^>]*>.*?<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>'
        response = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=20)
        response.raise_for_status()
        return re.findall(pattern, response.text, re.I | re.S)[:15]

    @classmethod
    def _direct_results(cls, domain):
        search_url = DIRECT_SEARCH.get(domain)
        if not search_url:
            return []
        try:
            response = requests.get(search_url, headers={"User-Agent": BROWSER_UA}, timeout=30)
            response.raise_for_status()
        except Exception as exc:
            LOG.warning("direct discovery failed for %s: %s", domain, exc)
            return []
        if domain == "offerup.com":
            parsed = offerup_search(response.text, search_url)
            return [(x["url"], x["title"], x) for x in parsed[:15]]
        if domain == "bonanza.com":
            parsed = bonanza_search(response.text, search_url)
            return [(x["url"], x["title"], x) for x in parsed[:15]]
        found = []
        for match in re.finditer(
                r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
                response.text, re.I | re.S):
            href, body = match.groups()
            url = urllib.parse.urljoin(search_url, html.unescape(href).replace(r"\/", "/"))
            if not cls._listing_url(domain, url) or any(old[0] == url for old in found):
                continue
            title = html.unescape(re.sub(r"<[^>]+>", " ", body))
            title = re.sub(r"\s+", " ", title).strip()
            if not title:
                parts = urllib.parse.urlparse(url).path.rstrip("/").split("/")
                slug = parts[-2] if parts[-1].isdigit() and len(parts) > 1 else parts[-1]
                slug = urllib.parse.unquote(slug)
                title = re.sub(r"[-_]+", " ", slug)
            if not MODEL.search(title):
                continue
            nearby = response.text[max(0, match.start() - 700):match.end() + 700]
            prices = list(re.finditer(r"\$\s*([0-9][0-9,]*(?:\.\d{1,2})?)", nearby))
            center = min(700, match.start())
            closest = min(prices, key=lambda x: abs(x.start() - center)) if prices else None
            price = float(closest.group(1).replace(",", "")) if closest else price_from_text(title)
            found.append((url, title, {"price": price}))
            if len(found) == 15:
                break
        return found

    @staticmethod
    def _result_url(raw_url):
        raw_url = html.unescape(raw_url)
        if raw_url.startswith("//"):
            raw_url = "https:" + raw_url
        parsed = urllib.parse.urlparse(raw_url)
        if parsed.netloc.endswith("search.yahoo.com"):
            match = re.search(r"/RU=(.*?)/RK=", parsed.path)
            if match:
                return urllib.parse.unquote(match.group(1))
        if parsed.netloc.endswith("duckduckgo.com"):
            return urllib.parse.parse_qs(parsed.query).get("uddg", [raw_url])[0]
        return raw_url

    @staticmethod
    def _listing_url(domain, url):
        parsed = urllib.parse.urlparse(url)
        host = domain.split("/")[0]
        if not (parsed.netloc == host or parsed.netloc.endswith("." + host)):
            return False
        return bool(re.search(LISTING_PATHS.get(domain, r"."), parsed.path, re.I))

    def _inspect(self, domain, title, url):
        item = Listing(domain, hashlib.sha256(url.encode()).hexdigest()[:24], title, url,
                       price_from_text(title),
                       None, condition="unknown", confidence="discovery only")
        try:
            if domain == "poshmark.com":
                post_id = re.search(r"([0-9a-f]{24})(?:[/?]|$)", url, re.I)
                if post_id:
                    detail = requests.get(
                        f"https://poshmark.com/vm-rest/posts/{post_id.group(1)}",
                        headers={"User-Agent": BROWSER_UA, "Accept": "application/json"}, timeout=20)
                    detail.raise_for_status()
                    parsed = poshmark_post(detail.json(), url)
                    if parsed["title"]:
                        item.title = parsed["title"]
                        item.item_price = parsed["price"]
                        item.currency = parsed["currency"]
                        item.condition = parsed["condition"] if parsed["available"] else "sold out"
                        item.fixed_price = item.item_price is not None
                        item.ships = True
                        item.shipping_price = 7.97
                        item.image_url = parsed["image"]
                        item.confidence = "price and standard shipping verified"
                        return item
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
                    availability = str(offer.get("availability", "")).rsplit("/", 1)[-1]
                    if availability.lower() in {"soldout", "outofstock", "discontinued"}:
                        item.condition = "sold out"
                    item.confidence = "price verified; shipping needs review"
                    item.image_url = obj.get("image", "") if isinstance(obj.get("image", ""), str) else ""
                    # Never guess shipping cost or eligibility.
                    return item
        except Exception as exc:
            LOG.debug("could not inspect %s: %s", url, exc)
        return item


def providers(cfg):
    return [Ebay(cfg), Etsy(cfg), *site_connectors(cfg)]
