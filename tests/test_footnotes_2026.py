"""Rules added/changed in the 10/2026 BuyLog edition (pp.11-77..11-81)."""

from superbox_bom.engine import Breaker, Spec, assemble_bom, frame_xspace, spec_from_dict


# ---- 11-80 fn1/fn2: XT2 / XT4 with COMs +1X ----

def test_xt2_xt4_coms_plus_one(catalog):
    assert frame_xspace("XT2", 3, catalog, has_coms=True) == 4
    assert frame_xspace("XT4", 3, catalog, has_coms=True) == 4
    assert frame_xspace("XT2", 3, catalog) == 3
    assert frame_xspace("XT4", 3, catalog) == 3


def test_coms_does_not_change_other_frames(catalog):
    assert frame_xspace("XT5", 3, catalog, has_coms=True) == 4
    assert frame_xspace("XT7", 3, catalog, has_coms=True) == 6


def test_coms_flows_through_bom(catalog):
    base = dict(panel_amps=600, main_type="MLO", enclosure="NEMA1",
                branches=[{"frame": "XT4", "poles": 3, "amps": 250, "int_rating": "H",
                           "trip_unit": "TMF", "qty": 2}])
    plain = assemble_bom(spec_from_dict(base), catalog)["validation"]["xspace"]["total"]
    base["branches"][0]["coms"] = True
    withc = assemble_bom(spec_from_dict(base), catalog)["validation"]["xspace"]["total"]
    assert withc == plain + 2


# ---- 11-81 fn4: GF-on-main SuperBox needs XT7 Ekip Touch LSIG or higher ----

def _gf_spec(trip_unit, enclosure="NEMA1"):
    return Spec(panel_amps=1200, main_type="MCB-GF", enclosure=enclosure,
                main=Breaker(frame="XT7", poles=3, amps=1200, int_rating="H", trip_unit=trip_unit))


def test_gf_sku_accepts_touch_lsig_main(catalog):
    for enc, sku in (("NEMA1", "RNSB12G9645A"), ("NEMA3R", "RNSB12G9645R")):
        r = assemble_bom(_gf_spec("Ekip Touch LSIG", enc), catalog)
        assert r["status"] == "ok", r.get("reason")
        assert r["validation"]["selected_superbox"] == sku


def test_gf_sku_rejects_lsi_main(catalog):
    for tu in ("Ekip Touch LSI", "Ekip DIP LSI"):
        r = assemble_bom(_gf_spec(tu), catalog)
        assert r["status"] == "error"
        assert "11-81" in r["reason"] and "LSIG" in r["reason"]


# ---- 11-78 fn4: RELT needs an XT7 with Ekip Touch or above ----

def _relt_spec(main):
    return Spec(panel_amps=1200, main_type="MCB", enclosure="NEMA1", main=main,
                accessories=[{"kind": "relt", "type": "kit", "volts": "480"}])


def test_relt_with_touch_xt7_ok(catalog):
    r = assemble_bom(_relt_spec(Breaker(frame="XT7", poles=3, amps=1200, int_rating="H",
                                        trip_unit="Ekip Touch LSI")), catalog)
    assert r["status"] == "ok", r.get("reason")
    assert "RT04B" in {l.part_number for l in r["bom"]}


def test_relt_with_dip_xt7_rejected(catalog):
    r = assemble_bom(_relt_spec(Breaker(frame="XT7", poles=3, amps=1200, int_rating="H",
                                        trip_unit="Ekip DIP LSI")), catalog)
    assert r["status"] == "error"
    assert "RELT" in r["reason"] and "11-78" in r["reason"]


def test_relt_without_xt7_rejected(catalog):
    r = assemble_bom(_relt_spec(Breaker(frame="XT5", poles=3, amps=600, int_rating="H",
                                        trip_unit="Ekip DIP LSI")), catalog)
    assert r["status"] == "error"


# ---- 11-77: A2N2125ABDXXXX prints 'A (10 kA)' -> visible warning ----

def test_a2n2125abd_warns(catalog):
    spec = Spec(panel_amps=600, main_type="MLO", enclosure="NEMA1",
                branches=[Breaker(frame="A2", poles=2, amps=125, int_rating="N", phase="AB")])
    r = assemble_bom(spec, catalog)
    assert r["status"] == "ok"
    assert "A2N2125ABDXXXX" in {l.part_number for l in r["bom"]}
    assert any("A2N2125ABDXXXX" in f and "10 kA" in f for f in r["validation"]["flags"])


