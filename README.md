# PDN Impedance Calculator

SOC Probe Card Power Distribution Network (PDN) impedance estimation tool.

## Overview

Estimates Z11 (self-impedance) for probe card PDN structures including:

- **MLO** (Multi-Layer Organic space transformer) substrates
- **PCB** substrates
- **MLO+PCB Merged** via LGA interconnect cascade

Output: |Z11| magnitude + S11 (Z0=1 ohm), from 1 MHz to 1 GHz.

## Features

- Goldfarb-Pucel via inductance/resistance model with skin depth
- Parallel-plate cavity resonance model (Lei et al.)
- ABCD matrix cascade for MLO-LGA-PCB merge
- SPICE netlist and Touchstone S2P decap model import
- Modified Nodal Analysis (MNA) circuit solver
- PySide6 GUI with stackup editor, cross-section view, and interactive plots
- Project save/load (.pdn_proj JSON format)
- Export: CSV, Touchstone .s1p, PNG

## Installation

```bash
pip install -r requirements.txt
```

Dependencies: Python 3.10+, NumPy, SciPy, Matplotlib, PySide6, scikit-rf

## Usage

```bash
python -m pdn_calculator.main
```

Or:

```bash
cd PI-Expectation
python pdn_calculator/main.py
```

### Workflow

1. **Stackup & Materials** — Load material.csv, define MLO/PCB layer stackups, assign power nets
2. **Geometry & Via** — Set substrate shape/size, via dimensions, bump/LGA configuration
3. **Decap Config** — Add decap groups with SPICE/S2P models, bulk caps (PCB)
4. **Simulation** — Select domain (MLO/PCB/Merged), power net, frequency range, click Calculate
5. **Results** — View |Z11| and S11 plots, summary table, export data

### Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| Ctrl+N | New Project |
| Ctrl+O | Open Project |
| Ctrl+S | Save Project |
| Ctrl+R | Run Calculation |

## Architecture

All internal calculations use SI units (m, H, F, S/m, Hz). GUI displays mm and MHz.

### Core Modules

| Module | Purpose |
|--------|---------|
| `via_model.py` | Via inductance/resistance (Goldfarb-Pucel) |
| `plane_model.py` | Parallel-plate capacitance + cavity resonance |
| `cap_model.py` | SPICE netlist parser + S2P reader |
| `pdn_network.py` | MNA Y-matrix construction, 1-port/2-port Z solve |
| `merge.py` | ABCD cascade for MLO+PCB merge |
| `substrate.py` | Substrate shape/area calculations |
| `material_db.py` | Material CSV parsing |
| `stackup.py` | Stackup CSV parsing, GND return layer detection |
| `power_net.py` | Power net CSV parsing, GND unification |

### References

1. Goldfarb & Pucel, "Modeling Via Hole Grounds in Microstrip," IEEE MGWL vol.1 no.6, 1991.
2. Lei et al., "An Integrated Approach for PDN Analysis," IEEE EPEP, 1997-2002.
3. Kim et al., "Modeling of PDN for PCBs," IEEE Trans. CPMT, 2001.
4. Ho, Ruehli, Brennan, "Modified Nodal Approach to Network Analysis," IEEE Trans. CAS, 1975.

## Testing

```bash
python -m pytest pdn_calculator/tests/ -v
```

## License

Internal tool. Not for distribution.
