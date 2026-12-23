"""Run with:  python -m pytest"""
import io

import pytest
from PIL import Image

from watch import db, search, support
from watch.priority import level, rate

P = {"name": "Shoe", "code": "X1", "retail": 500, "currency": "AED", "image_url": "https://a.test/x.jpg"}


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "folder", lambda: tmp_path)
    monkeypatch.setattr(search, "KEY_FILE", tmp_path / "key.txt")
    (tmp_path / "key.txt").write_text("k" * 40)
    a, b = (db.run("INSERT INTO brand (name) VALUES (?)", (n,)) for n in ("A", "B"))
    db.add_user("a", "password-a", "brand", a); db.add_user("b", "password-b", "brand", b); db.add_user("m", "password-m", "manager")
    users = [db.log_in(n, f"password-{n}") for n in "abm"]
    return a, b, *users


def item(**k):
    return {**search.tidy({"link": "https://shop.test/p", "title": "Shoe", "source": "Shop", "price": "AED 450", "extracted_price": 450}, "Similar photo"), **k}


def test_passwords(world):
    assert db.log_in("a", "wrong") is None and db.log_in("zzz", "x") is None
    assert "password-a" not in str(db.rows("SELECT * FROM user"))


def test_a_brand_only_sees_its_own_data(world):
    a, b, ua, ub, m = world
    pid = db.add_product(ua, a, **P)
    x = rate(item(), P, []); x["found_by"] = "Similar photo"
    db.save_scan(ua, pid, "ae", [x])
    lid = db.listings(ua, a)[0]["id"]
    assert len(db.listings(m, a)) == 1 and [z["name"] for z in db.brands(ub)] == ["B"]
    for forbidden in (lambda: db.listings(ub, a), lambda: db.products(ub, a), lambda: support.requests(ub, a), lambda: db.decide(ub, lid, "Fake"),
                      lambda: support.create(ub, b, "Question", "hi", "hi", listing_id=lid), lambda: db.save_scan(ub, pid, "ae", []), lambda: db.set_trusted(ub, a, []), lambda: db.add_product(ub, a, **P)):
        with pytest.raises(PermissionError):
            forbidden()


def test_a_new_search_keeps_the_decision(world):
    a, _, ua, *_ = world
    pid = db.add_product(ua, a, **P)
    x = rate(item(), P, []); x["found_by"] = "Similar photo"
    assert db.save_scan(ua, pid, "ae", [x]) == 1
    db.decide(ua, db.listings(ua, a)[0]["id"], "Fake")
    assert db.save_scan(ua, pid, "ae", [{**x, "price": 99}]) == 0
    assert (db.listings(ua, a)[0]["decision"], db.listings(ua, a)[0]["price"]) == ("Fake", 99)


def test_photos_edit_and_remove(world, monkeypatch):
    a, b, ua, ub, m = world
    pid = db.add_product(ua, a, **{**P, "image_url": ""})
    big = io.BytesIO(); Image.effect_noise((3000, 2500), 90).convert("RGB").save(big, "PNG")
    db.save_photo(ua, pid, big.getvalue())
    product = db.products(ua, a)[0]
    assert db.photo_path(product).stat().st_size < 500_000
    with pytest.raises(ValueError):
        db.save_photo(ua, pid, b"<html>not a photo</html>")
    for forbidden in (lambda: db.save_photo(ub, pid, big.getvalue()), lambda: db.edit_product(ub, pid, "x", "", 1, "AED"), lambda: db.remove_product(ub, pid)):
        with pytest.raises(PermissionError):
            forbidden()
    sent = []
    monkeypatch.setattr(search.requests, "post", lambda url, **k: sent.append(url) or Answer({"image_id": "abc"}))
    monkeypatch.setattr(search.requests, "get", lambda url, params, timeout: sent.append(params.get("image_id")) or Answer({}))
    search.search(product, "A", "tr")
    assert sent == ["https://serpapi.com/image", "abc", "abc", None]
    x = rate(item(), P, []); x["found_by"] = "Similar photo"
    db.save_scan(ua, pid, "ae", [x]); support.create(ua, a, "Question", "look", "look", listing_id=db.listings(ua, a)[0]["id"])
    db.remove_product(ua, pid)
    assert db.products(ua, a) == [] and db.listings(ua, a) == [] and len(support.requests(m, a)) == 1


