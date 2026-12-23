"""
Asks SerpApi for three things and puts the answers in one simple format:

  1. Google Lens, similar photos
  2. Google Lens, pages that use exactly the same photo
  3. Google Shopping, by product name

One scan = 3 searches from your monthly allowance.
"""
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

from watch.db import DEFAULT_FOLDER, photo_path

KEY_FILE = DEFAULT_FOLDER / "serpapi_key.txt"
SYMBOLS = [("AED", "AED"), ("د.إ", "AED"), ("US$", "USD"), ("SAR", "SAR"), ("TL", "TRY"), ("₺", "TRY"), ("£", "GBP"), ("€", "EUR"), ("₹", "INR"), ("$", "USD")]


class SearchError(Exception):
    """A problem worth showing to the person, in plain words."""


def read_key():
    key = KEY_FILE.read_text(encoding="utf-8-sig").strip() if KEY_FILE.exists() else ""
    return key if re.fullmatch(r"[0-9A-Za-z_-]{20,}", key) else None


def ask(params, photo=None):
    """Runs one search. With a photo, it uploads the photo instead."""
    key = read_key()
    if not key:
        raise SearchError("There is no SerpApi key yet. Paste it in private/serpapi_key.txt and save.")
    try:
        if photo:
            answer = requests.post("https://serpapi.com/image", data={"api_key": key}, files={"image": ("photo.jpg", photo, "image/jpeg")}, timeout=60)
        else:
            answer = requests.get("https://serpapi.com/search.json", params={**params, "api_key": key}, timeout=60)
        data = answer.json()
    except requests.RequestException:
        raise SearchError("SerpApi couldn't be reached. Check your internet connection and try again.") from None  # hides the key
    except ValueError:
        raise SearchError("SerpApi sent an answer that couldn't be read. Try again in a minute.") from None
    if answer.status_code == 401:
        raise SearchError("SerpApi refused the key. Copy it again from your SerpApi dashboard.")
    if answer.status_code == 429:
        raise SearchError("Your SerpApi searches are used up for now.")
    problem = str(data.get("error", ""))
    if problem and "hasn't returned any results" not in problem:
        raise SearchError("SerpApi says: " + problem.replace(key, "***"))
    return data


def currency_of(text):
    return next((code for symbol, code in SYMBOLS if symbol in str(text)), None)


def clean_link(link):
    """The same page with different tracking codes should count once."""
    p = urlsplit(link)
    query = [(k, v) for k, v in parse_qsl(p.query) if not re.match(r"utm_|gclid|fbclid|srsltid|ref$", k)]
    return urlunsplit(("https", p.netloc.lower(), p.path.rstrip("/"), urlencode(query), ""))


def tidy(item, found_by):
    link = item.get("link") or item.get("product_link") or ""
    if not re.match(r"https?://", link):
        return None
    price = item.get("price")
    if isinstance(price, dict):
        amount, currency = price.get("extracted_value"), currency_of(price.get("value")) or currency_of(price.get("currency"))
    else:
        amount, currency = item.get("extracted_price"), currency_of(price)
    thumbnail = item.get("thumbnail") or ""
    return {"link": link, "link_key": clean_link(link), "title": str(item.get("title") or "No title"),
            "shop": str(item.get("source") or urlsplit(link).netloc), "domain": urlsplit(link).netloc.lower().removeprefix("www."),
            "thumbnail": thumbnail if thumbnail.startswith("https://") else "", "price": float(amount) if amount else None,
            "currency": currency if amount else None, "condition": str(item.get("condition") or item.get("second_hand_condition") or ""),
            "found_by": [found_by]}


def search(product, brand_name, country):
    lens = {"engine": "google_lens", "country": country, "hl": "en"}
    if photo_path(product):
        lens["image_id"] = ask({}, photo_path(product).read_bytes()).get("image_id")            # valid for 10 minutes
        if not lens["image_id"]:
            raise SearchError("SerpApi didn't accept the photo. Try another one.")
    else:
        lens["url"] = product["image_url"]
    words = f"{brand_name} {product['name']} {product['code']}".strip()
    jobs = [("Similar photo", {**lens, "type": "visual_matches"}, "visual_matches"),
            ("Same photo", {**lens, "type": "exact_matches"}, "exact_matches"),
            ("Shopping search", {"engine": "google_shopping", "q": words, "gl": country, "hl": "en"}, "shopping_results")]
    together, problems = {}, []
    for found_by, params, field in jobs:
        try:
            items = ask(params).get(field) or []
        except SearchError as e:
            problems.append(f"{found_by}: {e}")
            continue
        for item in filter(None, (tidy(i, found_by) for i in items)):
            known = together.setdefault(item["link_key"], item)
            if known is not item:
                known["found_by"] = sorted(set(known["found_by"] + [found_by]))
                if known["price"] is None:
                    known.update(price=item["price"], currency=item["currency"])
    if len(problems) == len(jobs):
        raise SearchError(problems[0].split(": ", 1)[1])
    return list(together.values()), problems
