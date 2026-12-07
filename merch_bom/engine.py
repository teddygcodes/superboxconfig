"""BOM engine for ReliaGear merchandised, unassembled lighting panels (BuyLog 11-20..11-26).

Pure logic over MerchCatalog. Takes a spec dict, returns a JSON-able result:

    {"status": "ok" | "warn" | "error",
     "lines": [{"step", "qty", "code", "desc", "page", "notes": [...], "derived": bool}],
     "warnings": [...], "errors": [...], "summary": {...}}

Policy (agreed with the user): where the BuyLog is ambiguous or contradicts itself,
use the best reading and attach a warning to the affected line — never silently.
Where the BuyLog lists nothing at all, add no line and raise an error.

Spec keys:
    family        AQU1 | AQU3 | AEU3 | ASU3
    bus_amps      225 | 400 | 600
    circuits      30 | 42
    main          lug | breaker
    end           none | subfeed | feedthru        (opposite end of the interior)
    enclosure     nema1 | nema3r
    front_style   standard_flush | standard_surface | door_in_door | hinged_to_box  (NEMA 1)
    quarter_turn  bool  (only a choice at 49.5"; 76.5" fronts always have it, 43.5" never)
    main_kit      kit ordering code (main == breaker)
    main_breaker  breaker ordering code for the main kit
    subfeed_kit   kit ordering code (end == subfeed)
    subfeed_breakers  list of breaker codes (1 or 2, kit holds breakers_per_kit)
    main_lug_size, feedthru_lug_size   standard | oversized   (AQU/AEU)
    neutral_200, isolated_ground, service_entrance   bool
    branches      [{"qty": int, "code": str, "suffix": "" | "GFT2" | "AF2" | "DX" | "DF" | "GFEP2"}]
"""

from __future__ import annotations

from typing import Any

from .catalog import XT_FRAMES, MerchCatalog

STEP_NAMES = {
    1: "Interior", 2: "Box", 3: "Front", 4: "Breaker kit", 5: "Main / sub-feed breaker",
    6: "Lug kit", 7: "Accessory", 8: "Branch breaker",
}


class _Bom:
    def __init__(self) -> None:
        self.lines: list[dict] = []
        self.warnings: list[str] = []
        self.errors: list[str] = []

    def add(self, step: int, qty: int, code: str, desc: str, page: str,
            notes: list[str] | None = None, derived: bool = False) -> dict:
        for ln in self.lines:  # same part twice (e.g. MLA41 main + feed-thru) -> one line
            if ln["code"] == code:
                ln["qty"] += qty
                ln["desc"] = ln["desc"] if desc in ln["desc"] else f"{ln['desc']}; {desc}"
                ln["notes"] += [n for n in (notes or []) if n not in ln["notes"]]
                return ln
        ln = {"step": step, "step_name": STEP_NAMES[step], "qty": qty, "code": code, "desc": desc,
              "page": page, "notes": list(notes or []), "derived": derived}
        self.lines.append(ln)
        return ln

    def warn(self, msg: str, line: dict | None = None) -> None:
        if msg not in self.warnings:
            self.warnings.append(msg)
        if line is not None and msg not in line["notes"]:
            line["notes"].append(msg)


def _choose_interior(spec: dict, cat: MerchCatalog, bom: _Bom) -> dict | None:
    fam, amps, ckts = spec["family"], int(spec["bus_amps"]), int(spec["circuits"])
    main, end = spec["main"], spec.get("end", "none")
    if fam not in cat.families:
        bom.errors.append(f"Unknown interior family '{fam}'.")
        return None
    rows = cat.interior_candidates(fam, amps, ckts)
    if not rows:
        bom.errors.append(f"No {fam} interior is listed at {amps} A with {ckts} circuits (p.11-20).")
        return None
    rows = [r for r in rows if main in r["mains"]]
    if not rows:
        why = " 600 A is available as main lug only (p.11-20 footnote 3)." if amps == 600 else ""
        bom.errors.append(f"No {fam} {amps} A interior is listed for a main {main}.{why}")
        return None
    with_end = [r for r in rows if end in r["ends"]]
    if not with_end:
        alt = ", ".join(f"{r['code']} ({'/'.join(r['ends'])})" for r in rows)
        bom.errors.append(f"No {fam} {amps} A main-{main} interior is listed with opposite end '{end}' (p.11-20). "
                          f"Listed: {alt}.")
        return None
    return with_end[0]


