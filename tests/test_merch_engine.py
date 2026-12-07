"""ReliaGear merchandised (unassembled) panels — engine rules from BuyLog 10/2026 pp.11-20..11-25."""

import pytest

from merch_bom import MerchCatalog, assemble_bom


@pytest.fixture(scope="module")
def cat():
    return MerchCatalog.load()


def bom(cat, **spec):
    base = dict(end="none", enclosure="nema1", front_style="standard_surface")
    base.update(spec)
    return assemble_bom(base, cat)


def codes(r):
    return {ln["code"]: ln["qty"] for ln in r["lines"]}


# ---- catalog completeness (row counts as printed) -----------------------------------

def test_catalog_counts(cat):
    assert len(cat.interiors) == 21          # p.11-20: 12 AQU/AEU + 9 ASU
    assert len(cat.boxes) == 3 and len(cat.fronts) == 4
    assert len([k for k in cat.kits if k["role"] == "main"]) == 18
    assert len([k for k in cat.kits if k["role"] == "subfeed"]) == 21
    assert len(cat.xt) == 25
    assert len(cat.a2_breakers()) == 20
    assert len(cat.branch) == 266            # RQ 72 + RE 74 + RS 120
    assert len({r["code"] for r in cat.branch}) == 266


def test_every_interior_code_matches_nomenclature(cat):
    # p.11-26: prefix + phase + circuits + amp digit + R|M|D + C + XAX + [T1] + B4|B5
    amp_digit = {225: "2", 400: "4", 600: "6"}
    for r in cat.interiors:
        fam = cat.families[r["family"]]
        c = r["code"]
        assert c.startswith(fam["prefix"] + str(fam["phases"]) + str(r["circuits"]) + amp_digit[r["bus_amps"]])
        # R = main lug/main breaker (all AQU/AEU, incl. 600 A main-lug-only); ASU: M = main lug, D = main breaker
        itype = "R" if r["family"] != "ASU3" else {"lug": "M", "breaker": "D"}[r["mains"][0]]
        assert c[7] == itype and c[8:12] == "CXAX"
        assert ("T1" in c[12:]) == ("feedthru" in r["ends"])
        assert c.endswith(("B4", "B5"))


# ---- Step 1 interior selection -------------------------------------------------------

def test_600a_is_main_lug_only(cat):
    r = bom(cat, family="AQU3", bus_amps=600, circuits=42, main="breaker")
    assert r["status"] == "error" and "main lug only" in r["errors"][0]


def test_30_circuit_only_at_225(cat):
    assert bom(cat, family="AEU3", bus_amps=400, circuits=30, main="lug")["status"] == "error"
    r = bom(cat, family="AEU3", bus_amps=225, circuits=30, main="lug")
    assert "AEU3302RCXAXT1B4" in codes(r) and "AB43B" in codes(r) and "AF43S" in codes(r)


@pytest.mark.parametrize("main,end,code", [
    ("lug", "feedthru", "ASU3424MCXAXT1B4"),
    ("breaker", "feedthru", "ASU3424DCXAXT1B4"),
    ("breaker", "none", "ASU3424DCXAXB4"),
])
def test_asu_interior_by_type(cat, main, end, code):
    spec = dict(family="ASU3", bus_amps=400, circuits=42, main=main, end=end)
    if main == "breaker":
        spec.update(main_kit="MBM334", main_breaker="XT5HU340ABFF000XXX")
    assert code in codes(bom(cat, **spec))


def test_asu_no_subfeed(cat):
    r = bom(cat, family="ASU3", bus_amps=225, circuits=42, main="breaker", end="subfeed")
    assert r["status"] == "error"


def test_asu_600_main_breaker_is_silver_plated_b5(cat):
    r = bom(cat, family="ASU3", bus_amps=600, circuits=42, main="breaker",
            main_kit="MBM336", main_breaker="XT5NU360BBFF000XXX")
    assert "ASU3426DCXAXB5" in codes(r)


# ---- grounds (p.11-20 TGL20 table, footnote 2) -------------------------------------

