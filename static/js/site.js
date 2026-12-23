"use strict";
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const fold = s => s.normalize("NFD").replace(/[\u0300-\u036f'’]/g, "").toLowerCase();
const cache = {};
const load = name => cache[name] ||= fetch(`/data/${name}.json?v=${TFN.v}`).then(r => {
  if (!r.ok) throw Error(r.status);
  return r.json();
});

/* ---------- item icons ----------
   Weapons are up to three coloured parts stacked on top of each other, which plain <img> tags handle.
   Armor, helmets and cloaks are greyscale parts. Every pixel says how bright it is (red channel) and which
   dye it takes (green channel), and the colour comes from a row in one of the game's palettes. */
const PALETTES = ["pal_skin01", "pal_hair01", "pal_armor01", "pal_armor02", "pal_cloth01", "pal_cloth01", "pal_leath01", "pal_leath01", "pal_tattoo01", "pal_tattoo01"];
const pixels = {};
const readPixels = name => pixels[name] ||= new Promise((ok, no) => {
  const img = new Image();
  img.onload = () => {
    const c = Object.assign(document.createElement("canvas"), {width: img.width, height: img.height});
    const x = c.getContext("2d", {willReadFrequently: true});
    x.drawImage(img, 0, 0);
    ok(x.getImageData(0, 0, img.width, img.height));
  };
  img.onerror = no;
  img.src = `/i/${name}.png`;
});
async function dye(el) {
  const names = el.dataset.dyed.split(","), dyes = [0, 0, ...el.dataset.dyes.split(",").map(Number), 0, 0];
  const [pals, parts] = await Promise.all([Promise.all(PALETTES.map(readPixels)), Promise.all(names.map(readPixels))]);
  const {width, height} = parts[0], out = new ImageData(width, height);
  for (const p of parts)
    for (let i = 0; i < p.data.length; i += 4) {
      const shade = p.data[i], layer = p.data[i + 1];
      if (shade === 255 || layer > 9) continue;
      const at = (dyes[layer] * 256 + shade) * 4, pal = pals[layer].data;
      out.data[i] = pal[at]; out.data[i + 1] = pal[at + 1]; out.data[i + 2] = pal[at + 2]; out.data[i + 3] = 255;
    }
  const c = Object.assign(document.createElement("canvas"), {width, height});
  c.getContext("2d").putImageData(out, 0, 0);
  el.replaceChildren(c);
  el.removeAttribute("data-dyed");
}
const seen = new IntersectionObserver(list => {
  for (const e of list) if (e.isIntersecting) { seen.unobserve(e.target); dye(e.target).catch(() => {}); }
}, {rootMargin: "300px"});
const strong = props => props.filter(p => !p.startsWith("Weight Reduction"));
const paint = (root = document) => $$("[data-dyed]", root).forEach(el => seen.observe(el));
const iconHTML = (i, s = 1) => `<span class="icon" style="--w:${i[0]};--h:${i[1]};--s:${s}"` + (i[3]
  ? ` data-dyed="${i[2].join()}" data-dyes="${i[3].join()}"></span>`
  : `>${i[2].map(p => `<img src="/i/${p}.webp" alt="" loading="lazy">`).join("")}</span>`);
paint();

/* ---------- menu, copy buttons ---------- */
const burger = $(".burger");
burger.addEventListener("click", () => burger.setAttribute("aria-expanded", document.body.classList.toggle("menu")));
for (const b of $$("[data-copy]")) b.addEventListener("click", async () => {
  try { await navigator.clipboard.writeText(b.dataset.copy); } catch { return; }
  const old = b.textContent;
  b.textContent = "Copied";
  setTimeout(() => b.textContent = old, 1200);
});
if (innerWidth < 900) $$("details.side").forEach(d => d.open = false);

/* ---------- search ---------- */
const box = $("#search"), field = $("input", box), results = $(".results", box);
let picked = 0;
const openSearch = () => { if (!box.open) box.showModal(); field.select(); load("search").then(runSearch); };
$$("[data-search]").forEach(b => b.addEventListener("click", openSearch));
addEventListener("keydown", e => {
  const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName);
  if ((e.key === "/" && !typing) || (e.key.toLowerCase() === "k" && (e.ctrlKey || e.metaKey))) { e.preventDefault(); openSearch(); }
});
box.addEventListener("click", e => { if (e.target === box) box.close(); });
function score(row, words, whole) {
  const name = row.f ||= fold(row[1]);
  let total = 0;
  for (const w of words) {
    const at = name.indexOf(w);
    if (at === 0) total += 60;
    else if (at > 0) total += /[a-z0-9]/.test(name[at - 1]) ? 15 : 40;
    else if ((row.x ||= fold(`${row[3]} ${row[5] || ""}`)).includes(w)) total += 5;
    else return 0;
  }
  if (name === whole) total += 200;
  else if (name.startsWith(whole)) total += 60;
  return total - name.length / 10 + (row[0] === "Guide" ? 0 : 3);
}
async function runSearch() {
  const whole = fold(field.value.trim()), words = whole.split(/\s+/).filter(Boolean);
  if (!words.length) { results.innerHTML = `<p class="none">Try "longsword +2", "zombie", "Port Llast" or "horses".</p>`; return; }
  const rows = await load("search");
  if (whole !== fold(field.value.trim())) return;
  const hits = rows.map(r => [score(r, words, whole), r]).filter(h => h[0] > 0).sort((a, b) => b[0] - a[0]).slice(0, 40);
  picked = 0;
  results.innerHTML = hits.map(([, r], i) => {
    const art = Array.isArray(r[4]) ? iconHTML(r[4], .5) : r[4] ? `<img class="mini" src="/p/${r[4]}.webp" alt="" loading="lazy">` : "";
    return `<a role="option" href="${r[2]}"${i ? "" : ' aria-selected="true"'}><i>${art}</i><b>${esc(r[1])}</b><small>${esc(r[3])}</small><em>${r[0]}</em></a>`;
  }).join("") || `<p class="none">Nothing found.</p>`;
  results.scrollTop = 0;
  paint(results);
}
field.addEventListener("input", runSearch);
field.addEventListener("keydown", e => {
  const rows = $$("a", results);
  if (e.key === "Enter") { e.preventDefault(); rows[picked]?.click(); }
  if (e.key !== "ArrowDown" && e.key !== "ArrowUp" || !rows.length) return;
  e.preventDefault();
  rows[picked].removeAttribute("aria-selected");
  picked = (picked + (e.key === "ArrowDown" ? 1 : -1) + rows.length) % rows.length;
  rows[picked].setAttribute("aria-selected", "true");
  rows[picked].scrollIntoView({block: "nearest"});
});
results.addEventListener("click", () => box.close());

/* ---------- item cards when you point at an item ---------- */
const tip = document.body.appendChild(Object.assign(document.createElement("div"), {id: "tip", hidden: true}));
let over = null;
if (matchMedia("(hover: hover)").matches) document.addEventListener("pointerover", async e => {
  const el = e.target.closest?.("[data-item]");
  if (el === over) return;
  over = el;
  tip.hidden = true;
  if (!el) return;
  const items = await load("items"), i = (items.by ||= Object.fromEntries(items.map(r => [r[0], r])))[el.dataset.item];
  if (over !== el || !i) return;
  tip.className = `t${i[4].at(-1) || 0}`;
  tip.innerHTML = `<b>${esc(i[1])}</b><small>${esc(i[2])}${i[4].length ? `, tier ${i[4].join(", ")}` : ""}${i[6] ? `, level ${i[6]}` : ""}</small>` +
    (strong(i[8]).length ? `<ul>${strong(i[8]).map(p => `<li>${esc(p)}</li>`).join("")}</ul>` : "");
  tip.hidden = false;
  const r = el.getBoundingClientRect(), t = tip.getBoundingClientRect();
  tip.style.left = Math.max(8, Math.min(r.left, innerWidth - t.width - 8)) + "px";
  tip.style.top = (r.bottom + t.height + 8 > innerHeight && r.top > t.height + 8 ? r.top - t.height - 6 : r.bottom + 6) + "px";
});
addEventListener("scroll", () => { tip.hidden = true; over = null; }, {passive: true, capture: true});

/* ---------- item, enemy and people lists ---------- */
const between = (v, a, b) => (a === "" || v >= +a) && (b === "" || v <= +b);
const LISTS = {
  items: {
    text: r => `${r[1]} ${r[2]} ${r[8].join(" ")}`,
    keep: (r, f) => (!f.group || r[3] === f.group) && (!f.tier || f.tier.split(",").some(t => r[4].includes(+t))) && (!f.kind || r[9].includes(f.kind))
      && (!f.source || r[10].includes(f.source)) && (!f.pool || (f.pool === "any" ? r[11].length > 0 : f.pool.split(",").some(p => r[11].includes(p)))) && between(r[6] || 0, f.level0, f.level1),
    sort: {name: (a, b) => a[1].localeCompare(b[1]), level: (a, b) => (a[6] || 0) - (b[6] || 0) || a[7] - b[7], value: (a, b) => b[7] - a[7]},
    html: r => `<a class="card t${r[4].at(-1) || 0}" href="/items/${r[0]}/">${iconHTML(r[5])}<div><b>${esc(r[1])}</b><small>${esc(r[2])}${r[4].length ? `, tier ${r[4].join(", ")}` : ""}${r[6] ? `, level ${r[6]}` : ""}</small><ul>${strong(r[8]).slice(0, 5).map(p => `<li>${esc(p)}</li>`).join("")}${strong(r[8]).length > 5 ? `<li>and ${strong(r[8]).length - 5} more</li>` : ""}</ul></div></a>`,
  },
  creatures: {
    text: r => `${r[1]} ${r[7]} ${r[8]}`,
    keep: (r, f) => (!f.race || r[7] === f.race) && (!f.boss || (f.boss === "any" ? r[3] : r[3] === f.boss)) && (!f.role || r[9].includes(f.role)) && between(r[4], f.cr0 ?? "", f.cr1 ?? ""),
    sort: {name: (a, b) => a[1].localeCompare(b[1]), cr: (a, b) => a[4] - b[4], strong: (a, b) => b[4] - a[4]},
    html: r => `<a class="face${r[3] ? " boss" : ""}" href="/creatures/${r[0]}/">${r[2] ? `<img src="/p/${r[2]}.webp" alt="" loading="lazy" width="256" height="400">` : ""}<b>${esc(r[1])}</b><small>${r[9] === "enemy" ? `${r[3] ? r[3] + ", " : ""}CR ${r[4]}<br>${r[5]} HP, AC ${r[6]}` : esc(r[10])}</small></a>`,
  },
};
const form = $("[data-list]");
if (form) {
  const name = form.dataset.list, kit = LISTS[name === "items" ? "items" : "creatures"], out = $("#out"), count = $(".count");
  const more = document.createElement("div");
  out.after(more);
  for (const [k, v] of new URLSearchParams(location.search)) {
    const el = form.elements[k];
    if (!el) continue;
    // links can ask for more than one value at once, like tier=4,5, which the menus don't list
    if (el.tagName === "SELECT" && ![...el.options].some(o => o.value === v)) {
      const names = v.split(",").map(x => [...el.options].find(o => o.value === x)?.text || x);
      const run = names.length > 2 && names.every((x, n) => +x === +names[0] + n);
      el.add(new Option(run ? `${names[0]} to ${names.at(-1)}` : names.join(" or "), v));
    }
    el.value = v;
  }
  let shown = [], done = 0;
  const grow = () => {
    if (done >= shown.length) return;
    const t = document.createElement("template");
    t.innerHTML = shown.slice(done, done + 60).map(kit.html).join("");
    done += 60;
    out.append(t.content);
    paint(out);
  };
  const draw = rows => {
    const f = Object.fromEntries(new FormData(form)), words = fold(f.q).split(/\s+/).filter(Boolean);
    shown = rows.filter(r => kit.keep(r, f) && words.every(w => (r.f ||= fold(kit.text(r))).includes(w))).sort(kit.sort[f.sort] || kit.sort.name);
    count.textContent = shown.length === rows.length ? `${rows.length} in total` : `${shown.length} of ${rows.length}`;
    out.replaceChildren();
    done = 0;
    grow();
    const q = new URLSearchParams(Object.entries(f).filter(([k, v]) => v && !(k === "sort" && v === "name"))).toString();
    history.replaceState(null, "", q ? "?" + q : location.pathname);
  };
  load(name).then(rows => {
    let wait;
    form.addEventListener("input", () => { clearTimeout(wait); wait = setTimeout(draw, 80, rows); });
    form.addEventListener("reset", () => setTimeout(draw, 0, rows));
    draw(rows);
    new IntersectionObserver(e => { if (e[0].isIntersecting) grow(); }, {rootMargin: "800px"}).observe(more);
  }).catch(() => count.textContent = "Could not load the list. Try refreshing the page.");
  form.addEventListener("submit", e => e.preventDefault());
}

/* ---------- area and quest lists are already in the page, so just hide what doesn't match ---------- */
const cards = $("[data-cards]");
if (cards) {
  const filter = () => {
    const f = Object.fromEntries(new FormData(cards)), words = fold(f.q).split(/\s+/).filter(Boolean);
    for (const g of $$("[data-group]")) {
      let any = false;
      for (const el of $$("[data-t]", g)) any = !(el.hidden = !(words.every(w => fold(el.dataset.t).includes(w)) && between(+el.dataset.l, f.l0, f.l1))) || any;
      g.hidden = !any;
    }
  };
  cards.addEventListener("input", filter);
  cards.addEventListener("reset", () => setTimeout(filter));
  cards.addEventListener("submit", e => e.preventDefault());
}
const art = new IntersectionObserver(list => {
  for (const e of list) if (e.isIntersecting) { art.unobserve(e.target); e.target.style.setProperty("--art", `url(${e.target.dataset.art})`); }
}, {rootMargin: "400px"});
$$("[data-art]").forEach(el => art.observe(el));

/* ---------- area maps ----------
   An area is a grid of tiles, counted from the bottom left. Each one is a picture on the tileset's sheet,
   turned counterclockwise in quarter turns. A tile is 10 metres across, which is also how pins are placed. */
const LAYERS = {exit: "Exits", boss: "Bosses", quest: "Quests", shop: "Merchants", npc: "People", chest: "Good chests", enemy: "Enemies", note: "Map notes", spawn: "Random spawns"};
/* Pins show the game's own portrait when the creature or object has one, and a symbol for the kind otherwise. */
const GLYPHS = {
  exit: '<path d="M14 4h5v16h-5"/><path d="M4 12h10M10 8l4 4-4 4"/>',
  boss: '<path d="M12 3a7 7 0 0 0-7 7c0 2.6 1.2 4.2 3 5v3h8v-3c1.8-.8 3-2.4 3-5a7 7 0 0 0-7-7z"/><path d="M10 18v3M14 18v3"/><circle cx="9.5" cy="10.5" r="1.4" fill="currentColor" stroke="none"/><circle cx="14.5" cy="10.5" r="1.4" fill="currentColor" stroke="none"/>',
  quest: '<path d="M12 4v10"/><circle cx="12" cy="19" r="1.4" fill="currentColor" stroke="none"/>',
  shop: '<path d="M9 4h6l-2 3h-2z"/><path d="M11 7c-4 2-6 5-6 8a5 5 0 0 0 5 5h4a5 5 0 0 0 5-5c0-3-2-6-6-8"/>',
  npc: '<circle cx="12" cy="8" r="3.5"/><path d="M5 20c0-4 3-6.5 7-6.5s7 2.5 7 6.5"/>',
  chest: '<path d="M4 10h16v9H4z"/><path d="M4 10c0-3 2-5 4-5h8c2 0 4 2 4 5"/><path d="M11 10v3h2v-3"/>',
  enemy: '<path d="M19 5L9 15M19 5h-3.5M19 5v3.5M6 12l6 6M7.5 16.5L4 20"/>',
  note: '<path d="M12 21s-6-6.2-6-11a6 6 0 0 1 12 0c0 4.8-6 11-6 11z"/><circle cx="12" cy="10" r="2"/>',
  spawn: '<path d="M9 9a3 3 0 1 1 4.5 2.6c-.9.5-1.5 1.2-1.5 2.2V15"/><circle cx="12" cy="19" r="1.4" fill="currentColor" stroke="none"/>',
};
const glyph = k => `<svg viewBox="0 0 24 24" aria-hidden="true">${GLYPHS[k] || ""}</svg>`;
const map = $("[data-map]");
if (map) {
  const d = JSON.parse(map.dataset.map), view = $(".view", map), sheet = $(".sheet", map), canvas = $("canvas", map), pins = $(".pins", map);
  const T = d.size, W = d.w * T, H = d.h * T;
  canvas.width = W; canvas.height = H;
  sheet.style.width = W + "px"; sheet.style.height = H + "px";
  const img = new Image();
  img.onload = () => {
    const g = canvas.getContext("2d");
    for (let i = 0; i < d.tiles.length; i += 2) {
      const n = d.tiles[i], x = (i / 2) % d.w, y = d.h - 1 - Math.floor(i / 2 / d.w);
      if (n < 0) continue;
      g.save();
      g.translate((x + .5) * T, (y + .5) * T);
      g.rotate(-d.tiles[i + 1] * Math.PI / 2);
      g.drawImage(img, n % d.cols * T, Math.floor(n / d.cols) * T, T, T, -T / 2, -T / 2, T, T);
      g.restore();
    }
  };
  img.src = d.sheet;
  const kinds = Object.keys(LAYERS).filter(k => d.pins.some(p => p[0] === k));
  pins.innerHTML = d.pins.map(([k, x, y, t, u, p]) => {
    const at = `left:${x / 10 * T}px;top:${H - y / 10 * T}px`, tag = u ? "a" : "span";
    const face = p ? `<img src="/p/${esc(p)}.webp" alt="" decoding="async">` : "";
    return `<${tag} class="pin ${k}${p ? " pic" : ""}" ${u ? `href="${u}"` : 'tabindex="0"'} style="${at}" aria-label="${esc(t)}"><i>${glyph(k)}${face}</i><span>${esc(t)}</span></${tag}>`;
  }).join("");
  // a portrait that fails to load leaves the symbol showing
  pins.addEventListener("error", e => { if (e.target.tagName === "IMG") { e.target.closest(".pin")?.classList.remove("pic"); e.target.remove(); } }, true);
  $(".layers", map).innerHTML = kinds.map(k => `<label class="${k}"><input type="checkbox" value="${k}"${k === "spawn" || k === "note" ? "" : " checked"}><i>${glyph(k)}</i>${LAYERS[k]}</label>`).join("");
  const layers = () => $$(".layers input", map).forEach(c => pins.classList.toggle("no-" + c.value, !c.checked));
  $(".layers", map).addEventListener("change", layers);
  layers();
  let z = 1, px = 0, py = 0, drag = null, moved = false;
  const place = () => {
    const vw = view.clientWidth, vh = view.clientHeight, w = W * z, h = H * z;
    px = w <= vw ? (vw - w) / 2 : Math.min(0, Math.max(vw - w, px));
    py = h <= vh ? (vh - h) / 2 : Math.min(0, Math.max(vh - h, py));
    sheet.style.transform = `translate(${px}px,${py}px) scale(${z})`;
    sheet.style.setProperty("--z", 1 / z);
  };
  const least = () => Math.min(view.clientWidth / W, view.clientHeight / H, 2);
  const zoom = (k, cx = view.clientWidth / 2, cy = view.clientHeight / 2) => {
    const n = Math.max(least(), Math.min(4, z * k));
    px = cx - (cx - px) * n / z; py = cy - (cy - py) * n / z; z = n;
    place();
  };
  const fit = () => { z = least(); place(); };
  $(".zoom", map).addEventListener("click", e => { const v = e.target.dataset.z; if (v) +v ? zoom(+v > 0 ? 1.5 : 1 / 1.5) : fit(); });
  view.addEventListener("wheel", e => {
    if (!e.ctrlKey && !e.metaKey && !view.matches(":focus-within")) return;
    e.preventDefault();
    const r = view.getBoundingClientRect();
    zoom(e.deltaY < 0 ? 1.2 : 1 / 1.2, e.clientX - r.left, e.clientY - r.top);
  }, {passive: false});
  const down = new Map();
  view.addEventListener("pointerdown", e => { down.set(e.pointerId, e); drag = [e.clientX - px, e.clientY - py]; moved = false; });
  addEventListener("pointermove", e => {
    if (!down.has(e.pointerId)) return;
    if (down.size === 2) {
      const [a, b] = [...down.values()], far = (p, q) => Math.hypot(p.clientX - q.clientX, p.clientY - q.clientY), was = far(a, b);
      down.set(e.pointerId, e);
      const [c, f] = [...down.values()], r = view.getBoundingClientRect();
      zoom(far(c, f) / was, (c.clientX + f.clientX) / 2 - r.left, (c.clientY + f.clientY) / 2 - r.top);
      moved = true;
      return;
    }
    const from = down.get(e.pointerId);
    if (!moved && Math.hypot(e.clientX - from.clientX, e.clientY - from.clientY) < 5) return;
    moved = true;
    view.classList.add("drag");
    down.set(e.pointerId, e);
    px = e.clientX - drag[0]; py = e.clientY - drag[1];
    place();
  });
  const up = e => { down.delete(e.pointerId); const left = [...down.values()][0]; if (left) drag = [left.clientX - px, left.clientY - py]; view.classList.remove("drag"); };
  addEventListener("pointerup", up);
  addEventListener("pointercancel", up);
  view.addEventListener("click", e => { if (moved) e.preventDefault(); }, true);
  view.addEventListener("dragstart", e => e.preventDefault());
  addEventListener("resize", fit);
  fit();
}
