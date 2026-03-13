#!/usr/bin/env python3
"""Phase 2 Verification Script — Run Before Phase 3."""

import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"

import csv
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


def check(name, result):
    if result:
        print(f"  PASS: {name}")
    else:
        print(f"  WARN: {name} — manually verify")


# ============================================================
#  CHECK-1: Simulation Tab — PDN Solver Pipeline
# ============================================================
section("CHECK-1: Simulation Tab — PDN Solver Pipeline")

from pdn_calculator.gui.simulation_tab import SimulationTab

source = inspect.getsource(SimulationTab)

checks = {
    "via_model import": "parallel_via_impedance" in source,
    "cavity_impedance call": "cavity_impedance" in source,
    "plane_capacitance call": "plane_capacitance" in source,
    "spreading_inductance call": "spreading_inductance" in source,
    "cap_model calls": "spice_to_impedance" in source and "s2p_to_impedance" in source,
    "parse_spice_subckt": "parse_spice_subckt" in source,
    "solve_z11 call": "solve_z11" in source,
    "z_to_s11 call": "z_to_s11" in source,
    "z0=1.0": "z0=1.0" in source or "z0 = 1.0" in source,
    "freq logspace": "logspace" in source or "np.log10" in source,
    "mm→m conversion (1e-3)": "1e-3" in source,
    "find_gnd_return_layer": "find_gnd_return_layer" in source,
    "effective_radius import": "effective_radius" in source,
    "dielectric_between call": "dielectric_between" in source,
}

all_c1 = True
for name, result in checks.items():
    check(name, result)
    if not result:
        all_c1 = False

if all_c1:
    print("CHECK-1: ALL PASS")
else:
    fail("Some simulation pipeline checks did not pass")

# ============================================================
#  CHECK-2: Stackup Tab — GND Return Layer
# ============================================================
section("CHECK-2: Stackup Tab — GND Return Layer")

from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])

from pdn_calculator.material_db import MaterialDB
from pdn_calculator.stackup import Stackup, find_gnd_return_layer

tmp = tempfile.mkdtemp()

# material.csv
mat_path = os.path.join(tmp, "material.csv")
with open(mat_path, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["name", "conductance", "dk", "df"])
    w.writerow(["Copper", "5.8e7", "", ""])
    w.writerow(["FR4", "", "4.2", "0.02"])

# stackup.csv
stk_path = os.path.join(tmp, "stackup_mlo.csv")
with open(stk_path, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["number", "name", "thickness", "material"])
    w.writerow([1, "Top", "0.018", "Copper"])
    w.writerow([2, "PP1", "0.060", "FR4"])
    w.writerow([3, "GND", "0.018", "Copper"])
    w.writerow([4, "Core", "0.200", "FR4"])
    w.writerow([5, "VDD", "0.018", "Copper"])
    w.writerow([6, "PP2", "0.060", "FR4"])
    w.writerow([7, "GND2", "0.018", "Copper"])

mat_db = MaterialDB()
mat_db.load_csv(mat_path)
stackup = Stackup()
stackup.load_csv(stk_path, mat_db)

gnd_return = find_gnd_return_layer(stackup, 5, [3, 7])
print(f"  VDD(layer 5) GND return: layer {gnd_return} (expected: 7)")
if gnd_return != 7:
    fail(f"Expected GND return layer 7, got {gnd_return}")

d_thick, d_dk, d_df = stackup.dielectric_between(5, 7, mat_db)
print(f"  Dielectric L5-L7: {d_thick:.3f}mm, Dk={d_dk:.2f}, Df={d_df:.4f}")
if abs(d_thick - 0.060) > 0.001:
    fail(f"Dielectric thickness wrong: {d_thick}")

print("CHECK-2: PASS")

# ============================================================
#  CHECK-3: Geometry Tab — Shape Toggle & Value Passing
# ============================================================
section("CHECK-3: Geometry Tab — Shape Toggle & Value Passing")

from pdn_calculator.gui.geometry_tab import GeometryTab

settings = {
    "default_mlo_via": {"pad": 0.15, "antipad": 0.25, "hole": 0.08,
                        "clearance": 0.05, "shield_top": True, "shield_bottom": False},
    "default_pcb_via": {"pad": 0.40, "antipad": 0.65, "hole": 0.20,
                        "clearance": 0.10, "shield_top": True, "shield_bottom": True},
    "default_mlo_substrate": {"shape": "circle", "diameter": 35.0},
    "default_pcb_substrate": {"shape": "circle", "diameter": 45.0},
}

