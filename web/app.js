/* FarmToPlate website. Every number comes from data/site.json, built by web/export.py. */
"use strict";

let D = null;                 // site data
let LANG = "en";
const charts = [];            // live ECharts instances (disposed on theme change)
const maps = {};              // Leaflet maps
const rendered = new Set();   // pages already drawn
const state = { boardMode: "mandi", fpcVeg: "Tomato" };

// ------------------------------------------------------------------ helpers
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const rs = (n, d) => n == null || isNaN(n) ? "–" : "₹" + Number(n).toLocaleString("en-IN", { maximumFractionDigits: d ?? (n < 10 ? 1 : 0), minimumFractionDigits: 0 });
const pct = (n) => n == null || isNaN(n) ? "–" : (n > 0 ? "+" : "") + Math.round(n) + "%";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const store = {
  get(k, d) { try { const v = localStorage.getItem("ftp-" + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem("ftp-" + k, JSON.stringify(v)); } catch { /* private mode */ } },
};
const veg = (name) => D.vegetables[name];
const vegList = () => Object.values(D.vegetables);
const t = (key, fallback) => (window.I18N[LANG] && window.I18N[LANG][key]) || fallback;

function toast(msg) {
  const el = $("#toast"); el.textContent = msg; el.classList.add("show");
  clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove("show"), 2200);
}
function weekChange(v) { return v.this_week && v.last_week ? 100 * (v.this_week - v.last_week) / v.last_week : null; }
function changeBadge(p) {
  if (p == null) return "";
  if (Math.abs(p) < 2) return `<span class="badge b-flat">● ${Math.round(Math.abs(p))}%</span>`;
  return p > 0 ? `<span class="badge b-up">▲ ${Math.round(p)}%</span>` : `<span class="badge b-down">▼ ${Math.round(-p)}%</span>`;
}
function usual(v) {
  if (!v.this_week || !v.avg_1y) return { txt: "", cls: "" };
  const r = v.this_week / v.avg_1y;
  if (r < 0.85) return { txt: "Cheaper than usual", cls: "good", color: css("--good") };
  if (r > 1.15) return { txt: "Costlier than usual", cls: "bad", color: css("--red") };
  return { txt: "Normal for the year", cls: "", color: css("--muted") };
}
function vegName(v) { return LANG === "te" ? v.telugu : LANG === "hi" ? v.hindi : v.short; }
function seasonColor(idx) {
  if (idx == null) return css("--bg2");
  const g = [92, 201, 138], n = [242, 239, 224], r = [240, 120, 100];
  const k = Math.max(-1, Math.min(1, (idx - 100) / 40));
  const [a, b] = k < 0 ? [n, g] : [n, r];
  const m = Math.abs(k);
  return `rgb(${a.map((x, i) => Math.round(x + (b[i] - x) * m)).join(",")})`;
}
function haversineKm(a, b) {
  const R = 6371, toR = (x) => x * Math.PI / 180;
  const dLat = toR(b.lat - a.lat), dLon = toR(b.lon - a.lon);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(toR(a.lat)) * Math.cos(toR(b.lat)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

// ------------------------------------------------------------------ charts
function chart(el, option) {
  if (typeof el === "string") el = $(el);
  if (!el) return null;
  const old = echarts.getInstanceByDom(el); if (old) old.dispose();
  const c = echarts.init(el, null, { renderer: "canvas" });
  const ink2 = css("--ink2"), line = css("--line");
  c.setOption(Object.assign({
    textStyle: { fontFamily: "Plus Jakarta Sans, sans-serif", color: ink2 },
    grid: { left: 48, right: 18, top: 30, bottom: 34, containLabel: false },
    tooltip: { trigger: "axis", backgroundColor: css("--card"), borderColor: line, textStyle: { color: css("--ink") }, confine: true },
    animationDuration: 700,
  }, option));
  charts.push(c);
  return c;
}
const axisStyle = () => ({ axisLine: { lineStyle: { color: css("--line") } }, axisLabel: { color: css("--muted") }, splitLine: { lineStyle: { color: css("--line"), type: "dashed" } }, axisTick: { show: false } });
window.addEventListener("resize", () => charts.forEach((c) => !c.isDisposed() && c.resize()));

function sparkline(el, values, color) {
  chart(el, {
    grid: { left: 2, right: 2, top: 4, bottom: 2 }, tooltip: { show: false }, animation: false,
    xAxis: { type: "category", show: false, data: values.map((_, i) => i) }, yAxis: { type: "value", show: false, scale: true },
    series: [{ type: "line", data: values, smooth: true, symbol: "none", lineStyle: { width: 2, color },
      areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: color + "55" }, { offset: 1, color: color + "00" }]) } }],
  });
}

// ------------------------------------------------------------------ boot
async function boot() {
  applyTheme(store.get("theme", null));
  try {
    D = await (await fetch("data/site.json", { cache: "no-cache" })).json();
  } catch (e) {
    $("#app").innerHTML = `<div class="card"><h3>Could not load data</h3><p class="muted">Open this site through a web server, for example <code>python -m http.server</code> inside the <code>web</code> folder.</p></div>`;
    return;
  }
  LANG = store.get("lang", "en");
  $$("[data-i18n]").forEach((el) => { el.dataset.en = el.innerHTML; });
  setLang(LANG);
  renderTicker();
  $("#builtAt").textContent = `Data ${D.meta.first_date} → ${D.meta.last_date} · rebuilt ${D.meta.built_at}`;
  $("#sourceLine").textContent = `Source: ${D.meta.source}. ${D.meta.records.toLocaleString("en-IN")} cleaned records from ${D.meta.markets} markets in ${D.meta.districts} districts.`;
  const tom = veg("Tomato");
  $("#aboutHook").innerHTML = `This week tomato traded at about <b>${rs(tom.mandi_now)} a kg</b> in ${esc(tom.mandi_where)} mandis${tom.rbz_now ? ` and <b>${rs(tom.rbz_now)}</b> at government Rythu Bazars` : ""}. Shop prices are higher again, and most people have no way to tell whether what they pay is fair.`;
  bindGlobal();
  route();
}

