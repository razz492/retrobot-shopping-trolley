"use strict";
/* Store map in metres, drawn as SVG. The camera is the viewBox. */
class StoreMap {
  constructor(el, map) {
    this.map = map;
    const rect = ([x, y, w, h], extra) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" ${extra}/>`;
    const label = (s) => {
      const [x, y, w, h] = s.zone, wall = y < 1;
      const cy = s.id === "front" ? 19.3 : wall ? 0.72 : y + h - 0.15;
      return `<text x="${s.id === "front" ? 18.5 : x + w * (wall ? 0.36 : 0.5)}" y="${cy}" font-size="${w < 5 ? 0.56 : 0.78}" font-weight="600">${esc(s.name)}</text>`;
    };
    const [nx, ny] = map.nest;
    const nogo = (z) => {
      const [x, y, w, h] = z.zone, bays = [];
      for (let i = x + 3; i < x + w - 1; i += 3) bays.push(`M${i} ${y + h}v-${Math.min(2.6, h / 2)}`);
      return `<g>${rect(z.zone, 'fill="#f3b6ba"')}<path d="${bays.join("")}" stroke="#fff" stroke-width=".18"/><path d="M${x} ${y}h${w}" stroke="#cf1f35" stroke-width=".34" stroke-dasharray=".9 .5"/>
        <circle cx="${x + w * .2 - 4.2}" cy="${y + 1.75}" r=".95" fill="#cf1f35"/><path d="M${x + w * .2 - 4.75} ${y + 1.75}h1.1" stroke="#fff" stroke-width=".32"/>
        <text x="${x + w * .2 + .6}" y="${y + 1.8}" font-size="1.15" font-weight="700" style="fill:#8e1424">${esc(z.name[0].toUpperCase() + z.name.slice(1))}</text></g>`;
    };
    const inside = map.inside || [0, 0, map.width, map.height];
    el.insertAdjacentHTML("afterbegin", `<svg preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <rect width="${map.width}" height="${map.height}" fill="#dfe5e2"/>${rect(inside, 'fill="#fff"')}
      ${(map.restricted || []).map(nogo).join("")}
      ${map.sections.map((s) => rect(s.zone, `fill="${s.color}" opacity=".6"`)).join("")}
      ${map.shelves.map((r) => rect(r, 'rx=".18" fill="#fff" stroke="#8fa3a1" stroke-width=".07"')).join("")}
      <rect width="${map.width}" height="${map.height}" fill="none" stroke="#5d7573" stroke-width=".16"/>
      <g transform="translate(${nx} ${ny})"><circle r="1" fill="#07484c"/><path d="M-.5 .1L0-.4 .5 .1M-.33 0V.42H.33V0" fill="none" stroke="#fff" stroke-width=".14" stroke-linejoin="round" stroke-linecap="round"/></g>
      <g fill="none" stroke-linejoin="round" stroke-linecap="round">
        <path class="later" stroke="#a4abf5" stroke-width=".42"/>
        <path class="casing" stroke="#fff" stroke-width=".85"/><path class="now" stroke="#3a49f0" stroke-width=".58"/>
        <path class="done" stroke="#8b98a0" stroke-width=".58"/></g>
      <g class="names">${map.sections.map(label).join("")}</g>
      <g class="pins"></g>
      <g class="me"><g class="ping"><circle r="1"/><circle r="1"/><circle r="1"/></g><circle r="1.05" fill="#3a49f0" opacity=".18"/><circle r=".68" fill="#fff"/><circle r=".56" fill="#3a49f0"/><path d="M.36 0L-.24-.27-.1 0-.24 .27z" fill="#fff"/></g>
    </svg>`);
    this.svg = el.querySelector("svg");
    this.el = el;
    this.overview = false;
    this.cam = this.pos = null;
    this.legs = [];
    const loop = () => { if (!this.svg.isConnected) return; this.frame(); requestAnimationFrame(loop); };
    requestAnimationFrame(loop);
  }

  setRoute(legs, current) {
    this.legs = legs; this.current = current;
    const d = (p) => "M" + p.map((q) => q.join(" ")).join("L");
    const leg = legs[current];
    this.q(".later").setAttribute("d", legs.slice(current + 1).map((l) => d(l.path)).join(""));
    this.q(".casing").setAttribute("d", leg ? d(leg.path) : "");
    this.q(".now").setAttribute("d", leg ? d(leg.path) : "");
    this.q(".done").setAttribute("d", "");
    this.q(".pins").innerHTML = legs.map((l, i) => {
      const [x, y] = l.path[l.path.length - 1], past = i < current;
      return `<g transform="translate(${x} ${y})"><path d="M0 0C-.3-.5-.8-.8-.8-1.4a.8 .8 0 1 1 1.6 0C.8-.8 .3-.5 0 0z" fill="${past ? "#8b98a0" : i === current ? "#cf1f35" : "#07484c"}" stroke="#fff" stroke-width=".1"/><text y="-1.38" font-size=".85" font-weight="700" style="fill:#fff">${past ? "✓" : i + 1}</text></g>`;
    }).join("");
  }

  setAlong(along) {
    const leg = this.legs[this.current];
    if (!leg) return;
    const out = [leg.path[0]];
    let left = along;
    for (let i = 1; i < leg.path.length && left > 0; i++) {
      const [a, b] = [leg.path[i - 1], leg.path[i]], d = Math.hypot(b[0] - a[0], b[1] - a[1]);
      const t = d ? Math.min(1, left / d) : 1;
      out.push([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]);
      left -= d;
    }
    this.q(".done").setAttribute("d", out.length > 1 ? "M" + out.map((p) => p.join(" ")).join("L") : "");
  }

  q(s) { return this.svg.querySelector(s); }
  setPose(p) { if (p) this.goal = p; }

  frame() {
    const { width: W, height: H } = this.map;
    const ratio = this.el.clientWidth / Math.max(1, this.el.clientHeight);
    if (this.goal) {
      if (!this.pos) this.pos = [...this.goal];
      const turn = Math.atan2(Math.sin(this.goal[2] - this.pos[2]), Math.cos(this.goal[2] - this.pos[2]));
      this.pos = [this.pos[0] + (this.goal[0] - this.pos[0]) * 0.2, this.pos[1] + (this.goal[1] - this.pos[1]) * 0.2, this.pos[2] + turn * 0.15];
      this.q(".me").setAttribute("transform", `translate(${this.pos[0]} ${this.pos[1]}) rotate(${this.pos[2] * 180 / Math.PI}) scale(${this.whole ? 1.9 : 1})`);
    }
    let want;
    if (this.overview || !this.pos) {
      // Whole store, with room for the panels that sit on top of the map.
      const [ix, iy, iw, ih] = this.map.inside || [0, 0, W, H], out = this.whole || (this.pos && this.pos[1] > iy + ih);
      const [bx, by, bw, bh] = out ? [0, 0, W, H] : [ix, iy, iw, ih];
      const pad = this.el.dataset.panels ? 5 : 1, h = Math.max(bh + pad * 2, (bw + 2) / ratio);
      want = [bx + bw / 2, by + bh / 2, h];
    } else {
      want = [this.pos[0], this.pos[1], 13];
    }
    this.cam = this.cam ? this.cam.map((v, i) => v + (want[i] - v) * 0.12) : want;
    const [cx, cy, h] = this.cam, box = [cx - h * ratio / 2, cy - h / 2, h * ratio, h].map((v) => v.toFixed(3)).join(" ");
    if (box !== this.box) this.svg.setAttribute("viewBox", this.box = box);
  }
}