@pytest.mark.parametrize("amps,main,end,tgl20", [
    (225, "lug", "none", 1), (400, "lug", "subfeed", 2), (600, "lug", "none", 2),
    (600, "lug", "subfeed", 4), (600, "lug", "feedthru", 4), (225, "breaker", "feedthru", 2),
])
def test_tgl20_table(cat, amps, main, end, tgl20):
    spec = dict(family="AQU3", bus_amps=amps, circuits=42, main=main, end=end)
    if main == "breaker":
        spec.update(main_kit="MBC33", main_breaker="XT1NU3100AFF000XXX")
    if end == "subfeed":
        spec.update(subfeed_kit="MBM334", subfeed_breakers=["XT5NU340ABFF000XXX"])
    c = codes(bom(cat, **spec))
    assert c["TGL20"] == tgl20 and c["TGL2"] == 4


def test_tgl2_bars_30_circuit(cat):
    assert codes(bom(cat, family="AQU1", bus_amps=225, circuits=30, main="lug"))["TGL2"] == 3


def test_isolated_ground_5x_7x(cat):
    r30 = bom(cat, family="AQU1", bus_amps=225, circuits=30, main="lug", isolated_ground=True)
    r42 = bom(cat, family="AQU1", bus_amps=225, circuits=42, main="lug", isolated_ground=True)
    assert codes(r30)["TGL20"] == 5 and codes(r30)["EGS12"] == 3
    assert codes(r42)["TGL20"] == 7 and codes(r42)["EGS12"] == 4
    assert r30["status"] == "warn"  # reading of footnote 2 is flagged


def test_asu_has_factory_grounds(cat):
    c = codes(bom(cat, family="ASU3", bus_amps=225, circuits=42, main="lug", end="feedthru"))
    assert "TGL2" not in c and "TGL20" not in c and "MLA1" not in c


# ---- Steps 2-3 box / front ------------------------------------------------------------

def test_nema3r_has_no_front(cat):
    c = codes(bom(cat, family="AQU3", bus_amps=400, circuits=42, main="lug", enclosure="nema3r"))
    assert "AB763" in c and not any(k.startswith("AF") for k in c)


def test_asu_225_forces_quarter_turn_49(cat):
    c = codes(bom(cat, family="ASU3", bus_amps=225, circuits=42, main="lug", end="feedthru",
                  front_style="door_in_door", quarter_turn=False))
    assert "AF49SPT" in c


def test_quarter_turn_optional_on_aqu_49(cat):
    assert "AF49F" in codes(bom(cat, family="AQU3", bus_amps=225, circuits=42, main="lug",
                                front_style="standard_flush"))
    assert "AF49FT" in codes(bom(cat, family="AQU3", bus_amps=225, circuits=42, main="lug",
                                 front_style="standard_flush", quarter_turn=True))


def test_quarter_turn_not_listed_at_43(cat):
    r = bom(cat, family="AQU3", bus_amps=225, circuits=30, main="lug", quarter_turn=True)
    assert r["status"] == "error"


def test_76_front_hinged(cat):
    assert "AF76SDT" in codes(bom(cat, family="AEU3", bus_amps=400, circuits=42, main="lug",
                                  front_style="hinged_to_box"))


# ---- Steps 4-5 kits and breakers ------------------------------------------------------

def test_main_kit_must_match_family_and_bus(cat):
    r = bom(cat, family="AEU3", bus_amps=225, circuits=42, main="breaker",
            main_kit="MBA13", main_breaker="A2N225TT")  # A2 is RQ (AQU) only
    assert r["status"] == "error"


def test_xt_kaic_uses_480v_column_on_aeu(cat):
    k = cat.kit("main", "AEU3", 225, "MBC33")
    opts = {o["code"]: o["kaic"] for o in cat.kit_breaker_options(k)}
    assert opts["XT1HU3125AFF000XXX"] == 65 and opts["XT1NU3125AFF000XXX"] == 25
    k = cat.kit("main", "AQU3", 225, "MBC33")
    opts = {o["code"]: o["kaic"] for o in cat.kit_breaker_options(k)}
    assert opts["XT1HU3125AFF000XXX"] == 100


