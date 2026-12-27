"use strict";
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const main = $("#main");
let info, S = null, T = null, products = {}, sections = {};
let screenEl = null, map = null;

/* ---------- drawings ---------- */
// Handle on the left; flip = -1 puts it on the right, for driving in reverse.
const trolley = (x, y, s, flip = 1) => `<g transform="translate(${x} ${y}) scale(${s * flip} ${s})">
  <path d="M-96-40h-34" stroke="#ffd84d" stroke-width="16" stroke-linecap="round"/>
  <path d="M-96-44L-70 92" stroke="#dfe9e7" stroke-width="12" stroke-linecap="round"/>
  <path d="M-90-20H120L96 72H-72z" fill="#fff"/><path d="M60-20h60L96 72H50z" fill="#d6e4e1"/>
  <path d="M-50-20l8 92M-10-20l4 92M30-20v92M70-20l-6 92M-84 10H112M-78 42H104" stroke="#9db8b4" stroke-width="5"/>
  <rect x="-84" y="88" width="186" height="46" rx="20" fill="#ff7f50"/><path d="M50 88h32a20 20 0 0 1 20 20v6a20 20 0 0 1-20 20H38c14-10 18-30 12-46z" fill="#e0602f"/>
  <circle cx="-44" cy="140" r="20" fill="#0d2b2d"/><circle cx="62" cy="140" r="20" fill="#0d2b2d"/><circle cx="-44" cy="140" r="7" fill="#9db8b4"/><circle cx="62" cy="140" r="7" fill="#9db8b4"/>
  <rect x="-118" y="-128" width="104" height="72" rx="16" fill="#0d2b2d"/><path d="M-66-56v18" stroke="#0d2b2d" stroke-width="12"/>
  <g class="eyes"><path d="M-92-94v10M-42-94v10" stroke="#ffd84d" stroke-width="10" stroke-linecap="round"/></g><path d="M-78-74c6 6 18 6 24 0" stroke="#ffd84d" stroke-width="5" stroke-linecap="round" fill="none"/></g>`;
// Side view, facing right, in the trolley's own units (feet at y = 160, hands reach x = -118).
const profile = (c, dark, arms) => `<g stroke-linecap="round" stroke-linejoin="round" fill="none">
  <path d="M-222 26L-248 92L-282 146" stroke="#5a83b8" stroke-width="27"/><path d="M-284 150h26" stroke="#fff" stroke-width="17"/>
  ${arms ? `<path d="M-206-76L-168-40L-112-42" stroke="${dark}" stroke-width="19"/>` : `<path d="M-212-74L-184-22L-160 14" stroke="${dark}" stroke-width="19"/>`}
  <path d="M-218 26L-190 88L-196 148" stroke="#6f9bd1" stroke-width="29"/><path d="M-196 150h28" stroke="#fff" stroke-width="17"/></g>
  <path d="M-240-70c0-34 54-38 60-2 4 30 0 66-4 104h-70c-4-34 6-66 14-102z" fill="${c}"/>
  <path d="M-218-104h22v-18h-22z" fill="#8f5733"/><path d="M-236-146a31 31 0 0 1 62-2l9 11-9 5c-2 18-14 27-30 27-18 0-32-14-32-41z" fill="#a8683f"/>
  <path d="M-240-134c-10-54 58-66 70-22-14 4-28 4-38 0 0 10-2 18-8 22l-6 14c-10 0-16-6-18-14z" fill="#25160e"/><circle cx="-184" cy="-143" r="4" fill="#25160e"/><path d="M-187-129c1 6 7 8 12 5" stroke="#5c2c18" stroke-width="3" stroke-linecap="round" fill="none"/>`;
// Hands are drawn after the trolley so they close over the handle.
const pushing = (x, y, s, c = "#cf1f35", dark = "#9e1426", load = "") => `<g transform="translate(${x} ${y}) scale(${s})">${profile(c, dark, true)}${load}${trolley(0, 0, 1)}
  <path d="M-216-72L-180-30L-130-40" stroke="${c}" stroke-width="21" stroke-linecap="round" stroke-linejoin="round" fill="none"/><circle cx="-106" cy="-42" r="11" fill="#8f5733"/><circle cx="-124" cy="-41" r="12.5" fill="#a8683f"/></g>`;
