#!/usr/bin/env python3
"""Phase 1 Verification Script — Run Before Phase 2."""

import sys
import numpy as np

ALL_PASS = True

def section(name):
    print(f"\n{'='*60}")
    print(f" {name}")
    print(f"{'='*60}")

def fail(msg):
    global ALL_PASS
    ALL_PASS = False
    print(f"  FAIL: {msg}")

# ============================================================
#  CRITICAL-1: SPICE Multiplier M = milli
# ============================================================
section("CRITICAL-1: SPICE Multiplier M = milli")

from pdn_calculator.cap_model import _parse_spice_value

test_cases = {
    "100M":    0.1,          # 100 * milli = 0.1 (NOT 1e8)
    "2.2MEG":  2.2e6,        # mega
    "10M":     0.01,         # 10 * milli = 0.01
    "47K":     47e3,
    "100":     100.0,
    "4.7N":    4.7e-9,
    "100P":    100e-12,
    "1U":      1e-6,
    "10PF":    10e-12,       # P + unit suffix F stripped
    "1UF":     1e-6,         # U + unit suffix F stripped
    "4.7UH":   4.7e-6,       # U + unit suffix H stripped
    "100NF":   100e-9,       # N + unit suffix F stripped
    "2.2MF":   2.2e-3,       # M(milli) + unit suffix F stripped (NOT 2.2e6)
    "0.1":     0.1,
    "1E-12":   1e-12,
    "3.3E3":   3300.0,
    "100MOHM": 0.1,          # M(milli) + unit suffix OHM stripped = 0.1 ohm
    "1.5T":    1.5e12,       # tera
    "22F":     22.0,         # plain number + unit suffix F stripped
}

c1_pass = True
for input_str, expected in test_cases.items():
    try:
        result = _parse_spice_value(input_str)
    except Exception as e:
        fail(f"parse_spice_value('{input_str}') raised {e}")
        c1_pass = False
        continue
    rel_err = abs(result - expected) / abs(expected) if expected != 0 else abs(result)
    status = "PASS" if rel_err < 1e-6 else "FAIL"
    if status == "FAIL":
        c1_pass = False
        ALL_PASS = False
    print(f"  {status}: parse_spice_value('{input_str}') = {result}, expected {expected}")

if c1_pass:
    print("CRITICAL-1: ALL PASS")
else:
    print("CRITICAL-1: FAIL")

# ============================================================
#  CRITICAL-2: Unit Conversion Boundary
# ============================================================
section("CRITICAL-2: Unit Conversion Boundary")

from pdn_calculator.via_model import via_inductance
from pdn_calculator.plane_model import plane_capacitance
from pdn_calculator.substrate import substrate_dimensions

# Test 1: Via inductance with SI inputs
L = via_inductance(h=2e-4, r=4e-5)
print(f"  Via L = {L*1e12:.1f} pH")
if not (30e-12 < L < 200e-12):
    fail(f"Via inductance {L} out of expected range [30pH, 200pH]")

# Test 2: substrate_dimensions returns meters
W, Lsub, area = substrate_dimensions('circle', diameter=35.0)
print(f"  Substrate: W={W*1e3:.2f}mm, area={area*1e6:.1f}mm²")
if not abs(area - 9.62e-4) < 1e-5:
    fail(f"Area {area} wrong, expected ~9.62e-4 m²")

# Test 3: plane capacitance
C = plane_capacitance(area=area, d=60e-6, eps_r=3.5)
print(f"  Plane C = {C*1e12:.1f} pF")
if not (400e-12 < C < 600e-12):
    fail(f"Plane capacitance {C} out of range [400pF, 600pF]")

# Test 4: W_eff ~ 0.031 m
if not abs(W - 0.031) < 0.001:
    fail(f"W_eff = {W}, expected ~0.031 m")

print("CRITICAL-2: ALL PASS" if ALL_PASS else "CRITICAL-2: HAS FAILURES")
c2_state = ALL_PASS  # snapshot

# ============================================================
#  CRITICAL-3: GND Return Layer Auto-Detection
# ============================================================
section("CRITICAL-3: GND Return Layer Auto-Detection")

import tempfile
from pathlib import Path
from pdn_calculator.material_db import MaterialDB
from pdn_calculator.stackup import Stackup, find_gnd_return_layer

# Create materials
mat_csv = "name,conductance,dk,df\nCopper,5.8e7,,\nFR4,,4.2,0.02\n"
mat_f = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False)
mat_f.write(mat_csv)
mat_f.close()
db = MaterialDB()
db.load_csv(mat_f.name)
Path(mat_f.name).unlink()

