"""TEY / FB / A2 branch resolution (1- and 2-pole, phase-specific)."""

import pytest

from superbox_bom.engine import Breaker, resolve_breaker
from superbox_bom.errors import FactoryAssemblyRequired


@pytest.mark.parametrize("frame,poles,amps,rating,phase,code", [
    ("TEY", 1, 20, "D", "A", "TEYADED0AAXXXXXX"),
    ("TEY", 1, 20, "L", "C", "TEYALED0CAXXXXXX"),
    ("TEY", 2, 40, "D", "BC", "TEYADFHBCBXXXXXX"),
    ("TEY", 2, 125, "D", "AC", "TEYADFSACDXXXXXX"),
    ("FB", 1, 20, "V", "A", "NEFBV16TE020R2A"),
    ("FB", 1, 20, "H", "C", "NEFBH16TE020R2C"),
    ("FB", 2, 100, "V", "BC", "NEFBV26TE100R2BC"),
    ("A2", 2, 125, "A", "AB", "A2A2125ABDXXXX"),
    ("A2", 2, 200, "N", "AC", "A2N2200ACDXXXX"),
    ("A2", 2, 250, "N", "AB", "A2N2250ABDXXXX"),
])
def test_resolve_phase_specific(catalog, frame, poles, amps, rating, phase, code):
    b = Breaker(frame=frame, poles=poles, amps=amps, int_rating=rating, phase=phase)
    assert resolve_breaker(b, catalog)["ordering_code"] == code


def test_phase_required_to_disambiguate(catalog):
    # without phase, the three phase variants are ambiguous
    from superbox_bom.errors import CatalogError
    b = Breaker(frame="TEY", poles=1, amps=20, int_rating="D")
    with pytest.raises(CatalogError):
        resolve_breaker(b, catalog)


def test_a2_250_has_no_al_lug(catalog):
    b = Breaker(frame="A2", poles=2, amps=250, int_rating="N", phase="AB")
    row = resolve_breaker(b, catalog)
    assert row["al_load_lug"] is None
    assert row["load_lug"] == "1-250"


def test_unknown_phase_refused(catalog):
    # FB only comes in 20A (1P); a bogus amp -> factory-assembled
    b = Breaker(frame="FB", poles=1, amps=50, int_rating="N", phase="A")
    with pytest.raises(FactoryAssemblyRequired):
        resolve_breaker(b, catalog)


# ---- "any phase": spread evenly over the phases the catalog offers ----------

@pytest.mark.parametrize("frame,poles,amps,rating,qty,expected", [
    ("TEY", 1, 20, "H", 30, [("A", 10), ("B", 10), ("C", 10)]),
    ("TEY", 1, 20, "D", 31, [("A", 11), ("B", 10), ("C", 10)]),
    ("TEY", 1, 20, "L", 2, [("A", 1), ("B", 1)]),
    ("TEY", 2, 40, "D", 6, [("AB", 2), ("BC", 2), ("AC", 2)]),
    ("FB", 1, 20, "V", 7, [("A", 3), ("B", 2), ("C", 2)]),
    ("FB", 2, 100, "V", 3, [("AB", 1), ("BC", 1), ("AC", 1)]),
    ("A2", 2, 125, "A", 5, [("AB", 3), ("AC", 2)]),      # A2 is listed AB/AC only
])
def test_any_phase_split(catalog, frame, poles, amps, rating, qty, expected):
    from superbox_bom.engine import split_any_phase
    b = Breaker(frame=frame, poles=poles, amps=amps, int_rating=rating, qty=qty)
    out = split_any_phase(b, catalog)
    assert [(o.phase, o.qty) for o in out] == expected
    for o in out:                                   # every piece resolves to one part
        assert resolve_breaker(o, catalog)["phase"] == o.phase


def test_any_phase_single_variant_unchanged(catalog):
    from superbox_bom.engine import split_any_phase
    b = Breaker(frame="A2", poles=2, amps=250, int_rating="N", qty=4)  # AB only
    out = split_any_phase(b, catalog)
    assert len(out) == 1 and out[0].phase is None and out[0].qty == 4
    assert resolve_breaker(out[0], catalog)["ordering_code"] == "A2N2250ABDXXXX"


def test_any_phase_in_bom(catalog):
    from superbox_bom.engine import Spec, assemble_bom
    spec = Spec(panel_amps=1200, main_type="MLO", enclosure="NEMA1",
                branches=[Breaker(frame="TEY", poles=1, amps=20, int_rating="H", qty=30)])
    res = assemble_bom(spec, catalog)
    assert res["status"] == "ok", res
    lines = {l.part_number: l.qty for l in res["bom"] if l.item == "Branch breaker"}
    assert lines == {"TEYAHED0AAXXXXXX": 10, "TEYAHED0BAXXXXXX": 10, "TEYAHED0CAXXXXXX": 10}
    assert spec.branches[0].phase is None and spec.branches[0].qty == 30   # caller's spec untouched


# ---- drawing layout ---------------------------------------------------------

def _layout(catalog, branches, **kw):
    from superbox_bom.engine import assemble_bom, spec_from_dict
    d = {"panel_amps": 1200, "main_type": "MLO", "enclosure": "NEMA1", "branches": branches}
    d.update(kw)
    res = assemble_bom(spec_from_dict(d), catalog)
    assert res["status"] == "ok", res
    return res["validation"]["layout"]


def test_layout_balances_sides_and_mixes_phases(catalog):
    lay = _layout(catalog, [{"frame": "TEY", "poles": 1, "amps": 20, "int_rating": "H", "qty": 30}])
    left = sum(i["xspace"] for i in lay["left"]); right = sum(i["xspace"] for i in lay["right"])
    assert (left, right) == (15, 15)
    for side in ("left", "right"):
        phases = [i["phase"] for i in lay[side]]
        assert set(phases) == {"A", "B", "C"}
        assert phases[:3] == ["A", "B", "C"]          # rotates down the side


def test_layout_xt1_groups_carry_their_breakers(catalog):
    lay = _layout(catalog, [{"frame": "XT1", "poles": 3, "amps": 60, "int_rating": "H", "qty": 7},
                            {"frame": "TEY", "poles": 1, "amps": 20, "int_rating": "H", "qty": 3}])
    groups = [i for s in ("left", "right") for i in lay[s] if i["frame"] == "XT1"]
    assert sorted(len(g["members"]) for g in groups) == [2, 5]
    assert all(m["amps"] == 60 and m["poles"] == 3 for g in groups for m in g["members"])


def test_layout_big_frames_on_top(catalog):
    lay = _layout(catalog, [{"frame": "TEY", "poles": 1, "amps": 20, "int_rating": "H", "qty": 2},
                            {"frame": "XT5", "poles": 3, "amps": 400, "int_rating": "H", "trip_unit": "TMA", "qty": 1}],
                  panel_amps=600)
    assert lay["left"][0]["frame"] == "XT5"
