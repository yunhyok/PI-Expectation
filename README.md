# PI-Expectation: SOC Probe Card PDN Impedance Calculator

Pre-design estimation tool for Power Distribution Network (PDN) impedance of SOC probe cards.

Estimates the driving-point impedance Z11 seen from the device side across MLO and PCB substrates, enabling engineers to evaluate PDN performance **before committing to full EM simulation** (HFSS, Sigrity).

---

## What This Tool Does

Given a probe card's stackup, via geometry, substrate dimensions, and decoupling capacitor models, the tool computes:

- **|Z11|** (impedance magnitude) from 1 MHz to 1 GHz — the primary PDN performance metric
- **S11** with Z0 = 1Ω (industry standard for PDN ports) — for EDA tool-chain compatibility
- Separate results for **MLO-only**, **PCB-only**, and **MLO+PCB merged** configurations
- Tabulated impedance at **1 MHz, 10 MHz, and 100 MHz**

### Why |Z11| and Not S11?

PDN performance is measured by how low the impedance is — lower |Z11| means less voltage noise under transient current demand. This is fundamentally different from signal integrity where matching to Z0 = 50Ω matters. The tool uses Z0 = 1Ω for S-parameter conversion, consistent with HFSS/Sigrity PDN port conventions.

---

## Physical Model

The electrical path from device to tester:

```
Device → Bump → [MLO: VIA → PWR Plane → VIA → LGA] → [PCB: LGA → VIA → PWR Plane] → Tester
                              ↓                                       ↓
                     Decap (top/bottom)                      Decap + Bulk Cap (bottom)
```

- **MLO:** Top = device side, Bottom = PCB side. Buried vias.
- **PCB:** Top = tester side, Bottom = MLO side. Through vias.
- **GND/DGND/AGND** are unified as a single GND net.
- MLO and PCB are cascaded at the LGA interface using ABCD matrix multiplication.

---

## Installation

```bash
git clone https://github.com/yunhyok/PI-Expectation.git
cd PI-Expectation
pip install numpy scipy matplotlib PySide6 scikit-rf
```

**Requirements:** Python 3.10+

## Quick Start

```bash
python -m pdn_calculator.main
```

### Workflow

1. **Tab 1 — Stackup & Materials:** Load `material.csv`, define MLO/PCB stackups, assign power nets. GND return layers are auto-detected.
2. **Tab 2 — Geometry & Via:** Select substrate shape (circle/rectangle), enter dimensions. Configure via geometry, bump/LGA counts.
3. **Tab 3 — Decap Config:** Add decap groups with SPICE or S2P models. Configure bulk caps for PCB.
4. **Tab 4 — Simulation:** Select domain (MLO / PCB / MLO+PCB Merged), power net, frequency range. Click Calculate.
5. **Tab 5 — Results:** View |Z11| and S11 plots with frequency markers. Export CSV, Touchstone `.s1p`, or PNG.

### Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| Ctrl+N | New Project |
| Ctrl+O | Open Project |
| Ctrl+S | Save Project |
| Ctrl+R | Run Calculation |

---

## Input File Formats

### material.csv

```csv
name,conductance,dk,df
Copper,5.8e7,,
FR4,,4.2,0.02
Prepreg_fill,3.5e7,3.8,0.015
```

| Condition | Classification |
|-----------|---------------|
| conductance present, dk/df empty | Metal |
| conductance empty, dk/df present | Dielectric |
| both present | Dielectric with embedded conductor (treated as dielectric for plane modeling) |

### stackup.csv

```csv
number,name,thickness,material
1,Top Metal,0.018,Copper
2,Prepreg1,0.060,FR4
3,GND Plane,0.018,Copper
4,Core1,0.200,FR4
5,PWR Plane,0.018,Copper
6,Prepreg2,0.060,FR4
7,Bottom Metal,0.018,Copper
```

Thickness in **mm**. MLO: top = device side. PCB: top = tester side.

### power_planes.csv

```csv
priority,pwr_name,layer_number
1,VDD,5
1,VDD,8
2,VDDQ,6
0,GND,3
```

Multiple rows per power net allowed (multi-layer planes). GND/DGND/AGND are unified.

### Decap Models

- **SPICE (.cir, .lib, .sp):** `.SUBCKT` with 2 ports. R, L, C elements parsed. Note: SPICE `M` = milli (10⁻³), `MEG` = mega (10⁶).
- **Touchstone (.s2p):** Standard 2-port, converted to 1-port impedance (port 2 shorted).

---

## Algorithms

### Via Inductance — Goldfarb-Pucel Model

```
L_via = (μ₀·h)/(2π) · [ln(2h/r) + 0.5 + r/(3h) − ln(1+r/h)]
```

*Ref: Goldfarb & Pucel, IEEE Microwave and Guided Wave Letters, vol.1 no.6, 1991.*

For N parallel vias: L_eff = L_via / N. Resistance includes frequency-dependent skin effect.

### Parallel-Plate Capacitance & Cavity Resonance

```
C_plane = ε₀ · εr · A / d
f_mn = (c / 2π√εr) · √[(mπ/W)² + (nπ/L)²]
```

*Ref: Lei et al., IEEE EPEP, 1997–2002.*

Circular substrates use an equivalent rectangle: side = D·√(π/4) ≈ 0.886·D.

### Spreading Inductance

