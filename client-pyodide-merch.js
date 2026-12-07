"use strict";
// GitHub Pages build of the Merchandised configurator: load the real merch_bom engine
// with Pyodide and route the app's /api/merch/catalog and /api/merch/bom calls to it,
// so the same code as the Flask app runs fully client-side. webapp/static/merch/app.js
// is unchanged between the two modes.

(async () => {
  const PY_FILES = ["__init__.py", "catalog.py", "engine.py"];
  const DATA_FILES = ["interiors.json", "enclosures.json", "breaker_kits.json", "breakers.json",
                      "accessories.json", "branch.json"];
  const boot = document.getElementById("boot");
  const setMsg = (t) => { const m = boot && boot.querySelector(".msg"); if (m) m.textContent = t; };

  try {
    setMsg("Starting Python runtime…");
    const pyodide = await loadPyodide({ indexURL: "https://cdn.jsdelivr.net/pyodide/v0.26.2/full/" });

    setMsg("Loading the catalog…");
    // relative to the Pyodide cwd (mkdirTree would create them at the FS root instead)
    for (const dir of ["merch_bom", "data", "data/merch"]) pyodide.FS.mkdir(dir);
    const grab = async (url) => {
      const r = await fetch(url);
      if (!r.ok) throw new Error("could not load " + url + " (" + r.status + ")");
      return r.text();
    };
    for (const f of PY_FILES) pyodide.FS.writeFile("merch_bom/" + f, await grab("merch_bom/" + f));
    for (const f of DATA_FILES) pyodide.FS.writeFile("data/merch/" + f, await grab("data/merch/" + f));

    setMsg("Initializing the engine…");
    await pyodide.runPythonAsync([
      "import sys, json",
      "sys.path.insert(0, '.')",
      "from merch_bom import MerchCatalog, assemble_bom",
      "_mcat = MerchCatalog.load()",
      "def _merch_options():",
      "    return json.dumps(_mcat.export_options())",
      "def _merch_bom(spec_json):",
      "    try:",
      "        return json.dumps(assemble_bom(json.loads(spec_json or '{}'), _mcat))",
      "    except Exception as e:",  // same shape as the Flask 400 reply
      "        return json.dumps({'status': 'error', 'errors': ['bad spec: ' + str(e)], 'warnings': [],",
      "                           'lines': [], 'summary': {}})",
    ].join("\n"));

    const optionsFn = pyodide.globals.get("_merch_options");
    const bomFn = pyodide.globals.get("_merch_bom");

    const jsonResp = (s) => new Response(s, { status: 200, headers: { "Content-Type": "application/json" } });
    const origFetch = window.fetch.bind(window);
    window.fetch = async (url, opts) => {
      const u = typeof url === "string" ? url : (url && url.url);
      if (u === "/api/merch/catalog") return jsonResp(optionsFn());
      if (u === "/api/merch/bom") return jsonResp(bomFn(opts && opts.body));
      return origFetch(url, opts);
    };

    if (boot) boot.remove();
    const s = document.createElement("script");
    s.src = "webapp/static/merch/app.js";
    document.body.appendChild(s);
  } catch (err) {
    console.error(err);
    setMsg("Failed to load: " + (err && err.message ? err.message : err));
    const sub = boot && boot.querySelector(".sub");
    if (sub) sub.textContent = "Check your connection and refresh.";
  }
})();
