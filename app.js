// Edmonton growth atlas web map. Data: data/*.geojson, built by scripts/export_web.py.
// Short property keys (see HEX_PROPS / VLW_PROPS in export_web.py):
//   hexes and hoods (neighbourhoods): n name, a area_ha, v value/ha 2026, t tax/ha 2026 at full rates,
//          c real % change 2012-2026, x likely-exempt share 2023, h homes 2016-2026, u<year> homes that year
//   hoods also: V value 2026, T tax at full rates 2026, k property accounts 2026 (totals),
//          r City local and collector street m, l alley m, A arterial m,
//          q tax per metre of street and alley 2026, Q the same with arterials counted
//   vlw_stops (points): n stop, k homes (residential properties) 2026, a area_ha, d homes/ha, v value/ha, h homes 2016-26, h3 homes 2024-26,
//          dp homes on approved DPs 2023-26, old share built 1960-79, open share within 800 m of an open line

// Build stamp from the script's own URL (app.js?v=...), added to data URLs so a rebuild is never mixed
// with copies the browser cached from the last one.
const VERSION = new URL(document.currentScript.src).searchParams.get("v") || "dev";

const BASEMAP = "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json";
const LINE_COLOURS = { Capital: "#0081BC", Metro: "#FF0000", "Valley Line SE": "#008000", "Valley Line West": "#008000" };

// Colour scales. Sequential = one hue, light to dark; diverging = two hues around a grey middle.
const PURPLES6 = ["#dadaeb", "#bcbddc", "#9e9ac8", "#807dba", "#6a51a3", "#4a1486"];
const LOW_GREY = "#5e6166";
// Areas with no assessed property (or, for the road measure, little City road): a plain dark that sits
// just above the basemap, so gaps read as deliberate.
const EMPTY = "#2a2c30";
const hasValue = [">", ["coalesce", ["get", "v"], 0], 0];

const VIEWS = {
  value: {
    title: "Assessed value per hectare, 2026",
    note: (u) => `Assessment as of July 1, 2025. Per hectare of the whole ${u}, roads and parks included.`,
    filter: null,
    colour: ["case", hasValue, ["step", ["get", "v"], LOW_GREY, 1e6, PURPLES6[0], 3e6, PURPLES6[1], 5e6, PURPLES6[2],
      7e6, PURPLES6[3], 10e6, PURPLES6[4], 20e6, PURPLES6[5]], EMPTY],
    legend: [[EMPTY, "No assessed property (parks, river valley, roads)"], [LOW_GREY, "under $1M"], [PURPLES6[0], "$1–3M"], [PURPLES6[1], "$3–5M"], [PURPLES6[2], "$5–7M"],
      [PURPLES6[3], "$7–10M"], [PURPLES6[4], "$10–20M"], [PURPLES6[5], "$20M and up"]],
  },
  homes: {
    title: "New homes permitted",
    note: (u) => `Homes approved on building permits in each ${u} that year. Some may not be built yet.`
      + (u === "neighbourhood" ? " Big neighbourhoods collect more homes simply by being big." : ""),
    legend: (u) => homesBreaks(u).legend,
  },
  vlw: {
    title: "Valley Line West before it opens",
    note: () => "Each circle is one future stop, sized by the homes in its area: the land closer to that stop than "
      + "to any other, within 800 m. Construction is due to finish in 2028, then testing.",
    legend: [],
  },
};

// The Value view's second measure, drawn by neighbourhood only: hexagons cut streets at arbitrary
// points, so a hexagon's ratio would be noise. Breaks from the 2026 spread (median about $470/m).
const ROAD = {
  title: "Municipal tax per metre of local street, 2026",
  note: () => "Tax at full municipal rates divided by the length of City-maintained local and collector streets "
    + "and alleys in each neighbourhood. Arterials, which carry traffic for the whole city, are left out, so "
    + "areas whose shops face arterials score high; the pop-up also gives the figure with arterials counted. "
    + "Length ignores road width, age and condition. This compares areas; it doesn't measure what their "
    + "streets cost.",
  filter: null,
  colour: ["case", ["has", "q"], ["step", ["get", "q"], PURPLES6[0], 200, PURPLES6[1], 350, PURPLES6[2], 500,
    PURPLES6[3], 800, PURPLES6[4], 1500, PURPLES6[5]], EMPTY],
  legend: [[EMPTY, "Henday corridor, river valley, or little local street (parks, private roads)"],
    [PURPLES6[0], "under $200"], [PURPLES6[1], "$200–350"], [PURPLES6[2], "$350–500"], [PURPLES6[3], "$500–800"],
    [PURPLES6[4], "$800–1,500"], [PURPLES6[5], "$1,500 and up"]],
};