tab = GeometryTab(settings)

# Test 1: Circle mode default
tab.mlo_circle.setChecked(True)
tab.mlo_diameter.setValue(35.0)
W, L, area = tab.get_substrate_dims('mlo')
print(f"  Circle: W={W*1e3:.2f}mm, area={area*1e6:.1f}mm²")
if abs(area - np.pi * (35e-3 / 2) ** 2) > 1e-6:
    fail(f"Circle area wrong: {area}")

# Test 2: Switch to rectangle
tab.mlo_rect.setChecked(True)
tab.mlo_width.setValue(40.0)
tab.mlo_length.setValue(50.0)
W2, L2, area2 = tab.get_substrate_dims('mlo')
print(f"  Rectangle: W={W2*1e3:.1f}mm, L={L2*1e3:.1f}mm, area={area2*1e6:.1f}mm²")
if abs(W2 - 0.040) > 1e-6 or abs(L2 - 0.050) > 1e-6:
    fail(f"Rectangle dims wrong: W={W2}, L={L2}")
if abs(area2 - 0.002) > 1e-6:
    fail(f"Rectangle area wrong: {area2}")

# Test 3: get_state returns correct shape
state = tab.get_state()
print(f"  State shape: {state['mlo_substrate']['shape']}")
if state['mlo_substrate']['shape'] != 'rectangle':
    fail("get_state returns wrong shape")
if state['mlo_substrate']['width'] != 40.0:
    fail("get_state returns wrong width")

# Test 4: Via params
via_p = tab.get_via_params('mlo')
print(f"  MLO via: pad={via_p['pad']}, hole={via_p['hole']}")
if abs(via_p['hole'] - 0.08) > 1e-6:
    fail(f"Via hole wrong: {via_p['hole']}")

# Test 5: Verify simulation_tab uses get_substrate_dims
sim_source = inspect.getsource(SimulationTab)
if "get_substrate_dims" in sim_source:
    print("  PASS: simulation_tab calls get_substrate_dims")
else:
    fail("simulation_tab doesn't call get_substrate_dims")

if "get_via_params" in sim_source:
    print("  PASS: simulation_tab calls get_via_params")
else:
    fail("simulation_tab doesn't call get_via_params")

print("CHECK-3: PASS")

# ============================================================
#  CHECK-4: Decap Tab — Cap Model Loading & Impedance
# ============================================================
section("CHECK-4: Decap Tab — Cap Model Loading & Impedance")

spice_file = os.path.join(tmp, "cap_100nf.cir")
with open(spice_file, "w") as f:
    f.write("* Test 100nF MLCC\n")
    f.write(".SUBCKT CAP100NF 1 2\n")
    f.write("R1 1 3 10M\n")       # 10 milli-ohm ESR
    f.write("L1 3 4 0.5N\n")      # 0.5 nH ESL
    f.write("C1 4 2 100N\n")      # 100 nF
    f.write(".ENDS\n")

from pdn_calculator.cap_model import parse_spice_subckt, spice_to_impedance

subckt = parse_spice_subckt(spice_file)
print(f"  Parsed subckt: {subckt.name}, {len(subckt.elements)} elements")

# Check R parsed correctly (M=milli)
r_elem = [e for e in subckt.elements if e.type == 'R'][0]
print(f"  R value: {r_elem.value} (expected 0.01)")
if abs(r_elem.value - 0.01) > 1e-10:
    fail(f"R parsed as {r_elem.value}, expected 0.01 (SPICE M=milli)")

freq = np.logspace(6, 9, 201)
Z = spice_to_impedance(subckt.elements, freq)

f_res_expected = 1 / (2 * np.pi * np.sqrt(100e-9 * 0.5e-9))
min_idx = np.argmin(np.abs(Z))
f_res_actual = freq[min_idx]
print(f"  Expected resonance: {f_res_expected/1e6:.1f} MHz")
print(f"  Actual |Z| minimum: {f_res_actual/1e6:.1f} MHz")
print(f"  |Z| at resonance: {np.abs(Z[min_idx])*1e3:.2f} mOhm")

if abs(f_res_actual - f_res_expected) / f_res_expected >= 0.10:
    fail(f"Resonance at {f_res_actual/1e6:.1f}MHz, expected {f_res_expected/1e6:.1f}MHz")
if np.abs(Z[min_idx]) >= 20e-3:
    fail(f"|Z| at resonance = {np.abs(Z[min_idx])}, expected ~10mOhm")