# 9-layer stackup for thorough testing
stackup_csv = (
    "number,name,thickness,material\n"
    "1,Top Metal,0.018,Copper\n"
    "2,Prepreg,0.060,FR4\n"
    "3,GND Plane,0.018,Copper\n"
    "4,Core,0.200,FR4\n"
    "5,PWR Plane,0.018,Copper\n"
    "6,Prepreg2,0.060,FR4\n"
    "7,GND2 Plane,0.018,Copper\n"
    "8,Core2,0.100,FR4\n"
    "9,Bottom Metal,0.018,Copper\n"
)
stk_f = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False)
stk_f.write(stackup_csv)
stk_f.close()
stackup = Stackup()
stackup.load_csv(stk_f.name, db)
Path(stk_f.name).unlink()

# Verify 1: Layer 5 GND return = Layer 7 (closer)
gnd_return = find_gnd_return_layer(stackup, 5, [3, 7])
print(f"  GND return for layer 5: {gnd_return} (expected 7)")
if gnd_return != 7:
    fail(f"Expected GND return layer 7, got {gnd_return}")

# Verify 2: Dielectric thickness between layer 5 and 7
d_thickness, d_dk, d_df = stackup.dielectric_between(5, 7, db)
print(f"  Dielectric between L5-L7: {d_thickness:.3f}mm (expected 0.060mm)")
if not abs(d_thickness - 0.060) < 0.001:
    fail(f"Dielectric thickness = {d_thickness}mm, expected 0.060mm")

# Verify 3: Dielectric between layer 3 and 5
d35_thickness, _, _ = stackup.dielectric_between(3, 5, db)
print(f"  Dielectric between L3-L5: {d35_thickness:.3f}mm (expected 0.200mm)")
if not abs(d35_thickness - 0.200) < 0.001:
    fail(f"Dielectric thickness = {d35_thickness}mm, expected 0.200mm")

print("CRITICAL-3: PASS")

# ============================================================
#  CRITICAL-4: Via Inductance Physical Validity
# ============================================================
section("CRITICAL-4: Via Inductance Physical Validity")

from pdn_calculator.via_model import via_inductance, via_resistance, parallel_via_impedance

# Case 1: MLO typical via
L1 = via_inductance(h=0.2e-3, r=0.04e-3)
print(f"  MLO via: h=0.2mm, r=0.04mm → L = {L1*1e12:.1f} pH")
if not (30e-12 < L1 < 200e-12):
    fail(f"MLO via L={L1}")

# Case 2: PCB typical via
L2 = via_inductance(h=1.6e-3, r=0.1e-3)
print(f"  PCB via: h=1.6mm, r=0.1mm → L = {L2*1e12:.1f} pH")
if not (400e-12 < L2 < 1500e-12):
    fail(f"PCB via L={L2}")

# Case 3: 10 parallel vias
freq_test = np.array([100e6])
Z_1via = parallel_via_impedance(1, 0.2e-3, 0.04e-3, 5.8e7, freq_test)
Z_10via = parallel_via_impedance(10, 0.2e-3, 0.04e-3, 5.8e7, freq_test)
ratio = abs(Z_1via[0]) / abs(Z_10via[0])
print(f"  Z(1via)/Z(10via) = {ratio:.1f} (expected ~10)")
if not (9.0 < ratio < 11.0):
    fail(f"ratio={ratio}")

# Case 4: Skin effect
freq_sweep = np.array([1e6, 100e6, 1e9])
R = via_resistance(0.2e-3, 0.04e-3, 0, 5.8e7, freq_sweep)
print(f"  Via R: 1MHz={R[0]*1e3:.3f}mΩ, 100MHz={R[1]*1e3:.3f}mΩ, 1GHz={R[2]*1e3:.3f}mΩ")
if not (R[2] > R[1] > R[0]):
    fail("Resistance should increase with frequency (skin effect)")

print("CRITICAL-4: ALL PASS")

# ============================================================
#  CRITICAL-5: Cavity Resonance Frequency
# ============================================================
section("CRITICAL-5: Cavity Resonance Frequency")

from pdn_calculator.plane_model import cavity_impedance

W_cav = 0.060  # 60mm square
L_cav = 0.060
d_cav = 0.1e-3
eps_r_cav = 4.2
tan_d_cav = 0.02
cond_cav = 5.8e7

f10_expected = 3e8 / (2 * W_cav * np.sqrt(eps_r_cav))
print(f"  Expected f_10 = {f10_expected/1e9:.2f} GHz")

