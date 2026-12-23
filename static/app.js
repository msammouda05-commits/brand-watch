"use strict";
/* The screens. Everything shown comes from /api/all, which only holds what this person may see. */

const $ = (sel, from = document) => from.querySelector(sel);
const $$ = (sel, from = document) => [...from.querySelectorAll(sel)];
let D = null;                                                                  // the data
const ui = { page: "listings", listing: null, request: null, tab: "To review", brand: "", product: "", type: "", done: "Open", find: "", opened: false };

// ---------- small tools ----------
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
class Html { constructor(s) { this.s = s } toString() { return this.s } }
const put = v => v === false || v == null ? "" : Array.isArray(v) ? v.map(put).join("") : v instanceof Html ? v.s : esc(v);
const h = (parts, ...values) => new Html(parts.reduce((all, p, i) => all + put(values[i - 1]) + p));   // escapes everything that isn't already h`...`
const money = (v, c) => `${Number(v).toLocaleString("en", { maximumFractionDigits: v % 1 ? 2 : 0 })} ${c}`;
const many = (n, one, more = one + "s") => `${n} ${n === 1 ? one : more}`;
const isManager = () => D.user.role === "manager";
const photo = (src, alt) => src ? h`<img src="/photo/${src}" alt="${alt}">` : h`<div class="nophoto">No photo</div>`;

function day(text) {
  const then = new Date(text.replace(" ", "T")), days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(then).setHours(0, 0, 0, 0)) / 864e5);
  return days === 0 ? "today" : days === 1 ? "yesterday" : then.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

const ICONS = {
  products: '<path d="M4 8h16v12H4zM8 8a4 4 0 0 1 8 0"/>', listings: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>', support: '<path d="M4 5h16v11H10l-4 4v-4H4z"/>',
  world: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c3 3 3 14 0 17M12 3.5c-3 3-3 14 0 17"/>', bag: '<path d="M5 8h14l-1 12H6zM9 8a3 3 0 0 1 6 0"/>', ask: '<path d="M9 9a3 3 0 1 1 4 3c-1 .5-1 1-1 2M12 17.5v.1"/>',
};
const icon = name => new Html(`<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">${ICONS[name]}</svg>`);

async function api(path, body) {
  let answer;
  const form = body instanceof FormData;
  try {
    answer = await fetch(`/api/${path}`, body === undefined ? {} : { method: "POST", body: form ? body : JSON.stringify(body), headers: form ? {} : { "Content-Type": "application/json" } });
  } catch { throw new Error("The app doesn't answer. Check that its window is still open.") }
  const data = await answer.json().catch(() => ({}));
  if (answer.status === 409) { location.reload(); throw new Error("The app was restarted.") }
  if (!answer.ok) throw Object.assign(new Error(data.error || "Something went wrong. Try again."), { status: answer.status });
  return data;
}

let hide;
function toast(text, label, action) {
  const box = $("#toast");
  box.innerHTML = h`<span>${text}</span>${label && h`<button>${label}</button>`}`;
  if (label) $("button", box).onclick = () => { box.className = ""; action() };
  box.className = "on";
  clearTimeout(hide); hide = setTimeout(() => box.className = "", label ? 7000 : 4500);
}

async function load() { D = await api("all"); }
async function refresh() { await load(); draw(); }

// ---------- the frame ----------
function draw() {
  const scroll = $(".rows")?.scrollTop || 0;
  const unread = D.requests.reduce((n, r) => n + r.unread, 0);
  const name = isManager() ? "Account manager" : D.brands[0].name;
  const link = (page, label, count) => h`<button data-go="${page}" aria-label="${label}${count ? `, ${count} unread` : ""}" ${ui.page === page && new Html('aria-current="page"')}>${icon(page)}${count > 0 && h`<u>${count}</u>`}<s>${label}</s></button>`;
  $("#app").innerHTML = h`<div class="frame"><div class="rail"><div class="logo" aria-hidden="true">B</div>
    <nav aria-label="Pages">${link("products", "Products")}${link("listings", "Listings")}${link("support", "Support", unread)}</nav>
    <button class="who" data-do="account" aria-label="Account: ${name}">${name[0]}<s>${name}</s></button></div>${{ products: drawProducts, listings: drawListings, support: drawSupport }[ui.page]()}</div>`;
  document.title = `${{ products: "Products", listings: "Listings", support: "Support" }[ui.page]}, Brand Watch`;
  if ($(".rows")) $(".rows").scrollTop = scroll;
  fit();
  talk();
}

function go(page, more = {}) {
  Object.assign(ui, { page, opened: false }, more);
  draw();
  if ($(".rows")) $(".rows").scrollTop = 0;
  scrollTo(0, 0);
}

// ---------- the public page ----------
const GAME = [["lipstick", "The metal should be gold, not silver."], ["perfume", "The cap should be amber glass, not gold metal."], ["bag", "Look at the threads. The real one has straight, clean stitching."]];
let round = 0;
const pic = (name, alt = "") => h`<img src="/static/landing/${name}.jpg" alt="${alt}">`;
const top_ = h`<header class="bar"><a href="#" class="name"><span class="logo" aria-hidden="true">B</span>Brand Watch</a><nav aria-label="Main"><a href="#about">About us</a><a href="#how">How it works</a><a href="#login">Log in</a><a class="btn" href="#register">Register</a></nav></header>`;

function game() {
  const [name] = GAME[round % GAME.length], first = Math.random() < .5 ? "real" : "fake";
  $(".game").innerHTML = h`<div class="pair">${[first, first === "real" ? "fake" : "real"].map((k, i) => h`<button data-guess="${k}">${pic(`${name}-${k}`, `${i ? "Second" : "First"} photo`)}<span></span></button>`)}</div><p aria-live="polite"><b>One of these is fake.</b> Which one?</p>`;
}

function guess(button) {
  const [, why] = GAME[round % GAME.length], right = button.dataset.guess === "fake";
  for (const b of $$(".pair button")) { b.disabled = true; b.className = b.dataset.guess; $("span", b).textContent = b.dataset.guess === "fake" ? "Fake" : "Real" }
  $(".game p").innerHTML = h`<b>${right ? "You found it." : "Not that one."}</b> ${why} <button class="text" data-do="again">Try another</button>`;
}

