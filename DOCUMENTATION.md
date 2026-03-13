# PDN Impedance Calculator — Technical Documentation

## 1. Theory of Operation

### 1.1 What is PDN Impedance?

The Power Distribution Network (PDN) delivers current from voltage regulators to the device under test (DUT). The impedance Z11, seen from the device side looking into the PDN, determines voltage noise:

```
ΔV = Z11 × ΔI
```

Lower Z11 across the operating frequency range means cleaner power delivery. For SOC probe cards, the PDN path traverses the MLO space transformer and PCB, each contributing via inductance, plane capacitance, and decoupling capacitor networks.

### 1.2 Equivalent Circuit Model

For each power net, the tool constructs a lumped-element equivalent circuit:

```
Device Port (+)                                               Device Port (−)
    │                                                              │
    ├─── [Z_bump_via × N_pwr_bump] ─── Node: PWR Plane ──────────┤
    │                                       │          │           │
    │                                  [Z_cavity]  [Z_decap_branch]│
    │                                       │          │           │
    │                                   Node: GND Plane ──────────┤
    │                                                              │
    └─── [Z_bump_via × N_gnd_bump] ────────────────────────── GND Pad
```

The decap branch includes: spreading inductance → decap via → cap model (SPICE/S2P) → GND via.

For MLO+PCB merged analysis, each domain is modeled as a 2-port network, then cascaded via ABCD matrices through the LGA ball interconnect.

### 1.3 Port Convention

- **Port direction:** Device side → Tester side
- **Z11:** Impedance seen from device bump pads
- **S11 reference:** Z0 = 1Ω (fixed, PDN industry standard)
- **Return path:** Unified GND net (GND + DGND + AGND)

---

## 2. Analytical Models — Detailed Derivations

### 2.1 Via Model (via_model.py)

#### Self-Inductance

The Goldfarb-Pucel closed-form expression models a cylindrical via as a current-carrying conductor:

```
L = (μ₀·h)/(2π) · [ln(2h/r) + 0.5 + r/(3h) − ln(1 + r/h)]
```

Where:
- h = via height [m] — derived from stackup (distance between relevant layers)
- r = hole radius [m] — half of hole diameter input
- μ₀ = 4π × 10⁻⁷ H/m

**Typical values:**
- MLO via (h=0.2mm, r=0.04mm): L ≈ 100 pH
- PCB via (h=1.6mm, r=0.1mm): L ≈ 1200 pH
- LGA ball (h=0.3mm, r=0.15mm, SAC305): L ≈ 100 pH

#### Parallel Vias

For N parallel vias (fractional N allowed as average count):
```
L_eff = L_single / N
R_eff = R_single / N
Z_via(f) = R_eff(f) + j·2π·f·L_eff
```

Mutual coupling between vias is neglected. This is conservative — it overestimates inductance, producing pessimistic (higher) impedance estimates.

#### Skin-Effect Resistance

```
δ(f) = √(1 / (π·f·μ₀·σ))          — skin depth
t_eff = min(δ, wall_thickness)       — effective conducting thickness
A_eff = π·(r² − (r − t_eff)²)       — effective cross-section area
R(f) = h / (σ · A_eff)              — frequency-dependent resistance
```

### 2.2 Plane Model (plane_model.py)

#### Parallel-Plate Capacitance

```
C = ε₀ · εr · A / d
```

Where:
- A = plane area [m²] — from substrate shape (πr² for circle, W×L for rectangle)
- d = dielectric thickness [m] — between PWR plane and auto-detected GND return layer
- εr = relative permittivity (Dk from material.csv)

Dielectric loss is included via loss tangent (Df): the effective permittivity becomes ε_eff = εr·(1 − j·Df).

#### Cavity Resonance

At higher frequencies, the PWR-GND plane pair behaves as a resonant cavity with mode frequencies:

```
f_mn = (c / 2π√εr) · √[(mπ/W)² + (nπ/L)²]
```

The cavity impedance between two port locations is:

```
Z_cavity(f) = Σ_{m,n} [j·ω·μ₀·d · εm·εn · φ₁(m,n) · φ₂(m,n)] / [(W·L) · (k²_mn − ω²·μ₀·ε₀·εr·(1 − j/Q))]
```

Where:
- φ(m,n) = cos(mπx/W) · cos(nπy/L) — mode shape at port location
- εm, εn = Neumann factors (1 if index=0, else 2)
- Q = combined quality factor from conductor loss and dielectric loss
- Modes are summed up to 2× the maximum analysis frequency

**Circular substrates** use an equivalent rectangle with side = D·√(π/4) ≈ 0.886·D. This preserves the area and provides a reasonable approximation for low-order modes.

#### Spreading Inductance

```
L_spread = (μ₀·d)/(2π) · ln(r_eff / r_cluster)
```

Where r_eff = √(A/π) and r_cluster is derived from the via pad array extent. This models the additional inductance from lateral current spreading in the plane.

### 2.3 Cap Model (cap_model.py)

#### SPICE Parser

Reads `.SUBCKT` blocks and extracts R, L, C elements. Supports standard SPICE value notation:

| Suffix | Multiplier | Note |
|--------|-----------|------|
| T | 10¹² | |
| G | 10⁹ | |
| MEG | 10⁶ | |
| K | 10³ | |
| M | 10⁻³ | **milli, NOT mega** |
| U | 10⁻⁶ | |
| N | 10⁻⁹ | |
| P | 10⁻¹² | |
| F | 10⁻¹⁵ | femto (when not a unit suffix) |

Trailing unit suffixes (F, H, OHM) are stripped before multiplier parsing.

Example: `R1 1 2 10M` → 10 × 10⁻³ = 0.01 Ω (10 milliohms)

