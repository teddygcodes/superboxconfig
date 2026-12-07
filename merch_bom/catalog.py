"""Load the ReliaGear merchandised (unassembled) catalog from data/merch/*.json.

Pure data access, no rules. Importable under Pyodide (stdlib only).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "merch"
FILES = ("interiors", "enclosures", "breaker_kits", "breakers", "accessories", "branch")

FAMILY_LABELS = {
    "AQU1": "AQU — 240 V AC, 1-phase (RQ)",
    "AQU3": "AQU — 208Y/120 V AC, 3-phase (RQ)",
    "AEU3": "AEU — 480Y/277 V AC, 3-phase, 18 kAIC (RE)",
    "ASU3": "ASU — 480Y/277 V AC, 3-phase, 65 kAIC (RS)",
}
XT_FRAMES = ("XT1", "XT4", "XT5")


class MerchCatalog:
    def __init__(self, raw: dict):
        self.raw = raw
        i = raw["interiors"]
        self.families: dict = i["families"]
        self.interiors: list[dict] = i["interiors"]
        self.tgl20: dict = {k: v for k, v in i["tgl20"].items() if not k.startswith("_")}
        self.isolated_ground: dict = i["isolated_ground"]
        e = raw["enclosures"]
        self.boxes: list[dict] = e["boxes"]
        self.fronts: list[dict] = e["fronts"]
        self.front_styles: dict = e["front_styles"]
        self.kits: list[dict] = raw["breaker_kits"]["kits"]
        b = raw["breakers"]
        self.xt: list[dict] = b["xt"]
        self.xt_lugs: dict = {r["frame"]: r for r in b["xt_terminal_lugs"]}
        self.a2_rows: list[dict] = b["a2"]["rows"]
        a = raw["accessories"]
        self.main_lug_kits: list[dict] = a["main_lug_kits"]
        self.neutral_ft: dict = a["neutral_200_feedthru"]
        self.se_kits: list[dict] = a["service_entrance_kits"]["rows"]
        self.lug_covers: list[dict] = a["lug_cover_kits"]["rows"]
        self.grounds: dict = {k: v for k, v in a["grounds"].items() if not k.startswith("_")}
        br = raw["branch"]
        self.branch: list[dict] = br["breakers"]
        self.branch_by_code: dict = {r["code"]: r for r in br["breakers"]}
        self.suffix_options: dict = br["suffix_options"]
        self.panel_of_family: dict = br["panel_of_family"]

    @classmethod
    def load(cls, data_dir: str | Path | None = None) -> "MerchCatalog":
        d = Path(data_dir) if data_dir else DATA_DIR
        return cls({name: json.loads((d / f"{name}.json").read_text(encoding="utf-8")) for name in FILES})

    # ---- lookups -------------------------------------------------------
    def interior_candidates(self, family: str, bus_amps: int, circuits: int) -> list[dict]:
        return [r for r in self.interiors
                if r["family"] == family and r["bus_amps"] == bus_amps and r["circuits"] == circuits]

    def kit(self, role: str, family: str, bus_amps: int, code: str) -> Optional[dict]:
        for k in self.kits:
            if k["role"] == role and k["family"] == family and k["bus_amps"] == bus_amps and k["code"] == code:
                return k
        return None

    def kits_for(self, role: str, family: str, bus_amps: int) -> list[dict]:
        return [k for k in self.kits if k["role"] == role and k["family"] == family and k["bus_amps"] == bus_amps]

    def a2_breakers(self) -> list[dict]:
        """Flatten the A2 table into one row per orderable code."""
        out = []
        for r in self.a2_rows:
            for key, poles, kaic in (("p2_10", 2, 10), ("p2_22", 2, 22), ("p3_10", 3, 10), ("p3_25", 3, 25)):
                out.append({"frame": "A2", "code": r[key], "amps": r["amps"], "poles": poles,
                            "kaic_240": kaic, "kaic_480": None,
                            "desc": f"Formula A2 {r['amps']}A {poles}P", "page": "11-23"})  # kAIC shown by UI
        return out

    def kit_breaker_options(self, kit: dict) -> list[dict]:
        """Every breaker the BuyLog pairs with this kit row (best reading; see _conflicts)."""
        is480 = kit["family"] in ("AEU3", "ASU3")
        bt, maxa, poles = kit["breaker_type"], kit["max_breaker_amps"], kit["breaker_poles"]
        out = []
        if bt in XT_FRAMES:
            for r in self.xt:
                if r["frame"] != bt:
                    continue
                # Every XT4 is a 250 A frame, so the adjustable Ekip LSI 250 A is allowed in a 225 A-limited
                # kit (set Ir down, with a warning). No other frame gets this: an XT5 600 A frame is NOT
                # offered in the 400 A XT5 kits.
                lsi_over = bt == "XT4" and "LSI" in r["trip_unit"] and r["amps"] > maxa
                if r["amps"] > maxa and not lsi_over:
                    continue
                out.append({"code": r["code"], "desc": r["desc"], "amps": r["amps"], "poles": r["poles"],
                            "kaic": r["kaic_480"] if is480 else r["kaic_240"], "frame": bt,
                            "page": r["page"], "lsi_over": lsi_over})
        elif bt == "A2":
            for r in self.a2_breakers():
                if r["poles"] == poles and r["amps"] <= maxa:
                    out.append({"code": r["code"], "desc": r["desc"], "amps": r["amps"], "poles": poles,
                                "kaic": r["kaic_240"], "frame": "A2", "page": r["page"], "lsi_over": False})
        elif bt in ("THQB", "TEY"):
            series = ("THQB", "THHQB") if bt == "THQB" else ("TEY", "TEYF")
            for r in self.branch:
                if r["series"] in series and r["poles"] == poles and r["amps"] <= maxa:
                    out.append({"code": r["code"], "desc": f"{r['series']} {r['amps']}A {poles}P",
                                "amps": r["amps"], "poles": poles, "kaic": r["kaic"], "frame": r["series"],
                                "page": r["page"], "lsi_over": False})
        return sorted(out, key=lambda o: (o["amps"], o["kaic"], o["code"]))

    def box(self, height: float, enclosure: str) -> Optional[str]:
        for b in self.boxes:
            if b["height"] == height:
                return b["nema1" if enclosure == "nema1" else "nema3r"]
        return None

    def front_rows(self, height: float) -> list[dict]:
        return [f for f in self.fronts if f["height"] == height]

    def main_lug_kit(self, amps: int, size: str) -> Optional[dict]:
        for r in self.main_lug_kits:
            if r["amps"] == amps and r["size"] == size:
                return r
        return None

    def se_kit(self, amps: int) -> Optional[dict]:
        for r in self.se_kits:
            if r["amps"] == amps:
                return r
        return None

    def lug_cover(self, frame: str, poles: int) -> Optional[dict]:
        for r in self.lug_covers:
            if r["breaker"] == frame and r["poles"] == poles:
                return r
        return None

    # ---- UI options ----------------------------------------------------
    def export_options(self) -> dict:
        kits = []
        for k in self.kits:
            kits.append({**k, "breakers": self.kit_breaker_options(k)})
        return {
            "families": [{"id": f, "label": FAMILY_LABELS[f], **self.families[f]} for f in self.families],
            "interiors": self.interiors,
            "kits": kits,
            "front_styles": self.front_styles,
            "fronts": self.fronts,
            "boxes": self.boxes,
            "main_lug_kits": self.main_lug_kits,
            "branch": self.branch,
            "suffix_options": self.suffix_options,
            "panel_of_family": self.panel_of_family,
            "conflicts": self.conflicts(),
        }

    def conflicts(self) -> list[dict]:
        out = []
        for name in FILES:
            for c in self.raw[name].get("_conflicts", []):
                out.append({"file": f"data/merch/{name}.json", "note": c})
        return out
