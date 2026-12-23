"""
Requests between a brand and its account manager. Each one has a status and its own conversation.

  From the brand:   Question, Help in a country, Test purchase
  From the manager: Flagged listing

Each test purchase gets its own reference, like TP-2026-0007. The manager says if the purchase
was successful or not. Whether the product is fake is for the brand to decide.
"""
import json

from watch.db import brand_of, check, connect, decide, now, rows, run, store_photo
from watch.search import clean_link

FROM_BRAND = ("Question", "Help in a country", "Test purchase")
OUTCOMES = ("Successful", "Not successful")
VERDICTS = ("Fake", "Genuine", "Not sure")
OPEN = ("New", "In progress", "Waiting for the brand")
STATUSES = OPEN + ("Done", "Declined", "Cancelled")


def only(user, role):
    if user["role"] != role:
        raise PermissionError(f"Only the {'account manager' if role == 'manager' else 'brand'} can do this.")


def request(user, request_id):
    found = rows("""SELECT request.*, product.name AS product, listing.title AS listing_title, listing.link AS listing_link
                    FROM request LEFT JOIN product ON product.id = request.product_id LEFT JOIN listing ON listing.id = request.listing_id
                    WHERE request.id = ?""", (request_id,))
    if not found:
        raise PermissionError("Not found.")
    check(user, found[0]["brand_id"])
    return {**found[0], "details": json.loads(found[0]["details"])}


def requests(user, brand_id):
    """Newest activity first, with the number of messages this person hasn't read."""
    check(user, brand_id)
    return rows("""SELECT request.*, (SELECT count(*) FROM message WHERE request_id = request.id AND seen = 0 AND from_manager = ?) AS unread
                   FROM request WHERE brand_id = ? ORDER BY updated_at DESC, id DESC""", (int(user["role"] == "brand"), brand_id))


def create(user, brand_id, kind, subject, text, country="", details=None, product_id=None, listing_id=None):
    check(user, brand_id)
    only(user, "brand" if kind in FROM_BRAND else "manager")
    for table, row_id in (("product", product_id), ("listing", listing_id)):
        if row_id is not None and brand_of(table, row_id) != brand_id:
            raise PermissionError("This belongs to another brand.")
    if kind == "Help in a country" and not country:
        raise ValueError("Choose a country.")
    if kind == "Test purchase" and not (country and (details or {}).get("Shop") and (details or {}).get("Address")):
        raise ValueError("Fill in the country, the shop and its address.")
    status = "New" if kind in FROM_BRAND else "Waiting for the brand"
    series = f"TP-{now()[:4]}-" if kind == "Test purchase" else ""
    request_id = run("""INSERT INTO request (reference, brand_id, kind, subject, country, details, status, product_id, listing_id, created_by, created_at, updated_at)
                        VALUES (CASE WHEN ?1 = '' THEN '' ELSE ?1 || printf('%04d', (SELECT coalesce(max(CAST(substr(reference, 9) AS INTEGER)), 0) + 1 FROM request WHERE reference LIKE ?1 || '%')) END,
                                ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12)""",
                     (series, brand_id, kind, subject.strip(), country, json.dumps(details or {}), status, product_id, listing_id, user["username"], now(), now()))
    reply(user, request_id, text)
    return request_id


def reply(user, request_id, text):
    r = request(user, request_id)
    if not text.strip():
        raise ValueError("Write a message first.")
    with connect() as c:
        c.execute("INSERT INTO message (brand_id, request_id, sender, from_manager, text, sent_at) VALUES (?, ?, ?, ?, ?, ?)",
                  (r["brand_id"], request_id, user["username"], int(user["role"] == "manager"), text.strip(), now()))
        c.execute("UPDATE request SET updated_at = ? WHERE id = ?", (now(), request_id))
        if user["role"] == "brand" and r["status"] == "Waiting for the brand" and r["kind"] != "Flagged listing":
            c.execute("UPDATE request SET status = 'In progress' WHERE id = ?", (request_id,))


def conversation(user, request_id):
    """Returns the messages and marks them as read."""
    request(user, request_id)
    found = rows("SELECT * FROM message WHERE request_id = ? ORDER BY id", (request_id,))
    if any(not m["seen"] and m["from_manager"] == (user["role"] == "brand") for m in found):
        run("UPDATE message SET seen = 1 WHERE request_id = ? AND from_manager = ?", (request_id, int(user["role"] == "brand")))
    return found


