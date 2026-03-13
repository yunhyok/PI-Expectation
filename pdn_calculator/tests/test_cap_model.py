"""Tests for cap_model.py."""

import tempfile
from pathlib import Path

import numpy as np
import pytest

from pdn_calculator.cap_model import (
    _parse_spice_value, parse_spice_subckt, spice_to_impedance,
)


class TestParseSpiceValue:
    def test_plain_float(self):
        assert _parse_spice_value('100') == 100.0
        assert _parse_spice_value('1.5') == 1.5

    def test_pico(self):
        np.testing.assert_allclose(_parse_spice_value('100P'), 100e-12)

    def test_nano(self):
        np.testing.assert_allclose(_parse_spice_value('10N'), 10e-9)

    def test_micro(self):
        np.testing.assert_allclose(_parse_spice_value('4.7U'), 4.7e-6)

    def test_milli(self):
        np.testing.assert_allclose(_parse_spice_value('1.2M'), 1.2e-3)

    def test_kilo(self):
        np.testing.assert_allclose(_parse_spice_value('10K'), 10e3)

    def test_meg(self):
        np.testing.assert_allclose(_parse_spice_value('1MEG'), 1e6)

    def test_case_insensitive(self):
        np.testing.assert_allclose(_parse_spice_value('100p'), 100e-12)
        np.testing.assert_allclose(_parse_spice_value('10n'), 10e-9)

    def test_with_unit_suffix(self):
        # "100pF" → 100P (pico) with F unit stripped = 100e-12
        np.testing.assert_allclose(_parse_spice_value('100pF'), 100e-12)
        np.testing.assert_allclose(_parse_spice_value('1.5nH'), 1.5e-9)
        np.testing.assert_allclose(_parse_spice_value('10KOHM'), 10e3)


class TestParseSpiceSubckt:
    def _write_spice(self, content: str) -> Path:
        f = tempfile.NamedTemporaryFile(mode='w', suffix='.cir', delete=False)
        f.write(content)
        f.close()
        return Path(f.name)

    def test_simple_rlc(self):
        spice = """\
* Simple cap model
.SUBCKT CAP100NF 1 2
R1 1 3 0.01
L1 3 4 0.5N
C1 4 2 100N
.ENDS CAP100NF
"""
        path = self._write_spice(spice)
        result = parse_spice_subckt(path)
        assert result.name == 'CAP100NF'
        assert len(result.elements) == 3
        assert result.elements[0].type == 'R'
        np.testing.assert_allclose(result.elements[0].value, 0.01)
        assert result.elements[1].type == 'L'
        np.testing.assert_allclose(result.elements[1].value, 0.5e-9)
        assert result.elements[2].type == 'C'
        np.testing.assert_allclose(result.elements[2].value, 100e-9)
        np.testing.assert_allclose(result.capacitance, 100e-9)
        path.unlink()

    def test_no_subckt_raises(self):
        path = self._write_spice("* comment only\n")
        with pytest.raises(ValueError, match="No .SUBCKT"):
            parse_spice_subckt(path)
        path.unlink()

    def test_unsupported_construct_raises(self):
        spice = """\
.SUBCKT NESTED 1 2
X1 1 2 INNER
.ENDS NESTED
"""
        path = self._write_spice(spice)
        with pytest.raises(ValueError, match="Unsupported"):
            parse_spice_subckt(path)
        path.unlink()


class TestSpiceToImpedance:
    def test_series_rlc_resonance(self):
        """Series RLC should have minimum |Z| at resonance f = 1/(2*pi*sqrt(LC))."""
        from pdn_calculator.cap_model import SpiceElement

        R = 0.01
        L_val = 1e-9   # 1 nH
        C_val = 100e-9  # 100 nF
        elements = [
            SpiceElement('R', R, ('1', '2')),
            SpiceElement('L', L_val, ('2', '3')),
            SpiceElement('C', C_val, ('3', '4')),
        ]

        f_res = 1 / (2 * np.pi * np.sqrt(L_val * C_val))
        freq = np.logspace(4, 10, 1000)
        Z = spice_to_impedance(elements, freq)

        # Find minimum |Z|
        idx_min = np.argmin(np.abs(Z))
        f_min = freq[idx_min]

        # Should be near the analytical resonance
        np.testing.assert_allclose(f_min, f_res, rtol=0.05)

        # At resonance, |Z| ≈ R
        np.testing.assert_allclose(np.abs(Z[idx_min]), R, rtol=0.1)

    def test_pure_capacitor(self):
        """Pure capacitor: Z = 1/(j*omega*C)."""
        from pdn_calculator.cap_model import SpiceElement

        C_val = 1e-6
        elements = [SpiceElement('C', C_val, ('1', '2'))]
        freq = np.array([1e6])
        Z = spice_to_impedance(elements, freq)

        expected = 1.0 / (1j * 2 * np.pi * 1e6 * C_val)
        np.testing.assert_allclose(Z[0], expected, rtol=1e-10)
