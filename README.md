# ReliaGear Panelboard Configurators (SuperBox + Merchandised)

Two configurators that turn a panel spec into a complete, **orderable bill of materials**
for ABB ReliaGear® panelboards, straight from the ABB BuyLog (Section 11, 10/2026 edition):

- **SuperBox:** ReliaGear neXT SuperBox power panelboards, up to 1200 A. It also tells you
  plainly when a configuration falls outside the merchandised range and must be
  factory-assembled.
- **Merchandised:** ReliaGear merchandised lighting panelboards, unassembled. It covers
  AQU / AEU / ASU interiors from 100 to 600 A.

Both handle the fiddly, error-prone parts an estimator would otherwise work out by hand
from the BuyLog. SuperBox handles X-space, XT1 grouping and two-sided packing.
Merchandised handles the choice of interior, box and front, breaker kits, lug kits and
ground-bar quantities.

**Repo:** https://github.com/teddygcodes/superboxconfig
**By:** HESCO Solutions

---

## Use it online (no install)

The tool runs entirely in your browser. The same Python engine runs client-side through
[Pyodide](https://pyodide.org), so there is nothing to install and no server to run:

### 👉 https://teddygcodes.github.io/superboxconfig/

The first load downloads the Python runtime, which takes a few seconds. After that the
tool responds instantly.

The front page is a launcher with one card per configurator:

| Configurator | Page | BuyLog pages |
|---|---|---|
| SuperBox | [superbox.html](https://teddygcodes.github.io/superboxconfig/superbox.html) | 11-69..11-106 |
| Merchandised | [merch.html](https://teddygcodes.github.io/superboxconfig/merch.html) | 11-19..11-26 (plus 11-13 for ground bars) |

To run it locally or change the code, see below.

---

## Quick start

Requires **Python 3.9+**.

```bash
git clone https://github.com/teddygcodes/superboxconfig.git
cd superboxconfig

python -m venv .venv
# Windows:        .venv\Scripts\activate
# macOS / Linux:  source .venv/bin/activate
pip install -r requirements.txt
```

### Run the web app (recommended)

```bash
python webapp/app.py
```

This serves the launcher at **http://127.0.0.1:5000** and opens your browser. SuperBox is
at `/superbox` and Merchandised is at `/merch`. Build a panel visually and the BOM,
validation and drawing update live.

To check the static (GitHub Pages) build locally, serve the repo root with
`python -m http.server 8000` and open http://localhost:8000/.

### Run SuperBox from the command line

```bash
# from a spec file (YAML or JSON)
python -m superbox_bom.cli --spec examples/spec_mlo_nema1.yaml
python -m superbox_bom.cli --spec examples/spec_mlo_nema1.yaml --json

# or from flags (branch = frame:poles:amps:kA:qty[:lug[:trip[:phase]]], repeatable;
# leave phase off on a 1P/2P breaker to split the qty evenly across phases)
python -m superbox_bom.cli --panel-amps 1200 --main-type MLO --enclosure NEMA1 \
    --branch "XT4:3:250:65:2:3/0-350:TMF" --branch "TEY:1:20:H:30"
```

The exit code is `0` for a clean BOM, `2` for a refused or ambiguous result, and `1` for a
usage error.

### Run the tests

```bash
python -m pytest
```

---

## SuperBox configurator

It has five tabs, modeled on the ABB empower Panelboards flow:

- **Panel:** ampacity, main type, enclosure, voltage and system, and the main breaker
  for MCB panels.
  - You size by **amperage first**. The frame then defaults automatically but stays
    editable.
  - The main type only offers boxes that actually exist (for example, MCB-GF only at
    1200 A).
  - The main breaker has its own aux, shunt, UVR, padlock and service-entrance-barrier
    accessories.
- **Feeders:** a branch table with dropdowns built from the catalog.
  - Only real combinations of frame, amps, rating, trip unit and lug can be selected.
  - The part number resolves as you choose, and each row offers the accessories that fit
    its frame.
  - **Phase "(any)":** a 1-pole or 2-pole TEY, FB or A2 breaker left on "(any)" is split
    evenly across the phases the catalog lists for it. For example, 30 × TEY 1P becomes
    10 on phase A, 10 on B and 10 on C. A2 is listed as AB and AC only.
- **Accessories:** panel-level plug-in modules.
  - SPD: 9X with an MCB disconnect, 6X without.
  - RGM40 meter: 4X.
  - RELT kit: 3X.
  - Blanks.
- **BOM:** the live bill of materials, plus a validation panel showing:
  - the selected SuperBox;
  - the XT1 grouping with its rail part numbers;
  - left and right X-space bars against capacity;
  - any flags.
- **Drawing:** an empower-style panel-marks sheet beside a two-sided layout drawing.
  - The marks sheet lists technical specs (including a **derived KAIC/SCCR**), the main
    disconnect, interior X-values, and the Box and Interior BOMs.
  - The layout follows the BuyLog p.11-81 figure. The bus runs down the middle with
    breakers plugged in from each side: the main first, then large frames down to the
    small 1P/2P breakers.
  - Each breaker shows its rating and phase, and each XT1 rail group lists its breakers.
  - Has a **Print / Save PDF** button.

Every configuration either produces an orderable BOM or returns
*"REQUIRES FACTORY-ASSEMBLED neXT — contact ABB"* with a specific reason. The tool never
invents a part number.

### The rules it gets exact

1. **XT1 grouping.** X-space is non-linear: 1 breaker takes 3X, 2 take 5X and 5 take 11X.
   N breakers are grouped in fives, then twos, then ones to use the least X-space. For
   example, 7 breakers become 5+2 = 16X, *not* 5+1+1 = 17X. Each group needs its own
   mounting-rail part (`SR1XBF` / `SR2XBF` / `SR5XBF`) as a separate BOM line.
2. **Two-sided packing.** XT5, XT6 and XT7 mount on the wide (left) side only. A loadout
   that fits on *total* X but exceeds the *left* capacity is rejected, not rounded away.
   Everything else is split between the two sides as evenly as the breaker sizes allow.
3. **Main X-space.** The published left and right box capacities are used as printed.
   MLO charges 0X, because the lugs are already netted out. MCB charges only the X-space
   of the selected main breaker's frame.
4. **Extra X-space:**
   - +1X for an XT5 with electrical accessories.
   - +1X for an XT2 or XT4 with COMs.
5. **Box selection by exact ampacity.** `panel_amps` is the panel's rating, so the tool
   picks the box of *that* ampacity. If the load overflows it, the tool refuses and tells
   you to step up. It never upsizes silently.

## Merchandised configurator

Merchandised panels are unassembled: interior, box, front, breaker kits, lug kits and
branch breakers each ship as separate parts. The page uses the same tabs as SuperBox:

- **Panel:** family or system, bus amps and circuits, main type and opposite end, and
  enclosure and front.
  - These choices resolve the interior, box and front part numbers.
  - The tab also holds the main breaker kit or main lug kit, and the sub-feed breaker kit
    or feed-thru lugs.
- **Feeders:** branch breakers for the panel type. RQ uses THQB/THHQB, RE uses TEY/TEYF,
  and RS uses TEYD/H/L. A counter tracks the circuits used.
- **Accessories:** 200% neutral, isolated ground, and service entrance kit with lug cover.
- **BOM:** the part list with notes and a validation summary.
- **Drawing:** a marks sheet and a panel drawing.
  - The drawing shows the main at the top and numbered circuits on each side, with the
    A/B(/C) phases.
  - Below the circuits are the sub-feed or feed-thru lugs, plus the box dimensions.

Ground bars (TGL2 / TGL20 / EGS12) are quantified automatically.

Where the BuyLog is unclear or contradicts itself, the tool takes the best reading and
shows a visible warning on the affected line. Each such case is recorded in the
`_conflicts` list of the data file.

## How it's built

```
data/          breakers.json · xspace.json · superbox.json · accessories.json   (SuperBox catalog)
data/merch/    interiors · enclosures · breaker_kits · breakers · branch · accessories (Merchandised)
superbox_bom/  engine.py (pure rules) · catalog.py (I/O) · cli.py · errors.py
merch_bom/     engine.py (pure rules) · catalog.py (I/O)
webapp/        app.py (Flask) · static/ (launcher, SuperBox UI, merch/ UI; vanilla JS + CSS)
index.html · superbox.html · merch.html · client-pyodide*.js    (GitHub Pages / in-browser build)
tests/         164 unit tests
examples/      spec_mlo_nema1.yaml · spec_mcb_750kcmil_refuse.yaml · spec_accessories.yaml
```

All catalog data lives in JSON. The engines are pure functions with no data built in, so
the logic can be tested without a server and the catalog can be updated without touching
code. The Flask app, the CLI and the in-browser Pyodide build are thin layers over the
same `assemble_bom` functions.

The catalog is the **merchandised** subset of ABB's offering. Anything outside it returns
a clear factory-assembled flag rather than a made-up part number. Examples include a
breaker not in the table, 750 kcmil lugs, a 100%-rated breaker, or a load larger than the
biggest box.

## Data source & disclaimer

The catalog data is transcribed from **ABB BuyLog Section 11, Panelboards (10/2026
edition)**. ABB's catalog is copyrighted and is **not** included in this repo.

- **SuperBox** (pp. 11-73..11-82): 177 breaker rows, 14 SuperBox SKUs, the Step 2
  accessory tables, and the X-space and wire-bend tables.
- **Merchandised** (pp. 11-20..11-25, plus 11-13): 21 interiors, the boxes and fronts,
  main and sub-feed breaker kits, Tmax XT breakers and lug kits, 266 branch-breaker
  rows, and the lug, neutral, service-entrance and ground accessories.

Every table was transcribed from page images of the BuyLog and cross-checked against the
source.

This is an **independent tool and is not affiliated with, endorsed by, or supported by
ABB.** "ReliaGear", "SuperBox", "Tmax", and the part numbers are ABB's. Always verify the
generated BOM against current ABB documentation and your local ABB sales team before
ordering. The tool is provided **as-is, without warranty**, and the authors are not
responsible for ordering errors.

## License

The source code is released under the **MIT License** (see [LICENSE](LICENSE)). The
catalog data under `data/` is transcribed from ABB's BuyLog and remains ABB's
intellectual property. It is included here for interoperability and is not relicensed.