def _breaker_kit(role: str, spec: dict, interior: dict, cat: MerchCatalog, bom: _Bom,
                 kit_code: str | None, breaker_codes: list[str]) -> None:
    label = "Main" if role == "main" else "Sub-feed"
    if not kit_code:
        bom.errors.append(f"{label} breaker kit not selected.")
        return
    kit = cat.kit(role, interior["family"], interior["bus_amps"], kit_code)
    if kit is None:
        bom.errors.append(f"{kit_code} is not listed as a {label.lower()} breaker kit for "
                          f"{interior['family']} at {interior['bus_amps']} A (p.11-22).")
        return
    kdesc = (f"{label} breaker kit, {kit['breaker_type']} {kit['amperage']} A, {kit['kit_poles']}-pole "
             f"(breaker not included)")
    kline = bom.add(4, 1, kit["code"], kdesc, kit["page"])
    rec = spec.setdefault("_kits", {})[role] = {"kit": kit["code"], "type": kit["breaker_type"],
                                                 "amperage": kit["amperage"], "breakers": []}
    if 4 in kit["footnotes"]:
        bom.warn("MBM336 is marked with footnote 4 ('XT4 breaker ampacity limited to 225 A') although it holds an "
                 "XT5 600 A; footnote 5 ('ASU main breaker interiors only') appears to be the intended note. "
                 "Confirm with ABB.", kline)
    if 2 in kit["footnotes"]:
        kline["notes"].append("Total kit ampacity limited to 400 A; individual breaker limited to 225 A (footnote 2).")
    if 3 in kit["footnotes"]:
        kline["notes"].append("XT4 breaker ampacity limited to 225 A (footnote 3).")

    options = {o["code"]: o for o in cat.kit_breaker_options(kit)}
    codes = [c for c in breaker_codes if c]
    if 2 in kit["footnotes"]:
        total = sum(options[c]["amps"] for c in codes if c in options)
        if total > 400:
            bom.errors.append(f"Kit {kit['code']}: breakers total {total} A; footnote 2 (p.11-22) limits total kit "
                              "ampacity to 400 A.")
    if not codes:
        bom.errors.append(f"{label} breaker not selected for kit {kit['code']}.")
        return
    if len(codes) > kit["breakers_per_kit"]:
        bom.errors.append(f"Kit {kit['code']} holds {kit['breakers_per_kit']} breaker(s); {len(codes)} selected.")
        return
    if len(codes) < kit["breakers_per_kit"]:
        bom.warn(f"Kit {kit['code']} holds {kit['breakers_per_kit']} breakers; only {len(codes)} selected.", kline)
    for code in codes:
        opt = options.get(code)
        if opt is None:
            bom.errors.append(f"{code} is not a breaker the BuyLog pairs with kit {kit['code']} "
                              f"({kit['breaker_type']} up to {kit['max_breaker_amps']} A, {kit['breaker_poles']}-pole).")
            continue
        bline = bom.add(5, 1, code, f"{label} breaker, {opt['desc']}", opt["page"])
        bline["kaic"] = opt["kaic"]
        rec["breakers"].append({"code": code, "desc": opt["desc"], "frame": opt["frame"], "amps": opt["amps"],
                                "poles": opt["poles"], "kaic": opt["kaic"],
                                "lug": cat.xt_lugs[opt["frame"]]["code"] if opt["frame"] in XT_FRAMES else None})
        if opt["lsi_over"]:
            bom.warn(f"{code} is a {opt['amps']} A Ekip Dip LSI frame in a kit limited to "
                     f"{kit['max_breaker_amps']} A: set the long-time pickup to {kit['max_breaker_amps']} A or less.",
                     bline)
        if opt["frame"] in XT_FRAMES and kit["breaker_poles"] == 2:
            bom.warn(f"Kit {kit['code']} is 2-pole but the BuyLog lists Tmax XT breakers as 3-pole only "
                     f"(p.11-23). {code} is the listed 3-pole breaker; confirm with ABB.", bline)
        if opt["frame"] in XT_FRAMES:
            lug = cat.xt_lugs[opt["frame"]]
            bom.add(5, 1, lug["code"], f"{opt['frame']} terminal lug kit, {lug['kit_type']} {lug['cable']} "
                    f"{lug['cables_wire']}", lug["page"],
                    ["Tmax XT breakers ship with front terminals and no lugs (p.11-23 footnote 1)."])
        if role == "main":
            spec["_main_frame"] = opt["frame"]
            spec["_main_poles"] = opt["poles"]
            spec["_main_kaic"] = opt["kaic"]


