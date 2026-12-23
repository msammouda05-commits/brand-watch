"""
Brand Watch, the web server. It hands out the pages and answers their questions in JSON.

Brands register and log in. Who may see what is decided in watch/db.py, so every route here
only passes on the person who is logged in.

Everything is kept in the folder "private". Online, set HOST=0.0.0.0 and BRAND_WATCH_SEPARATE=1: each visitor
then gets a temporary copy, so strangers never see each other's brands.
"""
import json
import os
import secrets
import shutil
import socket
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

from flask import Flask, abort, g, has_request_context, jsonify, render_template, request, send_from_directory, session

from demo import world
from watch import db, support
from watch.priority import HIGH, TO_AED, level, rate, share_of_retail
from watch.search import tidy

HERE = Path(__file__).parent
SEPARATE = os.getenv("BRAND_WATCH_SEPARATE") == "1"
COPIES = Path(tempfile.mkdtemp(prefix="brand-watch-")) if SEPARATE else None
KEEP_FOR = 24 * 3600                                                           # an unused copy is removed after a day
COUNTRIES = json.loads((HERE / "static" / "countries.json").read_text(encoding="utf-8"))

app = Flask(__name__)
app.config.update(SESSION_COOKIE_HTTPONLY=True, MAX_CONTENT_LENGTH=25_000_000, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_NAME="brand_watch")
app.json.sort_keys = False
making = threading.Lock()


# ---------- where the data is ----------
def build(folder):
    """Fills an empty folder with the made-up brands. Nothing is left behind if it stops halfway."""
    half = Path(tempfile.mkdtemp(prefix="brand-watch-new-"))
    inside = has_request_context()
    if inside:
        g.folder = half                                                        # only this request looks there, everyone else goes on as usual
    else:
        db.folder = lambda: half
    world.build()
    folder.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(folder / "photos", ignore_errors=True)
    shutil.copytree(half / "photos", folder / "photos")
    shutil.copy(half / "brand_watch.db", folder / "brand_watch.db")
    shutil.rmtree(half, ignore_errors=True)
    if inside:
        g.folder = folder
    else:
        db.folder = here


def here():
    return g.folder


def new_copy():
    for old in COPIES.iterdir():
        if old.name != "original" and time.time() - old.stat().st_mtime > KEEP_FOR:
            shutil.rmtree(old, ignore_errors=True)
    name = secrets.token_hex(16)
    shutil.copytree(COPIES / "original", COPIES / name)
    return name


def secret():
    """Kept between starts, so people stay logged in."""
    file = db.DEFAULT_FOLDER / "session_key"
    if not file.exists():
        file.write_bytes(secrets.token_bytes(32))
    return file.read_bytes()


if SEPARATE:
    build(COPIES / "original")
    app.secret_key = secrets.token_bytes(32)
else:
    if not (db.DEFAULT_FOLDER / "brand_watch.db").exists():
        build(db.DEFAULT_FOLDER)
    app.secret_key = secret()
db.folder = here


@app.before_request
def who_is_it():
    if request.endpoint in (None, "static"):
        return
    if SEPARATE:
        with making:
            if not (session.get("copy") and (COPIES / session["copy"]).is_dir()):
                if request.method == "POST":
                    abort(409, "The app was restarted. Reload the page to continue.")
                session.clear()
                session["copy"] = new_copy()
        g.folder = COPIES / session["copy"]
        os.utime(g.folder)
    else:
        g.folder = db.DEFAULT_FOLDER
    found = db.rows("SELECT id, username, role, brand_id FROM user WHERE id = ? AND username = ?", (session["user"], session.get("email"))) if session.get("user") else []
    g.user = found[0] if found else None


def let_in(username):
    user = db.rows("SELECT id, username FROM user WHERE username = ?", (username,))[0]
    copy = session.get("copy")
    session.clear()
    session.update({"user": user["id"], "email": user["username"], **({"copy": copy} if copy else {})})
    session.permanent = True


@app.after_request
def stay_safe(answer):
    """The pages only load their own files, and other websites can't show them in a frame."""
    answer.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
    answer.headers["X-Content-Type-Options"] = "nosniff"
    answer.headers["Referrer-Policy"] = "same-origin"
    return answer


def me():
    if not g.user:
        abort(401, "Log in first.")
    return g.user


# ---------- problems, in plain words ----------
@app.errorhandler(PermissionError)
def forbidden(e):
    return jsonify(error=str(e)), 403


@app.errorhandler(ValueError)
def wrong(e):
    return jsonify(error=str(e)), 400


@app.errorhandler(413)
def too_big(e):
    return jsonify(error="These photos are too big. Send 25 MB at most."), 413


@app.errorhandler(400)
@app.errorhandler(401)
@app.errorhandler(404)
@app.errorhandler(409)
def stopped(e):
    return jsonify(error=e.description), e.code


# ---------- the page and its photos ----------
@app.get("/")
def page():
    return render_template("index.html")


@app.get("/photo/demo/<name>")
def demo_photo(name):
    return send_from_directory(world.HERE / "photos", name, max_age=3600)


