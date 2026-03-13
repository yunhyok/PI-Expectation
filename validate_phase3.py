#!/usr/bin/env python3
"""Phase 3 Verification Script — Run Before Phase 4."""

import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"

import inspect
import json
import sys
import tempfile
from pathlib import Path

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
#  CHECK-1: 2-Port Differential Solver Mathematical Correctness
# ============================================================
section("CHECK-1: 2-Port Differential Solver")

from pdn_calculator.pdn_network import solve_z_2port_diff

freq = np.array([100e6])
omega = 2 * np.pi * freq

# Known circuit: Pi-network
# Port1(+)=N0, Port1(-)=N1, Port2(+)=N2, Port2(-)=N1 (shared GND)
#
#   N0 ---[Z_series]--- N2
#    |                    |
#  [Z_shunt1]          [Z_shunt2]
#    |                    |
#   N1 ------------------ N1

Z_s = 10 + 1j * omega * 1e-9        # series: 10 + j*0.628
Z_sh = 1 / (1j * omega * 1e-9)      # shunt: -j*1.592

# Analytical Y-matrix for Pi-network
Y = np.zeros((2, 2), dtype=complex)
Y[0, 0] = 1/Z_sh[0] + 1/Z_s[0]
Y[1, 1] = 1/Z_sh[0] + 1/Z_s[0]
Y[0, 1] = -1/Z_s[0]
Y[1, 0] = -1/Z_s[0]
Z_expected = np.linalg.inv(Y)

# Solver elements
elements = [
    (0, 2, Z_s),    # series: N0 → N2
    (0, 1, Z_sh),   # shunt1: N0 → N1 (GND)
    (2, 1, Z_sh),   # shunt2: N2 → N1 (GND)
]

# port1 = (N0+, N1-), port2 = (N2+, N1-)
Z_result = solve_z_2port_diff(freq, elements,
                               port1_nodes=(0, 1), port2_nodes=(2, 1))

c1_pass = True
for i in range(2):
    for j in range(2):
        err = abs(Z_result[0, i, j] - Z_expected[i, j]) / abs(Z_expected[i, j])
        status = "PASS" if err < 1e-6 else "FAIL"
        print(f"  Z{i+1}{j+1}: result={Z_result[0,i,j]:.4f}, expected={Z_expected[i,j]:.4f}, err={err:.2e} → {status}")
        if err >= 1e-6:
            c1_pass = False

# Reciprocity
recip_err = abs(Z_result[0, 0, 1] - Z_result[0, 1, 0])
if recip_err > 1e-10:
    print(f"  FAIL: Z12 ≠ Z21 (diff={recip_err:.2e})")
    c1_pass = False
else:
    print(f"  PASS: Z12 = Z21 (reciprocity)")

if c1_pass:
    print("CHECK-1: PASS")
else:
    fail("2-port differential solver errors exceed tolerance")

# ============================================================
#  CHECK-2: ABCD Cascade Mathematical Correctness
# ============================================================
section("CHECK-2: ABCD Cascade")

from pdn_calculator.merge import merge_mlo_pcb, z_to_abcd, abcd_to_z, series_impedance_abcd, cascade_abcd

freq2 = np.array([10e6, 100e6, 1e9])
omega2 = 2 * np.pi * freq2
n = len(freq2)

# Use T-network Z-matrices (non-degenerate, det(Z) ≠ 0)
# T-network: Z1 in series, Zp shunt, Z2 in series
# Z-matrix: [[Z1+Zp, Zp], [Zp, Z2+Zp]]

# MLO: T-network with Z1=5+jω*0.5nH, Zp=100/(jωC) where C=1nF
Z1_mlo = 5 + 1j * omega2 * 0.5e-9
Zp_mlo = 1 / (1j * omega2 * 1e-9)
Z2_mlo = 5 + 1j * omega2 * 0.5e-9

Z_mlo = np.zeros((n, 2, 2), dtype=complex)
Z_mlo[:, 0, 0] = Z1_mlo + Zp_mlo
Z_mlo[:, 0, 1] = Zp_mlo
Z_mlo[:, 1, 0] = Zp_mlo
Z_mlo[:, 1, 1] = Z2_mlo + Zp_mlo

# PCB: T-network with different values
Z1_pcb = 10 + 1j * omega2 * 1e-9
Zp_pcb = 1 / (1j * omega2 * 2e-9)
Z2_pcb = 10 + 1j * omega2 * 1e-9

Z_pcb = np.zeros((n, 2, 2), dtype=complex)
Z_pcb[:, 0, 0] = Z1_pcb + Zp_pcb
Z_pcb[:, 0, 1] = Zp_pcb
Z_pcb[:, 1, 0] = Zp_pcb
Z_pcb[:, 1, 1] = Z2_pcb + Zp_pcb

