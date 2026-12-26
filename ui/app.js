"use strict";
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const main = $("#main");
let info, S = null, T = null, products = {}, sections = {};
let screenEl = null, map = null, stream = null;

/* ---------- drawings ---------- */
const trolley = (x, y, s) => `<g transform="translate(${x} ${y}) scale(${s})">
  <path d="M-96-40h-34" stroke="#ffd84d" stroke-width="16" stroke-linecap="round"/>
  <path d="M-96-44L-70 92" stroke="#dfe9e7" stroke-width="12" stroke-linecap="round"/>
  <path d="M-90-20H120L96 72H-72z" fill="#fff"/><path d="M60-20h60L96 72H50z" fill="#d6e4e1"/>
  <path d="M-50-20l8 92M-10-20l4 92M30-20v92M70-20l-6 92M-84 10H112M-78 42H104" stroke="#9db8b4" stroke-width="5"/>
  <rect x="-84" y="88" width="186" height="46" rx="20" fill="#ff7f50"/><path d="M50 88h32a20 20 0 0 1 20 20v6a20 20 0 0 1-20 20H38c14-10 18-30 12-46z" fill="#e0602f"/>
  <circle cx="-44" cy="140" r="20" fill="#0d2b2d"/><circle cx="62" cy="140" r="20" fill="#0d2b2d"/><circle cx="-44" cy="140" r="7" fill="#9db8b4"/><circle cx="62" cy="140" r="7" fill="#9db8b4"/>
  <rect x="-118" y="-128" width="104" height="72" rx="16" fill="#0d2b2d"/><path d="M-66-56v18" stroke="#0d2b2d" stroke-width="12"/>
  <path d="M-92-94v10M-42-94v10" stroke="#ffd84d" stroke-width="10" stroke-linecap="round"/><path d="M-78-74c6 6 18 6 24 0" stroke="#ffd84d" stroke-width="5" stroke-linecap="round" fill="none"/></g>`;
const goods = `<ellipse cx="-30" cy="-34" rx="22" ry="26" fill="#d7263d"/><rect x="-4" y="-84" width="40" height="70" rx="4" fill="#5aa9f5"/><rect x="-4" y="-84" width="40" height="16" fill="#fff"/><path d="M44-20c-4-50 10-76 26-90 12 22 16 60 8 90z" fill="#6fb04a"/><circle cx="92" cy="-34" r="20" fill="#ff9a1f"/>`;
const person = (x, y, s, c = "#ff7f50") => `<g transform="translate(${x} ${y}) scale(${s})"><path d="M-22 60l-8 100M20 60l10 100" stroke="#6f9bd1" stroke-width="28" stroke-linecap="round"/><path d="M-36-30c0-30 72-30 72 0l6 100h-84z" fill="${c}"/><path d="M36-24l26 60M-36-24l-24 62" stroke="${c}" stroke-width="20" stroke-linecap="round"/><circle cy="-84" r="32" fill="#a8683f"/><path d="M-34-84c-4-52 72-52 68 0-14-22-48-26-68 0z" fill="#25160e"/></g>`;
const svg = (box, body, cls = "") => `<svg viewBox="${box}" class="${cls}" aria-hidden="true">${body}</svg>`;

