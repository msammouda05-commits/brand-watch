"""Fills the app with the made-up brands, and answers "Search the web" with made-up listings."""
import json
import os
import random
import shutil
from pathlib import Path

from PIL import Image, ImageEnhance

from watch import db, support
from watch.priority import rate
from watch.search import clean_link

HERE = Path(__file__).parent
DATA = json.loads((HERE / "data.json").read_text(encoding="utf-8"))
MANAGER = "manager@brandwatch.example"
EXAMPLE = "hello@vyrello.example"
BOSS = {"username": MANAGER, "role": "manager", "brand_id": None}


def results(product, part="all"):
    """The made-up listings of one product. Some are kept for later, so a new search finds something new."""
    for brand in DATA:
        for p in brand["products"]:
            if (p["code"], p["name"]) == (product["code"], product["name"]):
                items = {"old": p["listings"][:3] + p["listings"][5:11], "start": p["listings"][:12], "all": p["listings"]}[part]
                return [{**x, "link_key": clean_link(x["link"]), "thumbnail": "demo/" + x["thumbnail"], "focus": json.dumps(x["focus"])} for x in items]
    return invent(product)


def invent(product):
    """Someone's own product: the demo makes up a few pages from its photo, so the whole app can be tried."""
    path = db.photo_path(product)
    if not path or not path.exists():
        return []
    chance, original, items = random.Random(product["id"]), Image.open(path).convert("RGB"), []
    name, host = product["name"], f"p{product['id']}"
    shops = chance.sample(["LuxLoft", "MegaFinds", "KlikMart", "Dealora", "BuyBarn", "Vendora", "ShopHarbor", "PazarPlus", "SouqLane", "OutletNest"], 6)
    plan = [(f"{name} 1:1", shops[0], .14), (f"{name}, factory price", shops[1], .19), (f"{name} AAA", shops[2], .24), (f"{name}, big sale", shops[3], .29), (f"{name}, no box", shops[4], .41),
            (f"{name}, pre-owned, very good condition", "Bazario", .64), (f"{name}, new with tags", "TrendDepo", .9), (f"{name}, last pieces", shops[5], .27)]
    for i, (title, shop, share) in enumerate(plan):
        w, h = original.size
        cut = chance.uniform(.02, .1)
        photo = original.rotate(chance.uniform(-5, 5), Image.BICUBIC, fillcolor=original.getpixel((2, 2))).crop((int(w * cut), int(h * cut), int(w * (1 - cut)), int(h * (1 - cut))))
        photo = ImageEnhance.Color(ImageEnhance.Brightness(photo).enhance(chance.uniform(.8, 1.12))).enhance(chance.uniform(.55, 1.15) if share < .5 else 1)
        file = f"made-{host}-{i}.jpg"
        photo.save(db.folder() / "photos" / file, "JPEG", quality=80)
        domain = shop.lower() + ".example"
        link = f"https://{domain}/item/{host}-{i}"
        items.append({"title": title, "shop": shop, "domain": domain, "link": link, "link_key": clean_link(link), "thumbnail": f"mine/{file}", "price": max(1.0, float(round(product["retail"] * share))),
                      "currency": product["currency"], "condition": "Used" if "pre-owned" in title else "", "kind": "", "found_by": ["Similar photo"]})
    return items if db.last_scan(BOSS, product["id"]) else items[:7]                 # the second search finds one more


def rated(items, product, shops):
    out = []
    for x in items:
        r = rate(x, product, shops)
        kind = x["kind"] if x["kind"] and r["kind"] != "Trusted shop" else r["kind"]
        out.append({**r, "kind": kind, "found_by": ", ".join(r["found_by"])})
    return out


def build():
    """Creates everything a visitor sees at the start."""
    (db.folder() / "photos").mkdir(parents=True, exist_ok=True)
    try:
        fill()
    finally:
        db.days_ago = 0