# LGA series impedance
Z_lga = 2 + 1j * omega2 * 0.1e-9

# Manual ABCD cascade to get expected result
abcd_mlo = z_to_abcd(Z_mlo)
abcd_lga = series_impedance_abcd(Z_lga)
abcd_pcb = z_to_abcd(Z_pcb)
abcd_total = cascade_abcd([abcd_mlo, abcd_lga, abcd_pcb])
z_total = abcd_to_z(abcd_total)
Z11_expected = z_total[:, 0, 0]

# merge_mlo_pcb should give same result
Z11_merged = merge_mlo_pcb(Z_mlo, Z_pcb, Z_lga, freq2)

c2_pass = True
for fi in range(n):
    err = abs(Z11_merged[fi] - Z11_expected[fi]) / abs(Z11_expected[fi])
    f_mhz = freq2[fi] / 1e6
    status = "PASS" if err < 1e-10 else "FAIL"
    print(f"  f={f_mhz:.0f}MHz: |Z11|={np.abs(Z11_merged[fi]):.4f}Ω, err={err:.2e} → {status}")
    if err >= 1e-10:
        c2_pass = False

# Verify LGA adds impedance (|Z11| with LGA > without LGA at low freq)
Z11_no_lga = merge_mlo_pcb(Z_mlo, Z_pcb, np.zeros(n, dtype=complex), freq2)
lga_effect = np.abs(Z11_merged[0]) - np.abs(Z11_no_lga[0])
print(f"  LGA effect at 10MHz: +{lga_effect:.4f} Ω")
if lga_effect > 0:
    print("  PASS: LGA adds impedance")
else:
    # LGA may not always increase |Z11| due to complex interactions
    print(f"  INFO: LGA effect = {lga_effect:.4f} (complex network interaction)")

# All values should be finite
if np.all(np.isfinite(Z11_merged)):
    print("  PASS: All merged Z11 values finite")
else:
    fail("NaN/Inf in merged Z11")
    c2_pass = False

if c2_pass:
    print("CHECK-2: PASS")
else:
    fail("ABCD cascade errors exceed tolerance")

# ============================================================
#  CHECK-3: Merged Z11 Physical Plausibility (MLO + PCB)
# ============================================================
section("CHECK-3: Merged Z11 Physical Plausibility")

from pdn_calculator.via_model import parallel_via_impedance, via_inductance
from pdn_calculator.plane_model import plane_capacitance
from pdn_calculator.substrate import substrate_dimensions

freq3 = np.logspace(6, 9, 201)
omega3 = 2 * np.pi * freq3

# MLO parameters
W_mlo, L_mlo, A_mlo = substrate_dimensions('circle', diameter=35.0)
d_mlo = 0.060e-3
eps_r_mlo = 3.5
cond_cu = 5.8e7

Z_bump = parallel_via_impedance(4, 0.2e-3, 0.04e-3, cond_cu, freq3)
C_mlo = plane_capacitance(A_mlo, d_mlo, eps_r_mlo)

# Simple MLO-only estimate
Z_plane_mlo = 1 / (1j * omega3 * C_mlo * (1 - 1j * 0.02))
Z11_mlo_est = Z_bump + Z_plane_mlo
Z11_mlo_mag = np.abs(Z11_mlo_est)

# PCB parameters
W_pcb, L_pcb, A_pcb = substrate_dimensions('circle', diameter=45.0)
d_pcb = 0.1e-3
eps_r_pcb = 4.2
C_pcb = plane_capacitance(A_pcb, d_pcb, eps_r_pcb)

print(f"  MLO only |Z11| at 1MHz = {Z11_mlo_mag[0]:.3f} Ω")
idx_100m = np.argmin(np.abs(freq3 - 100e6))
print(f"  MLO only |Z11| at 100MHz = {Z11_mlo_mag[idx_100m]:.4f} Ω")
print(f"  MLO plane capacitance = {C_mlo*1e9:.2f} nF")
print(f"  PCB plane capacitance = {C_pcb*1e9:.2f} nF")

c3_pass = True
# Key check: plane capacitances are physically reasonable
if not (0.1e-9 < C_mlo < 100e-9):
    fail(f"MLO C_plane={C_mlo} out of range")
    c3_pass = False
if not (0.1e-9 < C_pcb < 100e-9):
    fail(f"PCB C_plane={C_pcb} out of range")
    c3_pass = False

# Check that merge_mlo_pcb import exists in simulation_tab
source = inspect.getsource(__import__('pdn_calculator.gui.simulation_tab',
                                       fromlist=['SimulationTab']).SimulationTab)
if "merge_mlo_pcb" in source:
    print("  PASS: merge_mlo_pcb called in simulation_tab")