@app.get("/photo/mine/<name>")
def own_photo(name):
    """A photo is only shown to someone who can see its product or its request."""
    user = me()
    for b in db.brands(user):
        if any(p["photo"] == name for p in db.products(user, b["id"])) or any(name in json.loads(r["details"]).get("photos", []) for r in support.requests(user, b["id"])) \
                or any(x["thumbnail"] == f"mine/{name}" for x in db.listings(user, b["id"])):
            return send_from_directory(g.folder / "photos", name, max_age=0)
    abort(404, "This photo doesn't exist.")


@app.get("/shop/<int:listing_id>")
def shop_page(listing_id):
    """The pages in the demo don't exist, so 'Open page' shows what one could look like."""
    user = me()
    for b in db.brands(user):
        for x in db.listings(user, b["id"]):
            if x["id"] == listing_id:
                return render_template("shop.html", x=x)
    abort(404, "This page doesn't exist.")


# ---------- register and log in ----------
@app.get("/api/start")
def start():
    """What the public page may know: numbers, never the names of the brands."""
    counts = db.rows("""SELECT (SELECT count(*) FROM brand) AS brands, (SELECT count(*) FROM product) AS products, (SELECT count(*) FROM listing) AS pages,
                               (SELECT count(*) FROM request WHERE outcome = 'Successful') AS purchases""")[0]
    return jsonify(user=g.user and {"role": g.user["role"]}, counts=counts)


@app.post("/api/register")
def register():
    d = request.get_json()
    db.register(str(d["brand"]), str(d["email"]), str(d["password"]))
    let_in(str(d["email"]).strip().lower())
    return jsonify(ok=True)


tries = {}


@app.post("/api/login")
def login():
    d = request.get_json()
    email, moment = str(d["email"]).strip().lower(), time.time()
    recent = [t for t in tries.get(email, []) if moment - t < 60]
    if len(recent) >= 5:
        raise ValueError("Too many tries. Wait a minute, then try again.")
    user = db.log_in(email, str(d["password"]))
    if not user:
        tries[email] = recent + [moment]
        raise ValueError("The email or the password isn't right.")
    tries.pop(email, None)
    let_in(user["username"])
    return jsonify(ok=True)


@app.post("/api/example")
def example():
    """The two example accounts of the demo, without a password."""
    let_in(world.MANAGER if request.get_json()["who"] == "manager" else world.EXAMPLE)
    return jsonify(ok=True)


@app.post("/api/leave")
def leave():
    session.pop("user", None)
    return jsonify(ok=True)


@app.post("/api/restart")
def restart():
    """Back to the made-up brands only. Everything that was added is removed, registered brands too."""
    support.only(me(), "manager")
    with making:
        build(Path(g.folder))
    let_in(world.MANAGER)
    return jsonify(ok=True)


# ---------- everything this person may see ----------
@app.get("/api/all")
def everything():
    user, products, listings, requests = me(), [], [], []                      # a brand gets its own things, the manager gets them all
    brands = db.brands(user)
    for b in brands:
        b["trusted"] = db.trusted(user, b["id"])
        for p in db.products(user, b["id"]):
            products.append({**p, "focus": json.loads(p["focus"] or "null"), "photo": f"mine/{p['photo']}" if p["photo"] else "", "brand": b["name"], "last_search": db.last_scan(user, p["id"])})
        for x in db.listings(user, b["id"]):
            share = share_of_retail(x, x["retail"], x["retail_currency"])
            listings.append({**{k: x[k] for k in ("id", "product_id", "product", "title", "shop", "link", "thumbnail", "price", "currency", "retail", "retail_currency", "kind", "priority", "found_by", "decision", "decided_by", "flagged_by", "first_seen")},
                             "brand_id": b["id"], "brand": b["name"], "level": level(x["priority"]), "share": share, "reasons": json.loads(x["reasons"]), "focus": json.loads(x["focus"] or "null"),
                             "official": f"mine/{x['photo']}" if x["photo"] else "", "official_focus": json.loads(x["product_focus"] or "null")})
        for r in support.requests(user, b["id"]):
            requests.append({**r, "details": json.loads(r["details"]), "brand": b["name"]})
    listings.sort(key=lambda x: (not x["flagged_by"], 0 if x["flagged_by"] else -x["priority"], x["share"] if x["share"] is not None else 9))
    requests.sort(key=lambda r: r["updated_at"], reverse=True)
    return jsonify(user={"role": user["role"], "email": user["username"]}, brands=brands, products=products, listings=listings, requests=requests, high=HIGH, countries=COUNTRIES, currencies=list(TO_AED))


# ---------- products ----------
def product_of(user, product_id):
    brand_id = db.brand_of("product", product_id)
    return next(p for p in db.products(user, brand_id) if p["id"] == product_id)