const walking = (x, y, s, c = "#ff7f50", dark = "#d85f32") => `<g transform="translate(${x} ${y}) scale(${s})">${profile(c, dark, false)}<path d="M-216-72L-240-20L-226 20" stroke="${dark}" stroke-width="21" stroke-linecap="round" stroke-linejoin="round" fill="none"/><circle cx="-225" cy="24" r="11" fill="#a8683f"/></g>`;
const goods = `<ellipse cx="-30" cy="-34" rx="22" ry="26" fill="#d7263d"/><rect x="-4" y="-84" width="40" height="70" rx="4" fill="#5aa9f5"/><rect x="-4" y="-84" width="40" height="16" fill="#fff"/><path d="M44-20c-4-50 10-76 26-90 12 22 16 60 8 90z" fill="#6fb04a"/><circle cx="92" cy="-34" r="20" fill="#ff9a1f"/>`;
const person = (x, y, s, c = "#ff7f50") => `<g transform="translate(${x} ${y}) scale(${s})"><path d="M-22 60l-8 100M20 60l10 100" stroke="#6f9bd1" stroke-width="28" stroke-linecap="round"/><path d="M-36-30c0-30 72-30 72 0l6 100h-84z" fill="${c}"/><path d="M36-24l26 60M-36-24l-24 62" stroke="${c}" stroke-width="20" stroke-linecap="round"/><circle cy="-84" r="32" fill="#a8683f"/><path d="M-34-84c-4-52 72-52 68 0-14-22-48-26-68 0z" fill="#25160e"/></g>`;
const svg = (box, body, cls = "") => `<svg viewBox="${box}" class="${cls}" aria-hidden="true">${body}</svg>`;

const SHELF = ["#d7263d", "#ffb01f", "#6fb04a", "#5aa9f5", "#fff", "#f0609e", "#ff7f50"];
function welcomeScene() {
  let s = '<rect width="820" height="740" fill="#0c6166"/>', goodsOnShelf = "";
  for (let r = 0; r < 4; r++) {
    const y = 40 + r * 132;
    s += `<rect y="${y + 100}" width="820" height="16" fill="#07484c"/>`;
    for (let i = 0; i < 13; i++) {
      const h = 58 + ((i * 7 + r * 5) % 4) * 11, x = 14 + i * 63, c = SHELF[(i * 3 + r * 2) % 7];
      goodsOnShelf += `<g class="good" data-good>` + ((i + r) % 3 ? `<rect x="${x}" y="${y + 100 - h}" width="48" height="${h}" rx="6" fill="${c}"/><rect x="${x}" y="${y + 100 - h * .6}" width="48" height="${h * .28}" fill="#0d2b2d" opacity=".18"/>`
        : `<circle cx="${x + 24}" cy="${y + 76}" r="24" fill="${c}"/>`) + `<rect x="${x - 7}" y="${y}" width="62" height="102" fill="#fff" opacity="0"/></g>`;
    }
  }
  s += goodsOnShelf + '<path d="M0 560h820v180H0z" fill="#ffd84d"/><path d="M0 560h820v20H0z" fill="#e0b52a"/>';
  return `<svg class="scene" viewBox="0 0 820 740" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${s}
    <g class="drive"><ellipse cx="420" cy="690" rx="270" ry="24" fill="#d1a522"/><g class="hero" data-pet><g class="loot"></g>${trolley(430, 412, 1.75)}</g>
    <g class="bubble"><path d="M300 150l22 44 26-44z" fill="#fff"/><rect x="112" y="72" width="420" height="84" rx="26" fill="#fff"/><text x="322" y="116"></text></g></g><g class="sparks"></g></svg>`;
}