def _front(spec: dict, interior: dict, cat: MerchCatalog, bom: _Bom) -> None:
    h = interior["box_height"]
    style = spec.get("front_style") or "standard_surface"
    if style not in cat.front_styles:
        bom.errors.append(f"Unknown front style '{style}'.")
        return
    rows = cat.front_rows(h)
    want_qt = bool(spec.get("quarter_turn"))
    forced_note = None
    if interior["family"] == "ASU3":
        want_qt = True
        if not spec.get("quarter_turn") and any(not r["quarter_turn"] for r in rows):
            forced_note = "ASU interiors require a quarter-turn front (p.11-20 footnote 4); quarter-turn front selected."
    qt_rows = [r for r in rows if r["quarter_turn"] == want_qt]
    if not qt_rows:
        if want_qt:
            bom.errors.append(f"No quarter-turn front is listed at {h}\" (p.11-21).")
            return
        qt_rows = rows  # 76.5" only exists with quarter-turn
    row = qt_rows[0]
    code = row[style]
    desc = f"{cat.front_styles[style]}, {h}\" x 20\" wide" + (", quarter-turn lock" if row["quarter_turn"] else "")
    line = bom.add(3, 1, code, desc, row["page"])
    spec["_front"] = {"code": code, "style": cat.front_styles[style], "quarter_turn": row["quarter_turn"],
                      "mounting": "Flush" if style.endswith("flush") else "Surface"}
    if forced_note:
        line["notes"].append(forced_note)
    if row["height"] == 76.5:
        line["notes"].append("76.5\" fronts include a quarter-turn lock (p.11-21 footnote 2).")
    elif row["quarter_turn"] and interior["family"] != "ASU3":
        line["notes"].append("Quarter-turn front is optional on AQU/AEU interiors (p.11-21 footnote 1).")


def _grounds(spec: dict, interior: dict, cat: MerchCatalog, bom: _Bom) -> None:
    if interior["family"] == "ASU3":  # ground lugs & bars factory installed (footnote 4)
        if spec.get("isolated_ground"):
            bom.warn("Isolated ground: EGS12 is given for AQU/AEU interiors only (p.11-20 footnote 2 sits on the TGL2 "
                     "column, which is '-' for ASU). No isolated ground parts added; confirm with ABB.")
        return
    bars = interior["tgl2_bars"]
    g = cat.grounds
    bom.add(1, bars, "TGL2", g["TGL2"]["desc"], "11-20",
            [f"{bars} ground bars required for this interior (p.11-20); part defined on p.11-13."])
    key = f"{spec['main']}+{spec.get('end', 'none')}"
    qty = cat.tgl20.get(key, {}).get(str(interior["bus_amps"]))
    if qty is None:
        bom.errors.append(f"The TGL20 table (p.11-20) lists no quantity for {key.replace('+', ' + ')} at "
                          f"{interior['bus_amps']} A.")
        return
    notes = [f"TGL20 table, {key.replace('+', ' + ')} at {interior['bus_amps']} A (p.11-20)."]
    if spec.get("isolated_ground"):
        ig = cat.isolated_ground
        tot = ig["tgl20_total"][str(interior["circuits"])]
        eline = bom.add(1, bars, ig["code"], g["EGS12"]["desc"], "11-20")
        bom.warn(f"Isolated ground: footnote 2 (p.11-20) does not say whether EGS12 replaces the TGL2 bars or how "
                 f"the {tot}x TGL20 combines with the table quantity. Listed: {bars}x EGS12 in addition to TGL2, and "
                 f"{tot}x TGL20 total. Confirm with ABB.", eline)
        qty = tot
        notes = [f"{tot}x TGL20 required with EGS12 on {interior['circuits']}-circuit panels (p.11-20 footnote 2)."]
    bom.add(1, qty, "TGL20", g["TGL20"]["desc"], "11-20", notes)