const row = (name, title, shop, price, share) => h`<li>${pic(name)}<div><b>${title}</b><span>${shop}</span></div><div class="price low">${price}<em>${share}%</em></div></li>`;
function drawLanding(n) {
  return h`<div class="land">${top_}
    <section class="hero"><div><h1>Find the fakes before your customers do</h1><p>Register your brand and add your products. We search the web for pages that show them and put the suspicious ones first. You decide what's fake.</p>
      <div class="go"><a class="btn" href="#register">Register your brand</a><a class="btn quiet" href="#how">See how it works</a></div></div><div class="game"></div></section>
    <section class="count"><p><b>${many(n.brands, "brand")} ${n.brands === 1 ? "is" : "are"} registered.</b> Together they watch ${many(n.products, "product")}, and we've found ${many(n.pages, "page")} that show them.</p></section>
    <section class="us" id="about"><h2>About us</h2><div><p>We help brands deal with counterfeits. A copy can show up on any website, and looking for them one by one takes a lot of time.</p><p>Brand Watch does the looking. When a page isn't enough to be sure, an account manager can have someone buy the product in a shop, so you can check the real thing.</p><p>We never tell you that something is fake. Nobody knows your product better than you, so that decision is always yours.</p></div></section>
    <section class="how" id="how"><h2>How it works</h2><ol>
      <li><div><h3>Register and add your products</h3><p>A photo, a name and the normal price are enough. Only you and your account manager can see them.</p></div><div class="show card-show">${pic("bag-real", "A leather bag")}<dl><dt>Name</dt><dd>Leather tote</dd><dt>Normal price</dt><dd>1,690 AED</dd></dl></div></li>
      <li><div><h3>We search the web</h3><p>We look for pages that show your product. A very low price or words like "replica" move a page to the top of your list.</p></div><ul class="show rows-show">${row("bag-fake", "Leather tote 1:1", "LuxLoft", 210, 12)}${row("lipstick-fake", "Lipstick, factory price", "MegaFinds", 18, 20)}${row("perfume-fake", "Perfume 50 ml, no box", "KlikMart", 95, 20)}</ul></li>
      <li><div><h3>You decide what's fake</h3><p>Compare each page with your own photo under a magnifier, then mark it. Your account manager can point out a page, but can't decide for you.</p></div><div class="show decide-show"><div>${pic("handle-real", "The real bag")}${pic("threads-fake", "Loose threads on the copy")}</div><p><span class="btn">Fake</span><span class="btn quiet">Genuine</span><span class="btn quiet">Not sure</span></p></div></li>
      <li><div><h3>Not sure? Ask for a test purchase</h3><p>Tell us the shop. Someone goes there and buys the product. You get a reference number, and your account manager tells you if it worked.</p></div><div class="show ticket-show"><span class="ref">TP-2026-0014</span><b>Leather tote at Marigold Arcade</b><div class="path"><span class="past">Requested</span><span class="past">Started</span><span class="past">Successful</span></div></div></li></ol></section>
    <section class="roles"><h2>Who does what</h2><div><div><h3>Your brand</h3><p>Sees only its own products and pages.</p><p>Decides what's fake, genuine or not sure.</p><p>Asks for a test purchase, or for help in a country.</p></div><div><h3>Your account manager</h3><p>Sees all the registered brands.</p><p>Points out suspicious pages, but never decides what's fake.</p><p>Arranges test purchases and tells you if they were successful.</p></div></div></section>
    <section class="last"><h2>Start with one product</h2><a class="btn" href="#register">Register your brand</a></section>
    <footer>Brand Watch is a portfolio project. The example brands, shops, prices and pages are made up, and their photos were made with AI.</footer></div>`;
}

function drawForm(kind) {
  const fresh = kind === "register";
  return h`<div class="land">${top_}<section class="enter"><div><h1>${fresh ? "Register your brand" : "Log in"}</h1><p class="soft">${fresh ? "Only you and your account manager will see your products." : "Welcome back."}</p>
    <form data-enter="${kind}">${fresh && field("Name of your brand", "brand", 'required maxlength=60 autocomplete="organization"')}${field("Work email", "email", 'type=email required maxlength=120 autocomplete="username"')}${field("Password", "password", `type=password required maxlength=200 ${fresh ? 'minlength=8 autocomplete="new-password"' : 'autocomplete="current-password"'}`, "", fresh ? "At least 8 characters" : "")}<p class="bad" role="alert"></p><button class="btn">${fresh ? "Register" : "Log in"}</button></form>
    <p>${fresh ? h`Already registered? <a class="text" href="#login">Log in</a>` : h`New here? <a class="text" href="#register">Register your brand</a>`}</p>
    <div class="examples"><b>Just looking around?</b><p>Use one of the example accounts, no password needed.</p><button class="btn quiet" data-example="brand">Example brand</button><button class="btn quiet" data-example="manager">Account manager</button></div></div>
    <div class="side-pics">${pic(fresh ? "bag-real" : "lipstick-real")}${pic(fresh ? "bag-fake" : "lipstick-fake")}</div></section></div>`;
}

async function door() {
  D = null;
  const kind = location.hash.slice(1), form = ["login", "register"].includes(kind);
  document.title = form ? `${kind === "login" ? "Log in" : "Register"}, Brand Watch` : "Brand Watch";
  if (form) $("#app").innerHTML = drawForm(kind);
  else { $("#app").innerHTML = drawLanding((await api("start")).counts); game() }
  const place = !form && kind && document.getElementById(kind);
  place ? place.scrollIntoView() : scrollTo(0, 0);
  if (form) $("input").focus();
}
addEventListener("hashchange", () => { if (!D && (["", "#login", "#register"].includes(location.hash) || !$("#about"))) door() });

async function inside(page) {
  history.replaceState(null, "", location.pathname);
  Object.assign(ui, { page, listing: null, request: null, tab: "To review", brand: "", product: "", type: "", done: "Open", find: "", opened: false });
  await refresh(); scrollTo(0, 0);
}