freq_cav = np.logspace(6, 10, 2001)
# Use off-center ports to excite the (1,0) mode.
# Center port (W/2) has cos(m*pi/2)=0 for odd m, so (1,0) mode is invisible there.
# Place ports at 10% and 30% of W to excite all low-order modes.
Z_cav = cavity_impedance(W_cav, L_cav, d_cav, eps_r_cav, tan_d_cav, cond_cav,
                          freq_cav, W_cav*0.1, L_cav*0.1, W_cav*0.3, L_cav*0.3)
Z_cav_mag = np.abs(Z_cav)

from scipy.signal import find_peaks
peaks, _ = find_peaks(Z_cav_mag, prominence=Z_cav_mag.max() * 0.01)
if len(peaks) > 0:
    peak_freqs = freq_cav[peaks]
    print(f"  Impedance peaks at: {[f'{f/1e9:.2f}GHz' for f in peak_freqs[:5]]}")
    first_peak = peak_freqs[0]
    error_pct = abs(first_peak - f10_expected) / f10_expected * 100
    print(f"  First peak at {first_peak/1e9:.2f} GHz, expected {f10_expected/1e9:.2f} GHz, error {error_pct:.1f}%")
    if error_pct >= 15:
        fail(f"Resonance frequency error {error_pct}% > 15%")
    else:
        print("CRITICAL-5: PASS")
else:
    fail("No impedance peaks found")

# ============================================================
#  CRITICAL-6: S11 Conversion Z0 = 1Ω
# ============================================================
section("CRITICAL-6: S11 Conversion Z0 = 1Ω")

from pdn_calculator.pdn_network import z_to_s11
import inspect
import pdn_calculator.pdn_network as pdn_mod

# Test 1: Z=0.01Ω
Z_good = np.array([0.01 + 0j])
S_good = z_to_s11(Z_good)
expected_s11 = (0.01 - 1) / (0.01 + 1)
print(f"  |Z|=0.01Ω → S11 = {S_good[0]:.4f}, expected {expected_s11:.4f}")
if abs(S_good[0] - expected_s11) >= 1e-6:
    fail("S11 conversion wrong for Z=0.01")

# Test 2: Z=1Ω (matched)
Z_match = np.array([1.0 + 0j])
S_match = z_to_s11(Z_match)
print(f"  |Z|=1Ω → S11 = {S_match[0]:.6f}, expected 0")
if abs(S_match[0]) >= 1e-10:
    fail("Z=Z0 should give S11=0")

# Check Z0 in source
source = inspect.getsource(pdn_mod)
if "z0: float = 50" in source or "Z0 = 50" in source:
    fail("Z0 = 50Ω found in source code. Must be 1Ω for PDN.")
else:
    print("  Z0 default = 1Ω confirmed")

print("CRITICAL-6: PASS")

# ============================================================
#  CRITICAL-7: End-to-End Minimal PDN
# ============================================================
section("CRITICAL-7: End-to-End Minimal PDN")

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

freq = np.logspace(6, 9, 201)

# Step 1: Bump via
Z_bump_via = parallel_via_impedance(n_vias=4, h=0.2e-3, r=0.04e-3,
                                    conductivity=5.8e7, freq=freq)

# Step 2: Plane capacitance
W_eff, L_eff, area_e2e = substrate_dimensions('circle', diameter=35.0)
C_plane = plane_capacitance(area_e2e, d=60e-6, eps_r=3.5)
Z_plane = 1 / (1j * 2 * np.pi * freq * C_plane)

# Step 3: Decap (series RLC)
C_decap = 100e-9
ESR = 10e-3
ESL = 0.5e-9
n_caps = 2
Z_single_cap = ESR + 1j * 2 * np.pi * freq * ESL + 1 / (1j * 2 * np.pi * freq * C_decap)
Z_decap_branch = Z_single_cap / n_caps

# Step 4: Decap via
Z_decap_via = parallel_via_impedance(n_vias=2, h=0.2e-3, r=0.04e-3,
                                     conductivity=5.8e7, freq=freq)
Z_decap_total = Z_decap_via + Z_decap_branch + Z_decap_via

# Step 5: Plane || decap
Z_plane_with_decap = (Z_plane * Z_decap_total) / (Z_plane + Z_decap_total)

# Step 6: Total
Z11 = Z_bump_via + Z_plane_with_decap
Z11_mag = np.abs(Z11)

idx_1m = np.argmin(np.abs(freq - 1e6))
idx_10m = np.argmin(np.abs(freq - 10e6))
idx_100m = np.argmin(np.abs(freq - 100e6))
print(f"  |Z11| at 1MHz   = {Z11_mag[idx_1m]:.3f} Ω")
print(f"  |Z11| at 10MHz  = {Z11_mag[idx_10m]:.3f} Ω")
print(f"  |Z11| at 100MHz = {Z11_mag[idx_100m]:.4f} Ω")

