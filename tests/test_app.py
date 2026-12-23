"""The app through its web server, the way a browser uses it."""
import io

import pytest
from PIL import Image

import app as server
from demo import world

NAMES = ["Aurevyq", "Fyravo", "Nuvyq", "Vynqora", "Vyrello", "Zorvexa"]


@pytest.fixture(autouse=True)
def fresh():
    c = server.app.test_client()
    c.post("/api/example", json={"who": "manager"})
    assert c.post("/api/restart", json={}).status_code == 200


def example(who):
    c = server.app.test_client()
    assert c.post("/api/example", json={"who": who}).status_code == 200
    return c


def register(brand):
    c = server.app.test_client()
    assert c.post("/api/register", json={"brand": brand, "email": f"me@{brand.lower()}.test", "password": "long enough"}).status_code == 200
    return c


def everything(c): return c.get("/api/all").json


def photo(color="teal"):
    f = io.BytesIO(); Image.new("RGB", (300, 300), color).save(f, "PNG"); f.seek(0)
    return f, "bag.png"


def test_only_made_up_data():
    d = everything(example("manager"))
    assert [b["name"] for b in d["brands"]] == NAMES
    for x in d["listings"]:
        assert ".example/" in x["link"] and (world.HERE / "photos" / x["thumbnail"].removeprefix("demo/")).exists()


def test_the_public_page_has_numbers_but_no_names():
    c = server.app.test_client()
    assert c.get("/api/start").json["counts"]["brands"] == 6
    register("Luminelle")
    public = c.get("/").text + c.get("/api/start").text + c.get("/static/app.js").text
    assert c.get("/api/start").json["counts"]["brands"] == 7
    assert not [n for n in NAMES + ["Luminelle"] if n.lower() in public.lower()]


def test_a_registered_brand_only_sees_itself():
    new, manager = register("Luminelle"), example("manager")
    d = everything(new)
    assert [b["name"] for b in d["brands"]] == ["Luminelle"] and d["listings"] == d["products"] == d["requests"] == []
    pid = new.post("/api/product", data={"name": "Ring", "retail": "500", "currency": "AED", "photo": photo()}).json["id"]
    assert new.post(f"/api/product/{pid}/search", json={}).json == {"found": 7, "new": 7}
    assert new.post(f"/api/product/{pid}/search", json={}).json == {"found": 8, "new": 1}
    mine = everything(new)["listings"]
    assert new.get(f"/photo/{mine[0]['thumbnail']}").status_code == 200
    other = example("brand")
    assert "Luminelle" not in str(everything(other)) and "Luminelle" in str(everything(manager))
    assert other.get(f"/photo/{mine[0]['thumbnail']}").status_code == 404 and manager.get(f"/photo/{mine[0]['thumbnail']}").status_code == 200
    everyone = everything(manager)
    listing = next(x for x in everyone["listings"] if x["brand"] == "Fyravo")
    request = next(r for r in everyone["requests"] if r["brand"] == "Aurevyq")
    product = next(p for p in everyone["products"] if p["brand"] == "Fyravo")
    assert new.post(f"/api/listing/{listing['id']}/decide", json={"decision": "Fake"}).status_code == 403
    assert new.get(f"/api/request/{request['id']}").status_code == 403
    assert new.post(f"/api/product/{product['id']}/search", json={}).status_code == 403
    assert new.post(f"/api/product/{product['id']}/remove", json={}).status_code == 403
    assert new.get(f"/photo/{product['photo']}").status_code == 404 and new.get(f"/shop/{listing['id']}").status_code == 404
    assert new.post(f"/api/listing/{mine[0]['id']}/flag", json={"text": "x"}).status_code == 403
    assert new.post("/api/restart", json={}).status_code == 403


def test_log_in():
    register("Luminelle")
    c = server.app.test_client()
    assert c.get("/api/all").status_code == 401 and c.get("/photo/mine/vyrello.jpg").status_code == 401
    wrong = [c.post("/api/login", json={"email": "me@luminelle.test", "password": "nope"}).json["error"] for _ in range(6)]
    assert "isn't right" in wrong[0] and "Too many tries" in wrong[5]
    server.tries.clear()
    assert c.post("/api/login", json={"email": "ME@luminelle.test", "password": "long enough"}).status_code == 200
    assert everything(c)["brands"][0]["name"] == "Luminelle"
    c.post("/api/leave", json={})
    assert c.get("/api/all").status_code == 401


def test_an_old_login_never_opens_a_newer_account():
    old, manager = register("Luminelle"), example("manager")
    manager.post("/api/restart", json={})
    register("Another")                                                        # gets the same number in the database
    assert old.get("/api/all").status_code == 401


def test_the_manager_never_decides():
    m = example("manager")
    x = next(x for x in everything(m)["listings"] if not x["decision"])
    assert m.post(f"/api/listing/{x['id']}/decide", json={"decision": "Fake"}).status_code == 403
    done = next(r for r in everything(m)["requests"] if r["outcome"] == "Successful")
    assert m.post(f"/api/request/{done['id']}/judge", json={"decision": "Genuine"}).status_code == 403


def test_products():
    v = example("brand")
    pid = everything(v)["products"][0]["id"]
    assert v.post(f"/api/product/{pid}/search", json={}).json == {"found": 17, "new": 5}
    form = {"name": "Mini bag", "retail": "500", "currency": "AED"}
    assert v.post("/api/product", data=form).status_code == 400                # no photo
    assert v.post("/api/product", data={**form, "photo": (io.BytesIO(b"no"), "x.png")}).status_code == 400
    assert len(everything(v)["products"]) == 1
    new = v.post("/api/product", data={**form, "photo": photo()}).json["id"]
    v.post("/api/product", data={**form, "id": new, "name": "Maxi bag"})
    assert "Maxi bag" in [p["name"] for p in everything(v)["products"]]
    v.post(f"/api/product/{new}/remove", json={})
    assert len(everything(v)["products"]) == 1


def test_a_test_purchase_from_start_to_end():
    b, m = register("Luminelle"), example("manager")
    ask = {"kind": "Test purchase", "subject": "Ring at the station", "text": "", "country": "Kenya", "details": {"Shop": "Kiosk", "Address": "Station"}}
    assert b.post("/api/request", json={**ask, "details": {}}).status_code == 400
    made = b.post("/api/request", json=ask).json
    rid, taken = made["id"], [r["reference"] for r in everything(m)["requests"] if r["reference"]]
    assert made["reference"].startswith("TP-") and len(set(taken)) == len(taken) == 4
    m.post(f"/api/request/{rid}/status", json={"status": "In progress"})
    assert m.post(f"/api/request/{rid}/result", data={"outcome": "", "currency": "AED"}).status_code == 400
    assert m.post(f"/api/request/{rid}/result", data={"outcome": "Successful", "currency": "AED", "paid": "20", "notes": "Bought on Monday", "photos": photo()}).status_code == 200
    r = next(r for r in everything(b)["requests"] if r["id"] == rid)
    assert (r["status"], r["outcome"], r["verdict"]) == ("Done", "Successful", "") and b.get(f"/photo/mine/{r['details']['photos'][0]}").status_code == 200
    b.post(f"/api/request/{rid}/judge", json={"decision": "Fake"})
    assert next(r for r in everything(m)["requests"] if r["id"] == rid)["verdict"] == "Fake"