// ---------- listings ----------
const TABS = ["To review", "Fake", "Genuine", "Not sure", "All"];
const TYPES = { "": "All pages", high: "Suspicious pages", "Shop": "Shops", "Social or video": "Social or video", "Page without a price": "Pages without a price", "Trusted shop": "Trusted shops" };
const inTab = (x, tab) => tab === "All" || (tab === "To review" ? !x.decision && x.kind !== "Trusted shop" : x.decision === tab);
const shown = () => D.listings.filter(x => inTab(x, ui.type === "Trusted shop" ? "All" : ui.tab) && (!ui.brand || x.brand_id == ui.brand) && (!ui.product || x.product_id == ui.product) && (!ui.type || (ui.type === "high" ? x.priority >= D.high || x.flagged_by : x.kind === ui.type)));

function drawListings() {
  const list = shown(), hot = list.filter(x => (x.priority >= D.high || x.flagged_by) && !x.decision).length;
  if (!list.some(x => x.id === ui.listing)) ui.listing = list[0]?.id ?? null;
  const x = list.find(x => x.id === ui.listing);
  const title = ui.tab === "To review" ? `${list.length} to review` : ui.tab === "All" ? many(list.length, "page") : `${list.length} ${ui.tab.toLowerCase()}`;
  const options = isManager() ? h`<select data-pick="brand" aria-label="Brand"><option value="">All brands</option>${D.brands.map(b => h`<option value="${b.id}" ${b.id == ui.brand && "selected"}>${b.name}</option>`)}</select>`
    : D.products.length > 1 && h`<select data-pick="product" aria-label="Product"><option value="">All products</option>${D.products.map(p => h`<option value="${p.id}" ${p.id == ui.product && "selected"}>${p.name}</option>`)}</select>`;
  return h`<div class="listings ${ui.opened ? "open" : "shut"}"><div class="side"><h1>${title}</h1><p class="soft">${hot ? `${hot} ${hot === 1 ? "needs" : "need"} a closer look` : ui.tab === "To review" && list.length ? "Nothing suspicious in this list" : "Sorted by how suspicious they look"}</p>
    <div class="tabs">${TABS.map(t => h`<button data-tab="${t}" aria-pressed="${t === ui.tab}">${t}</button>`)}</div>
    <div class="picks">${options}<select data-pick="type" aria-label="Type of page">${Object.entries(TYPES).map(([v, t]) => h`<option value="${v}" ${v === ui.type && "selected"}>${t}</option>`)}</select></div>
    <div class="rows">${list.map(x => h`<button class="row" data-listing="${x.id}" ${x.id === ui.listing && new Html('aria-current="true"')}>${photo(x.thumbnail, "")}<div><b>${x.title}</b><span>${x.shop}</span></div>
      <div class="price ${x.share !== null && x.share < .6 ? "low" : ""}">${x.price ? Math.round(x.price).toLocaleString("en") : ""}<em>${x.share !== null ? `${Math.round(x.share * 100)}%` : "No price"}</em></div></button>`)}
      ${!list.length && h`<div class="empty"><b>${ui.tab === "To review" ? "All done" : "Nothing here"}</b>${ui.tab === "To review" ? D.products.length ? "Search the web again to look for new pages." : "Add a product first, then search the web." : "Try another filter."}</div>`}
      ${isManager() && h`<div class="ask"><button data-do="flag-page">Flag another page<small>One that the search didn't find</small></button></div>`}</div></div>
    ${x ? [drawListing(x), h`<div class="chat"><h3>${isManager() ? x.brand : "Account manager"}</h3><p class="soft">About this page</p><div class="thread"></div>
      <form class="write" data-talk="listing"><textarea rows="1" name="text" placeholder="${isManager() && !x.flagged_by ? "Say what looks wrong" : "Write a message"}" aria-label="Message"></textarea><button class="btn">${isManager() && !x.flagged_by ? "Flag" : "Send"}</button></form>
      ${!isManager() && h`<div class="ask"><button data-new="Test purchase" data-about="${x.id}">Request a test purchase<small>Someone buys it and checks it</small></button><button data-new="Help in a country" data-about="${x.id}">Get help in a country<small>For sellers you can't reach</small></button></div>`}</div>`]
      : h`<div class="sheet detail"><div class="empty"><b>No page selected</b>The pages of this list show up here.</div></div>`}</div>`;
}

function drawListing(x) {
  const clues = x.focus?.clues || [], off = x.share !== null;
  const reasons = [...(x.flagged_by ? ["Flagged by the account manager"] : []), ...x.reasons.filter(r => !r.startsWith("About "))];
  const zoom = (src, focus) => src && h`<i class="lens" data-src="/photo/${src}"></i>`;
  const at = f => [...(f?.at || [.5, .6]), f?.wide || .2].join(",");                // where the magnifier looks, and how wide that part is
  const open = /\.example\//.test(x.link) ? `/shop/${x.id}` : x.link;
  return h`<div class="sheet detail"><button class="back text" data-do="back">Back to the list</button><h2>${x.title}</h2><p class="soft">${x.kind === "Shop" ? "Sold by" : "Seen on"} ${x.shop}, found ${day(x.first_seen)}${/photo/i.test(x.found_by) ? " by photo" : /manager/.test(x.found_by) ? " by the account manager" : ""}</p>
    <div class="two"><div class="photo" data-at="${at(x.official_focus)}">${photo(x.official, "Official photo")}${zoom(x.official)}<span>${isManager() ? "Official photo" : "Yours"}</span></div>
      <div class="photo theirs" data-at="${at(x.focus)}">${photo(x.thumbnail, `Photo used by ${x.shop}`)}${zoom(x.thumbnail)}<span>${x.shop}</span></div></div>
    ${off && h`<div class="scale"><div><span>${money(x.price, x.currency)} ${x.share < .6 && h`<em>only ${Math.round(x.share * 100)}%</em>`}</span><span>Normal price ${money(x.retail, x.retail_currency)}</span></div><i style="--share:${Math.min(100, x.share * 100).toFixed(1)}%"></i></div>`}
    ${clues.length > 0 && h`<div class="clues">${clues.map(([a, b, text]) => h`<div><i data-src="/photo/${x.thumbnail}" data-at="${a},${b}"></i><b>${text}</b></div>`)}</div>`}
    ${reasons.length > 0 && h`<div class="why">${reasons.map(r => h`<span class="${x.kind === "Trusted shop" && "ok"}">${r}</span>`)}</div>`}
    <div class="choose">${x.decision ? h`<div class="decided">Marked as ${x.decision.toLowerCase()} ${isManager() ? `by ${x.brand}` : ""}</div>${!isManager() && h`<button class="btn quiet" data-decide="">Change</button>`}`
      : isManager() ? h`<div class="decided">${x.flagged_by ? `${x.brand} has to decide` : `${x.brand} hasn't decided yet`}</div>`
      : h`<button class="btn" data-decide="Fake">Fake</button><button class="btn quiet" data-decide="Genuine">Genuine</button><button class="btn quiet" data-decide="Not sure">Not sure</button>`}
      <a class="btn quiet" href="${open}" target="_blank" rel="noopener noreferrer">Open page</a></div></div>`;
}

async function decide(decision) {
  const x = D.listings.find(x => x.id === ui.listing), list = shown(), next = list[list.indexOf(x) + 1] || list[list.indexOf(x) - 1];
  await api(`listing/${x.id}/decide`, { decision });
  await load();
  if (decision && !shown().some(y => y.id === x.id)) ui.listing = next?.id ?? null;
  draw();
  if (decision) toast(`Marked as ${decision.toLowerCase()}`, "Undo", async () => {
    await api(`listing/${x.id}/decide`, { decision: "" });
    await load(); Object.assign(ui, { listing: x.id, page: "listings" }); draw();
  });
}

// ---------- photos and the magnifier ----------
const between = (v, a, b) => Math.max(a, Math.min(b, v));

function place(box, point, corner) {
  const img = $("img", box), lens = $(".lens", box);
  if (!lens || !img?.naturalWidth) return;
  const W = box.clientWidth, H = box.clientHeight, big = Math.max(W / img.naturalWidth, H / img.naturalHeight), w = img.naturalWidth * big, t = img.naturalHeight * big;
  const at = box.dataset.at.split(",").map(Number), left = between(at[0] * w - W * .42, 0, w - W), top = between(at[1] * t - H * .5, 0, t - H);
  img.style.objectPosition = `${w > W ? left / (w - W) * 100 : 0}% ${t > H ? top / (t - H) * 100 : 0}%`;
  const size = Math.min(188, W * .68, H * .56), WIDE = point ? 900 : between(size * .84 / at[2], 460, 860), scale = WIDE / w;
  const seen = point ? [(point[0] + left) / w, (point[1] + top) / t] : at;
  const spot = point || [W - size / 2 - 14, H - size / 2 - 14];
  Object.assign(lens.style, { width: `${size}px`, height: `${size}px`, left: `${spot[0] - size / 2}px`, top: `${spot[1] - size / 2}px`, backgroundImage: `url("${lens.dataset.src}")`,
    backgroundSize: `${WIDE}px`, backgroundPosition: `${size / 2 - 5 - seen[0] * WIDE}px ${size / 2 - 5 - seen[1] * t * scale}px` });
}

function fit() {
  for (const box of $$(".photo")) {
    const img = $("img", box);
    if (!img) continue;
    img.complete ? place(box) : img.onload = () => place(box);
    box.onpointermove = e => { const r = box.getBoundingClientRect(); place(box, [e.clientX - r.left, e.clientY - r.top]) };
    box.onpointerleave = () => place(box);
  }
  for (const i of $$(".clues i")) {
    const [x, y] = i.dataset.at.split(",").map(Number), size = Math.max(620, i.clientWidth * 2.6);
    Object.assign(i.style, { backgroundImage: `url("${i.dataset.src}")`, backgroundSize: `${size}px`, backgroundPosition: `${between(i.clientWidth / 2 - x * size, i.clientWidth - size, 0)}px ${between(i.clientHeight / 2 - y * size, i.clientHeight - size, 0)}px` });
  }
}
addEventListener("resize", fit);

// ---------- products ----------
function drawProducts() {
  const count = (p, test) => D.listings.filter(x => x.product_id === p.id && test(x)).length;
  const hot = p => count(p, x => (x.priority >= D.high || x.flagged_by) && !x.decision);
  const last = D.products.map(p => p.last_search?.made_at || "").sort().at(-1);
  const top = h`<div class="top"><div><h1>${isManager() ? many(D.brands.length, "brand") : D.brands[0].name}</h1><p class="soft">${isManager() ? `${many(D.products.length, "product")}. ` : ""}${last ? `Last search ${day(last)} at ${last.slice(11)}` : "No search yet"}</p></div>
    <div>${!isManager() && h`<button class="btn" data-do="add-product">Add a product</button>`}</div></div>`;
  if (!D.products.length) return h`<main class="products">${top}<div class="sheet"><div class="empty"><b>Add your first product</b>You need a photo, a name and the normal price.${!isManager() && h`<br><button class="btn" data-do="add-product">Add a product</button>`}</div></div></main>`;
  if (isManager() || D.products.length > 2) return h`<main class="products">${top}${isManager() && h`<div class="brands">${D.brands.map(b => { const own = D.products.filter(p => p.brand_id === b.id), n = own.reduce((n, p) => n + hot(p), 0); return h`<button data-brand="${b.id}"><b>${b.name}</b><span class="${n ? "hot" : "soft"}">${n ? many(n, "suspicious page") : own.length ? "Nothing suspicious" : "No products yet"}</span></button>` })}</div>`}<div class="grid">${D.products.map(p => h`<div class="card"><button class="pic" data-pages="${p.id}" aria-label="See the pages of ${p.name}">${photo(p.photo, "")}</button><button class="btn" data-search="${p.id}">Search the web</button>
    <div class="line"><b>${p.name}</b><span class="soft">${money(p.retail, p.currency)}</span></div><div class="line"><span class="${hot(p) ? "hot" : "soft"}">${hot(p) ? many(hot(p), "suspicious page") : "Nothing suspicious"}</span><button class="text" data-edit="${p.id}">Edit</button></div></div>`)}</div></main>`;
  return h`<main class="products">${top}<div class="big"><div>${D.products.map(p => h`<div class="sheet one">${photo(p.photo, p.name)}<div><h2>${p.name}</h2><p class="soft">${p.code ? `${p.code}, normal price ` : "Normal price "}${money(p.retail, p.currency)}</p>
      <div class="counts">${[["Suspicious", hot(p), "To review", "high"], ["To review", count(p, x => inTab(x, "To review")), "To review", ""], ["Fake", count(p, x => x.decision === "Fake"), "Fake", ""], ["Genuine", count(p, x => x.decision === "Genuine"), "Genuine", ""]].map(([label, n, tab, type]) => h`<button data-pages="${p.id}" data-in="${tab}" data-type="${type}">${label}<b class="${label === "Suspicious" && n && "hot"}">${n}</b></button>`)}</div>
      <div class="do"><button class="btn" data-search="${p.id}">Search the web</button><button class="btn quiet" data-pages="${p.id}">Review the pages</button></div>
      <div class="more"><button class="text" data-edit="${p.id}">Edit</button><button class="text" data-remove="${p.id}">Remove</button></div></div></div>`)}</div>
    <div><div class="box"><h3>Trusted shops</h3>${D.brands[0].trusted.length ? h`<ul>${D.brands[0].trusted.map(s => h`<li>${s}</li>`)}</ul>` : h`<p>Shops you add here are never suspicious.</p>`}<button class="text" data-do="trusted">Change the list</button></div>
    <div class="box"><h3>Need a hand?</h3><p>Your account manager can buy a product for you, or help you in another country.</p><button class="text" data-go="support">Open support</button></div></div></div></main>`;
}

async function searchWeb(button) {
  const id = Number(button.dataset.search);
  button.disabled = true; button.textContent = "Searching...";
  const [answer] = await Promise.all([api(`product/${id}/search`, {}), new Promise(done => setTimeout(done, 1100))]);
  await refresh();
  toast(answer.found ? `${many(answer.found, "made-up page")} found, ${answer.new ? `${answer.new} new` : "nothing new"}` : "Nothing found for this product.", answer.found && "See them", () => seePages(id));
}

function seePages(id, tab = "To review", type = "") {
  const p = D.products.find(p => p.id == id);
  go("listings", { tab, type, brand: isManager() ? p.brand_id : "", product: id, listing: null });
}

// ---------- support ----------
const KINDS = { "Test purchase": ["Request a test purchase", "Someone visits the shop and buys it", "bag"], "Help in a country": ["Get help in a country", "Sellers, customs or police", "world"], "Question": ["Ask a question", "Your account manager replies", "ask"] };
const closed = r => ["Done", "Declined", "Cancelled"].includes(r.status);
function pill(r) {
  const [text, look] = { "New": isManager() ? ["New", "turn"] : ["Sent", ""], "In progress": ["Started", ""], "Waiting for the brand": isManager() ? ["Waiting", ""] : ["Your turn", "turn"], "Done": r.outcome === "Not successful" ? ["Not successful", ""] : r.outcome ? !r.verdict && !isManager() ? ["You decide", "turn"] : ["Successful", "done"] : ["Done", "done"] }[r.status] || [r.status, ""];
  return h`<span class="pill ${look}">${text}</span>`;
}
const where = r => ({ "Test purchase": `Test purchase, ${r.country}`, "Help in a country": `Help in ${r.country}`, "Flagged listing": "Flagged by the account manager" }[r.kind] || r.kind);
function picture(r) {
  const x = r.listing_id && D.listings.find(x => x.id === r.listing_id), p = r.product_id && D.products.find(p => p.id === r.product_id);
  return r.details.photos?.length ? `mine/${r.details.photos[0]}` : x ? x.thumbnail : p ? p.photo : "";
}

function drawSupport() {
  const words = ui.find.trim().toLowerCase();
  const list = D.requests.filter(r => words ? `${r.reference} ${r.subject} ${r.brand}`.toLowerCase().includes(words) : (!isManager() || closed(r) === (ui.done === "Finished")) && (!ui.brand || r.brand_id == ui.brand));
  if (!list.some(r => r.id === ui.request)) ui.request = list[0]?.id ?? null;
  const r = list.find(r => r.id === ui.request);
  return h`<div class="support ${ui.opened ? "open" : "shut"}"><div class="side"><h1>Support</h1>
    ${isManager() ? h`<div class="tabs">${["Open", "Finished"].map(t => h`<button data-done="${t}" aria-pressed="${t === ui.done}">${t}</button>`)}</div><div class="picks"><select data-pick="brand" aria-label="Brand"><option value="">All brands</option>${D.brands.map(b => h`<option value="${b.id}" ${b.id == ui.brand && "selected"}>${b.name}</option>`)}</select></div>`
      : h`<div class="new">${Object.entries(KINDS).map(([kind, [title, text, i]]) => h`<button data-new="${kind}"><i>${icon(i)}</i><div>${title}<small>${text}</small></div></button>`)}</div>`}
    <input class="find" type="search" placeholder="Find a reference, like TP-2026-0001" aria-label="Find a request" value="${ui.find}">
    <div class="rows">${list.map(r => h`<button class="row" data-request="${r.id}" ${r.id === ui.request && new Html('aria-current="true"')}>${photo(picture(r), "")}<div><b>${r.subject}</b>${r.reference && h`<span class="ref">${r.reference}</span>`}<span>${isManager() ? `${r.brand}. ${where(r)}` : where(r)}</span></div>${pill(r)}</button>`)}
    ${!list.length && h`<div class="empty"><b>${words ? "Nothing found" : "No requests"}</b>${words ? "Check the reference and try again." : isManager() ? "New requests from the brands show up here." : "Choose one of the three options to start."}</div>`}</div></div>
    ${r ? h`<div class="sheet"><div class="about">${drawRequest(r)}</div><div class="chat"><h3>${isManager() ? r.brand : "Account manager"}</h3><div class="thread"></div><form class="write" data-talk="request"><textarea rows="1" name="text" placeholder="Write a message" aria-label="Message"></textarea><button class="btn">Send</button></form></div></div>` : h`<div class="sheet"><div class="empty"><b>Nothing selected</b>A request and its conversation show up here.</div></div>`}</div>`;
}

function drawRequest(r) {
  const { photos = [], ...facts } = r.details, x = r.listing_id && D.listings.find(x => x.id === r.listing_id);
  const act = (status, label, quiet) => h`<button class="btn ${quiet && "quiet"}" data-status="${status}">${label}</button>`;
  const finish = r.kind === "Test purchase" ? h`<button class="btn" data-do="result">Add the result</button>` : h`<button class="btn" data-do="finish">Finish</button>`;
  const buttons = r.kind === "Flagged listing" || closed(r) ? null : isManager() ? (r.status === "New" ? [act("In progress", "Start"), h`<button class="btn quiet" data-do="decline">Decline</button>`] : [finish, r.status === "In progress" ? act("Waiting for the brand", `Wait for ${r.brand}`, true) : act("In progress", "Continue", true)]) : r.status === "New" && act("Cancelled", "Cancel this request", true);
  const image = picture(r);
  return h`<button class="back text" data-do="back">Back to the list</button><div class="tags">${pill(r)}${r.reference && h`<span class="ref">${r.reference}</span>`}</div><h2>${r.subject}</h2><p class="soft">${isManager() ? `${r.brand}. ` : ""}${where(r)}</p><div class="path"></div>
    ${(r.outcome || r.result) && h`<div class="verdict ${r.outcome === "Not successful" && "no"}">${r.outcome ? `The test purchase was ${r.outcome.toLowerCase()}` : r.result}${r.outcome && r.result && h`<small>${r.result}</small>`}</div>`}
    ${r.outcome === "Successful" && h`<div class="judge">${r.verdict ? h`<b>${isManager() ? r.brand : "You"} decided: ${r.verdict.toLowerCase()}</b>${!isManager() && h`<button class="text" data-judge="">Change</button>`}` : isManager() ? h`<b>${r.brand} decides if it's fake</b>` : h`<b>Is it fake?</b><button class="btn" data-judge="Fake">Fake</button><button class="btn quiet" data-judge="Genuine">Genuine</button><button class="btn quiet" data-judge="Not sure">Not sure</button>`}</div>`}
    ${Object.keys(facts).length > 0 && h`<dl class="facts">${Object.entries(facts).map(([k, v]) => h`<dt>${k}</dt><dd>${v}</dd>`)}</dl>`}
    ${photos.length ? h`<div class="proof">${photos.map((p, i) => h`<a href="/photo/mine/${p}" target="_blank"><img src="/photo/mine/${p}" alt="Photo ${i + 1} of the purchase"></a>`)}</div>` : image && h`<div class="proof"><a href="/photo/${image}" target="_blank"><img src="/photo/${image}" alt="${r.product || r.subject}"></a></div>`}
    ${(buttons || x) && h`<div class="choose">${buttons}${x && h`<button class="btn ${(buttons || x.decision) && "quiet"}" data-see="${x.id}">${isManager() || x.decision ? "See the page" : "Review this page"}</button>`}</div>`}`;
}

/* Fills in the conversation that is on the screen, and marks it as read. */
async function talk() {
  const thread = $(".thread");
  if (!thread) return;
  const about = ui.page === "listings" ? D.requests.find(r => r.listing_id === ui.listing) : D.requests.find(r => r.id === ui.request);
  thread.dataset.request = about?.id ?? "";
  if (!about) { thread.innerHTML = h`<p class="soft">${isManager() ? "Flag this page to tell the brand what looks wrong." : "Not sure about this page? Ask your account manager."}</p>`; return }
  const r = await api(`request/${about.id}`);
  if (!thread.isConnected || thread.dataset.request != about.id) return;
  const status = m => m.text.match(/^Status: ([A-Za-z ]+)\.(?: (.*))?$/s);
  const decided = m => m.text.match(/^Decision: ([A-Za-z ]+)\.$/);
  const said = { "In progress": "Started", "Waiting for the brand": `Waiting for ${about.brand}`, "Done": "Finished", "Declined": "Declined", "Cancelled": "Cancelled" };
  thread.innerHTML = h`${r.messages.map(m => status(m) ? h`<div class="step">${said[status(m)[1]] || status(m)[1]} ${day(m.sent_at)}</div>` : decided(m) ? h`<div class="step">${about.brand} decided: ${decided(m)[1].toLowerCase()}, ${day(m.sent_at)}</div>` : h`<div class="m ${Boolean(m.from_manager) === isManager() && "me"}">${m.text}</div>`)}`;
  thread.scrollTop = thread.scrollHeight;
  if ($(".path")) {
    const when = s => r.messages.find(m => status(m)?.[1] === s)?.sent_at, end = closed(about) ? about.status : "Done";
    const last = about.kind === "Test purchase" && end === "Done" ? about.outcome || "Result" : { Done: "Finished" }[end] || end;
    const steps = about.kind === "Flagged listing" ? [["Flagged", r.created_at], [closed(about) ? "Answered" : isManager() ? `${about.brand} reviews it` : "You review it", closed(about) && r.updated_at]] : [["Requested", r.created_at], ...(closed(about) && !when("In progress") ? [] : [["Started", when("In progress")]]), [last, closed(about) && (when(end) || r.updated_at)]];
    $(".path").innerHTML = h`${steps.map(([name, at]) => h`<span class="${at && "past"}">${name}${at && h`<small>${day(at)[0].toUpperCase() + day(at).slice(1)}</small>`}</span>`)}`;
  }
  if (about.unread) {                                                          // now it's read, so the number goes down
    about.unread = 0;
    const left = D.requests.reduce((n, r) => n + r.unread, 0), dot = $(".rail u");
    if (dot) left ? dot.textContent = left : dot.remove();
  }
}

async function say(form) {
  const text = form.text.value.trim();
  if (!text) return form.text.focus();
  const id = $(".thread").dataset.request;
  if (id) await api(`request/${id}/reply`, { text });
  else if (isManager()) await api(`listing/${ui.listing}/flag`, { text });
  else { const x = D.listings.find(x => x.id === ui.listing); await api("request", { kind: "Question", subject: x.title, text, listing_id: x.id, product_id: x.product_id }) }
  const flagged = !id && isManager(), keep = ui.listing;
  form.text.value = "";
  await load(); ui.listing = keep; draw();
  if (flagged) toast(`Flagged. ${D.listings.find(x => x.id === keep).brand} will see it first.`);
}

// ---------- windows ----------
function ask(title, text, body, label, send) {
  const d = $("#dialog");
  d.innerHTML = h`<h2>${title}</h2>${text && h`<p class="soft">${text}</p>`}<form>${body}<p class="bad" role="alert"></p><div class="end"><button type="button" class="btn quiet" data-do="close">Cancel</button><button class="btn">${label}</button></div></form>`;
  const form = $("form", d), button = $(".end .btn:last-child", d);
  form.onsubmit = async e => {
    e.preventDefault(); button.disabled = true; $(".bad", d).textContent = "";
    try { const after = await send(new FormData(form)); d.close(); await load(); after ? after() : draw() }
    catch (problem) { $(".bad", d).textContent = problem.message }
    finally { button.disabled = false }
  };
  d.showModal();
}
const field = (label, name, more = "", value = "", hint = "") => h`<label>${label}${hint && h`<small>${hint}</small>`}<input name="${name}" value="${value}" ${new Html(more)}></label>`;
const area = (label, name, more = "", value = "", hint = "") => h`<label>${label}${hint && h`<small>${hint}</small>`}<textarea name="${name}" ${new Html(more)}>${value}</textarea></label>`;
const choice = (label, name, options, value = "", first = "", more = "") => h`<label>${label}<select name="${name}" ${new Html(more)}>${first && h`<option value="">${first}</option>`}${options.map(o => { const [v, t] = Array.isArray(o) ? o : [o, o]; return h`<option value="${v}" ${v == value && "selected"}>${t}</option>` })}</select></label>`;

function editProduct(p) {
  ask(p ? "Edit the product" : "Add a product", p ? "" : "The photo is used to find pages that show it.", h`${field("Name", "name", "required maxlength=80", p?.name)}<div class="half">${field("Normal price", "retail", "type=number min=0.01 step=0.01 required", p?.retail)}${choice("Currency", "currency", D.currencies, p?.currency || "AED")}</div>
    ${field("Product code", "code", "maxlength=40", p?.code, "Optional")}${field(p ? "New photo" : "Photo", "photo", `type=file accept="image/jpeg,image/png,image/webp" ${p ? "" : "required"}`, "", p ? "Leave empty to keep the current one" : "JPG, PNG or WebP")}`, p ? "Save" : "Add the product",
    async data => { if (p) data.append("id", p.id); await api("product", data); return () => { draw(); toast(p ? "Saved" : "Product added") } });
}

function newRequest(kind, listingId) {
  const x = D.listings.find(x => x.id == listingId), buy = kind === "Test purchase", help = kind === "Help in a country";
  const products = choice("Product", "product_id", D.products.map(p => [p.id, p.name]), x?.product_id ?? (D.products.length === 1 ? D.products[0].id : ""), buy ? "" : "No specific product");
  ask(KINDS[kind][0], { "Test purchase": "Someone goes there to buy it. You get a reference number, and your account manager tells you if it worked.", "Help in a country": "Tell your account manager what is happening and where.", "Question": "" }[kind],
    h`${buy ? h`${products}${field("Shop", "Shop", "required maxlength=80", x?.shop)}${field(x ? "Address or link" : "Address", "Address", "required maxlength=300", x?.link)}${choice("Country", "country", D.countries, "", "Choose a country", "required")}<div class="half">${field("Maximum budget", "budget", 'maxlength=30 placeholder="500 AED"', "", "Optional")}${field("Needed by", "Needed by", "type=date", "", "Optional")}</div>`
      : help ? h`${choice("Country", "country", D.countries, "", "Choose a country", "required")}${choice("What do you need?", "subject", ["Find out who is selling", "Register with customs", "Contact the police", "Contact a marketplace", "Something else"])}${products}${choice("Urgent", "Urgent", ["No", "Yes"])}`
      : h`${field("Subject", "subject", "required maxlength=100")}${products}`}${area(buy ? "What should the buyer check?" : "Message", "text", kind === "Question" ? "required" : "")}`, "Send the request",
    async data => {
      const v = Object.fromEntries(data), p = D.products.find(p => p.id == v.product_id);
      const details = buy ? { "Shop": v.Shop, "Address": v.Address, "Quantity": 1, "Maximum budget": v.budget, "Needed by": v["Needed by"] && day(v["Needed by"] + " 12:00") } : help ? { "Urgent": v.Urgent } : {};
      const { id, reference } = await api("request", { kind, subject: buy ? `${p.name} at ${v.Shop}` : v.subject, text: v.text, country: v.country || "", details, product_id: Number(v.product_id) || null, listing_id: x?.id ?? null });
      return () => { go("support", { request: id, brand: "", find: "", opened: true }); toast(reference ? `Sent. Your reference is ${reference}` : "Sent to your account manager") };
    });
}

const windows = {
  account: () => {
    $("#dialog").innerHTML = h`<h2>${isManager() ? "Account manager" : D.brands[0].name}</h2><p class="soft">Logged in as ${D.user.email}</p><div class="menu"><button class="btn" data-do="leave">Log out</button>${isManager() && h`<button class="btn quiet" data-do="restart">Reset the demo</button>`}<button class="btn quiet" data-do="close">Close</button></div>`;
    $("#dialog").showModal();
  },
  close: () => $("#dialog").close(),
  leave: async () => { await api("leave", {}); $("#dialog").close(); history.replaceState(null, "", location.pathname); await door() },
  again: () => { round++; game() },
  restart: () => { $("#dialog").close(); ask("Reset the demo?", "This removes every brand that registered, with its products and requests. Only the made-up brands stay. You can't undo this.", "", "Reset", async () => { await api("restart", {}); return () => { Object.assign(ui, { listing: null, request: null, tab: "To review", type: "", brand: "", product: "", find: "" }); draw(); toast("Everything is back to the start") } }) },
  back: () => { ui.opened = false; draw() },
  "add-product": () => editProduct(),
  trusted: () => ask("Trusted shops", "Pages from these shops are never suspicious.", area("Website addresses", "shops", "rows=6", D.brands[0].trusted.join("\n"), "One per line, like myshop.com. It counts from the next search."), "Save", async data => { await api("trusted", { brand_id: D.brands[0].id, shops: data.get("shops") }); return () => { draw(); toast("Saved") } }),
  "flag-page": () => ask("Flag another page", "The brand sees it at the top of its list.", h`${choice("Product", "product_id", D.products.map(p => [p.id, p.name]))}${field("Title of the page", "title", "required maxlength=160")}${field("Shop", "shop", "required maxlength=80")}${field("Link", "link", 'type=url required placeholder="https://"')}<div class="half">${field("Price", "price", "type=number min=0 step=0.01", "", "Optional")}${choice("Currency", "currency", D.currencies, "AED")}</div>${area("What looks wrong?", "text", "required")}`, "Flag it",
    async data => { await api("flag-page", Object.fromEntries(data)); return () => { draw(); toast("Flagged") } }),
  finish: () => ask("Finish this request", "", area("What was the result?", "result", "required"), "Finish", async data => { await api(`request/${ui.request}/status`, { status: "Done", result: data.get("result") }); return finished }),
  decline: () => ask("Decline this request", "", area("Why?", "result", "required"), "Decline", async data => { await api(`request/${ui.request}/status`, { status: "Declined", result: data.get("result") }); return finished }),
  result: () => ask("Was the test purchase successful?", "You only say if it worked. The brand decides if the product is fake.", h`${choice("Result", "outcome", ["Successful", "Not successful"], "", "Choose one", "required")}<div class="half">${field("Price paid", "paid", "type=number min=0 step=0.01", "", "If it was bought")}${choice("Currency", "currency", D.currencies, "AED")}</div>${area("What happened?", "notes", "", "", "Needed if it wasn't successful")}${field("Photos", "photos", 'type=file multiple accept="image/jpeg,image/png,image/webp"', "", "Up to 6")}`, "Save the result",
    async data => { await api(`request/${ui.request}/result`, data); return finished }),
};
const finished = () => { ui.done = "Finished"; draw(); toast("Saved. The brand can see the result.") };

// ---------- clicks ----------
document.addEventListener("click", async e => {
  const b = e.target.closest("button");
  if (!b || b.disabled) return;
  const d = b.dataset;
  try {
    if (d.example) { await api("example", { who: d.example }); await inside("listings") }
    else if (d.guess) guess(b);
    else if (d.brand) go("listings", { tab: "To review", type: "", brand: Number(d.brand), product: "", listing: null });
    else if (d.judge !== undefined) { await api(`request/${ui.request}/judge`, { decision: d.judge }); await refresh(); if (d.judge) toast(`Marked as ${d.judge.toLowerCase()}`) }
    else if (d.go) go(d.go, { type: "", product: "", find: "" });
    else if (d.do) await windows[d.do]();
    else if (d.tab) go("listings", { tab: d.tab, listing: null });
    else if (d.done) go("support", { done: d.done, request: null, find: "" });
    else if (d.listing) { ui.listing = Number(d.listing); ui.opened = true; draw(); if (innerWidth <= 960) scrollTo(0, 0) }
    else if (d.request) { ui.request = Number(d.request); ui.opened = true; draw(); if (innerWidth <= 960) scrollTo(0, 0) }
    else if (d.decide !== undefined) await decide(d.decide);
    else if (d.search) await searchWeb(b);
    else if (d.pages) seePages(Number(d.pages), d.in, d.type);
    else if (d.edit) editProduct(D.products.find(p => p.id == d.edit));
    else if (d.remove) { const p = D.products.find(p => p.id == d.remove); ask(`Remove ${p.name}?`, "Its pages and your decisions are removed too. You can't undo this.", "", "Remove", async () => { await api(`product/${p.id}/remove`, {}); return () => { draw(); toast("Removed") } }) }
    else if (d.new) newRequest(d.new, d.about);
    else if (d.see) { const x = D.listings.find(x => x.id == d.see); go("listings", { tab: x.decision || (x.kind === "Trusted shop" ? "All" : "To review"), type: "", brand: "", product: "", listing: x.id, opened: true }) }
    else if (d.status) { await api(`request/${ui.request}/status`, { status: d.status }); if (d.status === "Cancelled") toast("Request cancelled"); await refresh() }
  } catch (problem) { b.disabled = false; if (problem.status === 401) await door(); else { toast(problem.message); if (d.search) draw() } }
});
document.addEventListener("change", e => { const pick = e.target.dataset.pick; if (pick) { ui[pick] = e.target.value; ui.listing = ui.request = null; draw() } });
document.addEventListener("input", e => {
  if (!e.target.matches(".find")) return;
  ui.find = e.target.value; draw();
  const box = $(".find"); box.focus(); box.setSelectionRange(ui.find.length, ui.find.length);
});
document.addEventListener("submit", async e => {
  const kind = e.target.dataset.enter;
  if (kind) {
    e.preventDefault();
    const b = $("button", e.target); b.disabled = true; $(".bad", e.target).textContent = "";
    try { await api(kind, Object.fromEntries(new FormData(e.target))); await inside(kind === "register" ? "products" : "listings") }
    catch (problem) { $(".bad", e.target).textContent = problem.message; b.disabled = false }
    return;
  }
  if (!e.target.dataset.talk) return;
  e.preventDefault();
  const b = $("button", e.target); b.disabled = true;
  try { await say(e.target) } catch (problem) { toast(problem.message); b.disabled = false }
});
document.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey && e.target.closest(".write") && e.target.tagName === "TEXTAREA") { e.preventDefault(); e.target.form.requestSubmit() }
});

(async () => {
  try { (await api("start")).user ? await refresh() : await door() }
  catch (problem) { $("#app").innerHTML = h`<div class="empty"><b>Brand Watch couldn't start</b>${problem.message}</div>` }
})();