/* ---------- welcome: the trolley looks at you, collects what you tap and chats ---------- */
const HELLO = ["Hello there!", "Selamat datang!", "Tap a snack, I'll catch it", "Hai! Ready to shop?", "Give me a pat!", "Need a hand today?"];
const YUM = ["Got it!", "Nice catch, me!", "Ooh, tasty", "Sedap!", "One more?", "In you go!"];
const TICKLE = ["Hehe, that tickles!", "Beep boop!", "High five!", "You're fun!"];
const greeter = {
  start(root) {
    this.root = root; this.n = 0; this.busy = 0; this.lastTouch = 0; this.said = {};
    const stage = $(".stage", root);
    root.addEventListener("pointermove", (e) => this.look(e.clientX, e.clientY));
    root.addEventListener("pointerdown", (e) => {
      this.lastTouch = Date.now(); this.look(e.clientX, e.clientY);
      const good = e.target.closest("[data-good]");
      if (good) this.toss(good); else if (e.target.closest("[data-pet]")) this.pet();
    });
    setTimeout(() => this.say(HELLO, stage), 1300);
    const idle = setInterval(() => {
      if (!root.isConnected) return clearInterval(idle);
      if (Date.now() - this.lastTouch < 6000) return;
      this.turn = !this.turn;
      if (this.turn) { this.say(HELLO); this.look(innerWidth * Math.random(), innerHeight * Math.random()); }
      else { const all = [...root.querySelectorAll(".good:not(.gone)")].filter((g, i) => i < 13); if (all.length) this.toss(all[Math.floor(Math.random() * all.length)]); }
    }, 3500);
  },
  say(lines) {
    if (!this.root.isConnected) return;
    const i = this.said[lines[0]] = ((this.said[lines[0]] ?? -1) + 1) % lines.length;
    $(".bubble text", this.root).textContent = lines[i];
    $(".bubble", this.root).animate([{ transform: "scale(.6)", opacity: 0 }, { transform: "scale(1.06)", opacity: 1, offset: .6 }, { transform: "scale(1)", opacity: 1 }], { duration: 350, easing: "ease-out" });
  },
  look(x, y) {
    const eyes = $(".hero .eyes", this.root), b = eyes.getBoundingClientRect();
    const dx = x - b.x - b.width / 2, dy = y - b.y - b.height / 2, d = Math.hypot(dx, dy) || 1, k = Math.min(1, d / 200);
    eyes.style.translate = `${(dx / d * 11 * k).toFixed(1)}px ${(dy / d * 8 * k).toFixed(1)}px`;
  },
  hop(frames, duration = 500) { $(".hero", this.root).animate(frames, { duration, easing: "ease-in-out" }); },
  sparks(x, y, n = 9) {
    const layer = $(".sparks", this.root);
    for (let i = 0; i < n; i++) {
      const p = document.createElementNS("http://www.w3.org/2000/svg", "path"), a = Math.PI * 2 * i / n, r = 90 + 50 * Math.random();
      p.setAttribute("d", i % 2 ? "M0 10C-16-2-10-12-4-11-1-10 0-7 0-6 0-7 1-10 4-11 10-12 16-2 0 10z" : "M0-13l4 9 9 1-7 6 3 10-9-5-9 5 3-10-7-6 9-1z");
      p.setAttribute("fill", ["#ff7f50", "#ffd84d", "#fff", "#f0609e"][i % 4]); layer.append(p);
      p.animate([{ transform: `translate(${x}px,${y}px) scale(.4)`, opacity: 1 }, { transform: `translate(${x + Math.cos(a) * r}px,${y + Math.sin(a) * r - 40}px) scale(1.8)`, opacity: 0 }], { duration: 900, easing: "ease-out" }).onfinish = () => p.remove();
    }
  },
  pet() { this.say(TICKLE); this.sparks(314, 250, 11); this.hop([0, -5, 5, -4, 4, 0].map((r) => ({ transform: `rotate(${r}deg)` })), 650); },
  toss(good) {
    if (good.classList.contains("gone") || this.n + this.busy >= 7) return;
    this.busy++;
    const b = good.getBBox(), cx = b.x + b.width / 2, cy = b.y + 71, slot = this.n + this.busy - 1;
    const [tx, ty] = [[440, 352], [498, 350], [556, 352], [608, 354], [470, 300], [530, 296], [584, 304]][slot];
    const fly = good.cloneNode(true), dx = tx - cx, dy = ty - cy;
    fly.removeAttribute("data-good"); fly.setAttribute("class", "caught"); good.classList.add("gone");
    $(".loot", this.root).append(fly);
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const spin = dx > 0 ? 360 : -360;
    fly.animate([{ transform: "translate(0,0) rotate(0deg)" }, { transform: `translate(${dx * .5}px,${Math.min(0, dy) - 90}px) rotate(${spin / 2}deg)`, easing: "ease-in", offset: .5 }, { transform: `translate(${dx}px,${dy}px) rotate(${spin}deg)` }],
      { duration: still ? 1 : 850, easing: "ease-out", fill: "forwards" }).onfinish = () => {
      this.busy--; this.n++;
      this.hop([{ transform: "scale(1,1)" }, { transform: "scale(1.04,.95)" }, { transform: "scale(.98,1.03)" }, { transform: "scale(1,1)" }], 380);
      if (this.n < 7) return this.say(YUM);
      this.say(["I'm full! Let's go shopping", "Wow, a full basket!"]); this.sparks(500, 330, 16);
      setTimeout(() => {
        const loot = $(".loot", this.root);
        loot.animate([{ opacity: 1 }, { opacity: 0 }], 500).onfinish = () => {
          loot.replaceChildren(); this.n = 0;
          this.root.querySelectorAll(".gone").forEach((g) => g.classList.remove("gone"));
        };
      }, 5000);
    };
  },
};
const MINI_QR = '<g fill="#0d2b2d"><path d="M0 0h42v42H0zM78 0h42v42H78zM0 78h42v42H0z"/><path d="M52 0h14v28H52zM52 40h28v14H52zM92 52h28v14H92zM52 78h14v42H52zM78 84h20v16H78zM106 78h14v42h-14z"/></g><g fill="#fff"><path d="M10 10h22v22H10zM88 10h22v22H88zM10 88h22v22H10z"/></g>';
const LOCK = '<svg viewBox="0 0 100 110" aria-hidden="true"><path class="bow" d="M26 54V34a24 24 0 0 1 48 0v20" fill="none" stroke="#fff" stroke-width="12"/><rect x="10" y="48" width="80" height="58" rx="14" fill="#ffd84d"/><circle cx="50" cy="72" r="9" fill="#0d2b2d"/><path d="M50 74v16" stroke="#0d2b2d" stroke-width="8" stroke-linecap="round"/></svg>';
const ART = {
  manual: svg("0 0 480 300", pushing(306, 152, .8)),
  auto: svg("0 0 480 300", '<g fill="none" stroke="#ffd84d" stroke-width="10" stroke-linecap="round"><path d="M360 60c40 30 40 90 0 120M390 30c64 50 64 130 0 180"/></g>' + trolley(210, 150, .88)),
  guide: svg("0 0 480 300", '<path d="M40 260H190V150H330V80" fill="none" stroke="#3a49f0" stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/><path d="M370 122c-16-26-44-44-44-76a44 44 0 0 1 88 0c0 32-28 50-44 76z" fill="#cf1f35" transform="translate(-40 -20)"/><circle cx="330" cy="26" r="15" fill="#fff"/>' + trolley(150, 190, .62)),
  follow: svg("0 0 480 300", walking(562, 160, .8) + trolley(124, 160, .8, -1) + '<path d="M248 128h56M248 160h56" stroke="#ffd84d" stroke-width="10" stroke-linecap="round" stroke-dasharray="2 20"/>'),
  fresh: svg("0 0 480 300", '<rect x="130" y="10" width="220" height="280" rx="18" fill="#fff"/><g stroke="#07484c" stroke-width="12" stroke-linecap="round"><path d="M210 70h100M210 125h80M210 180h100"/></g><g fill="none" stroke="#cf1f35" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"><path d="M160 70l10 10 18-22M160 125l10 10 18-22"/></g><circle cx="172" cy="180" r="10" fill="#cfdedb"/><g transform="rotate(38 330 230)"><rect x="318" y="140" width="26" height="110" fill="#3a49f0"/><path d="M318 250h26l-13 30z" fill="#25160e"/></g>'),
  known: svg("0 0 480 300", '<rect x="40" y="20" width="216" height="216" rx="26" fill="#0d2b2d"/><path d="M148 236v44M96 286h104" stroke="#0d2b2d" stroke-width="16" stroke-linecap="round"/><rect x="62" y="42" width="172" height="172" rx="10" fill="#fff"/><g transform="translate(88 68)">QR</g><path d="M256 60L338 128V160L256 200z" fill="#ffd84d" opacity=".35"/><rect x="330" y="50" width="112" height="212" rx="20" fill="#fff"/><rect x="340" y="68" width="92" height="174" rx="6" fill="#ff7f50"/><path d="M356 104V88h16M416 104V88h-16M356 158v16h16M416 158v16h-16" fill="none" stroke="#fff" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/><path d="M372 132l11 11 20-24" fill="none" stroke="#fff" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>'.replace("QR", MINI_QR)),
  push: svg("0 0 520 420", '<path d="M0 372h520" stroke="#cfdedb" stroke-width="8"/>' + pushing(352, 212, 1, undefined, undefined, goods)),
  basket: svg("0 0 520 420", '<path d="M0 372h520" stroke="#cfdedb" stroke-width="8"/>' + trolley(180, 212, 1.05) + '<path d="M356 210h116l12 160H344z" fill="#ffd84d"/><path d="M384 230v-30c0-40 60-40 60 0v30" fill="none" stroke="#07484c" stroke-width="9"/><path d="M200 120c40-70 130-70 170 20" fill="none" stroke="#3a49f0" stroke-width="12" stroke-linecap="round" stroke-dasharray="2 24"/><path d="M350 128l22 18 10-28" fill="none" stroke="#3a49f0" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/>'),
  happy: svg("0 30 520 350", '<path d="M0 372h520" stroke="#cfdedb" stroke-width="8"/><g transform="translate(270 212) scale(1.05)">' + goods + "</g>" + trolley(270, 212, 1.05)),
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
  const warn = S.edge && ["manual", "following"].includes(screen);
  if (warn && $("#edge").hidden) chime([660, 880]);
  $("#edge").hidden = !warn;
  $("#edge").innerHTML = warn ? `${SIGN}<p><b>Please turn back.</b> I can't go into the ${esc(S.edge)}. My wheels will lock there.</p>` : "";
  $("#demo").hidden = !info.sim || !(info.map.restricted || []).length || !["manual", "following"].includes(screen);
  $("#demo").textContent = S.demo === "out" ? "Demo: turn back" : `Demo: walk to the ${info.map.restricted?.[0]?.name}`;
  SCREENS[screen].update?.();
  if (T) onTick(T);
}
function mount(screen) {
  promo.hide(); map = null; ad.stop(); dev.hide();
  $("#bar").hidden = screen === "welcome";
  $("#back").hidden = !["mode", "auto", "shopper", "list", "qr", "scan"].includes(screen);
  main.innerHTML = SCREENS[screen].html();
  screenEl = main.firstElementChild;
  live(null);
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

/* ---------- warning sounds ---------- */
const SIGN = '<svg viewBox="0 0 24 24"><path d="M12 2.5L23 21.5H1z" fill="#0d2b2d" stroke="#0d2b2d" stroke-width="2" stroke-linejoin="round"/><path d="M12 9v6M12 18v.4" stroke="#ffd84d" stroke-width="2.6" stroke-linecap="round"/></svg>';
let audio;
function chime(notes) {
  try {
    audio ||= new AudioContext();
    notes.forEach((f, i) => {
      const o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime + i * .22;
      o.frequency.value = f; g.gain.setValueAtTime(.25, t); g.gain.exponentialRampToValueAtTime(.001, t + .2);
      o.connect(g).connect(audio.destination); o.start(t); o.stop(t + .22);
    });
  } catch (e) { console.warn("sound", e); }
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
    if (list.length > 1 && list[this.i % list.length] === promo.now) this.i++;   // not the same ad twice
    const a = list[this.i % list.length], el = this.el;
    if (list.length === 1 && this.i > 0) return;
    this.now = a;
    el.style.backgroundColor = a.bg; el.style.color = a.ink; el.dataset.look = a.look || "plain";
    el.innerHTML = `<small>${esc(a.brand)} (demo ad)</small><h2>${esc(a.title)}</h2><p>${esc(a.text)}</p><img src="ads/${esc(a.image)}" alt=""><div class="price"><b>${esc(a.price)}</b>${a.was ? `<s>${esc(a.was)}</s>` : ""}</div>`;
    el.classList.remove("in"); void el.offsetWidth; el.classList.add("in");
  },
};