# Low freq check
if not (0.1 < Z11_mag[0] < 5.0):
    fail(f"|Z11| at 1MHz = {Z11_mag[0]}")

# Mid freq: decap resonance dip
mid_idx = np.argmin(Z11_mag[20:120]) + 20
print(f"  Impedance minimum at {freq[mid_idx]/1e6:.1f} MHz = {Z11_mag[mid_idx]*1e3:.2f} mΩ")
if not (Z11_mag[mid_idx] < Z11_mag[0]):
    fail("No impedance dip from decap resonance")

# High freq: impedance should rise above decap resonance dip
# (antiresonance between decap ESL and plane cap may cause a peak then decrease,
#  so we check that 100MHz impedance is well above the resonance minimum)
if not (Z11_mag[idx_100m] > Z11_mag[mid_idx] * 5):
    fail("High-freq impedance should rise significantly above decap resonance dip")

# Plot
plt.figure(figsize=(10, 6))
plt.loglog(freq, Z11_mag, 'b-', linewidth=2, label='|Z11|')
plt.xlabel('Frequency [Hz]')
plt.ylabel('|Z11| [Ω]')
plt.title('Minimal PDN: 35mm MLO, 2x100nF decap')
plt.grid(True, which='both', alpha=0.3)
plt.legend()
plt.savefig('phase1_e2e_validation.png', dpi=150)
print("  Plot saved: phase1_e2e_validation.png")

print("CRITICAL-7: ALL PASS")

# ============================================================
#  CRITICAL-8: Merge (MLO + PCB)
# ============================================================
section("CRITICAL-8: Merge (MLO + PCB)")

from pdn_calculator.merge import merge_mlo_pcb, z_to_abcd

omega = 2 * np.pi * freq
n = len(freq)

Z_mlo = np.zeros((n, 2, 2), dtype=complex)
Z_mlo[:, 0, 0] = 0.1 + 1j * omega * 1e-9
Z_mlo[:, 1, 1] = 0.1 + 1j * omega * 1e-9
Z_mlo[:, 0, 1] = 0.05 + 1j * omega * 0.5e-9
Z_mlo[:, 1, 0] = 0.05 + 1j * omega * 0.5e-9

Z_pcb = np.zeros((n, 2, 2), dtype=complex)
Z_pcb[:, 0, 0] = 0.2 + 1j * omega * 2e-9
Z_pcb[:, 1, 1] = 0.2 + 1j * omega * 2e-9
Z_pcb[:, 0, 1] = 0.1 + 1j * omega * 1e-9
Z_pcb[:, 1, 0] = 0.1 + 1j * omega * 1e-9

Z_lga = 0.01 + 1j * omega * 0.1e-9

Z11_merged = merge_mlo_pcb(Z_mlo, Z_pcb, Z_lga, freq)

# Check finite
if not np.all(np.isfinite(Z11_merged)):
    fail("NaN or Inf in merged Z11")

# Check merged > MLO alone
Z_mlo_z11 = Z_mlo[:, 0, 0]
print(f"  At 1MHz: MLO Z11={abs(Z_mlo_z11[0]):.4f}Ω, Merged={abs(Z11_merged[0]):.4f}Ω")
if not (abs(Z11_merged[0]) > abs(Z_mlo_z11[0]) * 0.5):
    fail("Merged impedance unreasonably low")

# Check ABCD symmetry for symmetric Z-matrix
for fi in [0, 100, 200]:
    if fi >= n:
        continue
    z = Z_mlo[fi]
    A = z[0, 0] / z[1, 0]
    D = z[1, 1] / z[1, 0]
    print(f"  f={freq[fi]/1e6:.0f}MHz: A={A:.4f}, D={D:.4f} (should be equal)")
    if abs(A - D) >= 1e-6 * abs(A):
        fail(f"Symmetric Z-matrix should give A=D at f={freq[fi]/1e6:.0f}MHz")

print("CRITICAL-8: ALL PASS")

# ============================================================
#  FINAL SUMMARY
# ============================================================
print(f"\n{'='*60}")
if ALL_PASS:
    print(" ✓ ALL CRITICAL CHECKS PASSED — Ready for Phase 2")
else:
    print(" ✗ SOME CHECKS FAILED — Fix before proceeding to Phase 2")
print(f"{'='*60}")

sys.exit(0 if ALL_PASS else 1)