def test_other_a2_no_warning(catalog):
    spec = Spec(panel_amps=600, main_type="MLO", enclosure="NEMA1",
                branches=[Breaker(frame="A2", poles=2, amps=125, int_rating="N", phase="AC")])
    r = assemble_bom(spec, catalog)
    assert r["status"] == "ok"
    assert not any("A2N2125" in f for f in r["validation"]["flags"])


# ---- page refs point at the 10/2026 edition ----

def test_bom_page_refs_are_new_edition(catalog):
    spec = Spec(panel_amps=600, main_type="MLO", enclosure="NEMA1",
                branches=[Breaker(frame="XT1", poles=3, amps=100, int_rating="N", qty=2)])
    r = assemble_bom(spec, catalog)
    pages = {l.item: l.page for l in r["bom"]}
    assert pages["SuperBox enclosure+interior"] == "11-81"
    assert pages["Branch breaker"] == "11-73"
    assert pages["XT1 mounting rail"] == "11-78"


# ---- verifier round 1 fixes ----

def test_relt_rows_cite_11_78(catalog):
    r = assemble_bom(_relt_spec(Breaker(frame="XT7", poles=3, amps=1200, int_rating="H",
                                        trip_unit="Ekip Touch LSI")), catalog)
    assert {l.page for l in r["bom"] if l.part_number == "RT04B"} == {"11-78"}


def test_xt5_to_xt7_left_only_everywhere(catalog):
    for oc in ("40in_offset", "45in_offset"):
        assert {"XT5", "XT6", "XT7"} <= catalog.left_only_frames(oc)


def test_xt6_xt7_refused_in_40in_box(catalog):
    for frame, amps, tu in (("XT6", 800, "TMA"), ("XT7", 1200, "Ekip DIP LSI")):
        spec = Spec(panel_amps=600, main_type="MLO", enclosure="NEMA3R",
                    branches=[Breaker(frame=frame, poles=3, amps=amps, int_rating="H",
                                      trip_unit=tu, qty=2)])
        r = assemble_bom(spec, catalog)
        assert r["status"] == "refused"
        assert frame in r["reason"] and "wire-bend" in r["reason"]


def test_xt6_ok_and_left_in_45in_box(catalog):
    spec = Spec(panel_amps=800, main_type="MLO", enclosure="NEMA1",
                branches=[Breaker(frame="XT6", poles=3, amps=800, int_rating="H", trip_unit="TMA")])
    r = assemble_bom(spec, catalog)
    assert r["status"] == "ok"
    assert all(i["frame"] != "XT6" for i in r["validation"]["layout"]["right"])


def test_plain_and_xt1_blank_resolve(catalog):
    from superbox_bom.engine import resolve_panel_accessory
    assert resolve_panel_accessory({"kind": "blank", "width": 1, "filler": False}, catalog)["code"] == "SR01BB"
    assert resolve_panel_accessory({"kind": "blank", "width": 1, "filler": False, "frame": "XT1"},
                                   catalog)["code"] == "SRT1BB"


def test_right_side_xt1_rail_warning(catalog):
    # 7 XT1 in a 600 A MLO box (12+12X): groups 5+2 = 11+5X -> one group must go right
    spec = Spec(panel_amps=600, main_type="MLO", enclosure="NEMA1",
                branches=[Breaker(frame="XT1", poles=3, amps=100, int_rating="N", qty=7)])
    r = assemble_bom(spec, catalog)
    assert r["status"] == "ok"
    right = [i for i in r["validation"]["layout"]["right"] if i["frame"] == "XT1"]
    flagged = any("RIGHT side" in f and "BR" in f for f in r["validation"]["flags"])
    assert right and flagged


def test_fb_2pole_warns(catalog):
    spec = Spec(panel_amps=600, main_type="MLO", enclosure="NEMA1",
                branches=[Breaker(frame="FB", poles=2, amps=100, int_rating="V", phase="AB")])
    r = assemble_bom(spec, catalog)
    assert r["status"] == "ok"
    assert any("NEFBV26TE100R2AB" in f and "240 V" in f for f in r["validation"]["flags"])


def test_single_xt1_goes_left_without_rail_warning(catalog):
    spec = Spec(panel_amps=600, main_type="MLO", enclosure="NEMA1",
                branches=[Breaker(frame="XT1", poles=3, amps=100, int_rating="N")])
    r = assemble_bom(spec, catalog)
    assert r["status"] == "ok"
    assert not [i for i in r["validation"]["layout"]["right"] if i["frame"] == "XT1"]
    assert not any("RIGHT side" in f for f in r["validation"]["flags"])
