"""Independent public marketplace connectors with conservative cost evidence."""
from dataclasses import dataclass
import hashlib
import html
import json
import logging
import re
import time
import urllib.parse

import requests

from .filtering import MODEL
from .marketplace_adapters import bonanza_search, offerup_search, poshmark_post
from .models import Listing

LOG = logging.getLogger(__name__)
UA = "V600-Watcher/1.0 (personal shopping alert; public pages only)"
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36"


@dataclass(frozen=True)
class SiteSpec:
    domain: str
    label: str
    path: str
    search_url: str = ""
    auction: bool = False


SITES = (
    SiteSpec("mercari.com", "Mercari", r"/us/item/"),
    SiteSpec("offerup.com", "OfferUp", r"/item/detail/", "https://offerup.com/search?q=epson%20v600"),
    SiteSpec("craigslist.org", "Craigslist", r"/d/", "https://losangeles.craigslist.org/search/sss?query=epson%20v600"),
    SiteSpec("facebook.com", "Facebook Marketplace", r"/marketplace/item/"),
    SiteSpec("poshmark.com", "Poshmark", r"/listing/", "https://poshmark.com/search?query=epson%20v600&type=listings"),
    SiteSpec("bonanza.com", "Bonanza", r"/(?:listings|listing)/", "https://www.bonanza.com/items/search?q%5Bsearch_term%5D=epson+v600"),
    SiteSpec("nextdoor.com", "Nextdoor", r"/for_sale_and_free/"),
    SiteSpec("shopgoodwill.com", "ShopGoodwill", r"/item/", "https://shopgoodwill.com/categories/listing?st=epson%20v600", True),
    SiteSpec("publicsurplus.com", "PublicSurplus", r"/auction/view", "https://www.publicsurplus.com/sms/browse/search?posting=y&keyWord=epson%20v600", True),
    SiteSpec("allsurplus.com", "AllSurplus", r"/(?:asset|listing|surplus-inventory)/", "https://prod-seo.allsurplus.com/en/search?search=epson%20v600", True),
    SiteSpec("govdeals.com", "GovDeals", r"/asset/", "https://www.govdeals.com/search?kWord=epson%20v600", True),
    SiteSpec("hibid.com", "HiBid", r"/lot/", "https://hibid.com/lots?search=epson%20v600", True),
    SiteSpec("estatesales.net", "EstateSales.net", r"/marketplace/items?/", "https://www.estatesales.net/marketplace?search=epson%20v600", True),
    SiteSpec("proxibid.com", "Proxibid", r"/lotinformation/", "https://www.proxibid.com/asp/SearchAdvanced_i.asp?searchTerm=epson%20v600", True),
    SiteSpec("liveauctioneers.com", "LiveAuctioneers", r"/item/", "https://www.liveauctioneers.com/search/?keyword=epson%20v600", True),
    SiteSpec("propertyroom.com", "PropertyRoom", r"/(?:listing|auction)/", "https://www.propertyroom.com/s/epson-v600", True),
    SiteSpec("keh.com", "KEH", r"/shop/", "https://www.keh.com/shop/catalogsearch/result/?q=epson%20v600"),
    SiteSpec("bhphotovideo.com", "B&H Used", r"/c/product/", "https://www.bhphotovideo.com/c/search?q=epson%20v600&sts=ma"),
    SiteSpec("adorama.com", "Adorama Used", r"/[^/]+\.html$", "https://www.adorama.com/l/?searchinfo=epson%20v600"),
    SiteSpec("mpb.com", "MPB", r"/product/", "https://www.mpb.com/en-us/search?q=epson%20v600"),
    SiteSpec("usedphotopro.com", "UsedPhotoPro", r"/products?/", "https://usedphotopro.com/search?q=epson%20v600"),
    SiteSpec("gearfocus.com", "GearFocus", r"/(?:products?|listing)/", "https://gearfocus.com/search?query=epson%20v600"),
    SiteSpec("reddit.com", "Reddit PhotoMarket", r"/r/photomarket/comments/", "https://www.reddit.com/r/photomarket/search/?q=epson%20v600&restrict_sr=1&sort=new"),
)


def _number(value):
    try: return float(str(value).replace("$", "").replace(",", "").strip())
    except (TypeError, ValueError): return None