def test_thqb_main_uses_branch_table(cat):
    k = cat.kit("main", "AQU3", 225, "MB613")
    opts = {o["code"] for o in cat.kit_breaker_options(k)}
    assert {"THQB32100", "THHQB32100"} <= opts and all(o.startswith(("THQB3", "THHQB3")) for o in opts)


def test_tey_main_kit(cat):
    k = cat.kit("main", "AEU3", 225, "MB423")
    opts = {o["code"] for o in cat.kit_breaker_options(k)}
    assert {"TEY3100", "TEYF3100"} <= opts


def test_xt_breaker_gets_lug_kit(cat):
    c = codes(bom(cat, family="AQU3", bus_amps=400, circuits=42, main="breaker",
                  main_kit="MBM334", main_breaker="XT5HU340AFFF000XXX"))
    assert c["MBM334"] == 1 and c["XT5HU340AFFF000XXX"] == 1 and c["KXT5CUAL2X500K-3PC"] == 1


def test_breaker_too_big_for_kit(cat):
    r = bom(cat, family="AQU3", bus_amps=225, circuits=42, main="breaker",
            main_kit="MBC33", main_breaker="XT4NU3225AFF000XXX")
    assert r["status"] == "error"


def test_xt4_lsi_250_allowed_with_warning(cat):
    r = bom(cat, family="AQU3", bus_amps=225, circuits=42, main="breaker",
            main_kit="MBB33", main_breaker="XT4HU32501FF000XXX")
    assert r["status"] == "warn" and any("long-time pickup" in w for w in r["warnings"])


def test_one_phase_xt_kit_warns(cat):
    r = bom(cat, family="AQU1", bus_amps=225, circuits=42, main="breaker",
            main_kit="MBC12", main_breaker="XT1NU3125AFF000XXX")
    assert r["status"] == "warn" and any("3-pole only" in w for w in r["warnings"])


def test_six_pole_subfeed_two_breakers(cat):
    # 600 A bus MBB36 is footnote 3 (each XT4 <= 225 A), no 400 A total limit
    r = bom(cat, family="AQU3", bus_amps=600, circuits=42, main="lug", end="subfeed",
            subfeed_kit="MBB36", subfeed_breakers=["XT4NU3225AFF000XXX", "XT4NU3225AFF000XXX"])
    c = codes(r)
    assert c["MBB36"] == 1 and c["XT4NU3225AFF000XXX"] == 2 and c["KXT4CUAL2-3PC"] == 2


def test_footnote2_total_kit_400a(cat):
    # 400 A bus MBB36/MBA16: footnote 2, total kit ampacity <= 400 A
    over = bom(cat, family="AQU3", bus_amps=400, circuits=42, main="lug", end="subfeed",
               subfeed_kit="MBA16", subfeed_breakers=["A2N225TT", "A2N225TT"])
    assert over["status"] == "error" and "400 A" in over["errors"][0]
    ok = bom(cat, family="AQU3", bus_amps=400, circuits=42, main="lug", end="subfeed",
             subfeed_kit="MBB36", subfeed_breakers=["XT4NU3225AFF000XXX", "XT4NU3150AFF000XXX"])
    assert ok["status"] == "ok"


def test_xt5_600_frame_not_offered_in_400a_kit(cat):
    opts = {o["code"] for o in cat.kit_breaker_options(cat.kit("main", "AQU3", 400, "MBM334"))}
    assert opts == {"XT5NU330ABFF000XXX", "XT5NU340ABFF000XXX", "XT5HU340ABFF000XXX",
                    "XT5NU340AFFF000XXX", "XT5HU340AFFF000XXX"}


def test_four_pole_thqb_subfeed(cat):
    r = bom(cat, family="AQU1", bus_amps=225, circuits=42, main="lug", end="subfeed",
            subfeed_kit="MB614", subfeed_breakers=["THQB21100", "THQB2160"])
    c = codes(r)
    assert c["MB614"] == 1 and c["THQB21100"] == 1 and c["THQB2160"] == 1