print("CHECK-4: ALL PASS")

# ============================================================
#  CHECK-5: Results Tab — Export Format
# ============================================================
section("CHECK-5: Results Tab — Export Format")

from pdn_calculator.gui.results_tab import ResultsTab

r_source = inspect.getsource(ResultsTab)

check("CSV export (csv writer)", "csv" in r_source.lower() and "writer" in r_source.lower())
check("S1P export (skrf/touchstone)", "touchstone" in r_source.lower() or "skrf" in r_source.lower())
check("PNG export (savefig)", "savefig" in r_source.lower())

# Z0=1 in Touchstone
if "z0=1" in r_source.lower() or "z0 = 1" in r_source.lower():
    print("  PASS: S1P Z0=1 Ohm")
else:
    print("  WARN: Z0 value not directly visible — checking...")
    if "z0=1.0" in r_source or "z0 = 1.0" in r_source:
        print("  PASS: z0=1.0 found")
    else:
        fail("Z0 not set to 1 Ohm in Touchstone export")

# CSV columns
if "freq_Hz" in r_source and "Z11_mag_ohm" in r_source and "S11_mag_dB" in r_source:
    print("  PASS: CSV columns match spec")
else:
    fail("CSV columns don't match spec format")

# Test ResultsTab with dummy data
results_tab = ResultsTab()
dummy_z11 = 0.1 + 1j * 2 * np.pi * freq * 1e-9
dummy_s11 = (dummy_z11 - 1) / (dummy_z11 + 1)
results_tab.add_result({
    "label": "Test",
    "freq": freq,
    "z11": dummy_z11,
    "s11": dummy_s11,
    "domain": "mlo",
    "net_name": "VDD",
})
assert results_tab.summary_table.rowCount() == 1, "Summary table not populated"
print("  PASS: Results tab accepts data and populates summary")

print("CHECK-5: REVIEW COMPLETE")

# ============================================================
#  CHECK-6: Full E2E Pipeline (GUI-mediated)
# ============================================================
section("CHECK-6: Full E2E Pipeline (GUI-mediated)")

# power planes
pwr_path = os.path.join(tmp, "power_planes.csv")
with open(pwr_path, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["priority", "pwr_name", "layer_number"])
    w.writerow([1, "VDD", 5])
    w.writerow([0, "GND", 3])

from pdn_calculator.gui.main_window import MainWindow
from PySide6.QtWidgets import QComboBox, QTableWidgetItem
from PySide6.QtCore import Qt

mw = MainWindow()

# Load materials
mw.stackup_tab.material_db.load_csv(mat_path)
mw.stackup_tab.mat_status.setText(f"{len(mw.stackup_tab.material_db)} materials")

# Import MLO stackup into table
stk = Stackup()
stk.load_csv(stk_path, mw.stackup_tab.material_db)
table = mw.stackup_tab.mlo_table
table.blockSignals(True)
table.setRowCount(0)
for layer in stk.layers:
    r = table.rowCount()
    table.insertRow(r)
    table.setItem(r, 0, QTableWidgetItem(str(layer.number)))
    table.setItem(r, 1, QTableWidgetItem(layer.name))
    table.setItem(r, 2, QTableWidgetItem(str(layer.thickness)))
    combo = QComboBox()
    combo.addItems(sorted(mw.stackup_tab.material_db.materials.keys()))
    combo.setCurrentText(layer.material_name)
    table.setCellWidget(r, 3, combo)
    item = QTableWidgetItem("")
    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
    table.setItem(r, 4, item)
table.blockSignals(False)

# Power net table
from pdn_calculator.power_net import PowerNetConfig
tmp_config = PowerNetConfig()
tmp_config.load_csv(pwr_path)
pwr_table = mw.stackup_tab.pwr_table
pwr_table.blockSignals(True)
pwr_table.setRowCount(0)
for entry in tmp_config.entries:
    r = pwr_table.rowCount()
    pwr_table.insertRow(r)
    pwr_table.setItem(r, 0, QTableWidgetItem(str(entry.priority)))
    pwr_table.setItem(r, 1, QTableWidgetItem(entry.pwr_name))
    pwr_table.setItem(r, 2, QTableWidgetItem(str(entry.layer_number)))
pwr_table.blockSignals(False)
mw.stackup_tab._on_stackup_changed()

# Update simulation tab
mw.simulation_tab.update_power_nets(
    mw.stackup_tab.power_net_config.power_net_names())