// Valley Line West circles: area in proportion to homes, so radius grows with the square root.
// DOT_K = pixels per sqrt(home), the same at every zoom so the legend's reference circles always match;
// the largest stop (about 7,900 homes) is about 22 px.
const DOT_K = 0.25;
const dotRadius = ["*", DOT_K, ["sqrt", ["get", "k"]]];
let vlwStops = []; // features of vlw_stops.geojson, for the ranked list

// Homes permitted in one year. Neighbourhoods are about 20 times the size of a hexagon, so they get higher breaks.
function homesBreaks(u) {
  const b = u === "neighbourhood" ? [10, 50, 100, 300] : [5, 20, 50, 200];
  const c = [PURPLES6[0], PURPLES6[1], PURPLES6[3], PURPLES6[4], PURPLES6[5]];
  return {
    colour: (year) => ["step", ["coalesce", ["get", `u${year}`], 0], c[0], b[0], c[1], b[1], c[2], b[2], c[3], b[3], c[4]],
    legend: [[c[0], `1–${b[0] - 1}`], [c[1], `${b[0]}–${b[1] - 1}`], [c[2], `${b[1]}–${b[2] - 1}`],
      [c[3], `${b[2]}–${b[3] - 1}`], [c[4], `${b[3]} and up`]],
  };
}

// Which areas the map is drawn by: H3 hexagons or the City's neighbourhood polygons.
const UNITS = {
  hex: { word: "hexagon", fill: "hex-fill", extra: ["hex-hover"] },
  hood: { word: "neighbourhood", fill: "hood-fill", extra: ["hood-line", "hood-hover"] },
};

const money = (v) => v == null ? "–" : v >= 1e9 ? `$${(v / 1e9).toFixed(2)}B`
  : v >= 1e6 ? `$${(v / 1e6).toFixed(1)}M` : v >= 1e3 ? `$${Math.round(v / 1e3)}k` : `$${Math.round(v)}`;
const perHa = (v, a) => v == null || !a ? "–" : (v / a).toFixed(1);
const num = (v) => v == null ? "0" : Math.round(v).toLocaleString("en-CA");
const pct = (v) => v == null ? "–" : `${Math.round(v * 100)}%`;
const signed = (v) => v == null ? "not measured" : `${v > 0 ? "+" : ""}${Math.round(v)}%`;
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]));

let view = "value";
let measure = "value"; // Value view only: "value" (per hectare) or "road" (tax per metre of road)
let unit = "hex"; // what is drawn now
let chosenUnit = "hex"; // what the reader picked; the road measure forces neighbourhoods without changing it
let year = 2024;
let timer = null;

const map = new maplibregl.Map({
  container: "map",
  style: BASEMAP,
  center: [-113.51, 53.535],
  zoom: 10.2,
  minZoom: 8,
  maxZoom: 16,
  attributionControl: { compact: true },
});
// On phones the panel sits over the bottom of the map, so keep the city above it.
// (On wide screens the panel is a sidebar beside the map, so no padding is needed.)
const narrow = window.innerWidth <= 640;
if (narrow) map.setPadding({ left: 0, top: 0, right: 0, bottom: window.innerHeight * 0.45 });
if (narrow) map.setZoom(9.2);
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");