def fill():
    db.days_ago = 12
    db.add_user(MANAGER, os.urandom(16).hex(), "manager")                      # nobody types these, the demo has buttons instead
    people = {}
    for brand in DATA:
        name = brand["name"]
        brand_id = db.run("INSERT INTO brand (name, note) VALUES (?, ?)", (name, "Demo. This brand, its products and all listings are made up."))
        db.add_user(f"hello@{name.lower()}.example", os.urandom(16).hex(), "brand", brand_id)
        people[name] = {"username": f"hello@{name.lower()}.example", "role": "brand", "brand_id": brand_id}
        db.set_trusted(BOSS, brand_id, brand["trusted"])
        for p in brand["products"]:
            product_id = db.add_product(BOSS, brand_id, p["name"], p["code"], p["retail"], p["currency"], image_url="")
            shutil.copy(HERE / "photos" / p["photo"], db.folder() / "photos" / p["photo"])
            db.run("UPDATE product SET photo = ?, focus = ? WHERE id = ?", (p["photo"], json.dumps(p["focus"]), product_id))
            for days, part in ((12, "old"), (0, "start")):
                db.days_ago = days
                db.save_scan(BOSS, product_id, "ae", rated(results(p, part), p, brand["trusted"]))
            db.days_ago = 12

    def listing(name, words):
        return next(x["id"] for x in db.listings(BOSS, people[name]["brand_id"]) if words in x["title"])

    product = lambda name: db.products(BOSS, people[name]["brand_id"])[0]["id"]
    photo = lambda name: (HERE / "photos" / name).read_bytes()

    db.days_ago = 9
    for name, user in people.items():
        db.decide(user, listing(name, "very good condition"), "Genuine")
    for name in ("Aurevyq", "Nuvyq", "Zorvexa"):
        cheap = [x for x in db.listings(BOSS, people[name]["brand_id"]) if x["kind"] == "Shop" and not x["decision"]]
        db.decide(people[name], cheap[0]["id"], "Fake")

    v, a, n = people["Vyrello"], people["Aurevyq"], people["Nuvyq"]
    y, z, f = people["Vynqora"], people["Zorvexa"], people["Fyravo"]

    r = support.create(v, v["brand_id"], "Test purchase", "Vyrello tote at Marigold Arcade", "Please look at where the name is, and ask for a receipt.", country="Türkiye", product_id=product("Vyrello"),
                       details={"Shop": "Marigold Arcade, stand 14", "Address": "Second floor, next to the stairs", "Quantity": 1, "Maximum budget": "500 AED", "Needed by": "No date"})
    db.days_ago = 7
    support.set_status(BOSS, r, "In progress")
    support.reply(BOSS, r, "A buyer will visit this week. I'll add the photos here.")
    db.days_ago = 2
    support.purchase_result(BOSS, r, "Successful", 340, "AED", "The name is on a metal plate on the front, yours is on the tag. No receipt was given.", [photo("vyrello-f2.jpg"), photo("vyrello-f4.jpg"), photo("vyrello-f8.jpg")])
    db.days_ago = 1
    support.judge_purchase(v, r, "Fake")
    support.reply(v, r, "Thank you. Can we find out who supplies this stand?")

    db.days_ago = 6
    r = support.create(v, v["brand_id"], "Test purchase", "Vyrello tote at Old Lantern Market", "Any bag with our name on it, please.", country="Morocco", product_id=product("Vyrello"),
                       details={"Shop": "Old Lantern Market, last row", "Address": "Next to the north gate", "Quantity": 1, "Maximum budget": "400 AED", "Needed by": "No date"})
    db.days_ago = 4
    support.set_status(BOSS, r, "In progress")
    db.days_ago = 3
    support.purchase_result(BOSS, r, "Not successful", 0, "AED", "The stand was closed on both visits. We can try again next month.")

    db.days_ago = 5
    r = support.create(y, y["brand_id"], "Help in a country", "Register with customs", "We'd like customs to stop copies of our watch.", country="Tunisia", product_id=product("Vynqora"), details={"Urgent": "No"})
    db.days_ago = 4
    support.set_status(BOSS, r, "In progress")
    support.set_status(BOSS, r, "Waiting for the brand")
    support.reply(BOSS, r, "I'll prepare the list of documents. Do you already have a registered trademark there?")

    db.days_ago = 3
    r = support.create(a, a["brand_id"], "Help in a country", "Find out who is selling", "Several customers told us about copies sold at a night market.", country="Kenya", product_id=product("Aurevyq"), details={"Urgent": "Yes"})
    db.days_ago = 2
    support.set_status(BOSS, r, "In progress")
    support.reply(BOSS, r, "I asked a contact in Nairobi to have a look on Saturday.")
    db.days_ago = 1
    support.create(z, z["brand_id"], "Test purchase", "Zorvexa sneakers at Harbour Kicks", "Compare the heel with the official photo, ours is blue.", country="United Arab Emirates", product_id=product("Zorvexa"),
                   details={"Shop": "Harbour Kicks", "Address": "Unit 7, Old Harbour Walk", "Quantity": 1, "Maximum budget": "250 AED", "Needed by": "No date"})
    support.create(n, n["brand_id"], "Question", "Used lipsticks", "How should we treat used lipsticks with a very low price?", product_id=product("Nuvyq"))
    db.days_ago = 0
    support.flag(BOSS, listing("Vyrello", "factory price"), "Another brand reported this shop last month. Look at the name and the tag.")
    support.flag(BOSS, next(x["id"] for x in db.listings(BOSS, f["brand_id"]) if x["kind"] == "Shop" and x["priority"] >= 45), "The box should be black. Can you confirm that you never sold a white one?")