#### S2P Reader

Uses scikit-rf to read Touchstone v1 2-port files. Converts to 1-port impedance:

```
Z_1port = Z11 − (Z12·Z21)/Z22
```

This corresponds to shorting port 2 (GND connection).

### 2.4 Network Solver (pdn_network.py)

#### Modified Nodal Analysis (MNA)

At each frequency point:
1. Construct Y-matrix (admittance matrix) from element stamps
2. Remove the GND reference node (row/column elimination)
3. Solve: Z11 = [Y⁻¹]₁₁ at the port node

For 2-port analysis (needed for merge), a differential-port solver handles cases where port +/− nodes are at different physical locations.

**Condition number check:** Before solving, cond(Y) is checked. If > 10¹⁴, a warning is raised indicating potential floating nodes.

### 2.5 Merge (merge.py)

#### ABCD Cascade

MLO and PCB 2-port Z-matrices are converted to ABCD (transmission) matrices:

```
A = Z11/Z21,  B = (Z11·Z22 − Z12·Z21)/Z21,  C = 1/Z21,  D = Z22/Z21
```

The LGA ball is modeled as a series impedance (ABCD: A=1, B=Z_lga, C=0, D=1).

Cascade: ABCD_total = ABCD_MLO × ABCD_LGA × ABCD_PCB

The merged Z11 is extracted from the total ABCD matrix converted back to Z-parameters.

---

## 3. GND Return Layer Auto-Detection

For each PWR plane layer, the algorithm:
1. Identifies all GND-assigned layers in the stackup
2. Computes the dielectric thickness to each GND layer (summing only dielectric layers, excluding metal thicknesses)
3. Selects the nearest GND layer
4. Tie-break: prefer the device-side GND layer

The result is displayed in the GUI for user verification.

---

## 4. Substrate Shape Handling

| Shape | Input | Area | Cavity Model |
|-------|-------|------|-------------|
| Circle | Diameter [mm] | π(D/2)² | Equivalent rect: side = D·√(π/4) |
| Rectangle | W × L [mm] | W·L | Direct W, L |

The equivalent rectangle approximation for circular substrates is valid for fundamental and low-order cavity modes. Higher-order mode accuracy degrades for strongly non-rectangular geometries.

---

## 5. GUI Architecture

### Technology: PySide6 (Qt6)

Main window: QMainWindow with QTabWidget (5 tabs) + QSplitter for plot panel.

### Tab Details

| Tab | Key Widgets |
|-----|-------------|
| Stackup & Materials | QTableWidget (editable), QComboBox (material dropdown), stackup cross-section (Matplotlib) |
| Geometry & Via | QRadioButton (circle/rect), QDoubleSpinBox (dimensions, via params), QSpinBox (bump/LGA counts) |
| Decap Config | QTableWidget (decap groups), QFileDialog (model browser), Matplotlib impedance preview |
| Simulation | QComboBox (domain, power net), QDoubleSpinBox (freq range), QPushButton (Calculate), QProgressBar |
| Results | Matplotlib |Z11| plot (log-log, MHz axis), S11 plot (dB), QTableWidget (summary), export buttons |

### Settings Persistence

- **Application settings** (`pdn_calc_settings.json`): material folder, default via dims, window geometry, last files
- **Project files** (`.pdn_proj`): complete state of all tabs, JSON format

---

## 6. Validation Summary

### Phase 1 Critical Checks (8 items)

| Check | Verified |
|-------|----------|
| SPICE M = milli (10⁻³) | ✅ 19 test cases |
| mm → m unit conversion | ✅ Via L, Plane C values match analytical |
| GND return layer detection | ✅ Correct layer selected, dielectric-only distance |
| Via inductance range | ✅ MLO ~108 pH, PCB ~1256 pH |
| Cavity resonance frequency | ✅ f₁₀ error < 0.1% |
| Z0 = 1Ω (not 50Ω) | ✅ Source code confirmed |
| E2E minimal PDN | ✅ Decap dip at 18.2 MHz, ESR floor correct |
| ABCD cascade | ✅ Symmetric matrix verified |

### Phase 2 Bug Found and Fixed

**GND bump via short circuit:** Original code connected GND bump vias as (node 0, node 2) — a shunt across the port — producing Z11 ≈ 3.1 μΩ. Fixed by introducing a separate GND pad node (node 3), with port = (0, 3) and GND bump via = (2, 3).

### Test Coverage

115 total tests: 72 (Phase 1 core) + 6 (GUI smoke) + 2 (2-port solver) + 35 (edge cases)

---

## 7. Known Limitations

1. **Via mutual inductance neglected.** Parallel via L = L_single/N is conservative (overestimates L). For closely-spaced via arrays, a Neumann formula correction could reduce error.

2. **Rectangular cavity only.** Circular and irregular plane shapes use equivalent-rectangle approximation. Accuracy degrades for higher-order modes.

3. **Simple SPICE parser.** Only handles flat .SUBCKT with R, L, C elements. Nested subcircuits, behavioral models, and frequency-dependent elements are not supported. Use S2P files for complex vendor models.

4. **No inter-net coupling.** Each power net is analyzed independently. Crosstalk between adjacent power planes is not modeled.

5. **No transient analysis.** The tool operates in frequency domain only. Time-domain voltage noise requires separate post-processing or Inverse FFT.

---

## 8. Future Work

- Via mutual inductance correction (Neumann formula)
- Non-rectangular plane support (polygon decomposition)
- Multi-power-net simultaneous analysis
- Parameter sweep / batch calculation
- HFSS/Sigrity reference data comparison framework
- Touchstone .s2p export for 2-port (MLO or PCB standalone)
