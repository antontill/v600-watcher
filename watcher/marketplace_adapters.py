import html
import json
import re
import urllib.parse


def _walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def offerup_search(page, base_url):
    match = re.search(r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.I | re.S)
    if not match:
        return []
    data = json.loads(html.unescape(match.group(1)))
    found = []
    seen = set()
    for obj in _walk(data):
        item_id = obj.get("listingId")
        if not item_id or item_id in seen or not obj.get("title"):
            continue
        seen.add(item_id)
        found.append({
            "url": f"https://offerup.com/item/detail/{item_id}",
            "title": obj["title"],
            "price": _number(obj.get("price")),
            "condition": obj.get("conditionText") or "unknown",
            "image": (obj.get("image") or {}).get("url", ""),
            "ships": "SHIPPING_ENABLED" in (obj.get("flags") or []),
            "shipping": None,
        })
    return found


def bonanza_search(page, base_url):
    found = []
    blocks = re.findall(
        r"<div class='search_result_item\b.*?(?=<div class='search_result_item\b|\Z)",
        page, re.I | re.S)
    for block in blocks:
        link = re.search(r"href=[\"']([^\"']*/listings/[^\"']+)[\"']", block, re.I)
        title = re.search(r"class='item_title'.*?<a[^>]*>(.*?)</a>", block, re.I | re.S)
        price = re.search(
            r"class=['\"]money-whole['\"]>([0-9,]+)</span>.*?class=['\"]money-decimal['\"]>([0-9]{2})</span>",
            block, re.I | re.S)
        if not link or not title or not price:
            continue
        image = re.search(r"<img[^>]+src=[\"']([^\"']+)[\"']", block, re.I)
        found.append({
            "url": urllib.parse.urljoin(base_url, html.unescape(link.group(1))),
            "title": re.sub(r"<[^>]+>", "", html.unescape(title.group(1))).strip(),
            "price": float(price.group(1).replace(",", "") + "." + price.group(2)),
            "condition": "unknown",
            "image": html.unescape(image.group(1)) if image else "",
            "ships": "free_shipping" in block,
            "shipping": 0.0 if "free_shipping" in block else None,
        })
    return found


def poshmark_post(data, url):
    # The live endpoint returns the post directly; some older clients wrapped it in data.
    obj = data.get("data", data) if isinstance(data, dict) else {}
    price = obj.get("price_amount") or {}
    inventory = obj.get("inventory") or {}
    cover = obj.get("cover_shot") or {}
    return {
        "url": url,
        "title": obj.get("title", ""),
        "price": _number(price.get("val")),
        "currency": price.get("currency_code", "USD"),
        "condition": "new" if obj.get("nwt") else obj.get("condition") or "used",
        "image": cover.get("url_large") or cover.get("url_small") or obj.get("first_image_url", ""),
        "available": inventory.get("status") != "sold_out" and obj.get("status") != "sold",
    }


def _number(value):
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None