def set_status(user, request_id, status, result=""):
    """The manager moves a request forward. The brand can only cancel one that hasn't started."""
    r = request(user, request_id)
    if status not in STATUSES:
        raise ValueError("Unknown status.")
    if user["role"] == "brand" and not (status == "Cancelled" and r["status"] == "New" and r["kind"] in FROM_BRAND):
        raise PermissionError("Only the account manager can change this status.")
    if r["kind"] == "Test purchase" and status == "Done" and not r["outcome"]:
        raise ValueError("Say if the test purchase was successful or not.")
    run("UPDATE request SET status = ?, result = CASE WHEN ? = '' THEN result ELSE ? END, updated_at = ? WHERE id = ?", (status, result, result, now(), request_id))
    reply(user, request_id, f"Status: {status}." + (f" {result}" if result else ""))


def purchase_result(user, request_id, outcome, paid, currency, notes, photos=()):
    """The manager closes a test purchase: did it work, what did it cost, and what is on the photos."""
    only(user, "manager")
    r = request(user, request_id)
    if r["kind"] != "Test purchase" or r["status"] not in OPEN:
        raise ValueError("This isn't an open test purchase.")
    if outcome not in OUTCOMES:
        raise ValueError("Say if the test purchase was successful or not.")
    if outcome == "Not successful" and not notes.strip():
        raise ValueError("Tell the brand why it didn't work.")
    names = [store_photo(f"request{request_id}", p) for p in photos]
    details = {**r["details"], **({"Price paid": f"{paid:,.2f} {currency}"} if paid else {}), "photos": r["details"].get("photos", []) + names}
    run("UPDATE request SET details = ?, outcome = ? WHERE id = ?", (json.dumps(details), outcome, request_id))
    set_status(user, request_id, "Done", notes.strip())


def judge_purchase(user, request_id, verdict):
    """After a successful purchase, the brand decides what was bought. This also answers the page it was about."""
    only(user, "brand")
    r = request(user, request_id)
    if r["outcome"] != "Successful":
        raise ValueError("You can decide this after a successful test purchase.")
    if verdict not in ("",) + VERDICTS:
        raise ValueError("Unknown decision.")
    run("UPDATE request SET verdict = ? WHERE id = ?", (verdict, request_id))
    if r["listing_id"]:
        decide(user, r["listing_id"], verdict)
    if verdict:
        reply(user, request_id, f"Decision: {verdict}.")


# ---------- flags ----------
def flag(user, listing_id, note):
    only(user, "manager")
    brand_id = brand_of("listing", listing_id)
    if not note.strip():
        raise ValueError("Explain why it looks suspicious.")
    x = rows("SELECT title, product_id, flagged_by FROM listing WHERE id = ?", (listing_id,))[0]
    if x["flagged_by"]:
        raise ValueError("This listing is already flagged.")
    run("UPDATE listing SET flagged_by = ?, flag_note = ?, decision = '', decided_by = '' WHERE id = ?", (user["username"], note.strip(), listing_id))
    return create(user, brand_id, "Flagged listing", x["title"], note, product_id=x["product_id"], listing_id=listing_id)


def flag_link(user, product_id, item, note):
    """Flags a page that the search didn't find. `item` comes from priority.rate()."""
    only(user, "manager")
    check(user, brand_of("product", product_id))
    if not note.strip():
        raise ValueError("Explain why it looks suspicious.")
    key = clean_link(item["link"])
    known = rows("SELECT id FROM listing WHERE product_id = ? AND link_key = ?", (product_id, key))
    listing_id = known[0]["id"] if known else run(
        """INSERT INTO listing (product_id, link_key, link, title, shop, domain, thumbnail, price, currency, found_by, kind, priority, reasons, first_seen, last_seen)
           VALUES (?, ?, ?, ?, ?, ?, '', ?, ?, 'Account manager', 'Shop', ?, ?, ?, ?)""",
        (product_id, key, item["link"], item["title"], item["shop"], item["domain"], item["price"], item["currency"], item["priority"], item["reasons"], now(), now()))
    return flag(user, listing_id, note)


def unread(user, brand_id):
    return sum(r["unread"] for r in requests(user, brand_id))