function bindGlobal() {
  window.addEventListener("hashchange", route);
  $("#themeBtn").onclick = () => {
    const dark = document.documentElement.dataset.theme === "dark" ||
      (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
    applyTheme(dark ? "light" : "dark"); store.set("theme", dark ? "light" : "dark");
    redraw();
  };
  $$(".lang button").forEach((b) => b.onclick = () => { setLang(b.dataset.lang); store.set("lang", b.dataset.lang); redraw(); });
  $("#drawerClose").onclick = closeDrawer; $("#drawerBg").onclick = closeDrawer;
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
}

function applyTheme(theme) {
  if (theme) document.documentElement.dataset.theme = theme; else delete document.documentElement.dataset.theme;
  const dark = theme === "dark" || (!theme && matchMedia("(prefers-color-scheme: dark)").matches);
  $("#themeBtn").textContent = dark ? "☀️" : "🌙";
  Object.values(maps).forEach((m) => m._tiles && m._tiles.setUrl(tileUrl()));
}
function tileUrl() {
  // OpenStreetMap tiles (free, no key). Dark mode darkens them with a CSS filter.
  return "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
}
function setLang(lang) {
  LANG = lang;
  document.documentElement.lang = lang;
  $$(".lang button").forEach((b) => b.classList.toggle("on", b.dataset.lang === lang));
  $$("[data-i18n]").forEach((el) => { el.innerHTML = lang === "en" ? el.dataset.en : t(el.dataset.i18n, el.dataset.en); });
}
function redraw() {
  charts.splice(0).forEach((c) => c.dispose());
  rendered.clear();
  renderTicker();
  route();
}

const PAGES = { home: renderHome, shop: renderShop, farm: renderFarm, gov: renderGov, lab: renderLab, about: () => {} };
function route() {
  const id = (location.hash || "#home").slice(1);
  const page = PAGES[id] ? id : "home";
  $$(".page").forEach((p) => p.hidden = p.id !== "page-" + page);
  $$(".nav a").forEach((a) => a.classList.toggle("on", a.getAttribute("href") === "#" + page));
  if (!rendered.has(page)) { rendered.add(page); PAGES[page](); }
  requestAnimationFrame(() => { charts.forEach((c) => !c.isDisposed() && c.resize()); Object.values(maps).forEach((m) => m.invalidateSize()); });
  window.scrollTo({ top: 0, behavior: "instant" in window ? "instant" : "auto" });
}

// ------------------------------------------------------------------ ticker
function renderTicker() {
  const items = vegList().map((v) => {
    const p = weekChange(v);
    const arrow = p == null ? "" : p > 1 ? `<b class="up">▲${Math.round(p)}%</b>` : p < -1 ? `<b class="down">▼${Math.round(-p)}%</b>` : "<b>●</b>";
    return `<span>${v.emoji} ${esc(vegName(v))} ${rs(v.mandi_now)}/kg ${arrow}</span>`;
  }).join("");
  $("#ticker").innerHTML = items + items;
}

// ------------------------------------------------------------------ HOME
function renderHome() {
  const days = Math.round((new Date(D.meta.last_date) - new Date(D.meta.first_date)) / 864e5) + 1;
  $("#heroStats").innerHTML = [
    [D.meta.records.toLocaleString("en-IN"), "price records"], [D.meta.markets, "markets"],
    [D.meta.districts, "districts"], [days, "days of data"],
  ].map(([a, b]) => `<div><b>${a}</b><span>${b}</span></div>`).join("");

  // Family basket hero card
  const b = D.basket, last = b[b.length - 1], prev = b[Math.max(0, b.length - 5)];
  const ch = prev ? 100 * (last.basket_cost - prev.basket_cost) / prev.basket_cost : null;
  $("#basketHero").innerHTML = `
    <div class="lbl">Family basket · this week</div>
    <div class="big">${rs(last.basket_cost)}</div>
    <div style="opacity:.8">10 vegetables, ~9 kg, for a family of four at mandi prices</div>
    <span class="chg">${ch == null ? "" : (ch >= 0 ? "▲ " : "▼ ") + Math.abs(Math.round(ch)) + "% vs 4 weeks ago"}</span>
    <div class="mini" id="heroSpark"></div>
    <div class="veg-row">${vegList().map((v) => `<span title="${esc(v.short)}">${v.emoji}</span>`).join("")}</div>`;
  sparkline($("#heroSpark"), b.slice(-30).map((r) => r.basket_cost), css("--accent") || "#f0a01c");

  const age = Math.floor((Date.now() - new Date(D.meta.last_date)) / 864e5);
  $("#asOf").innerHTML = `Latest data: ${D.meta.last_date}` + (age > 3 ? ` <span class="badge b-warn">${age} days old</span>` : "");
  $("#story").innerHTML = D.story.map((s) => `<div><span>${s.icon}</span>${esc(s.text)}</div>`).join("");

  $$("#boardMode button").forEach((btn) => btn.onclick = () => {
    state.boardMode = btn.dataset.mode;
    $$("#boardMode button").forEach((x) => x.classList.toggle("on", x === btn));
    renderBoard();
  });
  $("#shareBtn").onclick = shareWhatsApp;
  renderBoard();
}

function renderBoard() {
  const rbz = state.boardMode === "rbz";
  $("#board").innerHTML = vegList().map((v, i) => {
    const u = usual(v);
    const price = rbz ? v.rbz_now : v.mandi_now;
    return `<button class="veg" data-veg="${esc(v.name)}">
      <div class="top"><span class="emo">${v.emoji}</span>${rbz ? "" : changeBadge(weekChange(v))}</div>
      <div class="nm">${esc(v.short)}</div><div class="te">${esc(v.telugu)} · ${esc(v.hindi)}</div>
      <div class="price">${price == null ? "<small>No recent report</small>" : rs(price) + "<small> /kg</small>"}</div>
      <div class="spark" id="spark${i}"></div>
      <div class="status" style="color:${u.color || "inherit"}">${rbz ? (v.rbz_where ? esc(v.rbz_where) + " Rythu Bazars" : "") : u.txt}</div>
    </button>`;
  }).join("");
  vegList().forEach((v, i) => {
    const series = rbz ? v.rbz_daily.avg.slice(-60) : v.daily.ma7.slice(-60);
    const up = (weekChange(v) || 0) > 0;
    if (series.length) sparkline($("#spark" + i), series, rbz ? css("--blue") : up ? css("--red") : css("--good"));
  });
  $$("#board .veg").forEach((el) => el.onclick = () => openDrawer(el.dataset.veg));
}

function shareWhatsApp() {
  const lines = vegList().map((v) => `${v.emoji} ${v.short}: ${rs(v.mandi_now)}/kg ${weekChange(v) == null ? "" : (weekChange(v) > 0 ? "▲" : "▼") + Math.abs(Math.round(weekChange(v))) + "%"}`);
  const text = `🥕 FarmToPlate · Telangana mandi prices (${D.meta.last_date})\n\n${lines.join("\n")}\n\nShop prices are usually 1.5-2x the mandi price. Check yours: ${location.href.split("#")[0]}`;
  window.open("https://wa.me/?text=" + encodeURIComponent(text), "_blank", "noopener");
}

// ------------------------------------------------------------------ DRAWER (vegetable detail)
function openDrawer(name) {
  const v = veg(name);
  const best = [...v.season].sort((a, b) => a.seasonal_index - b.seasonal_index)[0];
  const wk = [...v.weekday].sort((a, b) => a.avg_per_kg - b.avg_per_kg)[0];
  $("#drawerBody").innerHTML = `
    <div class="dh"><span class="emo">${v.emoji}</span><div><h2 style="margin:0">${esc(v.short)}</h2>
      <div class="muted">${esc(v.telugu)} · ${esc(v.hindi)}</div></div></div>
    <div class="stats">
      <div class="fact"><b>${rs(v.mandi_now)}</b><span>Mandi now (${esc(v.mandi_where)})</span></div>
      <div class="fact"><b>${rs(v.rbz_now)}</b><span>Rythu Bazar now</span></div>
      <div class="fact"><b>${rs(v.avg_1y)}</b><span>12-month average</span></div>
      <div class="fact"><b>${rs(v.low)}</b><span>Lowest day on record</span></div>
      <div class="fact"><b>${rs(v.high)}</b><span>Highest day on record</span></div>
      <div class="fact"><b>${pct(weekChange(v))}</b><span>This week vs last</span></div>
    </div>
    <h3>Price history (₹/kg)</h3><div id="drawerChart" class="chart"></div>
    <h3 class="mt">Month by month</h3><div class="cal" id="drawerCal"></div>
    <p class="mt">🗓️ Usually cheapest in <b>${best ? best.month_name : "–"}</b>. 📅 Cheapest weekday at the mandi: <b>${wk ? wk.weekday : "–"}</b>.
      ${v.storable ? `📦 Stores well (about ${v.shelf_days} days).` : `⏱️ Spoils fast (about ${v.shelf_days} days).`}</p>
    <div class="row gap wrap mt"><a class="btn primary small" href="#shop" id="drawerFpc">Check a shop price for ${esc(v.short)}</a>
      <a class="btn ghost small" href="#farm" id="drawerFarm">Where to sell ${esc(v.short)}</a></div>`;
  drawCalendar($("#drawerCal"), v);
  $("#drawerFpc").onclick = () => { state.fpcVeg = name; rendered.delete("shop"); closeDrawer(); };
  $("#drawerFarm").onclick = () => { state.farmVeg = name; rendered.delete("farm"); closeDrawer(); };
  $("#drawerBg").hidden = false;
  $("#drawer").classList.add("open"); $("#drawer").setAttribute("aria-hidden", "false");
  setTimeout(() => priceHistoryChart($("#drawerChart"), v), 60);
}
function closeDrawer() {
  $("#drawer").classList.remove("open"); $("#drawer").setAttribute("aria-hidden", "true"); $("#drawerBg").hidden = true;
}
function priceHistoryChart(el, v) {
  const rbzMap = Object.fromEntries(v.rbz_daily.dates.map((d, i) => [d, v.rbz_daily.avg[i]]));
  chart(el, {
    legend: { top: 0, textStyle: { color: css("--ink2") } },
    grid: { left: 40, right: 12, top: 34, bottom: 60 },
    xAxis: { type: "category", data: v.daily.dates, ...axisStyle() },
    yAxis: { type: "value", ...axisStyle(), axisLabel: { color: css("--muted"), formatter: "₹{value}" } },
    dataZoom: [{ type: "inside", start: 60, end: 100 }, { type: "slider", height: 18, bottom: 8, start: 60, end: 100, borderColor: css("--line") }],
    series: [
      { name: "Mandi daily", type: "line", data: v.daily.avg, symbol: "none", lineStyle: { width: 1, color: css("--muted") }, itemStyle: { color: css("--muted") } },
      { name: "7-day average", type: "line", data: v.daily.ma7, symbol: "none", smooth: true, lineStyle: { width: 3, color: css("--good") }, itemStyle: { color: css("--good") } },
      { name: "Rythu Bazar", type: "line", data: v.daily.dates.map((d) => rbzMap[d] ?? null), connectNulls: true, symbol: "none", lineStyle: { width: 2, color: css("--blue") }, itemStyle: { color: css("--blue") } },
    ],
  });
}
function drawCalendar(el, v) {
  const nowM = new Date().getMonth() + 1;
  const byM = Object.fromEntries(v.season.map((s) => [s.month, s]));
  el.innerHTML = MONTHS.map((m, i) => {
    const s = byM[i + 1];
    return `<div class="${s ? "" : "na"} ${i + 1 === nowM ? "now" : ""}" style="background:${seasonColor(s && s.seasonal_index)}" title="${s ? `${m}: ${rs(s.avg_per_kg)}/kg, index ${s.seasonal_index}` : "no data"}">${m}<small>${s ? s.seasonal_index : "–"}</small></div>`;
  }).join("");
}

// ------------------------------------------------------------------ SHOPPERS
function renderShop() {
  $("#fpcVeg").innerHTML = vegList().map((v) => `<button class="chip ${v.name === state.fpcVeg ? "on" : ""}" data-v="${esc(v.name)}">${v.emoji} ${esc(vegName(v))}</button>`).join("");
  $$("#fpcVeg .chip").forEach((c) => c.onclick = () => {
    state.fpcVeg = c.dataset.v; $$("#fpcVeg .chip").forEach((x) => x.classList.toggle("on", x === c));
    const v = veg(state.fpcVeg); if (!$("#fpcPrice").value && v.mandi_now) $("#fpcPrice").placeholder = Math.round(v.mandi_now * 1.8);
    fairPrice();
  });
  $("#fpcPrice").oninput = fairPrice; $("#fpcUnit").onchange = fairPrice;
  fairPrice();
  renderBasket();
  const opts = vegList().map((v) => `<option value="${esc(v.name)}">${v.emoji} ${esc(vegName(v))}</option>`).join("");
  $("#whenVeg").innerHTML = opts; $("#whenVeg").value = state.fpcVeg;
  $("#whenVeg").onchange = whenCheapest; whenCheapest();
  $("#diaryVeg").innerHTML = opts;
  $("#diaryAdd").onclick = diaryAdd; $("#diaryClear").onclick = () => { if (confirm("Clear your price diary on this device?")) { store.set("diary", []); renderDiary(); } };
  renderDiary();
}

function fairPrice() {
  const v = veg(state.fpcVeg), out = $("#fpcOut");
  const raw = parseFloat($("#fpcPrice").value), unit = parseFloat($("#fpcUnit").value);
  if (!v.mandi_now) { out.innerHTML = `<p class="muted">No recent mandi price for ${esc(v.short)}.</p>`; return; }
  const mandi = v.mandi_now, low = mandi * 1.5;
  const high = Math.max(mandi * 2, v.rbz_now ? v.rbz_now * 1.15 : 0);
  if (!raw || raw <= 0) {
    out.innerHTML = `<div class="facts">
      <div class="fact"><b>${rs(mandi)}</b><span>Mandi today /kg</span></div>
      <div class="fact"><b>${rs(v.rbz_now)}</b><span>Rythu Bazar /kg</span></div>
      <div class="fact"><b>${rs(low)}–${rs(high)}</b><span>Fair shop price /kg</span></div></div>
      <p class="muted small mt">Type the shop's price above to get a verdict.</p>`;
    return;
  }
  const perKg = raw / unit;
  let cls, key, ico, txt;
  if (perKg <= low) [cls, key, ico, txt] = ["v-great", "v_great", "🎉", "Great price"];
  else if (perKg <= high) [cls, key, ico, txt] = ["v-fair", "v_fair", "✅", "Fair price"];
  else if (perKg <= high * 1.3) [cls, key, ico, txt] = ["v-high", "v_high", "🤏", "A little high - try bargaining"];
  else [cls, key, ico, txt] = ["v-over", "v_over", "🚩", "Overpriced - check another shop or a Rythu Bazar"];
  const maxX = Math.max(high * 1.7, perKg * 1.1);
  const w = (a, b) => (100 * (b - a) / maxX).toFixed(1) + "%";
  const share = Math.min(10, Math.max(0, Math.round(10 * mandi / perKg)));
  const markup = 100 * (perKg - mandi) / mandi;
  const target = Math.round(high);
  const say = LANG === "te" ? `అన్నా, కిలో ₹${target} కి ఇవ్వండి` : LANG === "hi" ? `भैया, ₹${target} किलो में दे दीजिए` : `Bhaiya, ₹${target} a kilo please`;
  out.innerHTML = `
    <div class="verdict ${cls}"><span class="ico">${ico}</span><div><h4>${esc(t(key, txt))}</h4>
      <div>${rs(perKg)}/kg is ${Math.round(markup)}% above today's mandi price of ${rs(mandi)}/kg</div></div></div>
    <div class="gauge-wrap"><div class="gauge">
      <i style="width:${w(0, low)};background:#5cc98a"></i><i style="width:${w(low, high)};background:#a6e3b8"></i>
      <i style="width:${w(high, high * 1.3)};background:#f6c56b"></i><i style="flex:1;background:#f08a75"></i></div>
      <span class="marker" style="left:${Math.min(98, 100 * perKg / maxX)}%">${rs(perKg)}</span></div>
    <div class="gauge-lbl"><span>Great</span><span>Fair up to ${rs(high)}</span><span>High</span><span>Overpriced</span></div>
    <div class="facts">
      <div class="fact"><b>${rs(mandi)}</b><span>Mandi (${esc(v.mandi_where)})</span></div>
      <div class="fact"><b>${rs(v.rbz_now)}</b><span>Rythu Bazar</span></div>
      <div class="fact"><b>${rs(low)}–${rs(high)}</b><span>Fair shop range</span></div></div>
    <div class="mt small"><b>Where your ₹10 goes</b>
      <div class="coins">${Array.from({ length: 10 }, (_, i) => `<i class="${i < share ? "f" : ""}">₹</i>`).join("")}</div>
      <span class="muted">About ₹${share} of every ₹10 is the wholesale mandi price. The rest covers transport, wastage and the shop's margin.</span></div>
    ${cls === "v-high" || cls === "v-over" ? `<div class="bargain">💬 Try saying: <q>${esc(say)}</q>${v.rbz_now ? `<br><span class="muted small">Or buy at a Rythu Bazar: about ${rs(v.rbz_now)}/kg.</span>` : ""}</div>` : ""}`;
}

function renderBasket() {
  const qty = store.get("basket", D.basket_kg);
  const rows = vegList().map((v) => {
    const q = qty[v.name] ?? 0, u = usual(v);
    const tag = u.cls === "good" ? `<span class="tag" style="color:${css("--good")}">Good value now</span>` : u.cls === "bad" ? `<span class="tag" style="color:${css("--red")}">Costly now</span>` : "";
    return `<div class="brow"><span class="emo">${v.emoji}</span><div><b>${esc(vegName(v))}</b><br>${tag}</div>
      <div class="stepper"><button data-d="-0.25" data-v="${esc(v.name)}" aria-label="less">−</button><span>${q} kg</span><button data-d="0.25" data-v="${esc(v.name)}" aria-label="more">+</button></div>
      <span class="amt">${rs(q * (v.this_week || v.mandi_now || 0))}</span></div>`;
  }).join("");
  $("#basketRows").innerHTML = rows;
  $$("#basketRows .stepper button").forEach((b) => b.onclick = () => {
    const q2 = store.get("basket", D.basket_kg);
    q2[b.dataset.v] = Math.max(0, Math.round(((q2[b.dataset.v] || 0) + parseFloat(b.dataset.d)) * 100) / 100);
    store.set("basket", q2); renderBasket();
  });
  let mandi = 0, ago = 0, kg = 0;
  const costly = [], good = [];
  vegList().forEach((v) => {
    const q = qty[v.name] || 0; kg += q;
    const now = v.this_week || v.mandi_now || 0;
    mandi += q * now; ago += q * (v.month_ago || now);
    if (q > 0 && usual(v).cls === "bad") costly.push(v.short);
    if (usual(v).cls === "good") good.push(v.short);
  });
  const ch = ago ? 100 * (mandi - ago) / ago : 0;
  $("#basketTotal").innerHTML = `
    <div class="sub">Fair shop bill for ${kg.toFixed(2).replace(/\.00$/, "")} kg this week</div>
    <div class="big">${rs(mandi * 1.5)} – ${rs(mandi * 2)}</div>
    <div class="sub">Mandi value ${rs(mandi)} (Telangana average this week) · ${ch >= 0 ? "▲" : "▼"} ${Math.abs(Math.round(ch))}% vs a month ago</div>
    ${costly.length ? `<div class="sub mt">💡 ${esc(costly.join(", "))} ${costly.length > 1 ? "are" : "is"} costlier than usual.${good.length ? ` Good value now: ${esc(good.join(", "))}.` : ""}</div>` : good.length ? `<div class="sub mt">💡 Good value now: ${esc(good.join(", "))}.</div>` : ""}
    <button class="btn small ghost mt" id="basketReset" style="color:var(--ink)">Reset to typical family</button>`;
  $("#basketReset").onclick = () => { store.set("basket", D.basket_kg); renderBasket(); };
}

function whenCheapest() {
  const v = veg($("#whenVeg").value);
  drawCalendar($("#calStrip"), v);
  const s = [...v.season].filter((x) => x.seasonal_index != null).sort((a, b) => a.seasonal_index - b.seasonal_index);
  const wk = [...v.weekday].sort((a, b) => a.avg_per_kg - b.avg_per_kg);
  const nowM = new Date().getMonth() + 1, cur = v.season.find((x) => x.month === nowM);
  const test = v.weekday_test;
  $("#whenText").innerHTML = `
    <div class="tip">🟢 Cheapest month<b>${s[0] ? s[0].month_name + " (" + s[0].seasonal_index + ")" : "–"}</b></div>
    <div class="tip">🔴 Costliest month<b>${s.length ? s[s.length - 1].month_name + " (" + s[s.length - 1].seasonal_index + ")" : "–"}</b></div>
    <div class="tip">📍 This month<b>${cur ? esc(cur.advice) : "–"}</b></div>
    <div class="tip">📅 Weekday<b>${wk[0] ? wk[0].weekday + " is cheapest" : "–"}</b>
      <span class="muted small">${test ? (test.significant ? `The weekday difference is statistically real (Kruskal-Wallis p = ${test.p_value < 0.001 ? "<0.001" : test.p_value}).` : `But the difference is small and not statistically real (p = ${test.p_value}). Buy any day.`) : ""}</span></div>`;
  const order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  const w = order.map((d) => v.weekday.find((x) => x.weekday === d)).filter(Boolean);
  const min = Math.min(...w.map((x) => x.avg_per_kg));
  chart("#chartWeekday", {
    grid: { left: 40, right: 10, top: 16, bottom: 26 },
    xAxis: { type: "category", data: w.map((x) => x.weekday.slice(0, 3)), ...axisStyle() },
    yAxis: { type: "value", scale: true, ...axisStyle(), axisLabel: { color: css("--muted"), formatter: "₹{value}" } },
    series: [{ type: "bar", barWidth: "55%", data: w.map((x) => ({ value: x.avg_per_kg, itemStyle: { color: x.avg_per_kg === min ? css("--good") : css("--line"), borderRadius: [6, 6, 0, 0] } })) }],
  });
}

function renderDiary() {
  const list = store.get("diary", []);
  if (!list.length) { $("#diaryOut").innerHTML = `<p class="muted small">No entries yet.</p>`; return; }
  const avg = list.reduce((a, r) => a + r.markup, 0) / list.length;
  $("#diaryOut").innerHTML = `<div class="diary-sum"><div><b>${list.length}</b><span class="muted small">entries</span></div>
    <div><b>${pct(avg)}</b><span class="muted small">average above mandi</span></div></div>
    <div class="table-wrap"><table><thead><tr><th>Date</th><th>Vegetable</th><th>Shop / area</th><th class="num">Paid /kg</th><th class="num">Mandi /kg</th><th class="num">Above mandi</th></tr></thead><tbody>
    ${list.slice().reverse().map((r) => `<tr><td>${esc(r.date)}</td><td>${esc(r.veg)}</td><td>${esc(r.shop || "–")}</td><td class="num">${rs(r.price)}</td><td class="num">${rs(r.mandi)}</td><td class="num">${pct(r.markup)}</td></tr>`).join("")}
    </tbody></table></div>`;
}
function diaryAdd() {
  const v = veg($("#diaryVeg").value), price = parseFloat($("#diaryPrice").value);
  if (!price || price <= 0) { toast("Enter the price you paid per kg"); return; }
  const list = store.get("diary", []);
  list.push({ date: new Date().toISOString().slice(0, 10), veg: v.short, shop: $("#diaryShop").value.trim().slice(0, 40), price, mandi: v.mandi_now, markup: 100 * (price - v.mandi_now) / v.mandi_now });
  store.set("diary", list.slice(-200));
  $("#diaryPrice").value = ""; $("#diaryShop").value = "";
  renderDiary(); toast("Saved on this device");
}

// ------------------------------------------------------------------ FARMERS
const CROP_DAYS = { Tomato: 100, Onion: 130, Potato: 100, "Green Chilli": 90, Brinjal: 85, "Bhindi(Ladies Finger)": 55,
  Cabbage: 90, Cauliflower: 95, Carrot: 90, Beans: 60 };

function renderFarm() {
  const opts = vegList().map((v) => `<option value="${esc(v.name)}">${v.emoji} ${esc(vegName(v))}</option>`).join("");
  ["#wsVeg", "#fcVeg", "#sowVeg"].forEach((s) => { $(s).innerHTML = opts; $(s).value = state.farmVeg || "Tomato"; });
  const dists = D.districts.map((d) => d.district).filter((d) => d !== "Hanmakonda").sort();
  $("#wsHome").innerHTML = dists.map((d) => `<option>${esc(d)}</option>`).join("");
  $("#wsHome").value = store.get("home", dists.includes("Nalgonda") ? "Nalgonda" : dists[0]);
  ["#wsVeg", "#wsHome", "#wsRate"].forEach((s) => $(s).onchange = whereToSell);
  $("#wsQty").oninput = () => { $("#wsQtyLbl").textContent = $("#wsQty").value; whereToSell(); };
  $("#fcVeg").onchange = forecastView; $("#sowVeg").onchange = harvestPlanner;
  whereToSell(); forecastView(); harvestPlanner();
}

function whereToSell() {
  const v = veg($("#wsVeg").value), home = $("#wsHome").value;
  const qtl = +$("#wsQty").value, rate = +$("#wsRate").value || 0;
  store.set("home", home);
  const C = Object.fromEntries(D.districts.map((d) => [d.district, d]));
  const h = C[home];
  const rows = v.markets.map((m) => {
    const c = C[m.district]; if (!c || !h) return null;
    const km = m.district === home ? 0 : haversineKm(h, c) * 1.3;
    const transport = km * rate * qtl, gross = m.price_qtl * qtl;
    return { ...m, km, transport, gross, net: gross - transport, lat: c.lat, lon: c.lon };
  }).filter(Boolean).sort((a, b) => b.net - a.net);
  if (!rows.length) { $("#wsBest").textContent = `No mandi reported ${v.short} in the last 14 days.`; $("#wsTable").innerHTML = ""; return; }
  const nearest = rows.reduce((a, b) => (b.km < a.km ? b : a));
  const best = rows[0], extra = best.net - nearest.net, maxNet = Math.max(...rows.map((r) => r.net));
  $("#wsBest").innerHTML = `🏆 Sell at <b>${esc(best.market)}</b> (${esc(best.district)}, ~${Math.round(best.km)} km): take home <b>${rs(best.net)}</b> for ${qtl} quintals.
    ${extra > 0 ? `That is <b>${rs(extra)} more</b> than your nearest mandi, ${esc(nearest.market)}.` : "Your nearest mandi is already the best choice."}`;
  $("#wsTable").innerHTML = `<table><thead><tr><th>#</th><th>Mandi</th><th class="num">km</th><th class="num">₹/qtl</th><th class="num">Transport</th><th class="num">Take home</th><th style="width:90px"></th></tr></thead><tbody>
    ${rows.map((r, i) => `<tr class="${i === 0 ? "best" : ""}"><td>${i + 1}</td><td>${esc(r.market)}<br><span class="muted small">${esc(r.district)} · ${r.days} days</span></td>
      <td class="num">${Math.round(r.km)}</td><td class="num">${rs(r.price_qtl)}</td><td class="num">${rs(r.transport)}</td><td class="num"><b>${rs(r.net)}</b></td>
      <td><div class="bar" style="width:${Math.max(2, 100 * r.net / maxNet)}%;${r.net < 0 ? "background:var(--red)" : ""}"></div></td></tr>`).join("")}</tbody></table>`;
  drawSellMap(h, rows, home);
}
function drawSellMap(h, rows, home) {
  if (!maps.sell) {
    maps.sell = L.map("wsMap", { scrollWheelZoom: false, attributionControl: true });
    maps.sell._tiles = L.tileLayer(tileUrl(), { attribution: "© OpenStreetMap contributors", maxZoom: 12 }).addTo(maps.sell);
    maps.sell._layer = L.layerGroup().addTo(maps.sell);
  }
  const g = maps.sell._layer; g.clearLayers();
  const seen = {};
  const pts = rows.map((r, i) => {
    const n = (seen[r.district] = (seen[r.district] || 0) + 1) - 1;   // spread markets in the same district
    const lat = r.lat + Math.sin(n * 2.1) * 0.06 * Math.min(n, 1) , lon = r.lon + Math.cos(n * 2.1) * 0.06 * Math.min(n, 1);
    const best = i === 0;
    L.circleMarker([lat, lon], { radius: best ? 13 : 8, color: "#fff", weight: 2, fillColor: best ? "#17804a" : r.net > 0 ? "#f0a01c" : "#d9412b", fillOpacity: .9 })
      .bindTooltip(`<b>${esc(r.market)}</b><br>${rs(r.price_qtl)}/qtl · ${Math.round(r.km)} km<br>Take home ${rs(r.net)}`).addTo(g);
    return [lat, lon];
  });
  if (h) {
    L.marker([h.lat, h.lon], { icon: L.divIcon({ html: "<div style='font-size:26px;line-height:1'>🏠</div>", className: "", iconSize: [26, 26], iconAnchor: [13, 13] }) })
      .bindTooltip(`Your farm: ${esc(home)}`).addTo(g);
    L.polyline([[h.lat, h.lon], pts[0]], { color: "#17804a", weight: 3, dashArray: "6 6" }).addTo(g);
    pts.push([h.lat, h.lon]);
  }
  maps.sell.fitBounds(L.latLngBounds(pts).pad(0.2));
}

function forecastView() {
  const v = veg($("#fcVeg").value), f = v.forecast, a = v.advice || {};
  const ico = a.advice && a.advice.startsWith("Sell now") ? "💰" : a.advice && a.advice.includes("hold") ? "⏳" : "🤝";
  const bg = a.advice && a.advice.includes("hold") ? "var(--accent-soft)" : "var(--brand-soft)";
  $("#fcAdvice").innerHTML = `<div class="advice" style="background:${bg}"><span class="ico">${ico}</span><div><h4>${esc(a.advice || "Not enough data")}</h4>
    <div class="small">${esc(a.reason || "")}${f ? ` Forecast error on past weeks: about ${f.mape}%.` : ""}</div></div></div>`;
  if (!f) { $("#chartForecast").innerHTML = ""; return; }
  const dates = [...f.history.dates, ...f.forecast.dates];
  const hist = [...f.history.values, ...f.forecast.values.map(() => null)];
  const lastH = f.history.values[f.history.values.length - 1];
  const fc = [...f.history.values.slice(0, -1).map(() => null), lastH, ...f.forecast.values];
  const err = f.mape / 100;
  const lo = [...f.history.values.slice(0, -1).map(() => null), lastH, ...f.forecast.values.map((x) => +(x * (1 - err)).toFixed(2))];
  const band = [...f.history.values.slice(0, -1).map(() => null), 0, ...f.forecast.values.map((x) => +(x * 2 * err).toFixed(2))];
  chart("#chartForecast", {
    legend: { top: 0, textStyle: { color: css("--ink2") }, data: ["Weekly price", "Forecast"] },
    xAxis: { type: "category", data: dates, ...axisStyle() },
    yAxis: { type: "value", scale: true, ...axisStyle(), axisLabel: { color: css("--muted"), formatter: "₹{value}" } },
    tooltip: { trigger: "axis", backgroundColor: css("--card"), borderColor: css("--line"), textStyle: { color: css("--ink") },
      formatter: (ps) => ps.filter((p) => p.seriesName !== "band" && p.seriesName !== "lo" && p.value != null).map((p) => `${p.axisValue}<br>${p.marker}${p.seriesName}: ${rs(p.value, 1)}/kg`).join("<br>") },
    series: [
      { name: "lo", type: "line", data: lo, stack: "b", symbol: "none", lineStyle: { opacity: 0 } },
      { name: "band", type: "line", data: band, stack: "b", symbol: "none", lineStyle: { opacity: 0 }, areaStyle: { color: css("--accent"), opacity: .22 } },
      { name: "Weekly price", type: "line", data: hist, symbol: "none", smooth: true, lineStyle: { width: 3, color: css("--good") }, itemStyle: { color: css("--good") } },
      { name: "Forecast", type: "line", data: fc, symbolSize: 7, lineStyle: { width: 3, type: "dashed", color: css("--amber") }, itemStyle: { color: css("--amber") } },
    ],
  });
}

function harvestPlanner() {
  const v = veg($("#sowVeg").value), days = CROP_DAYS[v.name] || 90;
  const today = new Date(), harvest = new Date(today.getTime() + days * 864e5);
  const hm = harvest.getMonth() + 1;
  const byM = Object.fromEntries(v.season.map((s) => [s.month, s]));
  const at = byM[hm];
  const best = [...v.season].sort((a, b) => b.seasonal_index - a.seasonal_index)[0];
  const sowBest = best ? new Date(2000, best.month - 1 - Math.round(days / 30), 15) : null;
  const verdict = !at ? "No price history for that month yet." : at.seasonal_index >= 110 ? "Good timing: prices are usually above normal then." : at.seasonal_index <= 90 ? "Prices are usually low then. Consider a different crop or timing." : "Prices are usually around normal then.";
  $("#sowOut").innerHTML = `<div class="sow-card">
    <div class="timeline"><div class="dot">🌱<b>Sow today</b><span class="muted small">${today.toLocaleDateString("en-IN", { day: "numeric", month: "short" })}</span></div>
      <span class="arrow">→</span><div class="dot">⏳<b>~${days} days</b><span class="muted small">typical crop time</span></div>
      <span class="arrow">→</span><div class="dot" style="background:${seasonColor(at && at.seasonal_index)};color:#102015">🧺<b>${MONTHS[hm - 1]}</b><span class="small">price index ${at ? at.seasonal_index : "–"}</span></div></div>
    <div class="advice" style="background:var(--bg)"><span class="ico">${at && at.seasonal_index >= 110 ? "👍" : at && at.seasonal_index <= 90 ? "⚠️" : "🙂"}</span><div class="small">${esc(verdict)}</div></div>
    ${best ? `<div class="tip small">⭐ Best month to harvest ${esc(v.short)} is usually <b>${best.month_name}</b> (index ${best.seasonal_index}). To harvest then, sow around <b>${MONTHS[sowBest.getMonth()]}</b>.</div>` : ""}
    <p class="muted small">Crop times are typical for Telangana and vary with variety and weather. Price pattern is based on about one year of mandi data.</p></div>`;
}

// ------------------------------------------------------------------ GOVERNMENT
function renderGov() {
  const A = D.alerts, spikes = A.filter((a) => a.status === "SPIKE").length, watch = A.filter((a) => a.status === "Watch").length;
  const gaps = D.rbz_gap.map((g) => g.gap_pct).sort((a, b) => a - b);
  const medGap = gaps.length ? gaps[Math.floor(gaps.length / 2)] : null;
  const worst = D.market_gap[0];
  const bLast = D.basket[D.basket.length - 1];
  $("#govKpis").innerHTML = [
    [`${spikes} / ${watch}`, "Spikes / on watch this week", spikes ? "--red" : watch ? "--amber" : "--good"],
    [pct(medGap), "Typical Rythu Bazar markup over mandi", "--ink"],
    [worst ? pct(worst.avg_gap_pct) : "–", `Avg same-day gap between mandis (${worst ? worst.commodity.replace("(Ladies Finger)", "") : ""})`, "--ink"],
    [bLast ? Math.round(bLast.idx) : "–", "Family basket index (first year = 100)", "--ink"],
  ].map(([a, b, c]) => `<div class="kpi"><b style="color:var(${c})">${a}</b><span>${esc(b)}</span></div>`).join("");

  const color = { SPIKE: css("--red"), Watch: css("--amber"), Normal: css("--good"), Falling: css("--blue") };
  $("#alerts").innerHTML = A.map((a) => {
    const v = veg(a.commodity);
    return `<div class="alert" style="--c:${color[a.status]}"><div class="hd"><span>${v.emoji} ${esc(v.short)}</span><span class="badge" style="background:${color[a.status]}22;color:${color[a.status]}">${a.status}</span></div>
      <div class="pct">${pct(a.change_pct)}</div><div class="small">${rs(a.this_week_per_kg)} vs normal ${rs(a.normal_per_kg)}/kg</div>
      <div class="z">z = ${a.z_score} · vs last year ${pct(a.vs_last_year_pct)}</div>
      <div class="zbar"><i style="width:${Math.min(100, Math.max(4, (a.z_score + 2) * 20))}%"></i></div></div>`;
  }).join("");

  // Volatility map
  if (maps.vol) { maps.vol.remove(); delete maps.vol; }
  maps.vol = L.map("volMap", { scrollWheelZoom: false });
  maps.vol._tiles = L.tileLayer(tileUrl(), { attribution: "© OpenStreetMap contributors", maxZoom: 12 }).addTo(maps.vol);
  const pts = [];
  const maxCv = Math.max(...D.volatility.map((d) => d.cv_pct));
  D.volatility.filter((d) => d.lat).forEach((d) => {
    const k = d.cv_pct / maxCv;
    L.circleMarker([d.lat, d.lon], { radius: 8 + 22 * k, color: "#fff", weight: 1.5, fillColor: k > .8 ? "#d9412b" : k > .6 ? "#f0a01c" : "#17804a", fillOpacity: .75 })
      .bindTooltip(`<b>${esc(d.district)}</b><br>Price swing (CV): ${d.cv_pct}%<br>${d.vegetables} vegetables tracked`).addTo(maps.vol);
    pts.push([d.lat, d.lon]);
  });
  if (pts.length) maps.vol.fitBounds(L.latLngBounds(pts).pad(0.25));

  const shortN = (c) => (veg(c) ? veg(c).short : c);
  chart("#chartMarkup", {
    grid: { left: 90, right: 40, top: 10, bottom: 30 },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, backgroundColor: css("--card"), borderColor: css("--line"), textStyle: { color: css("--ink") },
      formatter: (p) => { const g = D.rbz_gap[D.rbz_gap.length - 1 - p[0].dataIndex]; return `<b>${shortN(g.commodity)}</b><br>Mandi ${rs(g.mandi_per_kg)} → Rythu Bazar ${rs(g.rythu_bazar_per_kg)}<br>Markup ${pct(g.gap_pct)} (${g.weeks} weeks)`; } },
    xAxis: { type: "value", ...axisStyle(), axisLabel: { color: css("--muted"), formatter: "{value}%" } },
    yAxis: { type: "category", data: D.rbz_gap.map((g) => shortN(g.commodity)).reverse(), ...axisStyle() },
    series: [{ type: "bar", data: D.rbz_gap.map((g) => g.gap_pct).reverse(), barWidth: "60%", itemStyle: { color: css("--blue"), borderRadius: [0, 6, 6, 0] },
      label: { show: true, position: "right", formatter: (p) => Math.round(p.value) + "%", color: css("--ink2") } }],
  });
  chart("#chartGap", {
    grid: { left: 90, right: 46, top: 10, bottom: 30 },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, backgroundColor: css("--card"), borderColor: css("--line"), textStyle: { color: css("--ink") } },
    xAxis: { type: "value", ...axisStyle(), axisLabel: { color: css("--muted"), formatter: "{value}%" } },
    yAxis: { type: "category", data: D.market_gap.map((g) => shortN(g.commodity)).reverse(), ...axisStyle() },
    series: [
      { name: "Average gap", type: "bar", data: D.market_gap.map((g) => g.avg_gap_pct).reverse(), itemStyle: { color: css("--amber"), borderRadius: [0, 6, 6, 0] }, barWidth: "60%",
        label: { show: true, position: "right", formatter: (p) => Math.round(p.value) + "%", color: css("--ink2") } },
    ],
  });
  const segs = [...new Set(D.segments.map((s) => s.segment))];
  const palette = [css("--good"), css("--blue"), css("--amber"), css("--red")];
  const segOrder = segs.sort((a, b) => ["Cheapest", "Below", "Above", "Costliest"].findIndex((w) => a.startsWith(w)) - ["Cheapest", "Below", "Above", "Costliest"].findIndex((w) => b.startsWith(w)));
  chart("#chartSeg", {
    legend: { top: 0, textStyle: { color: css("--ink2"), fontSize: 11 }, itemWidth: 10 },
    grid: { left: 40, right: 16, top: 58, bottom: 40 },
    tooltip: { trigger: "item", backgroundColor: css("--card"), borderColor: css("--line"), textStyle: { color: css("--ink") },
      formatter: (p) => `<b>${esc(p.data[2])}</b><br>${esc(p.data[3])}<br>Price level ${p.data[0]}× state average<br>Instability ${p.data[1]}` },
    xAxis: { name: "Price level (1 = state average)", nameLocation: "middle", nameGap: 26, type: "value", scale: true, ...axisStyle() },
    yAxis: { type: "value", scale: true, ...axisStyle() },
    series: segOrder.map((s, i) => ({ name: s, type: "scatter", symbolSize: 13, itemStyle: { color: palette[i % 4], opacity: .85, borderColor: "#fff", borderWidth: 1 },
      data: D.segments.filter((x) => x.segment === s).map((x) => [x.price_level, x.instability, x.market, x.market_type]) })),
  });
  chart("#chartBasket", {
    grid: { left: 48, right: 16, top: 20, bottom: 30 },
    xAxis: { type: "category", data: D.basket.map((b) => b.week), ...axisStyle() },
    yAxis: { type: "value", scale: true, ...axisStyle(), axisLabel: { color: css("--muted"), formatter: "₹{value}" } },
    series: [{ name: "Basket cost", type: "line", data: D.basket.map((b) => b.basket_cost), smooth: true, symbol: "none", lineStyle: { width: 3, color: css("--amber") },
      areaStyle: { color: css("--amber"), opacity: .15 }, markPoint: { data: [{ type: "max", name: "Peak" }, { type: "min", name: "Low" }], symbolSize: 44, label: { formatter: (p) => "₹" + Math.round(p.value), fontSize: 10 } } }],
  });
  const lab = D.correlation.labels, M = D.correlation.matrix, cells = [];
  M.forEach((row, i) => row.forEach((val, j) => cells.push([j, i, val])));
  chart("#chartCorr", {
    grid: { left: 80, right: 20, top: 10, bottom: 70 },
    tooltip: { trigger: "item", backgroundColor: css("--card"), borderColor: css("--line"), textStyle: { color: css("--ink") }, formatter: (p) => `${lab[p.data[1]]} × ${lab[p.data[0]]}: ${p.data[2] ?? "–"}` },
    xAxis: { type: "category", data: lab, axisLabel: { rotate: 45, color: css("--muted") }, axisLine: { show: false }, axisTick: { show: false } },
    yAxis: { type: "category", data: lab, axisLabel: { color: css("--muted") }, axisLine: { show: false }, axisTick: { show: false } },
    visualMap: { min: -0.5, max: 1, show: false, inRange: { color: ["#6ea0ff", css("--bg2"), "#f0a01c", "#d9412b"] } },
    series: [{ type: "heatmap", data: cells, itemStyle: { borderColor: css("--card"), borderWidth: 2, borderRadius: 4 },
      label: { show: true, fontSize: 9, color: css("--ink"), formatter: (p) => (p.data[2] == null || p.data[0] === p.data[1] ? "" : p.data[2].toFixed(1)) } }],
  });
  renderBrief();
}