def _lugs_and_accessories(spec: dict, interior: dict, cat: MerchCatalog, bom: _Bom) -> None:
    fam, amps, end = interior["family"], interior["bus_amps"], spec.get("end", "none")
    if fam == "ASU3":
        if spec["main"] == "lug" or end == "feedthru":
            bom.lines[0]["notes"].append("Main / feed-thru lugs come factory installed on ASU interiors (p.11-20 footnote 4).")
    else:
        for role, needed, size_key in (("Main", spec["main"] == "lug", "main_lug_size"),
                                       ("Feed-thru", end == "feedthru", "feedthru_lug_size")):
            if not needed:
                continue
            size = spec.get(size_key) or "standard"
            row = cat.main_lug_kit(amps, size)
            if row is None:
                bom.errors.append(f"No {size} lug kit is listed at {amps} A (p.11-24).")
                continue
            bom.add(6, 1, row["code"], f"{role} lug kit, mechanical, {amps} A, {row['wire_range']}", row["page"])
            spec.setdefault("_lugs", {})[role.lower()] = {"code": row["code"], "wire_range": row["wire_range"]}

    if spec.get("neutral_200"):
        if fam == "ASU3":
            bom.warn("200% neutral: the BuyLog lists no 200% neutral kit for ASU interiors (lugs are factory "
                     "installed). No kit added; confirm with ABB.")
        else:
            # The 200% neutral column is one merged cell per amp rating, so lug size doesn't change the code.
            row = cat.main_lug_kit(amps, spec.get("main_lug_size") or "standard")
            ft = cat.neutral_ft
            if row is None or not row["neutral_200"]:
                bom.errors.append(f"No 200% neutral kit is listed at {amps} A (p.11-24).")
            elif end == "feedthru" and amps == ft["amps"]:
                ln = bom.add(7, 1, ft["code"], f"200% neutral feed-thru kit, {ft['wire_range']}", ft["page"],
                             ["Order NKA4FT (GO-101P) for 200% neutral feed-thru (p.11-24 footnote 1)."])
                bom.warn(f"200% neutral feed-thru: NKA4FT is listed instead of {row['neutral_200']} (footnote 1 on "
                         f"p.11-24 does not say whether it replaces or adds to {row['neutral_200']}). Confirm with ABB.",
                         ln)
            else:
                ln = bom.add(7, 1, row["neutral_200"], f"200% neutral kit, {amps} A", row["page"])
                if spec["main"] != "lug":
                    bom.warn("The 200% neutral code is printed in the main lug kit table; it is listed here by bus "
                             "rating for a main-breaker interior. Confirm with ABB.", ln)
                if end == "feedthru":
                    bom.warn(f"No 200% neutral feed-thru kit is listed at {amps} A (NKA4FT is the 400 A kit). "
                             "Confirm with ABB.", ln)

    if spec.get("service_entrance"):
        row = cat.se_kit(amps)
        line = bom.add(7, 1, row["code"], "Service entrance kit (bonding strap with hardware + service entrance label)",
                       row["page"])
        if spec["main"] != "breaker":
            bom.warn("Service entrance kit selected on a main-lug panel. The lug cover kits are for main breakers; "
                     "confirm the service disconnect arrangement.", line)
        else:
            frame, poles = spec.get("_main_frame"), spec.get("_main_poles")
            if frame in ("A2", "XT1", "XT4", "XT5"):
                cov = cat.lug_cover(frame, poles)
                if cov:
                    bom.add(7, 1, cov["code"], f"Main breaker service entrance lug cover kit, {cov['label']} "
                            f"{cov['poles']}-pole", cov["page"])
                else:
                    bom.warn(f"No service entrance lug cover kit is listed for a {poles}-pole {frame} (p.11-24).")
            elif frame:
                bom.warn(f"No service entrance lug cover kit is listed for {frame} main breakers (p.11-24).")