function welcomeScene() {
  const cols = ["#d7263d", "#ffb01f", "#6fb04a", "#5aa9f5", "#fff", "#f0609e", "#ff7f50"];
  let s = '<rect width="820" height="740" fill="#0c6166"/>';
  for (let r = 0; r < 4; r++) {
    const y = 40 + r * 132;
    for (let i = 0; i < 13; i++) {
      const w = 48, h = 58 + ((i * 7 + r * 5) % 4) * 11, x = 14 + i * 63, c = cols[(i * 3 + r * 2) % 7];
      s += (i + r) % 3 ? `<rect x="${x}" y="${y + 100 - h}" width="${w}" height="${h}" rx="6" fill="${c}"/><rect x="${x}" y="${y + 100 - h * .6}" width="${w}" height="${h * .28}" fill="#0d2b2d" opacity=".18"/>`
        : `<circle cx="${x + 24}" cy="${y + 76}" r="24" fill="${c}"/>`;
    }
    s += `<rect y="${y + 100}" width="820" height="16" fill="#07484c"/>`;
  }
  s += '<path d="M0 560h820v180H0z" fill="#ffd84d"/><path d="M0 560h820v20H0z" fill="#e0b52a"/><ellipse cx="420" cy="690" rx="270" ry="24" fill="#d1a522"/>';
  return `<svg class="scene" viewBox="0 0 820 740" preserveAspectRatio="xMidYMax slice" aria-hidden="true">${s}<g transform="translate(430 412) scale(1.75)">${goods}</g>${trolley(430, 412, 1.75)}</svg>`;
}
const ART = {
  manual: svg("0 0 480 300", person(120, 130, .85, "#cf1f35") + '<path d="M150 116l60 0" stroke="#cf1f35" stroke-width="17" stroke-linecap="round"/>' + trolley(320, 150, .95)),
  auto: svg("0 0 480 300", '<g fill="none" stroke="#ffd84d" stroke-width="10" stroke-linecap="round"><path d="M360 60c40 30 40 90 0 120M390 30c64 50 64 130 0 180"/></g>' + trolley(210, 150, .95)),
  guide: svg("0 0 480 300", '<path d="M40 260H190V150H330V80" fill="none" stroke="#3a49f0" stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/><path d="M370 122c-16-26-44-44-44-76a44 44 0 0 1 88 0c0 32-28 50-44 76z" fill="#cf1f35" transform="translate(-40 -20)"/><circle cx="330" cy="26" r="15" fill="#fff"/>' + trolley(150, 190, .62)),
  follow: svg("0 0 480 300", person(370, 130, .85) + trolley(140, 160, .85) + '<path d="M252 130h46M252 160h46" stroke="#ffd84d" stroke-width="10" stroke-linecap="round" stroke-dasharray="2 20"/>'),
  fresh: svg("0 0 480 300", '<rect x="130" y="10" width="220" height="280" rx="18" fill="#fff"/><g stroke="#07484c" stroke-width="12" stroke-linecap="round"><path d="M210 70h100M210 125h80M210 180h100"/></g><g fill="none" stroke="#cf1f35" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"><path d="M160 70l10 10 18-22M160 125l10 10 18-22"/></g><circle cx="172" cy="180" r="10" fill="#cfdedb"/><g transform="rotate(38 330 230)"><rect x="318" y="140" width="26" height="110" fill="#3a49f0"/><path d="M318 250h26l-13 30z" fill="#25160e"/></g>'),
  known: svg("0 0 480 300", '<rect x="160" y="4" width="160" height="292" rx="24" fill="#0d2b2d"/><rect x="172" y="24" width="136" height="246" rx="8" fill="#fff"/><g fill="#0d2b2d"><path d="M188 60h36v36h-36zM256 60h36v36h-36zM188 128h36v36h-36z"/><path d="M234 60h12v24h-12zM234 100h24v12h-24zM264 108h28v12h-28zM234 128h12v36h-12zM256 134h16v14h-16zM278 128h14v36h-14z"/></g><g fill="#fff"><path d="M197 69h18v18h-18zM265 69h18v18h-18zM197 137h18v18h-18z"/></g><rect x="188" y="192" width="104" height="16" rx="8" fill="#ffd84d"/><rect x="188" y="222" width="70" height="16" rx="8" fill="#cfdedb"/>'),
  push: svg("0 0 520 420", '<path d="M0 372h520" stroke="#cfdedb" stroke-width="8"/>' + person(130, 200, 1.05, "#cf1f35") + '<path d="M166 178l66 6" stroke="#cf1f35" stroke-width="21" stroke-linecap="round"/><g transform="translate(360 212) scale(1.05)">' + goods + "</g>" + trolley(360, 212, 1.05)),
  basket: svg("0 0 520 420", '<path d="M0 372h520" stroke="#cfdedb" stroke-width="8"/>' + trolley(180, 212, 1.05) + '<path d="M356 210h116l12 160H344z" fill="#ffd84d"/><path d="M384 230v-30c0-40 60-40 60 0v30" fill="none" stroke="#07484c" stroke-width="9"/><path d="M200 120c40-70 130-70 170 20" fill="none" stroke="#3a49f0" stroke-width="12" stroke-linecap="round" stroke-dasharray="2 24"/><path d="M350 128l22 18 10-28" fill="none" stroke="#3a49f0" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/>'),
  happy: svg("0 0 520 420", '<path d="M0 372h520" stroke="#cfdedb" stroke-width="8"/><g transform="translate(270 212) scale(1.05)">' + goods + "</g>" + trolley(270, 212, 1.05)),
};
const ARROW = {
  left: '<path d="M18 21V12a3 3 0 0 0-3-3H5M10 4L5 9l5 5"/>', right: '<path d="M6 21V12a3 3 0 0 1 3-3h10M14 4l5 5-5 5"/>',
  straight: '<path d="M12 21V4M6 10l6-6 6 6"/>', here: '<path d="M4 13l5 5L20 6"/>', pause: '<path d="M9 5v14M15 5v14"/>',
};
const icon = (n) => `<svg viewBox="0 0 24 24">${ARROW[n]}</svg>`;