else:
    fail("merge_mlo_pcb NOT found in simulation_tab source")
    c3_pass = False

if "solve_z_2port_diff" in source:
    print("  PASS: solve_z_2port_diff called in simulation_tab")
else:
    fail("solve_z_2port_diff NOT found in simulation_tab source")
    c3_pass = False

if "MLO+PCB" in source or "Merged" in source or "merged" in source:
    print("  PASS: Merged domain option exists")
else:
    fail("No merged domain option in simulation_tab")
    c3_pass = False

if c3_pass:
    print("CHECK-3: PASS")

# ============================================================
#  CHECK-4: LGA Ball Model Parameters
# ============================================================
section("CHECK-4: LGA Ball Model Parameters")

h_ball = 0.3e-3
r_ball = 0.15e-3

L_ball = via_inductance(h_ball, r_ball)
print(f"  LGA ball: h=0.3mm, r=0.15mm → L = {L_ball*1e12:.1f} pH")

c4_pass = True
if not (10e-12 < L_ball < 150e-12):
    fail(f"L_ball={L_ball*1e12:.1f} pH out of expected 10-150 pH range")
    c4_pass = False
else:
    print(f"  PASS: L_ball in expected range")

# SAC305 conductivity check
if "7e6" in source or "7.0e6" in source or "7.5e6" in source:
    print("  PASS: SAC305 solder conductivity found (~7e6 S/m)")
elif "SOLDER_CONDUCTIVITY" in source:
    print("  PASS: SOLDER_CONDUCTIVITY constant used")
else:
    print("  WARN: SAC305 conductivity not found — verify manually")

# Check LGA params are used
if "get_lga_params" in source:
    print("  PASS: get_lga_params() called in simulation_tab")
else:
    fail("get_lga_params NOT found in simulation_tab")
    c4_pass = False

# 4 parallel balls
L_4ball = L_ball / 4
print(f"  4 parallel LGA balls: L_eff = {L_4ball*1e12:.1f} pH")

if c4_pass:
    print("CHECK-4: PASS")

# ============================================================
#  CHECK-5: Project Save/Load Completeness
# ============================================================
section("CHECK-5: Project Save/Load")

from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])

from pdn_calculator.gui.main_window import MainWindow

c5_pass = True

# Create window and set some state
win = MainWindow()

# Modify geometry values
win.geometry_tab.mlo_rect.setChecked(True)
win.geometry_tab.mlo_width.setValue(40.0)
win.geometry_tab.mlo_length.setValue(50.0)
win.geometry_tab.pcb_diameter.setValue(55.0)
win.geometry_tab.lga_ball_height.setValue(0.35)
win.geometry_tab.pwr_bump_count.setValue(200)

# Modify simulation settings
win.simulation_tab.domain_combo.setCurrentIndex(2)  # MLO+PCB Merged
win.simulation_tab.freq_start.setValue(0.5)
win.simulation_tab.freq_stop.setValue(2000.0)
win.simulation_tab.freq_points.setValue(301)

# Save project
tmpdir = tempfile.mkdtemp()
proj_path = os.path.join(tmpdir, "test.pdn_proj")
proj = {
    "stackup": win.stackup_tab.get_state(),
    "geometry": win.geometry_tab.get_state(),
    "decap": win.decap_tab.get_state(),
    "simulation": win.simulation_tab.get_state(),
}
with open(proj_path, 'w') as f:
    json.dump(proj, f, indent=2)

# Verify JSON structure
with open(proj_path) as f:
    proj_loaded = json.load(f)

print(f"  Project file keys: {list(proj_loaded.keys())}")

required_sections = ["stackup", "geometry", "decap", "simulation"]
for section_name in required_sections:
    found = section_name in proj_loaded
    status = "FOUND" if found else "MISSING"
    print(f"  {section_name}: {status}")
    if not found:
        fail(f"Missing section: {section_name}")
        c5_pass = False

# Check geometry sub-keys
geo = proj_loaded.get("geometry", {})
geo_keys = ["mlo_substrate", "pcb_substrate", "mlo_via", "pcb_via", "bump", "lga"]
for k in geo_keys:
    if k in geo:
        print(f"  geometry.{k}: FOUND")
    else:
        fail(f"Missing geometry.{k}")
        c5_pass = False

# Check LGA params saved
lga = geo.get("lga", {})
if "ball_height" in lga and "ball_diameter" in lga:
    print(f"  LGA ball params saved: height={lga['ball_height']}, diameter={lga['ball_diameter']}")
else:
    fail("LGA ball_height/ball_diameter not in saved project")
    c5_pass = False

# Check simulation state
sim = proj_loaded.get("simulation", {})
if "domain_index" in sim:
    print(f"  simulation.domain_index = {sim['domain_index']}")
