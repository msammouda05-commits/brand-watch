# Brand Watch

**Find the fakes before your customers do.** A brand registers, adds its products, and gets a list of web pages that show them, with the most suspicious ones first. The brand decides what's fake. An account manager helps with the hard cases.

![Comparing a suspicious page with the real product](docs/demo.gif)

**[Watch the full video](docs/how-it-works.mp4)** (2 minutes)

> This is a demo. Every brand, product, shop, price and page is made up, and the photos were made with AI. The shops use addresses ending in `.example`, which can never be real websites.

## Who does what

| | The brand | The account manager |
|---|---|---|
| Sees | Only its own products, pages and requests | All the registered brands |
| Fake or genuine? | **Decides** | Can point out a page, but never decides |
| Test purchases | Asks for one, gets a reference like `TP-2026-0007` | Says if it was successful or not, with photos |

```mermaid
flowchart TD
    A[Register] --> B[Add a product]
    B --> C[Search the web]
    C --> D[Most suspicious pages first]
    D --> E{Is it fake?}
    E -->|The brand decides| F[Fake, genuine or not sure]
    E -->|Can't tell from a photo| G[Test purchase in a shop]
    G -->|The manager adds photos and the result| E
```

## Screenshots

| The first page | A finished test purchase |
|---|---|
| ![The first page, with a small game: which one is fake?](docs/landing.png) | ![A test purchase with its reference number, result and photos](docs/test_purchase.png) |

## Try it

You need Python 3.10 or newer.

**Windows:** download the project, then double-click `run_app.bat`.

**Mac or Linux:**

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

It opens on `http://localhost:8520`. Register a brand, or use one of the two example accounts on the login page.

## How a page gets its score

The score goes from 0 to 100 and only decides the order. It never says that something is fake.

| Clue | Points |
|---|---|
| The price is under 30%, 45% or 60% of the normal price | 45, 30 or 15 |
| The title says "replica", "1:1", "AAA" or similar | 50 |
| The title says "no box", "inspired", "factory" or similar | 10 |
| It uses the brand's own photo without being a trusted shop | 10 |

Second-hand items have lower price limits, because a used product can honestly be cheap. Trusted shops always get 0.

## What is real and what is made up

- **Real:** the accounts and permissions, the score, the requests, the photo upload, and the search code in `watch/search.py`, which uses Google Lens and Google Shopping through [SerpApi](https://serpapi.com).
- **Made up:** the results. The demo never goes online. "Search the web" answers with the pages in `demo/data.json`, and for your own products it makes up a few pages from your photo.
- **Not automatic:** the close-ups, like "Loose threads", are written in the demo data. The app doesn't detect them.

## How it's built

Python, Flask and SQLite, with plain HTML, CSS and JavaScript. No framework or build step in the browser.

```
app.py            the web server
static/           the screens, their style and the font
templates/        the two HTML pages
watch/db.py       storage, accounts, and who may see what
watch/support.py  requests, test purchases and their references
watch/priority.py the score
watch/search.py   the live search, not used by the demo
demo/             the made-up brands, pages and photos
tests/            run them with: python -m pytest
```

Some choices I'm happy with:

- **Permissions live in the storage layer, not in the screens.** Every function gets the logged-in person and checks what they may see. A new screen can't leak another brand's data by mistake.
- **References can't be given twice.** They are created inside a single database write, and the database refuses duplicates.
- **Passwords are never stored,** only a scrambled version (scrypt with a random salt). After five wrong tries in a minute, the login waits.
- **Everything typed by a person is escaped** before it's shown, and the pages only load their own files.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

They check, for example, that a brand can't open another brand's pages or photos, that the manager can't decide what's fake, that the first page never shows a brand's name, and a full test purchase from start to end.

## Settings

| Variable | What it does |
|---|---|
| `PORT` | The port, 8520 by default |
| `HOST` | `0.0.0.0` lets other computers open it. By default, only yours can |
| `BRAND_WATCH_SEPARATE` | `1` gives each visitor a temporary copy, so strangers never see each other's brands. Always use it online |
| `BRAND_WATCH_FOLDER` | Where accounts and photos are kept, `private/` by default |

## What's missing

- A way to reset a forgotten password
- A check that the person who registers really owns the brand
- Emails when something changes

## Credits

I came up with the idea, the roles and the rules, and built it with the help of Claude, an AI assistant. The font is [Schibsted Grotesk](https://github.com/schibsted/schibsted-grotesk), under the SIL Open Font License (`static/font-license.txt`).