function renderBrief() {
  const p = [];
  const spikes = D.alerts.filter((a) => a.status === "SPIKE"), watch = D.alerts.filter((a) => a.status === "Watch");
  const falling = D.alerts.filter((a) => a.status === "Falling");
  const nm = (c) => veg(c).short;
  p.push(spikes.length ? `🚨 Price spike: ${spikes.map((a) => `${nm(a.commodity)} (${pct(a.change_pct)})`).join(", ")} is well above its 90-day normal. Check supply at the main mandis and consider adding Rythu Bazar stock.` : "✅ No vegetable is in spike territory this week.");
  if (watch.length) p.push(`👀 On watch: ${watch.map((a) => `${nm(a.commodity)} (${pct(a.change_pct)})`).join(", ")}. Rising, but not yet a spike.`);
  if (falling.length) p.push(`📉 Falling fast: ${falling.map((a) => nm(a.commodity)).join(", ")}. Farmers may be getting low prices. Watch for distress sales.`);
  const v = D.volatility.slice().sort((a, b) => b.cv_pct - a.cv_pct)[0];
  if (v) p.push(`🌪️ Most unstable district: ${v.district} (price swing ${v.cv_pct}%). Farmers there face the most uncertain income.`);
  const g = D.market_gap[0];
  if (g) p.push(`⚖️ ${nm(g.commodity)}: on the same day the costliest mandi paid on average ${Math.round(g.avg_gap_pct)}% more than the cheapest. Sharing daily prices with farmers by SMS could close this gap.`);
  const b = D.basket, last = b[b.length - 1], ago = b[Math.max(0, b.length - 5)];
  if (last && ago) p.push(`🧺 A family's weekly vegetable basket costs ${rs(last.basket_cost)} at mandi prices, ${pct(100 * (last.basket_cost - ago.basket_cost) / ago.basket_cost)} vs four weeks ago.`);
  $("#brief").innerHTML = p.map((x) => `<p>${esc(x)}</p>`).join("");
  $("#copyBrief").onclick = () => {
    const txt = `FarmToPlate weekly brief (data to ${D.meta.last_date})\n\n` + p.join("\n\n");
    navigator.clipboard.writeText(txt).then(() => toast("Brief copied"), () => toast("Copy not allowed here"));
  };
}

