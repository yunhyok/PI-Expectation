"""Tests for material_db.py."""

import tempfile
from pathlib import Path

import pytest

from pdn_calculator.material_db import MaterialDB, Material


class TestMaterialDB:
    def _write_csv(self, content: str) -> Path:
        f = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False)
        f.write(content)
        f.close()
        return Path(f.name)

    def test_load_and_classify(self):
        csv = "name,conductance,dk,df\nCopper,5.8e7,,\nFR4,,4.2,0.02\n"
        path = self._write_csv(csv)
        db = MaterialDB()
        db.load_csv(path)

        assert len(db) == 2
        assert db.get('Copper').is_metal
        assert not db.get('Copper').is_dielectric
        assert db.get('FR4').is_dielectric
        assert not db.get('FR4').is_metal
        path.unlink()

    def test_dielectric_with_conductor(self):
        """conductance + dk/df present → dielectric."""
        csv = "name,conductance,dk,df\nPrepreg_fill,3.5e7,3.8,0.015\n"
        path = self._write_csv(csv)
        db = MaterialDB()
        db.load_csv(path)
        mat = db.get('Prepreg_fill')
        assert mat.is_dielectric
        assert not mat.is_metal
        assert mat.conductance == 3.5e7
        path.unlink()

    def test_missing_material_raises(self):
        db = MaterialDB()
        with pytest.raises(KeyError):
            db.get('NonExistent')

    def test_metals_and_dielectrics_lists(self):
        csv = "name,conductance,dk,df\nCu,5.8e7,,\nAg,6.3e7,,\nFR4,,4.2,0.02\n"
        path = self._write_csv(csv)
        db = MaterialDB()
        db.load_csv(path)
        assert len(db.metals()) == 2
        assert len(db.dielectrics()) == 1
        path.unlink()
