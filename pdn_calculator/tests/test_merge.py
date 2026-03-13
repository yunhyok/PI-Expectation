"""Tests for merge.py."""

import numpy as np
import pytest

from pdn_calculator.merge import (
    z_to_abcd, abcd_to_z, series_impedance_abcd, cascade_abcd, merge_mlo_pcb,
)


class TestABCDConversion:
    def test_roundtrip(self):
        """Z → ABCD → Z should be identity."""
        n_freq = 5
        z = np.zeros((n_freq, 2, 2), dtype=complex)
        z[:, 0, 0] = 100 + 10j
        z[:, 0, 1] = 50 + 5j
        z[:, 1, 0] = 50 + 5j
        z[:, 1, 1] = 80 + 8j

        abcd = z_to_abcd(z)
        z_back = abcd_to_z(abcd)
        np.testing.assert_allclose(z_back, z, rtol=1e-10)

    def test_series_impedance(self):
        """Series Z element: ABCD = [[1, Z], [0, 1]]."""
        z_s = np.array([50 + 10j, 100 + 20j])
        abcd = series_impedance_abcd(z_s)
        np.testing.assert_allclose(abcd[:, 0, 0], 1.0)
        np.testing.assert_allclose(abcd[:, 0, 1], z_s)
        np.testing.assert_allclose(abcd[:, 1, 0], 0.0)
        np.testing.assert_allclose(abcd[:, 1, 1], 1.0)


class TestCascade:
    def test_two_series_elements(self):
        """Two series impedances → total series impedance."""
        z1 = np.array([30 + 0j])
        z2 = np.array([70 + 0j])
        abcd1 = series_impedance_abcd(z1)
        abcd2 = series_impedance_abcd(z2)
        abcd_total = cascade_abcd([abcd1, abcd2])
        # Total: [[1, Z1+Z2], [0, 1]]
        np.testing.assert_allclose(abcd_total[:, 0, 1], z1 + z2, rtol=1e-10)


class TestMerge:
    def test_simple_merge(self):
        """Merge two simple 2-port Z-matrices with zero LGA impedance."""
        n_freq = 3
        freq = np.array([1e6, 100e6, 1e9])

        # Simple series impedance Z-matrices
        z_mlo = np.zeros((n_freq, 2, 2), dtype=complex)
        z_mlo[:, 0, 0] = 10 + 1j
        z_mlo[:, 0, 1] = 5 + 0.5j
        z_mlo[:, 1, 0] = 5 + 0.5j
        z_mlo[:, 1, 1] = 10 + 1j

        z_pcb = np.zeros((n_freq, 2, 2), dtype=complex)
        z_pcb[:, 0, 0] = 20 + 2j
        z_pcb[:, 0, 1] = 10 + 1j
        z_pcb[:, 1, 0] = 10 + 1j
        z_pcb[:, 1, 1] = 20 + 2j

        z_lga = np.zeros(n_freq, dtype=complex)  # zero LGA impedance

        Z11 = merge_mlo_pcb(z_mlo, z_pcb, z_lga, freq)
        assert Z11.shape == (n_freq,)
        assert np.all(np.isfinite(Z11))

    def test_lga_adds_impedance(self):
        """Adding LGA impedance should increase |Z11|."""
        n_freq = 1
        freq = np.array([1e6])

        z_mlo = np.zeros((n_freq, 2, 2), dtype=complex)
        z_mlo[:, 0, 0] = 10
        z_mlo[:, 0, 1] = 5
        z_mlo[:, 1, 0] = 5
        z_mlo[:, 1, 1] = 10

        z_pcb = z_mlo.copy()

        z_lga_zero = np.zeros(n_freq, dtype=complex)
        z_lga_nonzero = np.array([5 + 1j])

        Z11_no_lga = merge_mlo_pcb(z_mlo, z_pcb, z_lga_zero, freq)
        Z11_with_lga = merge_mlo_pcb(z_mlo, z_pcb, z_lga_nonzero, freq)

        assert np.abs(Z11_with_lga[0]) > np.abs(Z11_no_lga[0])
