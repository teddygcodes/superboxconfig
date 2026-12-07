"use strict";
// Launcher (front page). One card per configurator; add a configurator by adding an
// entry here. `flask` is the URL under webapp/app.py, `pages` the static GitHub Pages file.
// The page tells us which mode it is in via <body data-mode="flask|pages">.

const CONFIGURATORS = [
  {
    id: "superbox",
    use: "Power panelboards · 600–1200 A",
    title: "SuperBox",
    subtitle: "ReliaGear neXT SuperBox",
    desc: "Factory-built power panelboards up to 1200 A. Choose the box, main and feeder " +
          "breakers; it checks X-space and XT1 grouping and draws the panel.",
    features: [
      "Picks the SuperBox from the exact ampacity",
      "Packs both sides, groups XT1s on rails",
      "Flags factory-assembly cases",
    ],
    specs: [["Mains", "MLO · MCB · MCB-GF"], ["Enclosure", "NEMA 1 · 3R"], ["BuyLog", "11-69–11-106"]],
    cta: "Open SuperBox",
    art: "superbox",
    flask: "/superbox",
    pages: "superbox.html",
  },
  {
    id: "merch",
    use: "Lighting panelboards · 100–600 A",
    title: "Merchandised",
    subtitle: "ReliaGear merchandised · AQU / AEU / ASU",
    desc: "Build an unassembled lighting panel: interior, box and front, main and sub-feed " +
          "kits, lug kits and branch breakers, with ground bars counted for you.",
    features: [
      "Resolves interior, box and front part numbers",
      "Main / sub-feed breaker kits and lug kits",
      "Circuit-numbered panel drawing with phases",
    ],
    specs: [["Mains", "Main lugs · MCB"], ["Enclosure", "NEMA 1 · 3R"], ["BuyLog", "11-19–11-26"]],
    cta: "Open Merchandised",
    art: "merch",
    flask: "/merch",
    pages: "merch.html",
  },
];

// Small line drawings of each panel type (decorative).
const ART = {
  superbox: `
    <svg viewBox="36 4 128 112" preserveAspectRatio="xMidYMin slice" aria-hidden="true">
      <rect x="45" y="8" width="110" height="134" rx="5" fill="#fff" stroke="#b9c6e4" stroke-width="2"/>
      <rect x="54" y="17" width="92" height="116" rx="2" fill="#f4f7fc" stroke="#dbe3f3"/>
      <rect x="96" y="20" width="8" height="110" rx="1.5" fill="#d42a20"/>
      <rect x="58" y="22" width="35" height="22" rx="2" fill="#e0892f"/>
      <rect x="58" y="47" width="35" height="14" rx="2" fill="#2f9e7c"/>
      <rect x="64" y="64" width="29" height="14" rx="2" fill="#2f9e7c"/>
      <rect x="64" y="81" width="29" height="22" rx="2" fill="#5b8def"/>
      <rect x="70" y="106" width="23" height="6" rx="1.5" fill="#8e7cc3"/>
      <rect x="70" y="114" width="23" height="6" rx="1.5" fill="#8e7cc3"/>
      <rect x="107" y="22" width="29" height="14" rx="2" fill="#3f6fd1"/>
      <rect x="107" y="39" width="29" height="22" rx="2" fill="#5b8def"/>
      <rect x="107" y="64" width="23" height="6" rx="1.5" fill="#7a9b3f"/>
      <rect x="107" y="72" width="23" height="6" rx="1.5" fill="#7a9b3f"/>
      <rect x="107" y="80" width="23" height="6" rx="1.5" fill="#8e7cc3"/>
      <rect x="107" y="88" width="23" height="6" rx="1.5" fill="#8e7cc3"/>
      <rect x="107" y="96" width="23" height="6" rx="1.5" fill="#8e7cc3"/>
      <rect x="107" y="104" width="23" height="6" rx="1.5" fill="#8e7cc3"/>
    </svg>`,
  merch: `
    <svg viewBox="36 4 128 112" preserveAspectRatio="xMidYMin slice" aria-hidden="true">
      <rect x="45" y="8" width="110" height="134" rx="5" fill="#fff" stroke="#b9c6e4" stroke-width="2"/>
      <rect x="54" y="17" width="92" height="116" rx="2" fill="#f4f7fc" stroke="#dbe3f3"/>
      <rect x="80" y="22" width="40" height="14" rx="2" fill="#3f6fd1"/>
      <rect x="96" y="38" width="8" height="84" rx="1.5" fill="#d42a20"/>
      ${[0, 1, 2, 3, 4, 5, 6, 7, 8].map(i => {
        const y = 41 + i * 9;
        const l = i % 3 === 1 ? "#7a9b3f" : "#5b8def", r = i % 4 === 2 ? "#e0892f" : "#5b8def";
        return `<rect x="70" y="${y}" width="23" height="7" rx="1.5" fill="${l}"/>` +
               `<rect x="107" y="${y}" width="23" height="7" rx="1.5" fill="${r}"/>`;
      }).join("")}
    </svg>`,
};

const CHECK = `<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const esc = (s) => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

(function renderLauncher() {
  const mode = document.body.dataset.mode === "pages" ? "pages" : "flask";
  const grid = document.getElementById("launcherGrid");
  for (const c of CONFIGURATORS) {
    const a = document.createElement("a");
    a.className = "launch-card";
    a.href = c[mode];
    a.dataset.id = c.id;
    a.innerHTML = `
      <div class="lc-head">
        <div class="lc-art">${ART[c.art] || ""}</div>
        <div class="lc-title">
          <div class="lc-use">${esc(c.use)}</div>
          <h2>${esc(c.title)}</h2>
          <div class="lc-sub">${esc(c.subtitle)}</div>
        </div>
      </div>
      <div class="lc-body">
        <p class="lc-desc">${esc(c.desc)}</p>
        <ul class="lc-features">${c.features.map(f => `<li>${CHECK}<span>${esc(f)}</span></li>`).join("")}</ul>
        <dl class="lc-specs">${c.specs.map(([k, v]) => `<div${k === "BuyLog" ? ' class="ref"' : ""}><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>
        <span class="lc-go">${esc(c.cta)}<span class="arrow" aria-hidden="true">→</span></span>
      </div>`;
    grid.appendChild(a);
  }
})();
