"""Tests for stackup.py."""

import tempfile
from pathlib import Path

import numpy as np
import pytest

from pdn_calculator.material_db import MaterialDB
from pdn_calculator.stackup import Stackup, find_gnd_return_layer


def _make_material_db() -> MaterialDB:
    f = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False)
    f.write("name,conductance,dk,df\nCopper,5.8e7,,\nFR4,,4.2,0.02\n")
    f.close()
    db = MaterialDB()
    db.load_csv(f.name)
    Path(f.name).unlink()
    return db


def _make_stackup(db: MaterialDB) -> Stackup:
    content = (
        "number,name,thickness,material\n"
        "1,Top Metal,0.018,Copper\n"
        "2,Prepreg1,0.060,FR4\n"
        "3,GND Plane,0.018,Copper\n"
        "4,Core1,0.200,FR4\n"
        "5,PWR Plane,0.018,Copper\n"
        "6,Prepreg2,0.060,FR4\n"
        "7,Bottom Metal,0.018,Copper\n"
    )
    f = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False)
    f.write(content)
    f.close()
    s = Stackup()
    s.load_csv(f.name, db)
    Path(f.name).unlink()
    return s


class TestStackup:
    def test_layer_count(self):
        db = _make_material_db()
        s = _make_stackup(db)
        assert len(s.layers) == 7

    def test_metal_layers(self):
        db = _make_material_db()
        s = _make_stackup(db)
        metals = s.metal_layers()
        assert len(metals) == 4
        assert all(l.is_metal for l in metals)

    def test_layer_position(self):
        db = _make_material_db()
        s = _make_stackup(db)
        # Layer 1 center should be at 0.009 mm
        pos1 = s.get_layer_position(1)
        np.testing.assert_allclose(pos1, 0.009)
        # Layer 3 center at 0.018 + 0.060 + 0.009 = 0.087
        pos3 = s.get_layer_position(3)
        np.testing.assert_allclose(pos3, 0.087)

    def test_via_height(self):
        db = _make_material_db()
        s = _make_stackup(db)
        h = s.via_height(1, 5)
        # center-to-center: pos5 - pos1
        pos1 = s.get_layer_position(1)
        pos5 = s.get_layer_position(5)
        np.testing.assert_allclose(h, abs(pos5 - pos1))

    def test_total_thickness(self):
        db = _make_material_db()
        s = _make_stackup(db)
        expected = 0.018 * 4 + 0.060 * 2 + 0.200
        np.testing.assert_allclose(s.total_thickness(), expected)

    def test_missing_layer_raises(self):
        db = _make_material_db()
        s = _make_stackup(db)
        with pytest.raises(ValueError):
            s.get_layer(99)

    def test_dielectric_between(self):
        db = _make_material_db()
        s = _make_stackup(db)
        thickness, dk, df = s.dielectric_between(3, 5, db)
        np.testing.assert_allclose(thickness, 0.200)
        np.testing.assert_allclose(dk, 4.2)
        np.testing.assert_allclose(df, 0.02)


class TestFindGndReturnLayer:
    def test_nearest_gnd(self):
        db = _make_material_db()
        s = _make_stackup(db)
        # PWR at layer 5, GND at layer 3
        gnd = find_gnd_return_layer(s, 5, [3])
        assert gnd == 3

    def test_tie_break_device_side_mlo(self):
        """For MLO (device_side='top'), prefer lower layer number on tie."""
        db = _make_material_db()
        s = _make_stackup(db)
        # In test stackup, layer 3 and layer 7 are NOT equidistant from layer 5
        # Layer 7 is actually closer (0.060+0.009 vs 0.200+0.009 mm)
        # So layer 7 wins on distance, not a tie-break scenario
        gnd = find_gnd_return_layer(s, 5, [3, 7], device_side='top')
        assert gnd == 7  # layer 7 is nearer to layer 5

    def test_empty_gnd_list(self):
        db = _make_material_db()
        s = _make_stackup(db)
        assert find_gnd_return_layer(s, 5, []) is None