map.on("load", async () => {
  // Put data under the basemap's place labels so names stay readable.
  const firstLabel = map.getStyle().layers.find((l) => l.type === "symbol")?.id;
  const src = (id) => map.addSource(id, { type: "geojson", data: `data/${id}.geojson?v=${VERSION}`, generateId: true });
  ["hexes", "hoods", "lines", "stations", "rings", "boundary", "vlw_stops"].forEach(src);

  map.addLayer({ id: "hex-fill", type: "fill", source: "hexes", paint: { "fill-opacity": 0.88 } }, firstLabel);
  map.addLayer({
    id: "hex-hover", type: "line", source: "hexes",
    paint: { "line-color": "#ffffff", "line-width": 2,
      "line-opacity": ["case", ["boolean", ["feature-state", "hover"], false], 1, 0] },
  }, firstLabel);

  map.addLayer({ id: "hood-fill", type: "fill", source: "hoods", layout: { visibility: "none" },
    paint: { "fill-opacity": 0.88 } }, firstLabel);
  map.addLayer({ id: "hood-line", type: "line", source: "hoods", layout: { visibility: "none" },
    paint: { "line-color": "#1b1d20", "line-width": 0.7 } }, firstLabel);
  map.addLayer({
    id: "hood-hover", type: "line", source: "hoods", layout: { visibility: "none" },
    paint: { "line-color": "#ffffff", "line-width": 2,
      "line-opacity": ["case", ["boolean", ["feature-state", "hover"], false], 1, 0] },
  }, firstLabel);

  map.addLayer({ id: "boundary", type: "line", source: "boundary",
    paint: { "line-color": "#9a9ea4", "line-width": 1 } });
  map.addLayer({ id: "rings", type: "line", source: "rings",
    paint: { "line-color": "#d0d0d0", "line-width": 0.8, "line-opacity": 0.6, "line-dasharray": [3, 3] } });

  // Metro is drawn wide and Capital thin on top, so the shared track shows blue edged in red.
  const lineColour = ["match", ["get", "line"], ...Object.entries(LINE_COLOURS).flat(), "#cccccc"];
  map.addLayer({
    id: "lines-open", type: "line", source: "lines", filter: ["==", ["get", "status"], "open"],
    layout: { "line-cap": "round", "line-join": "round",
      "line-sort-key": ["match", ["get", "line"], "Capital", 3, "Valley Line SE", 2, 1] },
    paint: { "line-color": lineColour, "line-width": ["interpolate", ["linear"], ["zoom"], 10, ["match", ["get", "line"], "Metro", 5, 2.5],
      14, ["match", ["get", "line"], "Metro", 9, 4]] },
  });
  map.addLayer({
    id: "lines-building", type: "line", source: "lines", filter: ["!=", ["get", "status"], "open"],
    layout: { "line-join": "round" },
    paint: { "line-color": lineColour, "line-width": 3, "line-dasharray": [2, 1.5] },
  });
  map.addLayer({
    id: "stations", type: "circle", source: "stations",
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 2.5, 13, 6],
      "circle-color": "#ffffff",
      "circle-opacity": ["case", ["==", ["get", "status"], "open"], 1, 0],
      "circle-stroke-width": 1.5,
      "circle-stroke-color": ["case", ["==", ["get", "status"], "open"], "#1a1a1a",
        ["match", ["get", "line"], ...Object.entries(LINE_COLOURS).flat(), "#cccccc"]],
    },
  });

  // Valley Line West stops, above the lines: circles sized by homes, and their names.
  // Reuse a basemap font (the glyph server only has those); skip the italic one used for water names.
  const font = map.getStyle().layers.map((l) => l.layout?.["text-font"])
    .find((f) => Array.isArray(f) && f.every((n) => typeof n === "string" && !n.includes("Italic")));
  map.addLayer({
    // Smaller stops draw on top, so a big circle never hides a small one from a click.
    id: "vlw-dots", type: "circle", source: "vlw_stops",
    layout: { visibility: "none", "circle-sort-key": ["-", ["get", "k"]] },
    paint: { "circle-radius": dotRadius, "circle-color": PURPLES6[4], "circle-opacity": 0.85,
      "circle-stroke-color": "#ffffff",
      "circle-stroke-width": ["case", ["boolean", ["feature-state", "hover"], false], 2.5, 1] },
  });
  map.addLayer({
    id: "vlw-labels", type: "symbol", source: "vlw_stops",
    layout: { visibility: "none", "text-field": ["get", "n"], ...(font ? { "text-font": font } : {}), "text-size": 11,
      "text-variable-anchor": ["left", "right", "top", "bottom"], "text-radial-offset": 1.4, "text-justify": "auto" },
    paint: { "text-color": "#ffffff", "text-halo-color": "#1a1a1a", "text-halo-width": 1.5 },
  });

  setView(view);
  document.getElementById("loading")?.remove();
  hoverOn("hex-fill", "hexes");
  hoverOn("hood-fill", "hoods");
  hoverOn("vlw-dots", "vlw_stops");

  map.on("click", (e) => {
    const hit = map.queryRenderedFeatures(e.point, { layers: ["vlw-dots", "stations", "hex-fill", "hood-fill"] })[0];
    if (!hit) return;
    const html = hit.layer.id === "stations" ? stationPopup(hit.properties)
      : hit.layer.id === "vlw-dots" ? vlwPopup(hit.properties) : areaPopup(hit.properties);
    openPopup(e.lngLat, html);
  });
  ["stations", "hex-fill", "hood-fill", "vlw-dots"].forEach((id) => {
    map.on("mouseenter", id, () => { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", id, () => { map.getCanvas().style.cursor = ""; });
  });

  try {
    const meta = await (await fetch(`data/meta.json?v=${VERSION}`)).json();
    document.getElementById("built").textContent = `Data snapshot: ${meta.snapshot}. Built ${meta.built}.`;
  } catch (_) { /* meta is optional */ }
  vlwStops = (await (await fetch(`data/vlw_stops.geojson?v=${VERSION}`)).json()).features;
  renderVlwList();
});