/* ---------- talking to the trolley ---------- */
async function act(action, args = {}) {
  try {
    const r = await fetch("/api/action", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action, ...args }) });
    const data = await r.json();
    if (!r.ok) { toast(data.error); return false; }
    apply(data);
    return true;
  } catch { toast("The trolley is not answering. Please try again."); return false; }
}
let toastTimer;
function toast(text) {
  $("#toast").textContent = text; $("#toast").hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { $("#toast").hidden = true; }, 5000);
}
function apply(state) {
  if (S && state.rev < S.rev) return;
  const prev = S; S = state;
  const screen = S.screen;
  if (!prev || prev.screen !== screen) mount(screen);
  if (S.notice && (!prev || prev.notice !== S.notice)) toast(S.notice);
  SCREENS[screen].update?.();
  if (T) onTick(T);
}
function mount(screen) {
  stopCamera(); map = null; ad.stop();
  $("#bar").hidden = screen === "welcome";
  $("#back").hidden = !["mode", "auto", "shopper", "list", "qr", "scan"].includes(screen);
  main.innerHTML = SCREENS[screen].html();
  screenEl = main.firstElementChild;
  SCREENS[screen].mount?.();
}
function onTick(t) {
  T = t;
  $("#place").textContent = t.section && ["following", "guiding", "manual"].includes(S.screen) ? "Section: " + sections[t.section].name : "";
  $("#battery").textContent = t.battery == null ? "" : `Battery ${t.battery}%`;
  map?.setPose(t.pose);
  ad.section(t.section);
  SCREENS[S.screen].tick?.(t);
}

/* ---------- ads for the section the trolley is in ---------- */
const ad = {
  el: null, sec: null, i: 0, timer: null,
  start(el) { this.el = el; this.sec = null; this.section(T?.section || "front"); },
  stop() { clearInterval(this.timer); this.el = null; },
  section(id) {
    if (!this.el || !id || id === this.sec) return;
    this.sec = id; this.i = 0; this.show();
    clearInterval(this.timer); this.timer = setInterval(() => { this.i++; this.show(); }, 8000);
  },
  show() {
    const list = info.ads[this.sec] || [];
    if (!list.length) return;
    const a = list[this.i % list.length], el = this.el;
    if (list.length === 1 && this.i > 0) return;
    el.style.background = a.bg; el.style.color = a.ink;
    el.innerHTML = `<small>${esc(sections[this.sec].name)} offer (demo ad)</small><h2>${esc(a.title)}</h2><p>${esc(a.text)}</p><img src="ads/${esc(a.image)}" alt=""><b>${esc(a.price)}</b>`;
    el.classList.remove("in"); void el.offsetWidth; el.classList.add("in");
  },
};

/* ---------- QR camera ---------- */
function stopCamera() { stream?.getTracks().forEach((t) => t.stop()); stream = null; }
async function startCamera(video) {
  let mine;
  try {
    mine = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 } } });
  } catch (e) {
    console.warn("camera", e);
    const m = $("#cam-msg"); if (m) m.textContent = "The camera isn't available. Please go back and make a new list.";
    return;
  }
  if (!video.isConnected) { mine.getTracks().forEach((t) => t.stop()); return; }
  stream = mine; video.srcObject = mine; await video.play().catch(() => {});
  const canvas = document.createElement("canvas"), ctx = canvas.getContext("2d", { willReadFrequently: true });
  let last = "", lastAt = 0;
  const look = async () => {
    if (!video.isConnected) return;
    if (video.videoWidth) {
      const k = Math.min(1, 800 / video.videoWidth);
      canvas.width = video.videoWidth * k; canvas.height = video.videoHeight * k;
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      const hit = jsQR(ctx.getImageData(0, 0, canvas.width, canvas.height).data, canvas.width, canvas.height, { inversionAttempts: "attemptBoth" });
      if (hit?.data && (hit.data !== last || Date.now() - lastAt > 5000)) { last = hit.data; lastAt = Date.now(); await act("qr", { code: hit.data }); }
    }
    setTimeout(look, 200);
  };
  look();
}