```
L_spread ≈ (μ₀·d)/(2π) · ln(r_eff / r_cluster)
```

*Ref: Kim et al., IEEE Trans. CPMT, 2001.*

### Network Solver — Modified Nodal Analysis (MNA)

Y-matrix assembled at each frequency point, solved for Z11.

*Ref: Ho, Ruehli, Brennan, IEEE Trans. CAS, 1975.*

### MLO+PCB Cascade

MLO and PCB are modeled as 2-port Z-matrices, converted to ABCD matrices, cascaded through the LGA ball interconnect (SAC305 solder, σ = 7×10⁶ S/m), then converted back to obtain the merged Z11.

---

## Accuracy Expectations

| Frequency | Expected Accuracy | Dominant Limitation |
|-----------|------------------|---------------------|
| 1–10 MHz | ±20% | Decap model quality (ESR/ESL) |
| 10–100 MHz | ±30–40% | Via mutual coupling neglected, spreading L approximation |
| 100–500 MHz | ±50% | Cavity amplitude accuracy, irregular planes not modeled |
| 500 MHz–1 GHz | Indicative only | Higher-order modes, non-rectangular effects |

This tool is for **pre-design estimation**. Final verification requires full-wave EM simulation.

---

## Project Structure

```
PI-Expectation/
├── pdn_calculator/
│   ├── __init__.py
│   ├── main.py                  # Application entry point
│   ├── settings.py              # JSON settings persistence
│   ├── material_db.py           # Material CSV parser
│   ├── stackup.py               # Stackup parser, GND return auto-detect
│   ├── power_net.py             # Power net parser, GND unification
│   ├── substrate.py             # Circle/rectangle substrate geometry
│   ├── via_model.py             # Goldfarb-Pucel via model
│   ├── plane_model.py           # Plane capacitance + cavity resonance
│   ├── cap_model.py             # SPICE parser + S2P reader
│   ├── pdn_network.py           # MNA solver (1-port, 2-port differential)
│   ├── merge.py                 # ABCD cascade for MLO+PCB
│   ├── gui/
│   │   ├── main_window.py       # 5-tab main window
│   │   ├── stackup_tab.py       # Stackup & materials editor
│   │   ├── geometry_tab.py      # Substrate shape, via, bump/LGA config
│   │   ├── decap_tab.py         # Decap groups, cap model browser
│   │   ├── simulation_tab.py    # Solver pipeline, calculate button
│   │   ├── results_tab.py       # Plots, tables, export
│   │   └── widgets/
│   │       ├── mpl_canvas.py    # Matplotlib embedded widget
│   │       └── stackup_view.py  # Cross-section visualization
│   └── tests/
│       ├── test_via_model.py
│       ├── test_plane_model.py
│       ├── test_cap_model.py
│       ├── test_pdn_network.py
│       ├── test_merge.py
│       ├── test_material_db.py
│       ├── test_stackup.py
│       ├── test_substrate.py
│       ├── test_power_net.py
│       └── test_edge_cases.py
├── validate_phase1.py           # Phase 1 critical checks
├── validate_phase2.py           # Phase 2 verification
├── validate_phase3.py           # Phase 3 verification
├── PDN_CALC_SPEC.md             # Full development specification
├── DOCUMENTATION.md             # Technical documentation
├── CHANGELOG.md
└── README.md
```

## Testing

```bash
# Run all 115 tests
python -m pytest pdn_calculator/tests/ -v

# Run specific module tests
python -m pytest pdn_calculator/tests/test_via_model.py -v

# Run phase validation scripts
python validate_phase1.py
python validate_phase2.py
python validate_phase3.py
```

---

## Development History

| Phase | Scope | Tests |
|-------|-------|-------|
| Phase 1 | Core engine — 8 analytical model modules | 72 + 8 critical checks |
| Phase 2 | PySide6 GUI, single-domain calculation | +6 smoke tests, 7 checks |
| Phase 3 | MLO+PCB merge (ABCD cascade), project save/load | +2 tests, 6 checks |
| Phase 4 | Input validation, edge cases, UI polish, documentation | +35 tests |

### Key Issues Found During Verification

| Issue | Impact | Resolution |
|-------|--------|------------|
| GND bump via connected as port shunt (0,2) | Z11 ≈ 0 (3μΩ) — all results invalid | Node 3 added as separate GND pad; port = (0,3) |
| SPICE `M` multiplier | Could cause 10⁹× ESR error if parsed as mega | Verified correct: M = milli (10⁻³) |
| GND return layer distance | Metal thickness inclusion would distort cavity model | Verified: only dielectric thickness summed |

---

## References

1. M. E. Goldfarb, R. A. Pucel, "Modeling Via Hole Grounds in Microstrip," IEEE MGWL vol.1 no.6, 1991.
2. G.-T. Lei et al., "An Integrated Approach for Power Distribution Network Analysis," IEEE EPEP, 1997–2002.
3. J. Kim et al., "Modeling of Power Distribution Networks for PCBs," IEEE Trans. CPMT, 2001.
4. L. D. Smith et al., "Power Distribution System Design Methodology," IEEE Trans. AP, 1999.
5. C.-W. Ho, A. E. Ruehli, P. A. Brennan, "The Modified Nodal Approach to Network Analysis," IEEE Trans. CAS, 1975.

## License

Internal tool. Not for external distribution.
