"""
Decides what to look at FIRST. It never says that something is fake: that is for the brand.

High priority means several clues point the same way, from 0 to 100.
"""
import json
import re

HIGH, MEDIUM = 45, 20
# Rough rates to AED, only used to spot prices that are far too low. The dirham is pegged to the dollar.
TO_AED = {"AED": 1, "USD": 3.67, "EUR": 4.2, "GBP": 4.9, "SAR": 0.98, "TRY": 0.08, "INR": 0.04}
NOT_SHOPS = ("youtube.com", "pinterest.", "tiktok.com", "reddit.com", "wikipedia.org", "facebook.com", "instagram.com", "x.com", "linkedin.com")
CLEAR = r"\breplica|\b1:1\b|\baaa+\b|mirror quality|first copy|master copy|\bdupe\b|super ?copy|\breps?\b"
VAGUE = r"inspired|no box|unbranded|oem|factory"


def is_trusted(item, trusted):
    """A website counts with its subdomains. Google Shopping hides the website, so there the shop's name is used."""
    if "google." in item["domain"]:
        return item["shop"].strip().lower() in trusted
    return any("." in t and (item["domain"] == t or item["domain"].endswith("." + t)) for t in trusted)


def share_of_retail(item, retail, retail_currency):
    """0.25 means a quarter of the retail price. None when there is no price to compare."""
    if item["price"] and item["currency"] in TO_AED and retail_currency in TO_AED:
        return item["price"] * TO_AED[item["currency"]] / (retail * TO_AED[retail_currency])


def rate(item, product, trusted):
    if is_trusted(item, trusted):
        return {**item, "kind": "Trusted shop", "priority": 0, "reasons": json.dumps(["On your list of trusted shops"])}
    points, reasons = 0, []
    share = share_of_retail(item, product["retail"], product["currency"])
    if share is not None:
        used = bool(re.search(r"used|pre-?owned|second|refurb", f"{item['condition']} {item['title']}", re.I))
        for limit, value in ((0.15, 40), (0.25, 20)) if used else ((0.30, 45), (0.45, 30), (0.60, 15)):
            if share < limit:
                points += value
                reasons.append(f"About {share:.0%} of the retail price")
                break
    clear, vague = re.search(CLEAR, item["title"], re.I), re.search(VAGUE, item["title"], re.I)
    if clear:
        points += 50
        reasons.append(f'The title says "{clear.group()}"')
    elif vague:
        points += 10
        reasons.append(f'The title says "{vague.group()}"')
    if "Same photo" in item["found_by"]:
        points += 10
        reasons.append("Uses your official photo and isn't on your trusted list")
    social = any(s in item["domain"] for s in NOT_SHOPS)
    kind = "Shop" if item["price"] else "Social or video" if social else "Page without a price"
    return {**item, "kind": kind, "priority": min(100, points), "reasons": json.dumps(reasons)}


def level(points):
    return "High" if points >= HIGH else "Medium" if points >= MEDIUM else "Low"