def test_requests(world):
    a, b, ua, ub, m = world
    buy = {"Shop": "Mall kiosk", "Address": "Main street 1"}
    rid = support.create(ua, a, "Test purchase", "Buy one", "please", country="Kenya", details=buy)
    assert support.unread(m, a) == 1 and support.unread(ua, a) == 0
    support.conversation(m, rid)
    assert support.unread(m, a) == 0
    for wrong in (lambda: support.create(ua, a, "Test purchase", "x", "x", country="Kenya"), lambda: support.create(ua, a, "Help in a country", "x", "x"), lambda: support.reply(ua, rid, " ")):
        with pytest.raises(ValueError):
            wrong()
    for forbidden in (lambda: support.request(ub, rid), lambda: support.conversation(ub, rid), lambda: support.reply(ub, rid, "x"), lambda: support.set_status(ua, rid, "Done"),
                      lambda: support.purchase_result(ua, rid, "Successful", 1, "AED", ""), lambda: support.create(ua, a, "Flagged listing", "x", "x"), lambda: support.set_status(ub, rid, "Cancelled")):
        with pytest.raises(PermissionError):
            forbidden()
    support.set_status(m, rid, "In progress")
    with pytest.raises(PermissionError):
        support.set_status(ua, rid, "Cancelled")                              # too late, it has started
    photo = io.BytesIO(); Image.new("RGB", (50, 50)).save(photo, "PNG")
    for wrong in (lambda: support.set_status(m, rid, "Done"), lambda: support.purchase_result(m, rid, "Fake", 1, "AED", "x"), lambda: support.purchase_result(m, rid, "Not successful", 0, "AED", " "), lambda: support.judge_purchase(ua, rid, "Fake")):
        with pytest.raises(ValueError):
            wrong()
    support.purchase_result(m, rid, "Successful", 40, "USD", "Wrong label", [photo.getvalue()])
    for forbidden in (lambda: support.judge_purchase(m, rid, "Fake"), lambda: support.judge_purchase(ub, rid, "Fake")):
        with pytest.raises(PermissionError):
            forbidden()
    r = support.request(ua, rid)
    assert r["status"] == "Done" and "Wrong label" in r["result"] and r["details"]["Shop"] == "Mall kiosk" and len(r["details"]["photos"]) == 1
    assert support.unread(ua, a) == 2
    support.judge_purchase(ua, rid, "Fake")
    assert support.request(m, rid)["verdict"] == "Fake"


def test_every_test_purchase_has_its_own_reference(world):
    a, b, ua, ub, m = world
    buy = {"country": "Kenya", "details": {"Shop": "Kiosk", "Address": "Street 1"}}
    made = [support.create(u, x, "Test purchase", "Buy", "please", **buy) for u, x in ((ua, a), (ub, b), (ua, a))]
    year = db.now()[:4]
    assert [support.request(m, r)["reference"] for r in made] == [f"TP-{year}-000{n}" for n in (1, 2, 3)]
    assert support.request(m, support.create(ua, a, "Question", "Hi", "Hi"))["reference"] == ""


def test_only_the_brand_decides(world):
    a, _, ua, _, m = world
    pid = db.add_product(ua, a, **P)
    db.save_scan(ua, pid, "ae", [{**rate(item(), P, []), "found_by": "Similar photo"}])
    lid = db.listings(ua, a)[0]["id"]
    with pytest.raises(PermissionError):
        db.decide(m, lid, "Fake")
    rid = support.create(ua, a, "Test purchase", "Buy", "please", country="Kenya", details={"Shop": "Kiosk", "Address": "Street 1"}, listing_id=lid)
    support.purchase_result(m, rid, "Successful", 0, "AED", "")
    support.judge_purchase(ua, rid, "Genuine")
    assert db.listings(ua, a)[0]["decision"] == "Genuine"                      # the page it was about is answered too


def test_registration(world):
    db.register("  New   Brand ", "Me@New.test", "long enough")
    user = db.log_in("me@new.test", "long enough")
    assert user["role"] == "brand" and [b["name"] for b in db.brands(user)] == ["New Brand"]
    for wrong in (("new brand", "x@y.test", "long enough"), ("Other", "me@new.test", "long enough"), ("Other", "nope", "long enough"), ("Other", "x@y.test", "short"), (" ", "x@y.test", "long enough")):
        with pytest.raises(ValueError):
            db.register(*wrong)