function hoverOn(layer, source) {
  let id = null;
  const clear = () => { if (id !== null) map.setFeatureState({ source, id }, { hover: false }); id = null; };
  map.on("mousemove", layer, (e) => {
    clear();
    id = e.features[0].id;
    map.setFeatureState({ source, id }, { hover: true });
  });
  map.on("mouseleave", layer, clear);
}

const roadOn = () => view === "value" && measure === "road";
const current = () => (roadOn() ? ROAD : VIEWS[view]);

function setView(name) {
  view = name;
  unit = roadOn() ? "hood" : chosenUnit;
  renderPanel(name);
  if (name !== "homes") stop();
  if (!map.getLayer("hex-fill")) return; // panel only until the map has loaded
  const v = current();
  const isVlw = name === "vlw";
  const show = (id, on) => map.setLayoutProperty(id, "visibility", on ? "visible" : "none");
  for (const [key, u] of Object.entries(UNITS)) [u.fill, ...u.extra].forEach((id) => show(id, !isVlw && key === unit));
  show("vlw-dots", isVlw);
  show("vlw-labels", isVlw);
  if (isVlw) return;

  const fill = UNITS[unit].fill;
  if (name === "homes") {
    map.setFilter(fill, [">", ["coalesce", ["get", `u${year}`], 0], 0]);
    map.setPaintProperty(fill, "fill-color", homesBreaks(UNITS[unit].word).colour(year));
  } else {
    map.setFilter(fill, v.filter);
    map.setPaintProperty(fill, "fill-color", v.colour);
  }
}

function setUnit(u) {
  chosenUnit = u;
  setView(view);
}

function setMeasure(m) {
  measure = m;
  setView("value");
}

function renderPanel(name) {
  const v = current();
  const isVlw = name === "vlw";
  const word = UNITS[unit].word;
  const legend = typeof v.legend === "function" ? v.legend(word) : v.legend;
  document.getElementById("units").hidden = isVlw || roadOn();
  document.getElementById("measure").hidden = name !== "value";
  document.querySelectorAll("#views button").forEach((b) => b.classList.toggle("on", b.dataset.view === name));
  document.getElementById("view-title").textContent = name === "homes" ? `${v.title}, ${year}` : v.title;
  document.getElementById("view-note").textContent = v.note(word);
  document.getElementById("year-box").hidden = name !== "homes";
  document.getElementById("vlw-box").hidden = !isVlw;
  document.getElementById("legend").innerHTML =
    (name === "homes" ? `<div class="lg-head">Homes in the ${word} that year</div>` : "")
    + (isVlw ? vlwLegend() : "")
    + legend.map(([c, label]) => `<div class="lg-row"><span class="sw" style="background:${c}"></span>${label}</div>`).join("");
}