/* ---------- list builder ---------- */
const money = (n) => `${info.currency} ${n.toFixed(2)}`;
const find = { text: "", section: "" };
function drawResults() {
  const words = find.text.toLowerCase().split(/\s+/).filter(Boolean);
  const hits = info.products.filter((p) => (!find.section || words.length || p.section === find.section) &&
    words.every((w) => (p.name + " " + p.words + " " + sections[p.section].name).toLowerCase().includes(w)));
  const qty = Object.fromEntries(S.items.map((i) => [i.id, i.qty]));
  $(".results").innerHTML = hits.map((p) => `<button data-add="${p.id}" class="${qty[p.id] ? "on" : ""}"><b>${esc(p.name)}</b><span>${esc(sections[p.section].name)}, ${money(p.price)}</span><i>${qty[p.id] ? "×" + qty[p.id] : "+"}</i></button>`).join("")
    || `<p class="empty">Nothing found for “${esc(find.text)}”. Try a shorter word.</p>`;
  $(".chips").innerHTML = [{ id: "", name: "Everything" }, ...info.map.sections.filter((s) => s.id !== "front")]
    .map((s) => `<button data-sec="${s.id}" class="${!words.length && find.section === s.id ? "on" : ""}">${esc(s.name)}</button>`).join("");
}
function drawList() {
  const total = S.items.reduce((n, i) => n + i.qty * products[i.id].price, 0);
  $(".list ul").innerHTML = S.items.map((i) => `<li><span>${esc(products[i.id].name)}<small>${esc(sections[products[i.id].section].name)}</small></span>
    <button data-qty="${i.id}" data-by="-1" aria-label="One less">−</button><b>${i.qty}</b><button data-qty="${i.id}" data-by="1" aria-label="One more">+</button></li>`).join("")
    || "<li><span>Tap an item on the left to add it here.</span></li>";
  $(".sum").innerHTML = `<span>${S.items.length} ${S.items.length === 1 ? "item" : "items"}</span><b>about ${money(total)}</b>`;
  $("[data-act=plan]").disabled = !S.items.length;
}
const changeQty = (id, by) => act("set_item", { id, qty: (S.items.find((i) => i.id === id)?.qty || 0) + by });
const KEYS = ["qwertyuiop", "asdfghjkl", "zxcvbnm"];
const keyboard = () => `<div class="keys">${KEYS.map((r, n) => `<div>${[...r].map((k) => `<button data-key="${k}">${k}</button>`).join("")}${n === 2 ? '<button data-key="back" class="wide">Delete</button>' : ""}</div>`).join("")}<div><button data-key=" " class="space wide">Space</button><button data-key="hide" class="wide">Hide keyboard</button></div></div>`;

/* ---------- screens ---------- */
const choice = (title, a, b) => `<section class="choice"><h1>${title}</h1><div class="halves">${[a, b].map((c, i) =>
  `<button class="c${i + 1}" data-act="${c[0]}">${ART[c[1]]}<b>${c[2]}</b><span>${c[3]}</span></button>`).join("")}</div></section>`;
const message = (art, title, body) => `<section class="message"><div><h1>${title}</h1>${body}</div><div class="art">${art}</div></section>`;
const stopName = (leg) => leg.checkout ? "Checkout" : sections[leg.section].name;