@app.post("/api/product")
def save_product():
    user, form, photo = me(), request.form, request.files.get("photo")
    name, currency = form.get("name", "").strip(), form.get("currency")
    try:
        retail = float(form.get("retail", ""))
    except ValueError:
        retail = 0
    if not name or not 0 < retail < 1e9 or currency not in TO_AED:
        raise ValueError("Fill in the name and the normal price.")
    data = photo.read() if photo else None
    if form.get("id"):
        product_id = int(form["id"])
        db.edit_product(user, product_id, name, form.get("code", "").strip(), retail, currency)
    else:
        if not data:
            raise ValueError("Add a photo of the product.")
        db.store_photo("check", data)                                          # stops here if it isn't a photo, before anything is saved
        product_id = db.add_product(user, user["brand_id"] or int(form["brand_id"]), name, form.get("code", "").strip(), retail, currency, "")
    if data:
        db.save_photo(user, product_id, data)
        db.run("UPDATE product SET focus = '' WHERE id = ?", (product_id,))
    return jsonify(id=product_id)


@app.post("/api/product/<int:product_id>/remove")
def remove_product(product_id):
    db.remove_product(me(), product_id)
    return jsonify(ok=True)


@app.post("/api/product/<int:product_id>/search")
def search_product(product_id):
    """The demo never goes online: it answers with made-up pages. watch/search.py is the real search."""
    user = me()
    product = product_of(user, product_id)
    found = world.rated(world.results(product), product, db.trusted(user, product["brand_id"]))
    return jsonify(found=len(found), new=db.save_scan(user, product_id, "ae", found))


@app.post("/api/trusted")
def save_trusted():
    data = request.get_json()
    db.set_trusted(me(), int(data["brand_id"]), str(data["shops"]).splitlines())
    return jsonify(ok=True)


# ---------- listings ----------
@app.post("/api/listing/<int:listing_id>/decide")
def decide(listing_id):
    decision = request.get_json()["decision"]
    if decision not in ("", "Fake", "Genuine", "Not sure"):
        raise ValueError("Unknown decision.")
    db.decide(me(), listing_id, decision)
    return jsonify(ok=True)


@app.post("/api/listing/<int:listing_id>/flag")
def flag(listing_id):
    return jsonify(id=support.flag(me(), listing_id, request.get_json()["text"]))


@app.post("/api/flag-page")
def flag_page():
    """The manager found a page that the search missed."""
    user, data = me(), request.get_json()
    product = product_of(user, int(data["product_id"]))
    item = tidy({"link": data["link"].strip(), "title": data["title"].strip(), "source": data["shop"].strip(), "price": data["currency"], "extracted_price": float(data["price"] or 0)}, "Account manager")
    if not item or not data["title"].strip():
        raise ValueError("Fill in the title and a link that starts with https://")
    return jsonify(id=support.flag_link(user, product["id"], rate(item, product, db.trusted(user, product["brand_id"])), data["text"]))


# ---------- support ----------
@app.get("/api/request/<int:request_id>")
def one_request(request_id):
    r = support.request(me(), request_id)
    return jsonify({**r, "messages": support.conversation(me(), request_id)})


@app.post("/api/request")
def new_request():
    user, d = me(), request.get_json()
    kind, details = d["kind"], {k: str(v).strip() for k, v in d.get("details", {}).items() if str(v).strip()}
    if not d["subject"].strip():
        raise ValueError("Write a subject.")
    support.only(user, "brand")
    new = support.create(user, user["brand_id"], kind, d["subject"], d["text"].strip() or "No extra details.", d.get("country", ""), details, d.get("product_id"), d.get("listing_id"))
    return jsonify(id=new, reference=support.request(user, new)["reference"])


@app.post("/api/request/<int:request_id>/reply")
def reply(request_id):
    support.reply(me(), request_id, request.get_json()["text"])
    return jsonify(ok=True)


@app.post("/api/request/<int:request_id>/status")
def status(request_id):
    data = request.get_json()
    support.set_status(me(), request_id, data["status"], data.get("result", "").strip())
    return jsonify(ok=True)


@app.post("/api/request/<int:request_id>/result")
def result(request_id):
    form = request.form
    if form.get("currency") not in TO_AED:
        raise ValueError("Choose the currency.")
    photos = [p.read() for p in request.files.getlist("photos") if p.filename][:6]
    support.purchase_result(me(), request_id, form.get("outcome"), float(form.get("paid") or 0), form["currency"], form.get("notes", ""), photos)
    return jsonify(ok=True)


@app.post("/api/request/<int:request_id>/judge")
def judge(request_id):
    support.judge_purchase(me(), request_id, request.get_json()["decision"])
    return jsonify(ok=True)


if __name__ == "__main__":
    from waitress import serve
    port, host = int(os.getenv("PORT", 8520)), os.getenv("HOST", "127.0.0.1")       # only this computer can open it, unless HOST says otherwise
    if host != "127.0.0.1":
        print(f"Brand Watch is running on port {port}")
        sys.exit(serve(app, host=host, port=port, threads=8))
    with socket.socket() as test:
        if test.connect_ex(("127.0.0.1", port)) == 0:
            webbrowser.open(f"http://localhost:{port}")
            sys.exit("Brand Watch is already running in another window.")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.5, webbrowser.open, (f"http://localhost:{port}",)).start()
    print(f"Brand Watch is running on http://localhost:{port}\nKeep this window open. Close it to stop the app.")
    serve(app, host="127.0.0.1", port=port, threads=8)
