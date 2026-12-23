"""
Everything that is stored, in one SQLite file: brand_watch.db

Who can see what is decided HERE and not in the screens. Each function receives the
logged-in user and calls check(), so a brand can never reach another brand's data.
"""
import hashlib
import hmac
import io
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image, ImageOps

DEFAULT_FOLDER = Path(os.getenv("BRAND_WATCH_FOLDER", Path(__file__).parent.parent / "private"))


def folder():
    """Where the database and photos are. The demo replaces this, so every visitor gets their own copy."""
    return DEFAULT_FOLDER


TABLES = """
CREATE TABLE IF NOT EXISTS brand (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS user (id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, password TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('brand', 'manager')), brand_id INTEGER REFERENCES brand,
    CHECK ((role = 'brand') = (brand_id IS NOT NULL)));
CREATE TABLE IF NOT EXISTS product (id INTEGER PRIMARY KEY, brand_id INTEGER NOT NULL REFERENCES brand, name TEXT NOT NULL,
    code TEXT NOT NULL DEFAULT '', retail REAL NOT NULL CHECK (retail > 0), currency TEXT NOT NULL, image_url TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trusted (brand_id INTEGER NOT NULL REFERENCES brand, shop TEXT NOT NULL, PRIMARY KEY (brand_id, shop));
CREATE TABLE IF NOT EXISTS scan (id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES product, made_at TEXT NOT NULL,
    country TEXT NOT NULL, found INTEGER NOT NULL, new INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS listing (id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES product, link_key TEXT NOT NULL,
    link TEXT NOT NULL, title TEXT NOT NULL, shop TEXT NOT NULL, domain TEXT NOT NULL, thumbnail TEXT NOT NULL, price REAL,
    currency TEXT, condition TEXT NOT NULL DEFAULT '', found_by TEXT NOT NULL, kind TEXT NOT NULL, priority INTEGER NOT NULL,
    reasons TEXT NOT NULL, decision TEXT NOT NULL DEFAULT '', decided_by TEXT NOT NULL DEFAULT '', first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL, UNIQUE (product_id, link_key));
CREATE TABLE IF NOT EXISTS message (id INTEGER PRIMARY KEY, brand_id INTEGER NOT NULL REFERENCES brand,
    listing_id INTEGER REFERENCES listing, sender TEXT NOT NULL, from_manager INTEGER NOT NULL, text TEXT NOT NULL,
    sent_at TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS request (id INTEGER PRIMARY KEY, brand_id INTEGER NOT NULL REFERENCES brand, kind TEXT NOT NULL,
    subject TEXT NOT NULL, country TEXT NOT NULL DEFAULT '', details TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL,
    product_id INTEGER REFERENCES product ON DELETE SET NULL, listing_id INTEGER REFERENCES listing ON DELETE SET NULL,
    result TEXT NOT NULL DEFAULT '', created_by TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
"""
NEW_COLUMNS = [("product", "photo", "TEXT NOT NULL DEFAULT ''"), ("listing", "flagged_by", "TEXT NOT NULL DEFAULT ''"),
               ("listing", "flag_note", "TEXT NOT NULL DEFAULT ''"), ("listing", "focus", "TEXT NOT NULL DEFAULT ''"),
               ("product", "focus", "TEXT NOT NULL DEFAULT ''"), ("request", "reference", "TEXT NOT NULL DEFAULT ''"),
               ("request", "outcome", "TEXT NOT NULL DEFAULT ''"), ("request", "verdict", "TEXT NOT NULL DEFAULT ''"), ("message", "request_id", "INTEGER REFERENCES request")]
days_ago = 0                                                                   # only the demo changes this, to give the made-up data a past


