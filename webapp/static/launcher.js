"use strict";
// Launcher (front page). One card per configurator; add a configurator by adding an
// entry here. `flask` is the URL under webapp/app.py, `pages` the static GitHub Pages file.
// The page tells us which mode it is in via <body data-mode="flask|pages">.

const CONFIGURATORS = [
  {
    id: "superbox",
    title: "SuperBox",
    subtitle: "ReliaGear neXT SuperBox power panelboards",
    desc: "Factory-built power panelboards up to 1200 A: pick the SuperBox, main and branch " +
          "feeder breakers, and accessories; checks X-space and XT1 grouping and draws the panel.",
    tags: ["BuyLog 11-69..11-106 (10/2026)", "MLO / MCB", "Tmax XT feeders"],
    flask: "/superbox",
    pages: "superbox.html",
  },
  {
    id: "merch",
    title: "Merchandised",
    subtitle: "ReliaGear merchandised lighting panelboards, unassembled",
    desc: "Build an unassembled lighting panel from interior, box, front, breaker kits, main / " +
          "sub-feed breaker, lug kits and branch breakers, 100–600 A, AQU / AEU / ASU.",
    tags: ["BuyLog 11-19..11-26", "AQU / AEU / ASU", "100–600 A"],
    flask: "/merch",
    pages: "merch.html",
  },
];

(function renderLauncher() {
  const mode = document.body.dataset.mode === "pages" ? "pages" : "flask";
  const grid = document.getElementById("launcherGrid");
  for (const c of CONFIGURATORS) {
    const a = document.createElement("a");
    a.className = "card launch-card";
    a.href = c[mode];
    a.dataset.id = c.id;
    const h = document.createElement("h2"); h.textContent = c.title;
    const sub = document.createElement("div"); sub.className = "lc-sub"; sub.textContent = c.subtitle;
    const desc = document.createElement("div"); desc.className = "lc-desc"; desc.textContent = c.desc;
    const meta = document.createElement("div"); meta.className = "lc-meta";
    c.tags.forEach(t => { const p = document.createElement("span"); p.className = "pill"; p.textContent = t; meta.appendChild(p); });
    const go = document.createElement("div"); go.className = "lc-go"; go.textContent = "Open configurator →";
    a.append(h, sub, desc, meta, go);
    grid.appendChild(a);
  }
})();