// ------------------------------------------------------------------ DATA LAB
let DB = null, lastResult = null;
async function renderLab() {
  $("#pipeline").innerHTML = [
    ["01 · EXTRACT", "data.gov.in API", "Resumable Python download of Agmarknet daily prices"],
    ["02 · CLEAN", "pandas", `${D.quality.length} logged rules: aliases, duplicates, MAD outliers`],
    ["03 · LOAD", "SQLite", "Fact + dimension tables and 9 SQL views"],
    ["04 · ANALYSE", "Python stats & ML", "Kruskal-Wallis, Holt-Winters, z-scores, K-means"],
    ["05 · PUBLISH", "Daily job + GitHub Actions", "Downloads new prices every morning and republishes this site"],
  ].map(([n, b, p]) => `<div class="step"><span class="n">${n}</span><b>${b}</b><p>${p}</p></div>`).join("");
  $("#quality").innerHTML = table(Object.keys(D.quality[0] || {}), D.quality.map((r) => Object.values(r)));
  $("#examples").innerHTML = D.sql_examples.map((e, i) => `<button class="chip" data-i="${i}" title="${esc(e.title)}">${esc(e.title.split(".")[0])}: ${esc(e.title.replace(/^Q\d+\.\s*/, "").replace(/\s*\([^()]*\)$/, "").slice(0, 46))}</button>`).join("");
  $$("#examples .chip").forEach((c) => c.onclick = () => { $("#sql").value = D.sql_examples[c.dataset.i].sql; runSql(); });
  $("#sql").onkeydown = (e) => { if ((e.metaKey || e.ctrlKey) && e.key === "Enter") { e.preventDefault(); runSql(); } };
  $("#sqlRun").onclick = runSql;
  $("#sqlCsv").onclick = downloadCsv;
  if (DB) { drawSchema(); return; }
  try {
    const SQL = await initSqlJs({ locateFile: (f) => `https://cdnjs.cloudflare.com/ajax/libs/sql.js/1.8.0/${f}` });
    const buf = await (await fetch("data/farmtoplate.db")).arrayBuffer();
    DB = new SQL.Database(new Uint8Array(buf));
    drawSchema();
    $("#sqlRun").disabled = false;
    runSql();
  } catch (e) {
    $("#schema").innerHTML = `<div class="err">Could not load the database: ${esc(e.message)}</div>`;
  }
}
function drawSchema() {
  const objs = DB.exec("SELECT name, type FROM sqlite_master WHERE type IN ('table','view') ORDER BY type, name")[0].values;
  $("#schema").innerHTML = `<h3>Schema</h3><p class="muted small">Click a name to insert it.</p>` + objs.map(([n, ty]) => {
    const cols = DB.exec(`PRAGMA table_info("${n}")`)[0]?.values || [];
    return `<details ${n === "prices" ? "open" : ""}><summary><span data-ins="${esc(n)}">${esc(n)}</span><span class="k">${ty}</span></summary>
      ${cols.map((c) => `<code data-ins="${esc(c[1])}">${esc(c[1])} <span class="muted">${esc(c[2] || "")}</span></code>`).join("")}</details>`;
  }).join("");
  $$("#schema [data-ins]").forEach((el) => el.onclick = (e) => {
    e.preventDefault();
    const ta = $("#sql"), s = ta.selectionStart, ins = el.dataset.ins;
    ta.value = ta.value.slice(0, s) + ins + ta.value.slice(ta.selectionEnd); ta.focus(); ta.selectionStart = ta.selectionEnd = s + ins.length;
  });
}
function table(cols, rows) {
  return `<table><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((x) => `<td class="${typeof x === "number" ? "num" : ""}">${x == null ? '<span class="muted">null</span>' : esc(typeof x === "number" ? Math.round(x * 100) / 100 : x)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}
function runSql() {
  if (!DB) return;
  const sql = $("#sql").value.trim(); if (!sql) return;
  const t0 = performance.now();
  try {
    const res = DB.exec(sql);
    const ms = Math.round(performance.now() - t0);
    if (!res.length) { $("#sqlOut").innerHTML = `<div class="muted small" style="padding:12px">Query ran. No rows returned.</div>`; $("#sqlStatus").textContent = `Done in ${ms} ms`; lastResult = null; $("#sqlCsv").disabled = true; return; }
    const r = res[res.length - 1];
    lastResult = r;
    $("#sqlOut").innerHTML = table(r.columns, r.values.slice(0, 500));
    $("#sqlStatus").textContent = `${r.values.length.toLocaleString("en-IN")} rows in ${ms} ms${r.values.length > 500 ? " (showing first 500)" : ""}`;
    $("#sqlCsv").disabled = false;
  } catch (e) {
    $("#sqlOut").innerHTML = `<div class="err">${esc(e.message)}</div>`;
    $("#sqlStatus").textContent = "Error"; lastResult = null; $("#sqlCsv").disabled = true;
  }
}
function downloadCsv() {
  if (!lastResult) return;
  const q = (x) => (x == null ? "" : /[",\n]/.test(String(x)) ? `"${String(x).replace(/"/g, '""')}"` : String(x));
  const csv = [lastResult.columns, ...lastResult.values].map((r) => r.map(q).join(",")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  a.download = "farmtoplate_query.csv"; a.click(); URL.revokeObjectURL(a.href);
}

boot();