def now():
    return (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M")


@contextmanager
def connect():
    folder().mkdir(exist_ok=True)
    conn = sqlite3.connect(folder() / "brand_watch.db")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.executescript(TABLES)
        for table, column, kind in NEW_COLUMNS:                                # brings older databases up to date
            if column not in [c["name"] for c in conn.execute(f"PRAGMA table_info({table})")]:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_reference ON request (reference) WHERE reference != ''")
        with conn:
            yield conn
    finally:
        conn.close()


def rows(sql, args=()):
    with connect() as c:
        return [dict(r) for r in c.execute(sql, args)]


def run(sql, args=()):
    with connect() as c:
        return c.execute(sql, args).lastrowid


# ---------- accounts ----------
def scramble(password, salt=None):
    """Passwords are never stored, only a scrambled version that can't be turned back."""
    salt = salt or os.urandom(16)
    return f"{salt.hex()}:{hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()}"


def add_user(username, password, role, brand_id=None):
    return run("INSERT INTO user (username, password, role, brand_id) VALUES (?, ?, ?, ?)",
               (username.strip().lower(), scramble(password), role, brand_id))


def register(brand, email, password):
    """A new brand and its login. The email is the username."""
    brand, email = " ".join(brand.split()), email.strip().lower()
    if not 2 <= len(brand) <= 60:
        raise ValueError("Write the name of your brand.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("This email doesn't look right.")
    if len(password) < 8:
        raise ValueError("The password needs at least 8 characters.")
    hidden = scramble(password)
    with connect() as c:
        if any(r["name"].casefold() == brand.casefold() for r in c.execute("SELECT name FROM brand")):
            raise ValueError("This brand is already registered.")
        if c.execute("SELECT 1 FROM user WHERE username = ?", (email,)).fetchone():
            raise ValueError("This email already has an account. Log in instead.")
        brand_id = c.execute("INSERT INTO brand (name) VALUES (?)", (brand,)).lastrowid
        return c.execute("INSERT INTO user (username, password, role, brand_id) VALUES (?, ?, 'brand', ?)", (email, hidden, brand_id)).lastrowid


def log_in(username, password):
    found = rows("SELECT * FROM user WHERE username = ?", (username.strip().lower(),))
    stored = found[0]["password"] if found else scramble("nobody")
    correct = hmac.compare_digest(scramble(password, bytes.fromhex(stored.split(":")[0])), stored)
    return {k: found[0][k] for k in ("id", "username", "role", "brand_id")} if found and correct else None


def check(user, brand_id):
    if user["role"] != "manager" and user["brand_id"] != brand_id:
        raise PermissionError("This belongs to another brand.")


def brand_of(table, row_id):
    sql = {"product": "SELECT brand_id FROM product WHERE id = ?",
           "listing": "SELECT brand_id FROM listing JOIN product ON product.id = product_id WHERE listing.id = ?"}[table]
    found = rows(sql, (row_id,))
    if not found:
        raise PermissionError("Not found.")
    return found[0]["brand_id"]


# ---------- brands and products ----------
def brands(user):
    if user["role"] == "manager":
        return rows("SELECT * FROM brand ORDER BY name")
    return rows("SELECT * FROM brand WHERE id = ?", (user["brand_id"],))


def products(user, brand_id):
    check(user, brand_id)
    return rows("SELECT * FROM product WHERE brand_id = ? ORDER BY name", (brand_id,))


def add_product(user, brand_id, name, code, retail, currency, image_url):
    check(user, brand_id)
    return run("INSERT INTO product (brand_id, name, code, retail, currency, image_url) VALUES (?, ?, ?, ?, ?, ?)",
               (brand_id, name, code, retail, currency, image_url))


def photo_path(product):
    return folder() / "photos" / product["photo"] if product.get("photo") else None


def store_photo(prefix, data):
    """Keeps a smaller copy of a photo: SerpApi accepts 500 KB at most. Raises ValueError if it isn't a photo."""
    try:
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGBA")
        white = Image.new("RGBA", image.size, "white")
        white.alpha_composite(image)
        photo = white.convert("RGB")
        photo.thumbnail((1000, 1000))
    except (OSError, ValueError, Image.DecompressionBombError):
        raise ValueError("This file couldn't be read as a photo. Use a JPG, PNG or WebP.") from None
    (folder() / "photos").mkdir(parents=True, exist_ok=True)
    for quality in (88, 75, 60, 40):
        small = io.BytesIO()
        photo.save(small, "JPEG", quality=quality)
        if small.tell() < 450_000:
            break
    name = f"{prefix}-{hashlib.sha256(small.getvalue()).hexdigest()[:8]}.jpg"
    (folder() / "photos" / name).write_bytes(small.getvalue())
    return name


def save_photo(user, product_id, data):
    check(user, brand_of("product", product_id))
    run("UPDATE product SET photo = ? WHERE id = ?", (store_photo(product_id, data), product_id))


def edit_product(user, product_id, name, code, retail, currency):
    check(user, brand_of("product", product_id))
    run("UPDATE product SET name = ?, code = ?, retail = ?, currency = ? WHERE id = ?", (name, code, retail, currency, product_id))


def remove_product(user, product_id):
    """Also removes its listings and searches. Requests to the manager stay, without the link to the listing."""
    check(user, brand_of("product", product_id))
    with connect() as c:
        for table in ("message", "request"):
            c.execute(f"UPDATE {table} SET listing_id = NULL WHERE listing_id IN (SELECT id FROM listing WHERE product_id = ?)", (product_id,))
        for table in ("listing", "scan"):
            c.execute(f"DELETE FROM {table} WHERE product_id = ?", (product_id,))
        c.execute("DELETE FROM product WHERE id = ?", (product_id,))


def trusted(user, brand_id):
    check(user, brand_id)
    return [r["shop"] for r in rows("SELECT shop FROM trusted WHERE brand_id = ? ORDER BY shop", (brand_id,))]


def set_trusted(user, brand_id, shops):
    check(user, brand_id)
    with connect() as c:
        c.execute("DELETE FROM trusted WHERE brand_id = ?", (brand_id,))
        c.executemany("INSERT OR IGNORE INTO trusted VALUES (?, ?)", [(brand_id, s.strip().lower()) for s in shops if s.strip()])


# ---------- listings ----------
def save_scan(user, product_id, country, found):
    """Adds new listings and refreshes the known ones. A decision already made is never overwritten."""
    check(user, brand_of("product", product_id))
    new = 0
    with connect() as c:
        for x in found:
            known = c.execute("SELECT 1 FROM listing WHERE product_id = ? AND link_key = ?", (product_id, x["link_key"])).fetchone()
            new += not known
            c.execute("""INSERT INTO listing (product_id, link_key, link, title, shop, domain, thumbnail, price, currency, condition,
                             found_by, kind, priority, reasons, focus, first_seen, last_seen)
                         VALUES (:product_id, :link_key, :link, :title, :shop, :domain, :thumbnail, :price, :currency, :condition,
                             :found_by, :kind, :priority, :reasons, :focus, :now, :now)
                         ON CONFLICT (product_id, link_key) DO UPDATE SET title = excluded.title, thumbnail = excluded.thumbnail,
                             price = excluded.price, currency = excluded.currency, found_by = excluded.found_by, kind = excluded.kind,
                             priority = excluded.priority, reasons = excluded.reasons, last_seen = excluded.last_seen""",
                      {"focus": "", **x, "product_id": product_id, "now": now()})
        c.execute("INSERT INTO scan (product_id, made_at, country, found, new) VALUES (?, ?, ?, ?, ?)", (product_id, now(), country, len(found), new))
    return new


def last_scan(user, product_id):
    check(user, brand_of("product", product_id))
    found = rows("SELECT * FROM scan WHERE product_id = ? ORDER BY id DESC LIMIT 1", (product_id,))
    return found[0] if found else None


def listings(user, brand_id):
    check(user, brand_id)
    return rows("""SELECT listing.*, product.name AS product, product.retail, product.currency AS retail_currency, product.image_url, product.photo, product.focus AS product_focus
                   FROM listing JOIN product ON product.id = product_id WHERE brand_id = ? ORDER BY flagged_by = '', priority DESC, listing.id""", (brand_id,))


def decide(user, listing_id, decision):
    """Only the brand can say what is fake. The account manager can't, not even for a brand."""
    if user["role"] != "brand":
        raise PermissionError("Only the brand can decide this.")
    check(user, brand_of("listing", listing_id))
    run("UPDATE listing SET decision = ?, decided_by = ? WHERE id = ?", (decision, user["username"] if decision else "", listing_id))
    if not decision:                                                           # the brand changed its mind, so the flag is open again
        run("UPDATE request SET status = 'Waiting for the brand', result = '' WHERE listing_id = ? AND kind = 'Flagged listing' AND status = 'Done'", (listing_id,))
    if decision:                                                               # the brand has answered the manager's flag
        run("UPDATE request SET status = 'Done', result = ?, updated_at = ? WHERE listing_id = ? AND kind = 'Flagged listing' AND status != 'Done'",
            (f"Marked as {decision.lower()} by {user['username']}", now(), listing_id))