function setYear(y) {
  year = y;
  document.getElementById("year").value = y;
  document.getElementById("year-out").textContent = y;
  if (view === "homes") setView("homes");
}

function stop() {
  if (timer) clearInterval(timer);
  timer = null;
  document.getElementById("play").textContent = "▶";
  document.getElementById("play").setAttribute("aria-label", "Play years");
}

function areaPopup(p) {
  if (unit === "hood") return hoodPopup(p);
  if (!(p.v > 0) && !p.h && view !== "homes") {
    return popup(p.n || "Hexagon", [["Assessed property (2026)", "none"]],
      `Hexagon of ${num(p.a)} ha: parks, river valley, roads or land counted in a neighbouring hexagon.`);
  }
  const rows = [
    ["Assessed value per ha (2026)", money(p.v)],
    ["Municipal tax per ha at full rates (2026)", money(p.t)],
    ["Change since 2012, after inflation", signed(p.c)],
    ["Homes permitted 2016–2026", num(p.h)],
  ];
  if (view === "homes") rows.push([`Homes permitted in ${year}`, num(p[`u${year}`])]);
  if (p.x) rows.push(["Value likely tax-exempt (2023)", pct(p.x)]);
  const word = UNITS[unit].word;
  const title = p.n || word[0].toUpperCase() + word.slice(1);
  return popup(title, rows, `${word[0].toUpperCase() + word.slice(1)} of ${num(p.a)} ha. These figures describe the area and don't show what caused them.`);
}

// Neighbourhoods get two columns: per hectare (comparable between areas) and the whole neighbourhood.
function hoodPopup(p) {
  const rows = [
    ["Assessed value (2026)", money(p.v), money(p.V)],
    ["Municipal tax at full rates (2026)", money(p.t), money(p.T)],
    ["Homes permitted 2016–2026", perHa(p.h, p.a), num(p.h)],
  ];
  if (view === "homes") rows.push([`Homes permitted in ${year}`, perHa(p[`u${year}`], p.a), num(p[`u${year}`])]);
  rows.push(["Properties assessed (2026)", perHa(p.k, p.a), num(p.k)]);
  const km = (m) => (m ? `${(m / 1000).toFixed(1)} km` : "–");
  rows.push(["Local streets and alleys (City)", "", km((p.r || 0) + (p.l || 0))]);
  rows.push(["Arterial roads (City)", "", km(p.A)]);
  rows.push(["Tax at full rates per metre of local street (2026)", p.q == null ? "–" : `$${num(p.q)}`]);
  rows.push(["… per metre with arterials counted", p.Q == null ? "–" : `$${num(p.Q)}`]);
  rows.push(["Change since 2012, after inflation", signed(p.c)]);
  if (p.x) rows.push(["Value likely tax-exempt (2023)", pct(p.x)]);
  return popup(p.n || "Neighbourhood", rows,
    `${num(p.a)} ha. A condo unit counts as one property, and so does a whole rental building. `
    + "These figures describe the area and don't show what caused them.", ["", "Per ha", "Total"]);
}

// Reference circles at the map's scale.
function vlwLegend() {
  const item = (k) => {
    const d = 2 * DOT_K * Math.sqrt(k);
    return `<span class="item"><span class="dot" style="width:${d}px;height:${d}px"></span>${num(k)}</span>`;
  };
  return `<div class="lg-head">Homes in each stop's area (2026)</div><div class="dot-row">${[1000, 3000, 7500].map(item).join("")}</div>`;
}

// One pop-up at a time: clicks in the sidebar don't close the map's pop-ups, so replace the last one.
let openPopupRef = null;
function openPopup(lngLat, html) {
  openPopupRef?.remove();
  openPopupRef = new maplibregl.Popup({ maxWidth: "340px" }).setLngLat(lngLat).setHTML(html).addTo(map);
}