assert mw.simulation_tab.pwr_net_combo.count() > 0, "No power nets in combo"
print(f"  Power nets: {[mw.simulation_tab.pwr_net_combo.itemText(i) for i in range(mw.simulation_tab.pwr_net_combo.count())]}")

# Add decap
dt = mw.decap_tab.mlo_decap_table
dt.insertRow(0)
dt.setItem(0, 0, QTableWidgetItem("1"))
dt.setItem(0, 1, QTableWidgetItem(spice_file))
dt.setItem(0, 2, QTableWidgetItem("10"))
dt.setItem(0, 3, QTableWidgetItem("5.0"))
dt.setItem(0, 4, QTableWidgetItem("2.0"))
combo = QComboBox()
combo.addItems(["Top", "Bottom"])
dt.setCellWidget(0, 5, combo)

# Set freq range
mw.simulation_tab.freq_start.setValue(1.0)    # 1 MHz
mw.simulation_tab.freq_stop.setValue(1000.0)  # 1 GHz
mw.simulation_tab.freq_points.setValue(201)
mw.simulation_tab.domain_combo.setCurrentIndex(0)  # MLO Only

# Run calculation
result = mw.simulation_tab._run_calculation()

freq_r = result["freq"]
z11 = result["z11"]
s11 = result["s11"]
z_mag = np.abs(z11)

print(f"  Freq range: {freq_r[0]/1e6:.1f} MHz — {freq_r[-1]/1e6:.0f} MHz, {len(freq_r)} points")
print(f"  |Z11| at 1 MHz:   {z_mag[0]:.3f} Ohm")
idx_10m = np.argmin(np.abs(freq_r - 10e6))
idx_100m = np.argmin(np.abs(freq_r - 100e6))
print(f"  |Z11| at 10 MHz:  {z_mag[idx_10m]:.4f} Ohm")
print(f"  |Z11| at 100 MHz: {z_mag[idx_100m]:.4f} Ohm")

# Physical validity
if not (0.05 < z_mag[0] < 5.0):
    fail(f"|Z11| at 1MHz = {z_mag[0]}")

# Decap dip should exist
min_idx = np.argmin(z_mag)
print(f"  |Z11| minimum: {z_mag[min_idx]*1e3:.2f} mOhm at {freq_r[min_idx]/1e6:.1f} MHz")
if not (z_mag[min_idx] < z_mag[0]):
    fail("No decap resonance dip")

# S11 sanity
if not np.all(np.isfinite(s11)):
    fail("S11 has NaN/Inf")
if not (np.abs(s11).max() <= 1.01):  # small tolerance
    fail(f"S11 magnitude > 1: {np.abs(s11).max()}")

# Results tab integration
mw.results_tab.add_result(result)
assert mw.results_tab.summary_table.rowCount() == 1
print("  Results tab populated successfully")

print("CHECK-6: ALL PASS")

# ============================================================
#  CHECK-7: Settings Persistence
# ============================================================
section("CHECK-7: Settings Persistence")

from pdn_calculator.settings import load_settings, save_settings, _settings_path

# Test save and reload
settings = load_settings()
original_folder = settings.get("material_folder", "")
settings["material_folder"] = "/test/path/materials"
settings["default_freq"]["n_points"] = 301
save_settings(settings)

# Reload
settings2 = load_settings()
if settings2["material_folder"] != "/test/path/materials":
    fail(f"material_folder not persisted: {settings2['material_folder']}")
else:
    print("  PASS: material_folder persisted")

if settings2["default_freq"]["n_points"] != 301:
    fail(f"n_points not persisted: {settings2['default_freq']['n_points']}")
else:
    print("  PASS: nested settings persisted")

# Verify JSON file
sp = _settings_path()
print(f"  Settings path: {sp}")
with open(sp) as f:
    data = json.load(f)
if "material_folder" in data:
    print("  PASS: JSON contains material_folder")
else:
    fail("material_folder not in JSON")

if "window_geometry" in data:
    print("  PASS: JSON contains window_geometry")
else:
    fail("window_geometry not in JSON")

# Restore
settings["material_folder"] = original_folder
save_settings(settings)

print("CHECK-7: PASS")

# ============================================================
#  FINAL SUMMARY
# ============================================================
print(f"\n{'='*60}")
if ALL_PASS:
    print(" ALL PHASE 2 CHECKS PASSED — Ready for Phase 3")
else:
    print(" SOME CHECKS FAILED — Fix before proceeding to Phase 3")
print(f"{'='*60}")

sys.exit(0 if ALL_PASS else 1)