def price_from_text(text):
    for pattern in (r"\$\s*([0-9][0-9,]*(?:\.\d{1,2})?)", r"\bUSD\s*\$?\s*([0-9][0-9,]*(?:\.\d{1,2})?)\b",
                    r"\b(?:price|asking|current price|current bid)\s*[:\-]?\s*\$?\s*([0-9][0-9,]*(?:\.\d{1,2})?)"):
        match = re.search(pattern, text, re.I)
        if match: return _number(match.group(1))
    return None


class SiteConnector:
    allow_manual_review = True
    def __init__(self, cfg, spec): self.cfg, self.spec, self.name, self.direct_errors = cfg, spec, spec.domain, []
    def enabled(self): return self.cfg.enable_web

    def search(self):
        self.direct_errors = []
        rows = self._direct_results()
        if not rows:
            rows = self._indexed_results()
        if not rows and self.direct_errors:
            raise RuntimeError("direct connector failed and fallback was empty: " + "; ".join(self.direct_errors))
        for url, title, metadata in rows:
            item = self.inspect(url, title)
            # Search-card adapters are scoped to the listing card and therefore
            # outrank generic page text. This prevents unrelated page prices.
            if metadata.get("price") is not None: item.item_price = metadata["price"]
            if not item.image_url: item.image_url = metadata.get("image", "")
            if item.condition == "unknown": item.condition = metadata.get("condition", "unknown")
            if metadata.get("ships"):
                item.ships = True
                if metadata.get("shipping") is not None:
                    item.shipping_price = metadata["shipping"]
            if item.item_price is not None and item.evidence == "discovery_only":
                item.evidence, item.confidence = "verified_price", "price verified; shipping/fees need review"
            yield item

    def _direct_results(self):
        if not self.spec.search_url: return []
        urls = [self.spec.search_url]
        if self.spec.domain == "craigslist.org":
            urls = [f"https://{region}.craigslist.org/search/sss?query=epson%20v600"
                    for region in getattr(self.cfg, "craigslist_regions", ("losangeles",))]
        combined = []
        for search_url in urls:
            combined.extend(self._direct_url(search_url))
        return combined[:15]

    def _direct_url(self, search_url):
        try:
            response = requests.get(search_url, headers={"User-Agent": BROWSER_UA}, timeout=30)
            response.raise_for_status()
        except Exception as exc:
            LOG.warning("%s direct search failed: %s", self.name, exc); self.direct_errors.append(str(exc)); return []
        if self.spec.domain == "offerup.com": parsed = offerup_search(response.text, search_url)
        elif self.spec.domain == "bonanza.com": parsed = bonanza_search(response.text, search_url)
        else: parsed = self._anchor_cards(response.text, search_url)
        return [(x["url"], x["title"], x) if isinstance(x, dict) else x for x in parsed[:15]]

    def _anchor_cards(self, page, search_url=None):
        found = []
        for match in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page, re.I | re.S):
            url = urllib.parse.urljoin(search_url or self.spec.search_url, html.unescape(match.group(1)).replace(r"\/", "/"))
            if not self.matches(url) or any(x["url"] == url for x in found): continue
            title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(match.group(2)))).strip()
            if not MODEL.search(title): continue
            nearby = page[max(0, match.start()-600):match.end()+600]
            found.append({"url":url, "title":title, "price":price_from_text(nearby)})
        return found

    def _indexed_results(self):
        query = f'site:{self.spec.domain} "Epson V600" scanner'
        errors = []
        reached_engine = False
        for url, params, pattern in (
            ("https://search.yahoo.com/search", {"p":query,"n":30}, r'<h3[^>]*>.*?<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>'),
            ("https://html.duckduckgo.com/html/", {"q":query}, r'class=["\']result__a["\'][^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>')):
            try:
                r=requests.get(url,params=params,headers={"User-Agent":UA},timeout=20); r.raise_for_status()
                reached_engine = True
                out=[]
                for raw,title in re.findall(pattern,r.text,re.I|re.S)[:15]:
                    target=self._unwrap(raw)
                    if self.matches(target): out.append((target,re.sub(r"<[^>]+>","",html.unescape(title)),{}))
                if out: return out
            except Exception as exc: errors.append(str(exc))
        if reached_engine: return []
        if errors: raise RuntimeError("; ".join(errors))
        return []

    @staticmethod
    def _unwrap(raw):
        raw=html.unescape(raw); raw="https:"+raw if raw.startswith("//") else raw
        p=urllib.parse.urlparse(raw)
        m=re.search(r"/RU=(.*?)/RK=",p.path) if p.netloc.endswith("search.yahoo.com") else None
        if m:return urllib.parse.unquote(m.group(1))
        if p.netloc.endswith("duckduckgo.com"):return urllib.parse.parse_qs(p.query).get("uddg",[raw])[0]
        return raw

    def matches(self,url):
        p=urllib.parse.urlparse(url); host=p.netloc.lower().split(":")[0]
        return (host==self.spec.domain or host.endswith("."+self.spec.domain)) and bool(re.search(self.spec.path,p.path,re.I))

    def inspect(self,url,title):
        item=Listing(self.name,hashlib.sha256(url.encode()).hexdigest()[:24],title,url,price_from_text(title),None,
                     confidence="discovery only",sale_type="auction" if self.spec.auction else "fixed",evidence="discovery_only",costs_complete=False)
        try:
            if self.spec.domain == "poshmark.com":
                post_id=re.search(r"([0-9a-f]{24})(?:[/?]|$)",url,re.I)
                if post_id:
                    r=requests.get(f"https://poshmark.com/vm-rest/posts/{post_id.group(1)}",headers={"User-Agent":BROWSER_UA},timeout=20);r.raise_for_status()
                    x=poshmark_post(r.json(),url); item.title=x["title"];item.item_price=x["price"];item.currency=x["currency"]
                    item.condition=x["condition"] if x["available"] else "sold out";item.image_url=x["image"]
                    item.fixed_price=True;item.ships=True;item.shipping_price=7.97;item.evidence="verified_total";item.costs_complete=True;item.confidence="price and standard shipping verified";return item
            r=requests.get(url,headers={"User-Agent":BROWSER_UA},timeout=20); r.raise_for_status()
            for raw in re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',r.text,re.I|re.S):
                try: data=json.loads(html.unescape(raw))
                except Exception: continue
                for obj in (data if isinstance(data,list) else [data]):
                    if not isinstance(obj,dict) or obj.get("@type") not in {"Product","Offer"}: continue
                    offer=obj.get("offers",obj); offer=offer[0] if isinstance(offer,list) and offer else offer
                    if not isinstance(offer,dict):continue
                    item.title=obj.get("name",item.title);item.item_price=_number(offer.get("price") or offer.get("lowPrice"));item.currency=offer.get("priceCurrency","USD")
                    item.condition=str(obj.get("itemCondition","used")).rsplit("/",1)[-1];item.image_url=obj.get("image","") if isinstance(obj.get("image",""),str) else "";item.description=str(obj.get("description", ""))[:4000]
                    availability=str(offer.get("availability","")).lower()
                    if any(x in availability for x in ("soldout","outofstock","discontinued")):item.condition="sold out"
                    item.fixed_price=not self.spec.auction;item.evidence="verified_price";item.confidence="price verified; shipping/fees need review";return item
            page_text=re.sub(r"\s+"," ",re.sub(r"<[^>]+>"," ",html.unescape(r.text)))
            item.description=page_text[:4000]
            # Whole-page prices are only discovery hints and never supersede a
            # scoped card/JSON value or become a verified total.
            if item.item_price is None:item.item_price=price_from_text(page_text)
            shipping=re.search(r"\bshipping\s*[:\-]?\s*\$\s*([0-9][0-9,]*(?:\.\d{1,2})?)",page_text,re.I)
            if shipping:item.shipping_price=_number(shipping.group(1));item.ships=True
            elif re.search(r"\b(?:buyer must pickup|pickup only|local pickup)\b",page_text,re.I):item.ships=False
            premium=re.search(r"\bbuyer(?:'s)? premium\s*[:\-]?\s*([0-9]+(?:\.\d+)?)\s*%",page_text,re.I)
            if premium and item.item_price is not None:item.buyer_premium=round(item.item_price*float(premium.group(1))/100,2)
            ending=re.search(r"\b(?:auction ends?|end date|closes?)\s*[:\-]?\s*([^|]{5,45})",page_text,re.I)
            if ending:item.ends_at=ending.group(1).strip()
            if re.search(r"\b(?:sold|closed|auction ended|out of stock)\b",page_text,re.I):item.condition="sold out"
            if item.item_price is not None:item.evidence="verified_price";item.confidence="price verified; shipping/fees need review"
        except Exception as exc: LOG.debug("%s inspection failed for %s: %s",self.name,url,exc)
        return item


def site_connectors(cfg):
    wanted=set(x.split("/")[0] for x in cfg.web_domains)
    return [SiteConnector(cfg,s) for s in SITES if s.domain in wanted]