def test_subfeed_kit_cannot_be_main(cat):
    r = bom(cat, family="AQU3", bus_amps=400, circuits=42, main="breaker",
            main_kit="MBB36", main_breaker="XT4NU3225AFF000XXX")
    assert r["status"] == "error"


def test_mbm336_footnote_conflict_flagged(cat):
    r = bom(cat, family="ASU3", bus_amps=600, circuits=42, main="breaker",
            main_kit="MBM336", main_breaker="XT5HU360BBFF000XXX")
    assert r["status"] == "warn" and any("MBM336" in w for w in r["warnings"])


# ---- Steps 6-7 lugs and accessories ---------------------------------------------------

def test_main_and_feedthru_lugs_aggregate(cat):
    c = codes(bom(cat, family="AQU3", bus_amps=400, circuits=42, main="lug", end="feedthru"))
    assert c["MLA41"] == 2


def test_oversized_lugs(cat):
    c = codes(bom(cat, family="AEU3", bus_amps=225, circuits=42, main="lug", main_lug_size="oversized"))
    assert "MLA2" in c


def test_200_neutral(cat):
    assert "NKA" in codes(bom(cat, family="AQU3", bus_amps=225, circuits=42, main="lug", neutral_200=True))
    assert bom(cat, family="AQU3", bus_amps=600, circuits=42, main="lug", neutral_200=True)["status"] == "error"


def test_200_neutral_merged_cell_covers_oversized(cat):
    # p.11-24: the 200% neutral column is one merged cell per amp rating
    r = bom(cat, family="AQU3", bus_amps=225, circuits=42, main="lug", main_lug_size="oversized", neutral_200=True)
    assert codes(r)["NKA"] == 1 and r["status"] == "ok"
    r = bom(cat, family="AEU3", bus_amps=400, circuits=42, main="lug", main_lug_size="oversized", neutral_200=True)
    assert codes(r)["NK4A"] == 1 and r["status"] == "ok"


def test_200_neutral_feedthru_uses_nka4ft_with_warning(cat):
    r = bom(cat, family="AQU3", bus_amps=400, circuits=42, main="lug", end="feedthru", neutral_200=True)
    c = codes(r)
    assert "NKA4FT" in c and "NK4A" not in c and r["status"] == "warn"


def test_asu_isolated_ground_warns(cat):
    r = bom(cat, family="ASU3", bus_amps=225, circuits=42, main="lug", end="feedthru", isolated_ground=True)
    assert "EGS12" not in codes(r) and any("Isolated ground" in w for w in r["warnings"])


def test_asu_main_lug_without_feedthru_names_listed_interior(cat):
    r = bom(cat, family="ASU3", bus_amps=225, circuits=42, main="lug", end="none")
    assert r["status"] == "error" and "ASU3422MCXAXT1B4" in r["errors"][0]


def test_service_entrance(cat):
    c = codes(bom(cat, family="AQU3", bus_amps=225, circuits=42, main="breaker", service_entrance=True,
                  main_kit="MBA13", main_breaker="A2N225TT"))
    assert "BNDKT" in c and "A2P3SB1" in c
    c = codes(bom(cat, family="AQU3", bus_amps=400, circuits=42, main="breaker", service_entrance=True,
                  main_kit="MBM334", main_breaker="XT5NU340ABFF000XXX"))
    assert "BNDKT6" in c and "XT5P3SB1" in c


# ---- Step 8 branch breakers -----------------------------------------------------------

def test_branch_family_compatibility(cat):
    r = bom(cat, family="AEU3", bus_amps=225, circuits=42, main="lug",
            branches=[{"qty": 1, "code": "THQB1120"}])
    assert r["status"] == "error" and "RQ" in r["errors"][0]
    r = bom(cat, family="ASU3", bus_amps=225, circuits=42, main="lug", end="feedthru",
            branches=[{"qty": 1, "code": "TEY120"}])
    assert r["status"] == "error"