def test_flags(world):
    a, b, ua, ub, m = world
    pid = db.add_product(ua, a, **P)
    x = {**rate(item(), P, []), "found_by": "Similar photo"}
    db.save_scan(ua, pid, "ae", [x])
    lid = db.listings(ua, a)[0]["id"]
    with pytest.raises(PermissionError):
        support.flag(ua, lid, "x")
    rid = support.flag(m, lid, "Seller is known")
    db.save_scan(ua, pid, "ae", [x])                                          # a new search keeps the flag
    assert db.listings(ua, a)[0]["flagged_by"] == "m" and support.request(ua, rid)["status"] == "Waiting for the brand"
    with pytest.raises(ValueError):
        support.flag(m, lid, "again")
    db.decide(ua, lid, "Fake")
    assert support.request(m, rid)["status"] == "Done"
    support.flag_link(m, pid, rate(item(link="https://new.test/z", domain="new.test"), P, []), "Found by hand")
    assert len(db.listings(ua, a)) == 2


def test_priority():
    points = lambda t=(), **k: rate(item(**k), P, t)["priority"]
    assert level(points(price=100)) == "High" and level(points(price=450)) == "Low"
    assert level(points(title="Shoe 1:1 replica")) == "High"
    assert points(price=30, currency="USD") > 0 and points(price=100, currency=None) == 0
    assert points(price=100, title="Shoe pre-owned") < points(price=100)
    assert rate(item(price=10), P, ["shop.test"])["kind"] == "Trusted shop"
    assert rate(item(domain="shop.test.evil.com"), P, ["shop.test"])["kind"] == "Shop"          # look-alike address
    assert rate(item(shop="shop.test"), P, ["other.test"])["kind"] == "Shop"


class Answer:
    def __init__(self, data, code=200): self.data, self.status_code = data, code
    def json(self): return self.data


def test_search_merges_and_never_leaks_the_key(world, monkeypatch):
    def fake(url, params, timeout):
        if params["engine"] == "google_shopping":
            return Answer({"shopping_results": [{"title": "S", "product_link": "https://www.google.com/shopping/1", "source": "Z", "price": "AED 90.00", "extracted_price": 90.0}]})
        if params["type"] == "exact_matches":
            return Answer({"exact_matches": [{"title": "S", "link": "https://www.shop.test/p/?utm_source=x", "source": "Shop", "price": "€20", "extracted_price": 20.0}, {"title": "bad", "link": "javascript:alert(1)"}]})
        return Answer({"visual_matches": [{"title": "S", "link": "https://www.shop.test/p", "source": "Shop", "price": {"value": "$80*", "extracted_value": 80.0, "currency": "$"}}]})
    monkeypatch.setattr(search.requests, "get", fake)
    found, problems = search.search(P, "A", "ae")
    assert len(found) == 2 and not problems
    assert found[0]["found_by"] == ["Same photo", "Similar photo"] and found[0]["currency"] == "USD" and found[1]["currency"] == "AED"
    for bad, words in ((Answer({"error": "Invalid API key " + "k" * 40}, 401), "refused"), (Answer({"error": "bad " + "k" * 40}), "***"), (Answer({}, 429), "used up")):
        monkeypatch.setattr(search.requests, "get", lambda *a, bad=bad, **k: bad)
        with pytest.raises(search.SearchError) as e:
            search.search(P, "A", "ae")
        assert words in str(e.value) and "kkkk" not in str(e.value)
    def broken(*a, **k): raise search.requests.ConnectionError("url?api_key=" + "k" * 40)
    monkeypatch.setattr(search.requests, "get", broken)
    with pytest.raises(search.SearchError) as e:
        search.search(P, "A", "ae")
    assert "kkkk" not in str(e.value)
    (db.folder() / "key.txt").write_text("")
    with pytest.raises(search.SearchError, match="no SerpApi key"):
        search.search(P, "A", "ae")


def test_changing_a_decision_opens_the_flag_again(world):
    a, _, ua, _, m = world
    pid = db.add_product(ua, a, **P)
    db.save_scan(ua, pid, "ae", [{**rate(item(), P, []), "found_by": "Similar photo"}])
    lid = db.listings(ua, a)[0]["id"]
    rid = support.flag(m, lid, "Look")
    db.decide(ua, lid, "Fake"); db.decide(ua, lid, "")
    assert (support.request(m, rid)["status"], support.request(m, rid)["result"]) == ("Waiting for the brand", "")