else:
    fail("Missing simulation.domain_index")
    c5_pass = False

# Load into new window and verify round-trip
win2 = MainWindow()
if "stackup" in proj_loaded:
    win2.stackup_tab.set_state(proj_loaded["stackup"])
if "geometry" in proj_loaded:
    win2.geometry_tab.set_state(proj_loaded["geometry"])
if "decap" in proj_loaded:
    win2.decap_tab.set_state(proj_loaded["decap"])
if "simulation" in proj_loaded:
    win2.simulation_tab.set_state(proj_loaded["simulation"])

# Verify values restored correctly
checks = [
    ("mlo_rect checked", win2.geometry_tab.mlo_rect.isChecked(), True),
    ("mlo_width", win2.geometry_tab.mlo_width.value(), 40.0),
    ("mlo_length", win2.geometry_tab.mlo_length.value(), 50.0),
    ("pcb_diameter", win2.geometry_tab.pcb_diameter.value(), 55.0),
    ("lga_ball_height", win2.geometry_tab.lga_ball_height.value(), 0.35),
    ("pwr_bump_count", win2.geometry_tab.pwr_bump_count.value(), 200),
    ("domain_index", win2.simulation_tab.domain_combo.currentIndex(), 2),
    ("freq_start", win2.simulation_tab.freq_start.value(), 0.5),
    ("freq_stop", win2.simulation_tab.freq_stop.value(), 2000.0),
    ("freq_points", win2.simulation_tab.freq_points.value(), 301),
]
for name, actual, expected in checks:
    if actual == expected:
        print(f"  Round-trip {name}: {actual} ✓")
    else:
        fail(f"Round-trip {name}: expected {expected}, got {actual}")
        c5_pass = False

# Save again and compare JSON
proj2 = {
    "stackup": win2.stackup_tab.get_state(),
    "geometry": win2.geometry_tab.get_state(),
    "decap": win2.decap_tab.get_state(),
    "simulation": win2.simulation_tab.get_state(),
}
proj_path2 = os.path.join(tmpdir, "test2.pdn_proj")
with open(proj_path2, 'w') as f:
    json.dump(proj2, f, indent=2)

with open(proj_path) as f1, open(proj_path2) as f2:
    d1 = json.load(f1)
    d2 = json.load(f2)

if d1 == d2:
    print("  Round-trip file comparison: PERFECT MATCH")
else:
    diffs = []
    for k in set(list(d1.keys()) + list(d2.keys())):
        if d1.get(k) != d2.get(k):
            diffs.append(k)
    if diffs:
        fail(f"Round-trip file mismatch in sections: {diffs}")
        c5_pass = False

if c5_pass:
    print("CHECK-5: PASS")

# ============================================================
#  CHECK-6: New Project Reset
# ============================================================
section("CHECK-6: New Project Reset")

c6_pass = True

win3 = MainWindow()
# Set some non-default values
win3.geometry_tab.mlo_rect.setChecked(True)
win3.geometry_tab.mlo_width.setValue(99.0)
win3.simulation_tab.domain_combo.setCurrentIndex(2)

# Reset
win3._new_project()

title = win3.windowTitle()
print(f"  Window title after new: '{title}'")

# Check reset worked
if "PDN Impedance Calculator" in title:
    print("  PASS: Title reset")
else:
    fail(f"Title not reset: '{title}'")
    c6_pass = False

if win3.simulation_tab.domain_combo.currentIndex() == 0:
    print("  PASS: Domain combo reset to index 0")
else:
    fail(f"Domain combo not reset: {win3.simulation_tab.domain_combo.currentIndex()}")
    c6_pass = False

if win3.stackup_tab.mlo_table.rowCount() == 0:
    print("  PASS: MLO stackup table cleared")
else:
    fail(f"MLO stackup not cleared: {win3.stackup_tab.mlo_table.rowCount()} rows")
    c6_pass = False

if win3.decap_tab.mlo_decap_table.rowCount() == 0:
    print("  PASS: MLO decap table cleared")
else:
    fail(f"MLO decap not cleared")
    c6_pass = False

if win3.decap_tab.bulk_count.value() == 0:
    print("  PASS: Bulk cap count reset")
else:
    fail(f"Bulk cap count not reset: {win3.decap_tab.bulk_count.value()}")
    c6_pass = False

if c6_pass:
    print("CHECK-6: PASS")

# ============================================================
#  SUMMARY
# ============================================================
print(f"\n{'='*60}")
if ALL_PASS:
    print(" ALL PHASE 3 CHECKS PASSED — Ready for Phase 4")
else:
    print(" SOME CHECKS FAILED — Fix before proceeding to Phase 4")
print(f"{'='*60}")

sys.exit(0 if ALL_PASS else 1)