const SCREENS = {
  welcome: { html: () => `<button class="welcome" data-act="start"><div><h1>Hello! Shall we shop?</h1><p>I can carry, follow you or lead the way.</p><span class="btn">Start</span></div>${welcomeScene()}</button>`,
    mount() { find.text = find.section = ""; } },

  mode: { html: () => choice("How do you want to use me?",
    ["manual", "manual", "Manual", "Push me like a normal trolley"], ["auto", "auto", "Autonomous", "I drive myself, hands free"]) },

  manual: { html: () => message(ART.push, "I'm all yours", `<p>Push me like a normal trolley. My motors are off, so you are in control.</p><button class="btn" data-act="stop">I've finished</button>`) },

  auto: { html: () => choice("Who leads?",
    ["guide", "guide", "Guide me", "Give me your list and I'll take you to each item"], ["follow", "follow", "Follow me", "Walk anywhere and I'll stay behind you"]) },

  scan: {
    html: () => `<section class="message scan"><div id="scan-text"></div><div class="finder">${info.scan_stream_url ? `<img src="${esc(info.scan_stream_url)}" alt="">` : ""}
      ${svg("0 0 520 460", (info.scan_stream_url ? "" : person(260, 200, 1.25)) + '<path d="M90 110V60h50M430 110V60h-50M90 350v50h50M430 350v50h-50" fill="none" stroke="#ffd84d" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/><path class="beam" d="M100 85h320" stroke="#ffd84d" stroke-width="6" opacity=".8"/>')}</div></section>`,
    update() {
      const failed = S.target === "timeout";
      $(".beam").style.display = failed ? "none" : "";
      $("#scan-text").innerHTML = failed
        ? `<h1>I couldn't see you clearly</h1><p>Stand on your own, 1 to 2 metres in front of me, then try again.</p><button class="btn" data-act="rescan">Scan again</button>`
        : `<h1>Stand still, please</h1><p>I'm learning what you look like. Stand 1 to 2 metres in front of me, alone. I follow one person only.</p><div class="meter"><i></i></div>`;
    },
    tick(t) { const m = $(".meter i"); if (m) m.style.width = t.progress * 100 + "%"; },
  },

  following: {
    html: () => `<section class="following"><div class="live"><h1></h1><p></p>${svg("0 0 620 380", '<path d="M0 352h620" stroke="#ffd84d" stroke-width="10"/><g class="walk">' + person(470, 170, 1.05) + "</g>" + '<path d="M300 190h70M300 230h70" stroke="#ffd84d" stroke-width="12" stroke-linecap="round" stroke-dasharray="2 24"/><g transform="translate(180 190) scale(1.05)">' + goods + "</g>" + trolley(180, 190, 1.05))}</div>
      <aside class="ad"></aside><div class="foot"></div></section>`,
    mount() { ad.start($(".ad")); },
    update() {
      const lost = S.target === "lost";
      screenEl.classList.toggle("lost", lost);
      $("h1", screenEl).textContent = lost ? "I lost you" : "Following you";
      $(".live p").textContent = lost ? "I've stopped. Come back in front of me and scan again." : "Walk at a normal pace. I follow only you.";
      $(".foot").innerHTML = (lost ? '<button class="btn" data-act="rescan">Scan me again</button>' : "") + `<button class="btn stop" data-act="stop">${lost ? "Finish" : "Stop following"}</button>`;
    },
    tick(t) { if (S.target === "locked" && t.distance != null) $(".live p").textContent = `Walk at a normal pace. I'm ${t.distance.toFixed(1)} m behind you.`; },
  },

  shopper: { html: () => choice("Do you have a list in our app?",
    ["new_user", "fresh", "I'm new here", "Make a list on this screen"], ["existing_user", "known", "I use the app", "Scan your QR code to get your list"]) },

  qr: {
    html: () => `<section class="message scan"><div><h1>Show me your QR code</h1><p id="cam-msg">Open your shopping list in the app and hold the code in front of my camera.</p>
      ${Object.keys(info.demo_codes).length ? `<div class="demo"><span>Demo lists:</span>${Object.entries(info.demo_codes).map(([c, n]) => `<button data-code="${esc(c)}">${esc(n)}</button>`).join("")}</div>` : ""}</div>
      <div class="finder"><video muted playsinline></video>${svg("0 0 520 460", '<path d="M130 130V90h40M390 130V90h-40M130 330v40h40M390 330v40h-40" fill="none" stroke="#ffd84d" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/>')}</div></section>`,
    mount() { startCamera($("video")); },
  },

  list: {
    html: () => `<section class="builder"><div class="find"><label class="search"><input id="q" inputmode="none" autocomplete="off" placeholder="Search milk, rice, sabun…" aria-label="Search items"><button data-key="clear">Clear</button></label>
      <div class="chips"></div><div class="results"></div>${keyboard()}</div>
      <div class="list"><h2>${S.shopper ? `Hi ${esc(S.shopper)}, here's your list` : "Your list"}</h2><ul></ul><div class="sum"></div><button class="btn" data-act="plan">Find my route</button></div></section>`,
    mount() {
      $("#q").value = find.text; $(".keys").hidden = !!S.shopper;
      $("#q").addEventListener("input", (e) => { find.text = e.target.value; drawResults(); });
      $("#q").addEventListener("focus", () => { $(".keys").hidden = false; });
    },
    update() { const y = $(".results").scrollTop, x = $(".chips").scrollLeft; drawResults(); drawList(); $(".results").scrollTop = y; $(".chips").scrollLeft = x; },
  },

  routing: {
    html: () => `<section class="routing"><div><h1>Finding your route</h1><ol></ol></div><div class="map"></div></section>`,
    mount() { map = new StoreMap($(".map"), info.map); map.overview = true; },
    update() {
      if (!S.legs.length) return;
      $("h1", screenEl).textContent = "Here's your route";
      $("ol").innerHTML = S.legs.map((l, i) => `<li style="animation-delay:${i * .12}s"><b>${i + 1}</b>${esc(stopName(l))}</li>`).join("");
      map.setRoute(S.legs, 0);
    },
  },

  guiding: {
    html: () => `<section class="guiding"><div class="map" data-panels="1"><div class="turn"></div>
      <button class="zoom" data-zoom aria-label="Show whole store or follow trolley"><svg viewBox="0 0 24 24"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg></button>
      <div class="trip"><div><b></b><span></span><div class="bar"><i></i></div></div><span class="row"></span></div></div>
      <div class="side"><div class="stop-card"></div><aside class="ad"></aside></div></section>`,
    mount() { map = new StoreMap($(".map"), info.map); ad.start($(".ad")); this.total = 0; this.turnKey = ""; },
    update() {
      const leg = S.legs[S.leg], here = S.phase === "arrived", last = S.leg === S.legs.length - 1;
      map.setRoute(S.legs, S.leg);
      $(".trip .row").innerHTML = (S.phase === "moving" ? '<button class="btn plain" data-act="pause">Pause</button>' : "") +
        (S.phase === "paused" || S.phase === "blocked" ? '<button class="btn" data-act="resume">Go on</button>' : "") + '<button class="btn stop" data-act="stop">End trip</button>';
      const items = leg.checkout ? [] : S.items.filter((i) => products[i.id].section === leg.section);
      const card = $(".stop-card"), y = $(".stop-card ul")?.scrollTop || 0;
      card.classList.toggle("now", here);
      card.innerHTML = `<h2>${here ? (leg.checkout ? "Time to pay" : "Pick up here") : "Next: " + esc(stopName(leg))}</h2>` +
        (leg.checkout ? `<p>${S.items.some((i) => !i.picked) ? "Some items are not ticked yet." : "Everything on your list is ticked."}</p>` : `<ul>${items.map((i) => `<li><button data-pick="${i.id}" class="${i.picked ? "on" : ""}"><i>${i.picked ? '<svg viewBox="0 0 24 24"><path d="M5 13l5 5L19 7"/></svg>' : ""}</i><span>${esc(products[i.id].name)}${i.qty > 1 ? " × " + i.qty : ""}</span></button></li>`).join("")}</ul>`) +
        (here ? `<button class="btn" data-act="next">${last ? "Finish" : "Go to " + esc(stopName(S.legs[S.leg + 1]))}</button>` : "");
      const ul = $(".stop-card ul"); if (ul) ul.scrollTop = y;
    },
    tick(t) {
      if (t.remaining == null) return;
      map.setAlong(S.phase === "arrived" ? 1e9 : t.along);
      const name = stopName(S.legs[S.leg]), m = (d) => `${Math.max(1, Math.round(d))} m`;
      const [ic, big, small] = {
        arrived: ["here", "You're at " + name, S.legs[S.leg].checkout ? "Please pay here" : "Take your items, then continue"],
        paused: ["pause", "Paused", "Tap Go on when you're ready"],
        blocked: ["pause", "My way is blocked", "Please clear the path, then tap Go on"],
      }[S.phase] || (t.turn === "straight" ? ["straight", `${name} in ${m(t.turn_in)}`, "Straight ahead"] : [t.turn, `Turn ${t.turn} in ${m(t.turn_in)}`, "Towards " + name]);
      const key = ic + big + small;
      if (key !== this.turnKey) { this.turnKey = key; $(".turn").innerHTML = `${icon(ic)}<div><b>${esc(big)}</b>${esc(small)}</div>`; }
      this.total = Math.max(this.total, t.remaining);
      $(".trip b").textContent = t.remaining < 1 ? "Last stop" : `${Math.max(1, Math.ceil(t.minutes))} min walk`;
      $(".trip div > span").textContent = `${Math.round(t.remaining)} m left, stop ${S.leg + 1} of ${S.legs.length}`;
      $(".trip .bar i").style.width = (this.total ? 100 * (1 - t.remaining / this.total) : 100) + "%";
    },
  },

  finish: { html: () => message(ART.happy, "What next?", `<p>${S.items.length ? `${S.items.length} ${S.items.length === 1 ? "item is" : "items are"} still on your list. I'll keep it if you stay.` : "I can keep helping, or head home."}</p>
      <div class="row"><button class="btn" data-act="keep">Keep using</button><button class="btn plain" data-act="done">I'm done</button></div>`) },

  clear: { html: () => message(ART.basket, "Please empty the trolley", `<ul><li>Take out all your items and bags</li><li>Check the bottom of the basket</li><li>Step back, I'm about to drive home</li></ul><button class="btn" data-act="empty">It's empty, go home</button>`) },

  returning: {
    html: () => `<section class="guiding"><div class="map" data-panels="1"><div class="turn"></div><div class="trip"><div><b></b><span>Thank you for shopping with me</span></div><button class="btn stop" data-act="stop_return">Stop</button></div></div>
      <div class="side"><aside class="ad"></aside></div></section>`,
    mount() { map = new StoreMap($(".map"), info.map); map.overview = true; ad.start($(".ad")); },
    update() {
      const stuck = S.phase === "blocked";
      $(".turn").innerHTML = `${icon(stuck ? "pause" : "straight")}<div><b>${stuck ? "My way is blocked" : "Going back to my nest"}</b>${stuck ? "Please tell a staff member" : "Please keep the way clear"}</div>`;
      $(".trip b").textContent = "Bye for now!";
    },
  },
};

/* ---------- touch ---------- */
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  const d = b.dataset;
  if (d.act) act(d.act);
  else if (d.add) changeQty(d.add, 1);
  else if (d.qty) changeQty(d.qty, +d.by);
  else if (d.pick) act("pick", { id: d.pick });
  else if (d.code) act("qr", { code: d.code });
  else if ("zoom" in d) map.overview = !map.overview;
  else if ("sec" in d) { find.section = d.sec; find.text = $("#q").value = ""; drawResults(); $(".results").scrollTop = 0; }
  else if (d.key) {
    if (d.key === "hide") { $(".keys").hidden = true; return; }
    find.text = d.key === "clear" ? "" : d.key === "back" ? find.text.slice(0, -1) : find.text + d.key;
    $("#q").value = find.text; drawResults(); $(".results").scrollTop = 0;
  }
});
document.addEventListener("contextmenu", (e) => e.preventDefault());

async function boot() {
  try { info = await (await fetch("/api/info")).json(); } catch { $("#offline").hidden = false; return setTimeout(boot, 1000); }
  products = Object.fromEntries(info.products.map((p) => [p.id, p]));
  sections = Object.fromEntries(info.map.sections.map((s) => [s.id, s]));
  $("#brand").textContent = info.brand;
  let wasOffline = false;
  const es = new EventSource("/api/events");
  es.addEventListener("state", (e) => apply(JSON.parse(e.data)));
  es.addEventListener("tick", (e) => { if (S) onTick(JSON.parse(e.data)); });
  es.onopen = () => { if (wasOffline) location.reload(); $("#offline").hidden = true; };
  es.onerror = () => { wasOffline = true; $("#offline").hidden = false; };
}
boot();