// Ranked list of the stops; a click flies to the stop and opens its pop-up.
function renderVlwList() {
  const rows = [...vlwStops].sort((a, b) => (b.properties.k || 0) - (a.properties.k || 0));
  const max = rows[0]?.properties.k || 1;
  const list = document.getElementById("vlw-list");
  list.innerHTML = rows.map((f, i) => `<li data-i="${i}" title="${esc(f.properties.n)}"><span class="nm">${esc(f.properties.n)}</span>`
    + `<span class="bar" style="width:${Math.max(2, 100 * (f.properties.k || 0) / max)}%"></span>`
    + `<span class="ct">${num(f.properties.k)}</span></li>`).join("");
  list.querySelectorAll("li").forEach((li) => li.addEventListener("click", () => {
    const f = rows[+li.dataset.i];
    map.flyTo({ center: f.geometry.coordinates, zoom: 13 });
    openPopup(f.geometry.coordinates, vlwPopup(f.properties));
  }));
}

function vlwPopup(p) {
  const rows = [
    ["Homes (2026)", num(p.k)],
    ["Homes per hectare (2026)", p.d?.toFixed(1)],
    ["Assessed value per ha (2026)", money(p.v)],
    ["Homes permitted 2016–2026", num(p.h)],
    ["Homes permitted 2024–2026", num(p.h3)],
    ["Homes on approved development permits 2023–2026", num(p.dp)],
    ["Homes built 1960–1979", pct(p.old)],
  ];
  const served = p.open >= 0.5 ? " Mostly within 800 m of an existing line already." : "";
  return popup(`${p.n} stop`, rows, `Area ${p.a} ha.${served} Recorded before the line opens, as a starting point to compare against later.`);
}

function stationPopup(p) {
  const status = { open: "Open", under_construction: "Under construction", built_not_open: "Built, not yet open" }[p.status] || p.status;
  const line = p.line === "Valley Line SE" ? "Valley Line Southeast" : `${p.line}${p.line.startsWith("Valley") ? "" : " Line"}`;
  return popup(p.n, [["Line", line], ["Status", status]], "");
}

// rows: [label, value] or, with a head, [label, value, value]; a two-item row in a
// three-column table spans both value columns.
function popup(title, rows, foot, head) {
  const cols = head ? head.length : 2;
  const th = head ? `<tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr>` : "";
  const tr = ([k, ...vals]) => `<tr><td>${esc(k)}</td>${vals.map((v, i) => {
    const span = vals.length === 1 && cols === 3 ? ' colspan="2"' : "";
    const cls = i === vals.length - 1 ? "num total" : "num";
    return `<td class="${cls}"${span}>${esc(v)}</td>`;
  }).join("")}</tr>`;
  return `<div class="pop"><h3>${esc(title)}</h3><table>${th}${rows.map(tr).join("")}</table>`
    + `${foot ? `<div class="foot">${esc(foot)}</div>` : ""}</div>`;
}

// Controls
renderPanel(view);
document.querySelectorAll("#views button").forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));
document.querySelectorAll('input[name="unit"]').forEach((r) => r.addEventListener("change", () => setUnit(r.value)));
document.querySelectorAll('input[name="measure"]').forEach((r) => r.addEventListener("change", () => setMeasure(r.value)));
document.getElementById("year").addEventListener("input", (e) => { stop(); setYear(+e.target.value); });
document.getElementById("play").addEventListener("click", () => {
  if (timer) return stop();
  if (view !== "homes") setView("homes");
  const btn = document.getElementById("play");
  btn.textContent = "❚❚";
  btn.setAttribute("aria-label", "Pause");
  if (year >= 2026) setYear(2009);
  timer = setInterval(() => (year >= 2026 ? stop() : setYear(year + 1)), 900);
});
document.getElementById("toggle").addEventListener("click", (e) => {
  const panel = document.getElementById("panel");
  const closed = panel.classList.toggle("closed");
  e.target.textContent = closed ? "Show panel" : "Hide panel";
  e.target.setAttribute("aria-expanded", String(!closed));
});