def test_branch_suffix_rules(cat):
    ok = bom(cat, family="AQU3", bus_amps=225, circuits=42, main="lug",
             branches=[{"qty": 2, "code": "THQB1115", "suffix": "DX"}])
    assert codes(ok)["THQB1115DX"] == 2 and ok["lines"][-1]["derived"] is True
    bad = bom(cat, family="AQU3", bus_amps=225, circuits=42, main="lug",
              branches=[{"qty": 1, "code": "THQB1120", "suffix": "DX"}])  # DX is 1115 only
    assert bad["status"] == "error"
    bad = bom(cat, family="AQU3", bus_amps=225, circuits=42, main="lug",
              branches=[{"qty": 1, "code": "THQB1130", "suffix": "GFT2"}])  # printed with no footnote
    assert bad["status"] == "error"


def test_branch_pole_count(cat):
    over = bom(cat, family="AQU3", bus_amps=225, circuits=30, main="lug",
               branches=[{"qty": 11, "code": "THQB32020"}])
    assert over["status"] == "error" and "33 poles" in over["errors"][0]
    fits = bom(cat, family="AQU3", bus_amps=225, circuits=30, main="lug",
               branches=[{"qty": 10, "code": "THQB32020"}])
    assert fits["status"] == "ok" and fits["summary"]["poles_used"] == 30


def test_one_phase_accepts_1_and_2_pole_branch(cat):
    # p.11-25: RQ breakers are 'for use with RQ panels (208Y/120 V AC 3-phase or 240 V AC 1-phase)'
    r = bom(cat, family="AQU1", bus_amps=225, circuits=42, main="lug",
            branches=[{"qty": 4, "code": "THQB2120"}, {"qty": 2, "code": "THHQB1120"}])
    assert r["status"] == "ok" and r["summary"]["poles_used"] == 10


def test_one_phase_rejects_3_pole_branch(cat):
    r = bom(cat, family="AQU1", bus_amps=225, circuits=42, main="lug",
            branches=[{"qty": 1, "code": "THQB32020"}])
    assert r["status"] == "error"


def test_export_options_is_json(cat):
    import json
    opts = cat.export_options()
    json.dumps(opts)
    assert all("breakers" in k and k["breakers"] for k in opts["kits"])
    assert opts["conflicts"]


# ---- drawing layout (presentation; mirrors SuperBox's layout block) -----------------

def test_layout_numbering_and_phases(cat):
    r = bom(cat, family="AQU3", bus_amps=225, circuits=42, main="breaker",
            main_kit="MBB33", main_breaker="XT4NU3225AFF000XXX",
            branches=[{"qty": 3, "code": "THQB1120"}, {"qty": 1, "code": "THQB32030"}])
    lay = r["layout"]
    assert lay["rows"] == 21 and lay["phase_seq"][:4] == ["A", "B", "C", "A"]
    left, right = lay["left"], lay["right"]
    # 1P breakers alternate left/right from the top: circuits 1, 2, 3; then the 3P goes on the right (rows 1-3)
    assert [b["circuits"] for b in left] == [[1], [3]]
    assert [b["circuits"] for b in right] == [[2], [4, 6, 8]]
    assert lay["main"]["kind"] == "breaker" and lay["main"]["breaker"] == "XT4NU3225AFF000XXX"
    assert lay["main"]["kit"] == "MBB33" and lay["main"]["lug"] == "KXT4CUAL2-3PC"
    assert lay["end"]["kind"] == "none" and not lay["overflow"]


def test_layout_one_phase_and_ends(cat):
    r = bom(cat, family="AQU1", bus_amps=225, circuits=30, main="lug", end="subfeed",
            subfeed_kit="MB614", subfeed_breakers=["THQB21100", "THQB2160"])
    lay = r["layout"]
    assert lay["rows"] == 15 and set(lay["phase_seq"]) == {"A", "B"}
    assert lay["main"] == {"kind": "lug", "lug": "MLA1", "wire_range": "Standard: 6-350 kcmil", "factory": False}
    assert lay["end"]["kit"] == "MB614" and [b["code"] for b in lay["end"]["breakers"]] == ["THQB21100", "THQB2160"]


def test_layout_absent_on_error(cat):
    assert "layout" not in bom(cat, family="AQU3", bus_amps=600, circuits=42, main="breaker")