/* ---------- big promo that pops out when the trolley stops during a guide ---------- */
const promo = {
  turn: {}, timer: null,
  show(sec) {
    this.hide();
    const list = (info.ads[sec] || []).filter((a) => a.big), box = $(".map");
    if (!list.length || !box) return;
    const i = this.turn[sec] = ((this.turn[sec] ?? -1) + 1) % list.length, a = list[i];
    const bits = Array.from({ length: 18 }, (_, n) => `<i style="left:${(n * 53) % 100}%;background:${["#ffd84d", "#ff7f50", "#5aa9f5", "#fff", "#f0609e"][n % 5]};animation-delay:${(n % 6) * .09}s"></i>`).join("");
    box.insertAdjacentHTML("beforeend", `<div class="promo" data-look="rays" style="background-color:${esc(a.bg)};color:${esc(a.ink)}"><div class="bits">${bits}</div>
      <div class="say"><small>${esc(a.brand)}, here in ${esc(sections[sec].name)} (demo ad)</small><h1>${esc(a.title)}</h1><p>${esc(a.text)}</p><div class="price"><b>${esc(a.price)}</b><s>${esc(a.was)}</s></div></div>
      <div class="pack"><img src="ads/${esc(a.image)}" alt=""><strong>${esc(a.badge)}<span>off</span></strong></div>
      <button data-promo aria-label="Close offer"><svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg></button><div class="left"></div></div>`);
    this.now = a;
    if (ad.now === a) ad.show();
    this.timer = setTimeout(() => this.hide(), 12000);
  },
  hide() { clearTimeout(this.timer); this.now = null; $(".promo")?.remove(); },
};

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