def _branches(spec: dict, interior: dict, cat: MerchCatalog, bom: _Bom) -> dict:
    panel = cat.panel_of_family[interior["family"]]
    phases = cat.families[interior["family"]]["phases"]
    poles_used, kaics = 0, []
    for i, b in enumerate(spec.get("branches") or [], start=1):
        code, qty, suffix = b.get("code"), int(b.get("qty") or 0), (b.get("suffix") or "").strip()
        if qty <= 0 or not code:
            continue
        row = cat.branch_by_code.get(code)
        if row is None:
            bom.errors.append(f"Branch row {i}: {code} is not a listed branch breaker (p.11-25).")
            continue
        if row["panel"] != panel:
            bom.errors.append(f"Branch row {i}: {row['series']} breakers are only compatible with {row['panel']} "
                              f"panels; this {interior['family']} interior is {panel} (p.11-25).")
            continue
        if phases == 1 and row["poles"] == 3:
            bom.errors.append(f"Branch row {i}: {code} is 3-pole; a 1-phase panel takes 1- and 2-pole "
                              "breakers only.")
            continue
        final, notes, derived = code, [], False
        if suffix:
            opt_fn = next((int(k) for k, v in cat.suffix_options.items() if v["suffix"] == suffix), None)
            if opt_fn is None or opt_fn not in row["footnotes"]:
                bom.errors.append(f"Branch row {i}: the '{suffix}' option is not offered on {code} (p.11-25 footnotes).")
                continue
            final, derived = code + suffix, True
            notes.append(f"{code} + '{suffix}' suffix per p.11-25 footnote {opt_fn}; combined code built from the "
                         "footnote rule (not printed in the BuyLog).")
        desc = f"Branch breaker {row['series']} {row['amps']}A {row['poles']}P, {row['kaic']} kAIC"
        if suffix:
            desc += f", {cat.suffix_options[str(opt_fn)]['label']}"
        bom.add(8, qty, final, desc, row["page"], notes, derived=derived)
        spec.setdefault("_branch_items", []).append(
            {"qty": qty, "code": final, "series": row["series"], "amps": row["amps"], "poles": row["poles"],
             "suffix": suffix})
        poles_used += qty * row["poles"]
        kaics.append(row["kaic"])
    if poles_used > interior["circuits"]:
        bom.errors.append(f"Branch breakers use {poles_used} poles; the interior has {interior['circuits']} circuits.")
    return {"poles_used": poles_used, "branch_min_kaic": min(kaics) if kaics else None}


def assemble_bom(spec: dict[str, Any], cat: MerchCatalog) -> dict:
    spec = dict(spec)
    bom = _Bom()
    for k in ("family", "bus_amps", "circuits", "main"):
        if spec.get(k) in (None, ""):
            bom.errors.append(f"Missing '{k}'.")
    if bom.errors:
        return _result(bom, {})
    spec.setdefault("end", "none")
    enclosure = spec.get("enclosure") or "nema1"

    interior = _choose_interior(spec, cat, bom)
    if interior is None:
        return _result(bom, {})
    fam = cat.families[interior["family"]]
    bom.add(1, 1, interior["code"],
            f"Interior {interior['family'][:3]}, {fam['voltage']}, {interior['bus_amps']} A bus, "
            f"{interior['circuits']} circuits", interior["page"])

    box = cat.box(interior["box_height"], enclosure)
    bom.add(2, 1, box, f"Box {interior['box_height']}\" x 20\" wide, {'NEMA 1' if enclosure == 'nema1' else 'NEMA 3R'}, "
            "blank endwalls", "11-21")
    if enclosure == "nema1":
        _front(spec, interior, cat, bom)
    elif interior["family"] == "ASU3":
        bom.warn("ASU interiors require a quarter-turn front (p.11-20), but fronts are listed for NEMA 1 only. "
                 "Confirm the NEMA 3R box door meets this with ABB.")

    _grounds(spec, interior, cat, bom)
    if spec["main"] == "breaker":
        _breaker_kit("main", spec, interior, cat, bom, spec.get("main_kit"), [spec.get("main_breaker")])
    if spec["end"] == "subfeed":
        _breaker_kit("subfeed", spec, interior, cat, bom, spec.get("subfeed_kit"),
                     list(spec.get("subfeed_breakers") or []))
    _lugs_and_accessories(spec, interior, cat, bom)
    br = _branches(spec, interior, cat, bom)

    bom.lines.sort(key=lambda ln: (ln["step"], ln["code"].startswith("KXT")))  # lug kits after their breakers
    summary = {
        "interior": interior["code"], "family": interior["family"], "voltage": fam["voltage"],
        "panel_type": cat.panel_of_family[interior["family"]], "bus_amps": interior["bus_amps"],
        "circuits": interior["circuits"], "box_height": interior["box_height"], "enclosure": enclosure,
        "main": spec["main"], "end": spec["end"], "main_kaic": spec.get("_main_kaic"),
        "box": box, "front": spec.get("_front"),
        **br,
    }
    res = _result(bom, summary)
    if not bom.errors:
        res["layout"] = build_layout(spec, interior, cat)
    return res