// What to tell the person being scanned (see trolley/vision/lock.py).
const HINTS = {
  starting: "Waking up my camera", camera: "My camera isn't working", nobody: "Stand where I can see you",
  far: "Come a little closer", near: "Take a step back", side: "Move to the middle",
  crowd: "One person at a time, please", still: "Stand still, please", ok: "Stand still, please",
  turn: "Now turn around slowly",
};
let camera = null;                  // the live picture being shown, if any
// Picture by picture: Firefox can freeze a never-ending camera stream, and a lost picture here just means the next one.
async function live(canvas) {
  if (camera === canvas) return;
  camera = canvas;
  while (canvas && camera === canvas) {
    let wait = 60;
    try {
      const r = await fetch("/api/camera", { cache: "no-store", signal: AbortSignal.timeout(2000) });
      if (!r.ok) throw r.status;
      const pic = await createImageBitmap(await r.blob());
      if (canvas.width !== pic.width || canvas.height !== pic.height) { canvas.width = pic.width; canvas.height = pic.height; }
      canvas.getContext("2d").drawImage(pic, 0, 0);
      pic.close();
    } catch { wait = 400; }         // camera still starting, or off
    await new Promise((done) => setTimeout(done, wait));
  }
}

const SCREENS = {
  welcome: {
    html: () => `<section class="welcome"><div><h1>Hello! Shall we shop?</h1><p>I can carry, follow you or lead the way.</p><button class="btn" data-act="start">Start</button></div><div class="stage">${welcomeScene()}</div>${info.kiosk ? `<button class="gear" data-dev="open" aria-label="Developer options">${GEAR}</button>` : ""}</section>`,
    mount() { find.text = find.section = ""; greeter.start(screenEl); },
  },

  mode: { html: () => choice("How do you want to use me?",
    ["manual", "manual", "Manual", "Push me like a normal trolley"], ["auto", "auto", "Autonomous", "I drive myself, hands free"]) },

  manual: {
    html: () => message(ART.push, "I'm all yours", `<p>Push me like a normal trolley. My motors are off, so you are in control.</p><button class="btn" data-act="stop">I've finished</button>`),
    update() {                       // near a no-go area the picture turns into a live map
      if (map || !(S.edge || S.demo)) return;
      const art = $(".art"); art.innerHTML = ""; art.className = "art map";
      map = new StoreMap(art, info.map); map.overview = map.whole = true; map.setPose(T?.pose);
    },
  },

  restricted: {
    html: () => `<section class="ending nogo"><section class="message"><div><div class="padlock">${LOCK}</div><h1>I can't go into the ${esc(S.place)}</h1><p>My wheels are locked, so please don't push. Take all your items and I'll drive home by myself.</p></div>
      <div class="art map"></div></section><div class="foot"><button class="btn huge" data-act="empty">I've taken everything</button></div></section>`,
    mount() { map = new StoreMap($(".map"), info.map); map.overview = map.whole = true; chime([440, 330, 440, 330]); },
  },

  locating: {
    html: () => `<section class="routing locating"><div><h1></h1><p></p><div class="act"></div></div><div class="map"></div></section>`,
    mount() { map = new StoreMap($(".map"), info.map); map.overview = true; },
    update() {
      const [h, p] = { locating: ["Finding where I am", "Please stand back. I'm looking around before I drive."], found: ["Found it!", "This is my way home."],
        lost: ["I don't know where I am", "I'll stay here to be safe. Please call a staff member, or try again."] }[S.phase];
      $("h1", screenEl).textContent = h; $("p", screenEl).textContent = p;
      $(".act").innerHTML = S.phase === "lost" ? '<button class="btn" data-act="empty">Try again</button>' : "";
      $(".map").classList.toggle("pinging", S.phase === "locating");
      if (S.legs.length) map.setRoute(S.legs, 0);
    },
  },

  auto: { html: () => choice("Who leads?",
    ["guide", "guide", "Guide me", "Give me your list and I'll take you to each item"], ["follow", "follow", "Follow me", "Walk anywhere and I'll stay right behind you"]) },

  scan: {
    mount() { if (info.vision) live($(".finder canvas")); },
    html: () => `<section class="message scan"><div id="scan-text"></div><div class="finder">${info.vision ? "<canvas></canvas>" : info.scan_stream_url ? `<img src="${esc(info.scan_stream_url)}" alt="">` : ""}
      ${svg("0 0 520 460", (info.vision || info.scan_stream_url ? "" : person(260, 200, 1.25)) + (info.vision ? "" : '<path d="M90 110V60h50M430 110V60h-50M90 350v50h50M430 350v50h-50" fill="none" stroke="#ffd84d" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/><path class="beam" d="M100 85h320" stroke="#ffd84d" stroke-width="6" opacity=".8"/>'))}</div></section>`,
    update() {
      const failed = S.target === "timeout";
      if ($(".beam")) $(".beam").style.display = failed ? "none" : "";
      const where = info.vision ? info.stand : "behind my handle";
      $("#scan-text").innerHTML = failed
        ? `<h1>I couldn't see you clearly</h1><p>Stand on your own, 1 to 2 metres ${esc(where)}, then try again.</p><button class="btn" data-act="rescan">Scan again</button>`
        : `<h1>Stand still, please</h1><p>I'm learning what you look like. Stand 1 to 2 metres ${esc(where)}, alone. I follow one person only.</p><div class="meter"><i></i></div>`;
    },
    tick(t) {
      const m = $(".meter i"), h = $("#scan-text h1"), say = info.vision && HINTS[t.hint || "starting"];
      if (!m) return;
      m.style.width = t.progress * 100 + "%";
      if (say && h.textContent !== say) h.textContent = say;
    },
  },

  following: {
    html: () => `<section class="following"><div class="live"><h1></h1><p></p>${info.vision ? '<canvas class="cam"></canvas>' : svg("0 0 620 380", '<path class="road" d="M-80 366h780" stroke="#ffd84d" stroke-width="10" stroke-dasharray="50 30"/><g class="walk">' + walking(712, 196, 1) + '</g><path class="link" d="M318 160h78M318 200h78" stroke="#ffd84d" stroke-width="12" stroke-linecap="round" stroke-dasharray="1 25"/><g class="roll"><g transform="translate(150 196) scale(-1 1)">' + goods + "</g>" + trolley(150, 196, 1, -1) + "</g>")}</div>
      <aside class="ad"></aside><div class="foot"></div></section>`,
    mount() { ad.start($(".ad")); if (info.vision) live($(".cam")); },
    update() {
      const lost = S.target === "lost";
      screenEl.classList.toggle("lost", lost);
      $("h1", screenEl).textContent = lost ? "I lost you" : "Following you";
      $(".live p").textContent = lost ? `I've stopped. ${info.vision ? "Stand " + info.stand : "Come back to my handle"} and scan again.` : "Walk at a normal pace. I follow only you.";
      $(".foot").innerHTML = (lost ? '<button class="btn" data-act="rescan">Scan me again</button>' : "") + `<button class="btn stop" data-act="stop">${lost ? "Finish" : "Stop following"}</button>`;
    },
    tick(t) {
      if (S.target !== "locked") return;
      if (info.vision) {
        const h = $(".live h1"), say = t.visible ? "Following you" : "Where are you?";
        if (h.textContent !== say) h.textContent = say;
        if (!t.visible) { $(".live p").textContent = "I'm waiting. Step back into view."; return; }
      }
      if (t.distance != null) $(".live p").textContent = `Walk at a normal pace. I'm ${t.distance.toFixed(1)} m ${info.vision ? "away from" : "behind"} you.`;
    },
  },

  shopper: { html: () => choice("Do you have a list in our app?",
    ["new_user", "fresh", "I'm new here", "Make a list on this screen"], ["existing_user", "known", "I use the app", "Scan my QR code with your phone"]) },

  qr: {
    html: () => `<section class="link-phone"><div><h1>Scan me with your phone</h1>
      <ol><li><b>1</b>Open our app on your phone</li><li><b>2</b>Tap <strong>Link a trolley</strong></li><li><b>3</b>Point your phone at this code</li></ol>
      ${Object.keys(info.demo_codes).length ? `<div class="demo"><span>Demo, no phone:</span>${Object.entries(info.demo_codes).map(([c, n]) => `<button data-code="${esc(c)}">${esc(n)}</button>`).join("")}</div>` : ""}</div>
      <div class="code"><div class="box"></div><p></p></div></section>`,
    mount() { this.url = ""; },
    update() {
      if (!S.pair) return;
      if (this.url !== S.pair.url) {
        this.url = S.pair.url;
        const q = qrcode(0, "Q"); q.addData(this.url); q.make();
        const n = q.getModuleCount(), hole = Math.floor(n * .11), mid = n / 2;
        let d = "";
        for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (q.isDark(y, x) && !(Math.abs(x + .5 - mid) < hole && Math.abs(y + .5 - mid) < hole)) d += `M${x} ${y}h1v1h-1z`;
        $(".code .box").innerHTML = `<svg viewBox="-4 -4 ${n + 8} ${n + 8}" shape-rendering="crispEdges"><path d="${d}" fill="#0d2b2d"/></svg><svg class="face" viewBox="-124 -134 116 84">${'<rect x="-118" y="-128" width="104" height="72" rx="16" fill="#0d2b2d"/><g class="eyes"><path d="M-92-94v10M-42-94v10" stroke="#ffd84d" stroke-width="10" stroke-linecap="round"/></g><path d="M-78-74c6 6 18 6 24 0" stroke="#ffd84d" stroke-width="5" stroke-linecap="round" fill="none"/>'}</svg><div class="ok">${icon("here")}</div>`;
      }
      const on = S.pair.state === "scanned";
      $(".code").classList.toggle("scanned", on);
      $(".code p").textContent = on ? "Phone found! Now send your list from the phone." : "This code works once and renews itself.";
    },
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
    mount() { map = new StoreMap($(".map"), info.map); ad.start($(".ad")); this.total = 0; this.turnKey = this.halt = ""; },
    update() {
      const leg = S.legs[S.leg], here = S.phase === "arrived", last = S.leg === S.legs.length - 1;
      map.setRoute(S.legs, S.leg);
      const halt = here || S.phase === "paused" ? S.leg + S.phase : "";
      if (halt !== this.halt) {
        this.halt = halt;
        if (halt) promo.show(here ? leg.section : T?.section || leg.section); else promo.hide();
      }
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

  finish: { html: () => `<section class="centre">${ART.happy}<h1>What next?</h1><p>${S.items.length ? `${S.items.length} ${S.items.length === 1 ? "item is" : "items are"} still on your list. I'll keep it if you stay.` : "I can keep helping, or head home."}</p>
      <div class="pair"><button class="btn huge" data-act="keep">Keep using</button><button class="btn huge plain" data-act="done">I'm done</button></div></section>` },

  clear: { html: () => `<section class="ending">${message(ART.basket, "Please empty the trolley", `<ul><li>Take out all your items and bags</li><li>Check the bottom of the basket</li><li>Step back, I'm about to drive home</li></ul>`)}<div class="foot"><button class="btn huge" data-act="empty">It's empty, go home</button></div></section>` },

  returning: {
    html: () => `<section class="guiding homeward"><div class="map" data-panels="1"><div class="turn"></div><div class="trip"><div><b></b><span>Thank you for shopping with me</span></div><button class="btn stop" data-act="stop_return">Stop</button></div></div>
      <div class="side"><aside class="ad"></aside></div></section>`,
    mount() { map = new StoreMap($(".map"), info.map); map.overview = true; ad.start($(".ad")); },
    update() {
      if (S.legs.length) map.setRoute(S.legs, 0);
      const stuck = S.phase === "blocked";
      $(".turn").innerHTML = `${icon(stuck ? "pause" : "straight")}<div><b>${stuck ? "My way is blocked" : "Going back to my nest"}</b>${stuck ? "Please tell a staff member" : "Please keep the way clear"}</div>`;
      $(".trip b").textContent = "Bye for now!";
    },
    tick(t) { if (t.along != null) map.setAlong(t.along); },
  },
};

/* ---------- developer options (gear on the welcome screen, behind a PIN) ---------- */
const GEAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="6.5"/><circle cx="12" cy="12" r="2.2"/><path d="M12 5.5V2M12 22v-3.5M5.5 12H2M22 12h-3.5M7.4 7.4L5 5M19 19l-2.4-2.4M7.4 16.6L5 19M19 5l-2.4 2.4" stroke-width="3"/></g></svg>';
const dev = {
  pin: "", timer: null,
  hide() { clearTimeout(this.timer); this.pin = ""; $("#dev").hidden = true; $("#dev").innerHTML = ""; },
  // Close by itself, so that the menu is never left open for the next shopper.
  wait() { clearTimeout(this.timer); this.timer = setTimeout(() => this.hide(), 30000); },
  draw(menu, error = "") {
    const keys = [1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => `<button data-dev="${n}">${n}</button>`).join("");
    $("#dev").innerHTML = `<div class="panel"><h2>Developer options</h2>${menu
      ? `<button class="btn" data-dev="${info.kiosk === "full" ? "window" : "full"}">${info.kiosk === "full" ? "Exit full screen" : "Back to full screen"}</button>${info.sensor_test ? `<button class="btn" data-dev="sensors">Sensor test</button>` : ""}<button class="btn stop" data-dev="close">Close the trolley screen</button>`
      : `<p class="dots" aria-label="${this.pin.length} digits entered">${this.pin ? "●".repeat(this.pin.length) : "Enter the PIN"}</p><p class="error" role="alert">${esc(error)}</p>
        <div class="pad">${keys}<button data-dev="del">Delete</button><button data-dev="0">0</button><button class="ok" data-dev="unlock">OK</button></div>`}
      <button class="btn plain" data-dev="hide">Cancel</button></div>`;
    $("#dev").hidden = false; this.wait();
  },
  async press(key) {
    if (key === "open") { this.pin = ""; return this.draw(); }
    if (key === "hide") return this.hide();
    if (key === "del") { this.pin = this.pin.slice(0, -1); return this.draw(); }
    if (/^\d$/.test(key)) { this.pin = (this.pin + key).slice(0, 12); return this.draw(); }
    let error = "The trolley is not answering. Please try again.";
    try {
      const r = await fetch("/api/dev", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pin: this.pin, do: key }) });
      if (r.ok) {
        if (key === "sensors") toast("Opening the sensor test. This takes a few seconds.");
        return key === "unlock" ? this.draw(true) : this.hide();
      }
      error = (await r.json()).error;
    } catch (e) { console.warn("dev", e); }
    this.pin = ""; this.draw(false, error);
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
  else if (d.code) act("demo_link", { code: d.code });
  else if (d.dev) dev.press(d.dev);
  else if ("promo" in d) promo.hide();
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