def build_layout(spec: dict, interior: dict, cat: MerchCatalog) -> dict:
    """Panel drawing data: main at the top, two branch columns (odd circuits left, even right,
    one pole per row per side), opposite end at the bottom.

    Presentation only, not a BuyLog rule: breakers are placed in the order entered, each on the
    side with more room at the top (left on a tie), with all its poles in consecutive rows of one
    side. Rows take phases A, B, C in turn (A, B on 1-phase).
    """
    rows = interior["circuits"] // 2
    phases = cat.families[interior["family"]]["phases"]
    seq = "AB" if phases == 1 else "ABC"
    nxt = {"left": 0, "right": 0}
    placed = {"left": [], "right": []}
    overflow = []
    for item in spec.get("_branch_items", []):
        for _ in range(item["qty"]):
            p = item["poles"]
            fits = [s for s in ("left", "right") if nxt[s] + p <= rows]
            if not fits:
                overflow.append(item["code"])
                continue
            side = min(fits, key=lambda s: (nxt[s], s != "left"))
            r0 = nxt[side]
            first = 2 * r0 + (1 if side == "left" else 2)
            placed[side].append({"row": r0, "poles": p, "code": item["code"], "series": item["series"],
                                 "amps": item["amps"], "suffix": item["suffix"],
                                 "circuits": [first + 2 * i for i in range(p)]})
            nxt[side] += p

    kits = spec.get("_kits", {})
    lugs = spec.get("_lugs", {})
    if spec["main"] == "breaker":
        k = kits.get("main", {})
        b = (k.get("breakers") or [{}])[0]
        main = {"kind": "breaker", "kit": k.get("kit"), "breaker": b.get("code"), "frame": b.get("frame"),
                "amps": b.get("amps"), "poles": b.get("poles"), "kaic": b.get("kaic"), "desc": b.get("desc"),
                "lug": b.get("lug")}
    else:
        main = {"kind": "lug", "lug": (lugs.get("main") or {}).get("code"),
                "wire_range": (lugs.get("main") or {}).get("wire_range"),
                "factory": interior["family"] == "ASU3"}
    end_kind = spec.get("end", "none")
    if end_kind == "subfeed":
        k = kits.get("subfeed", {})
        end = {"kind": "subfeed", "kit": k.get("kit"), "breakers": k.get("breakers") or []}
    elif end_kind == "feedthru":
        end = {"kind": "feedthru", "lug": (lugs.get("feed-thru") or {}).get("code"),
               "factory": interior["family"] == "ASU3"}
    else:
        end = {"kind": "none"}
    return {"interior": interior["code"], "rows": rows, "circuits": interior["circuits"],
            "phase_seq": [seq[r % len(seq)] for r in range(rows)],
            "left": placed["left"], "right": placed["right"], "overflow": overflow,
            "main": main, "end": end, "bus_amps": interior["bus_amps"],
            "box_height": interior["box_height"], "box_width": 20}


def _result(bom: _Bom, summary: dict) -> dict:
    status = "error" if bom.errors else ("warn" if bom.warnings else "ok")
    return {"status": status, "lines": [] if bom.errors else bom.lines, "warnings": bom.warnings,
            "errors": bom.errors, "summary": summary}
