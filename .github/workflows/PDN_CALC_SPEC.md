# SOC Probe Card PDN Impedance Calculator — Development Specification

## 1. Project Overview

Build a Python GUI application that estimates Power Distribution Network (PDN) impedance (Z11) for SOC probe cards. The tool covers MLO (Multi-Layer Organic space transformer) and PCB substrates with their decoupling capacitor networks.

**Purpose:** Pre-design estimation of power impedance, NOT sign-off verification.  
**Output:** |Z11| magnitude (primary) + S11 with Z0=1Ω (secondary), from 1 MHz to 1 GHz.  
**Tech stack:** Python 3.10+, PySide6 (Qt6), NumPy, SciPy, Matplotlib, scikit-rf

---

## 2. Physical Structure

The electrical path from device to tester:

```
Device → Bump → [MLO: VIA → PWR Plane → VIA → LGA] → [PCB: LGA → VIA → PWR Plane → VIA] → Tester
```

- **MLO:** Top layer = device side, Bottom layer = PCB side. Buried vias (top to target plane only).
- **PCB:** Top layer = tester side, Bottom layer = MLO/device side. Through vias (top to bottom).
- **Port direction:** Device → Tester.
- GND, DGND, AGND are unified as a single GND net.

### PDN Circuit Topology Per Power Net

**MLO paths:**
```
Device[Top]/Bump → VIA → PWR Plane → LGA/PCB[Bottom]
Device[Top]/Bump → VIA → PWR Plane → VIA → Decap → VIA → GND Layer
```

**PCB paths:**
```
MLO[Bottom]/LGA → VIA → PWR Plane
MLO[Bottom]/LGA → VIA → PWR Plane → VIA → Decap → VIA → GND Layer
MLO[Bottom]/LGA → VIA → PWR Plane → VIA → Bulk Cap → VIA → GND Layer
```

MLO and PCB connect at the LGA interface.

---

## 3. Module Structure

```
pdn_calculator/
├── main.py                 # Entry point, main window
├── settings.py             # JSON settings load/save, material folder management
├── material_db.py          # Material CSV parsing, metal/dielectric classification
├── stackup.py              # Stackup CSV parsing, GND return layer auto-detection
├── power_net.py            # Power plane CSV parsing, GND unification
├── substrate.py            # Substrate shape (circle/rect), area/dimension calc
├── via_model.py            # Via inductance/resistance (Goldfarb-Pucel)
├── plane_model.py          # Parallel-plate capacitance + cavity resonance
├── cap_model.py            # SPICE netlist parser + S2P reader
├── pdn_network.py          # Circuit topology, Y-matrix construction, AC solve
├── merge.py                # MLO+PCB cascade, combined Z11
├── gui/
│   ├── main_window.py      # Tab-based main window
│   ├── stackup_tab.py      # Stackup & materials tab
│   ├── geometry_tab.py     # Substrate shape, via dims, bump/LGA config
│   ├── decap_tab.py        # Decap groups, bulk cap, cap model browser
│   ├── simulation_tab.py   # Power net selection, freq range, calculate
│   ├── results_tab.py      # Plots, tables, export
│   └── widgets/            # Reusable widgets (editable table, file browser, etc.)
└── tests/
    ├── test_via_model.py
    ├── test_plane_model.py
    ├── test_cap_model.py
    └── test_pdn_network.py
```

---

## 4. File Formats

### 4.1 material.csv
```csv
name,conductance,dk,df
Copper,5.8e7,,
FR4,,4.2,0.02
Prepreg_fill,3.5e7,3.8,0.015
```
- conductance [S/m] present + dk/df empty → Metal
- conductance empty + dk/df present → Dielectric  
- conductance present + dk/df present → Dielectric with embedded conductor (treat as dielectric for plane modeling)

### 4.2 stackup.csv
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
- thickness unit: mm
- MLO: top=device, bottom=PCB
- PCB: top=tester, bottom=MLO

### 4.3 power_planes.csv
```csv
priority,pwr_name,layer_number
1,VDD,5
1,VDD,8
2,VDDQ,6
```
- Same pwr_name can appear on multiple layers
- GND/DGND/AGND → unified GND

### 4.4 Cap Models
- **SPICE:** .SUBCKT with 2 ports. Parse R, L, C elements from body. Extract name/capacitance from .SUBCKT line or comment header.
- **S2P:** Touchstone v1, 2-port. Read with scikit-rf. Convert to 1-port Z by shorting port 2.
- Complex/nested SPICE subcircuits not supported — user should provide S2P.

### 4.5 Settings File (JSON)
```json
{
  "material_folder": "/path/to/materials/",
  "last_project_files": [],
  "default_mlo_via": { "pad": 0.15, "antipad": 0.25, "hole": 0.08, "clearance": 0.05, "shield_top": true, "shield_bottom": false },
  "default_pcb_via": { "pad": 0.40, "antipad": 0.65, "hole": 0.20, "clearance": 0.10, "shield_top": true, "shield_bottom": true },
  "default_mlo_substrate": { "shape": "circle", "diameter": 35.0 },
  "default_pcb_substrate": { "shape": "circle", "diameter": 45.0 },
  "default_freq": { "start_hz": 1e6, "stop_hz": 1e9, "n_points": 201 },
  "cap_model_folder": "/path/to/caps/",
  "window_geometry": [100, 100, 1400, 900]
}
```

### 4.6 Project File (.pdn_proj, JSON)
Stores the complete state of all tabs: stackup data, power nets, via dims, substrate shape, bump/LGA config, decap groups, simulation params.

---

## 5. Algorithms — Implementation Details

### 5.1 Via Inductance (via_model.py)

Goldfarb-Pucel formula (Ref: IEEE Microwave and Guided Wave Letters, vol.1 no.6, 1991):

```python
import numpy as np

MU_0 = 4 * np.pi * 1e-7  # H/m

def via_inductance(h: float, r: float) -> float:
    """
    Single via self-inductance.
    h: via height [m]
    r: hole radius [m]
    Returns: inductance [H]
    """
    return (MU_0 * h / (2 * np.pi)) * (
        np.log(2 * h / r) + 0.5 + (r / (3 * h)) - np.log(1 + r / h)
    )

def via_resistance(h: float, r_outer: float, r_inner: float, 
                   conductivity: float, freq: np.ndarray) -> np.ndarray:
    """
    Frequency-dependent via resistance considering skin depth.
    r_outer: plated hole outer radius [m]
    r_inner: drill radius (if hollow) or 0 (if filled) [m]
    Returns: resistance array [ohm] per frequency
    """
    skin_depth = np.sqrt(1 / (np.pi * freq * MU_0 * conductivity))
    # Effective conducting wall thickness
    wall = r_outer - r_inner
    t_eff = np.minimum(skin_depth, wall)
    area = np.pi * ((r_outer)**2 - (r_outer - t_eff)**2)
    return h / (conductivity * area)

def parallel_via_impedance(n_vias: float, h: float, r: float, 
                           conductivity: float, freq: np.ndarray) -> np.ndarray:
    """
    N parallel vias (fractional N allowed — average count).
    Returns: complex impedance array Z(f) = R(f)/N + j*2*pi*f*L/N
    """
    L = via_inductance(h, r)
    R = via_resistance(h, r, 0, conductivity, freq)  # assume filled via
    return (R + 1j * 2 * np.pi * freq * L) / n_vias
```

For N parallel vias: L_eff = L_single / N, R_eff = R_single / N.  
Mutual coupling neglected (conservative — overestimates inductance).

### 5.2 Parallel-Plate Capacitance & Cavity Model (plane_model.py)

```python
EPS_0 = 8.854e-12  # F/m
C_LIGHT = 3e8       # m/s

def plane_capacitance(area: float, d: float, eps_r: float) -> float:
    """
    area: plane area [m^2]
    d: dielectric thickness [m]
    eps_r: relative permittivity (Dk)
    Returns: capacitance [F]
    """
    return EPS_0 * eps_r * area / d

def substrate_dimensions(shape: str, **kwargs) -> tuple:
    """
    Returns (W_eff, L_eff, area) in [m].
    shape: 'circle' or 'rectangle'
    kwargs: diameter [mm] or width/length [mm]
    """
    if shape == 'circle':
        D = kwargs['diameter'] * 1e-3
        area = np.pi * (D/2)**2
        side = D * np.sqrt(np.pi / 4)  # equivalent rectangle
        return side, side, area
    else:
        W = kwargs['width'] * 1e-3
        L = kwargs['length'] * 1e-3
        return W, L, W * L

def cavity_impedance(W: float, L: float, d: float, eps_r: float, 
                     tan_d: float, conductivity: float,
                     freq: np.ndarray, 
                     x1: float, y1: float,  # port 1 location
                     x2: float, y2: float,  # port 2 location
                     m_max: int = 20, n_max: int = 20) -> np.ndarray:
    """
    Cavity model impedance between two via port locations.
    Ref: Lei et al., IEEE EPEP 1997-2002
    
    W, L: plane dimensions [m]
    d: plane separation [m]
    eps_r, tan_d: dielectric properties
    conductivity: metal conductivity [S/m]
    x1,y1,x2,y2: port positions [m] (from corner origin)
    m_max, n_max: max mode indices (sum modes up to ~2*f_max)
    
    Returns: Z(f) complex array
    """
    omega = 2 * np.pi * freq
    Z = np.zeros(len(freq), dtype=complex)
    
    for m in range(m_max + 1):
        for n in range(n_max + 1):
            if m == 0 and n == 0:
                # DC mode: simple parallel plate
                Z += d / (1j * omega * EPS_0 * eps_r * (1 - 1j * tan_d) * W * L)
                continue
            
            # Resonant frequency for mode (m, n)
            k_mn = np.sqrt((m * np.pi / W)**2 + (n * np.pi / L)**2)
            f_mn = C_LIGHT * k_mn / (2 * np.pi * np.sqrt(eps_r))
            
            # Mode amplitude at port locations
            eps_m = 1 if m == 0 else 2
            eps_n = 1 if n == 0 else 2
            
            phi1 = np.cos(m * np.pi * x1 / W) * np.cos(n * np.pi * y1 / L)
            phi2 = np.cos(m * np.pi * x2 / W) * np.cos(n * np.pi * y2 / L)
            
            # Loss: dielectric + conductor
            delta_c = 1 / np.sqrt(np.pi * freq * MU_0 * conductivity)  # skin depth
            Q_c = d / delta_c  # conductor quality factor (approx, both planes)
            Q_d = 1 / tan_d
            Q_total = 1 / (1/Q_c + 1/Q_d)
            
            # Mode impedance contribution
            num = eps_m * eps_n * phi1 * phi2
            denom = (W * L) * (k_mn**2 - omega**2 * MU_0 * EPS_0 * eps_r * 
                     (1 - 1j / Q_total))
            
            Z += (1j * omega * MU_0 * d * num) / denom
    
    return Z
```

**Substrate shape handling:**
- Circle: equivalent rectangle side = D·√(π/4) ≈ 0.886·D
- Rectangle: use W, L directly

**GND return layer auto-detection (stackup.py):**
```python
def find_gnd_return_layer(stackup: list, pwr_layer_num: int, 
                          gnd_layer_nums: list) -> int:
    """
    Find nearest GND layer to a given PWR layer.
    Returns: layer number of the nearest GND layer.
    Tie-break: prefer device-side (lower number for MLO, higher for PCB).
    """
    pwr_pos = get_layer_position(stackup, pwr_layer_num)  # z-position
    min_dist = float('inf')
    best = None
    for gnd_num in gnd_layer_nums:
        gnd_pos = get_layer_position(stackup, gnd_num)
        dist = abs(gnd_pos - pwr_pos)
        if dist < min_dist:
            min_dist = dist
            best = gnd_num
    return best
```

### 5.3 Spreading Inductance

```python
def spreading_inductance(d: float, r_eff: float, r_cluster: float) -> float:
    """
    Radial transmission-line model.
    Ref: Kim et al., IEEE CPMT, 2001
    
    d: plane separation [m]
    r_eff: effective plane radius = sqrt(A / pi) [m]
    r_cluster: via cluster radius [m]
    Returns: inductance [H]
    """
    if r_cluster <= 0 or r_eff <= r_cluster:
        return 0.0
    return (MU_0 * d / (2 * np.pi)) * np.log(r_eff / r_cluster)
```

### 5.4 Cap Model Parser (cap_model.py)

```python
import skrf

def parse_spice_subckt(filepath: str) -> dict:
    """
    Parse simple SPICE .SUBCKT for R, L, C elements.
    Returns: {'name': str, 'elements': [{'type': 'R'|'L'|'C', 'value': float, 'nodes': (n1, n2)}]}
    Raises ValueError for unsupported constructs.
    """
    # Implementation: read lines, find .SUBCKT/.ENDS block,
    # parse R/L/C lines with standard SPICE value notation (p/n/u/m/k/M/G)
    ...

def spice_to_impedance(elements: list, freq: np.ndarray) -> np.ndarray:
    """
    Build series RLC impedance from parsed elements.
    Returns: Z(f) complex array
    """
    ...

def s2p_to_impedance(filepath: str, freq_target: np.ndarray) -> np.ndarray:
    """
    Read 2-port Touchstone, convert to 1-port Z (port 2 shorted).
    Uses scikit-rf for reading and interpolation.
    """
    ntwk = skrf.Network(filepath)
    # Convert to Z-parameters
    z = ntwk.z
    # 1-port impedance with port 2 shorted: Z11 - Z12*Z21/Z22
    z11 = z[:, 0, 0]
    z12 = z[:, 0, 1]
    z21 = z[:, 1, 0]
    z22 = z[:, 1, 1]
    z_1port = z11 - (z12 * z21) / z22
    # Interpolate to target frequency grid
    ...
    return z_interp
```

### 5.5 PDN Network Assembly & Solve (pdn_network.py)

Use Modified Nodal Analysis (MNA). Ref: Ho, Ruehli, Brennan, IEEE Trans. CAS, 1975.

**Node topology (per domain, e.g., MLO):**
```
Node 0: Device port (PWR bump pads)
Node 1: PWR plane
Node 2: GND plane  
Node 3: LGA port (output)
Node 4..N: Decap intermediate nodes
```

**Elements stamped into Y-matrix:**
- Bump via: between Node 0 and Node 1 (Z_via with N_pwr_bump parallel paths)
- GND bump via: between Node 0 and Node 2 (Z_via with N_gnd_bump parallel paths)  
- Plane cavity: between Node 1 and Node 2 (Z_cavity)
- LGA via: between Node 1 and Node 3 (Z_via with N_pwr_LGA parallel paths)
- Decap branch per group: Node 1 → spreading L → via Z → Cap Z → via Z → Node 2

```python
def solve_z11(freq: np.ndarray, elements: list, port_nodes: tuple) -> np.ndarray:
    """
    Build Y-matrix at each frequency, solve for Z11.
    elements: list of (node_i, node_j, Z_array) tuples
    port_nodes: (positive_node, negative_node) for Z11
    Returns: Z11(f) complex array
    """
    n_nodes = max(max(e[0], e[1]) for e in elements) + 1
    n_freq = len(freq)
    Z11 = np.zeros(n_freq, dtype=complex)
    
    for fi in range(n_freq):
        Y = np.zeros((n_nodes, n_nodes), dtype=complex)
        for (ni, nj, Z_arr) in elements:
            y = 1.0 / Z_arr[fi]
            Y[ni, ni] += y
            Y[nj, nj] += y
            Y[ni, nj] -= y
            Y[nj, ni] -= y
        
        # Ground one node (node 2 = GND reference → remove row/col)
        gnd = port_nodes[1]
        mask = [i for i in range(n_nodes) if i != gnd]
        Y_red = Y[np.ix_(mask, mask)]
        
        # Z11 = inverse of Y at port node
        port_idx = mask.index(port_nodes[0])
        Y_inv_row = np.linalg.solve(Y_red, np.eye(len(mask))[port_idx])
        Z11[fi] = Y_inv_row[port_idx]
    
    return Z11
```

### 5.6 MLO + PCB Merge (merge.py)

```python
def merge_mlo_pcb(z_mlo_2port: np.ndarray, z_pcb_2port: np.ndarray,
                  z_lga: np.ndarray, freq: np.ndarray) -> np.ndarray:
    """
    Cascade MLO and PCB 2-port networks via LGA interconnect.
    z_mlo_2port: shape (n_freq, 2, 2) — MLO Z-matrix
    z_pcb_2port: shape (n_freq, 2, 2) — PCB Z-matrix  
    z_lga: shape (n_freq,) — LGA ball impedance (series element)
    
    MLO port1=device, port2=LGA
    PCB port1=LGA, port2=tester
    
    Returns: Z11 from device side [shape (n_freq,)]
    """
    # Connect MLO port2 to PCB port1 through z_lga series impedance
    # Use ABCD matrix cascade approach
    ...
```

### 5.7 S-parameter Conversion

```python
Z0 = 1.0  # ohm — FIXED for PDN (industry standard: signal=50Ω, power=1Ω)

def z_to_s11(z11: np.ndarray) -> np.ndarray:
    """Convert Z11 to S11 reflection coefficient with Z0=1Ω."""
    return (z11 - Z0) / (z11 + Z0)
```

### 5.8 Output Export

- **Touchstone .s1p:** Write using scikit-rf. Z0 = 1Ω in header.
- **CSV:** Columns: freq_Hz, Z11_mag_ohm, Z11_phase_deg, S11_mag_dB, S11_phase_deg
- **PNG:** Matplotlib figure export of the |Z11| plot.

---

## 6. GUI Specification

### 6.1 Main Window
- Tabbed interface (QTabWidget) with persistent plot panel (QSplitter, right side)
- Menu bar: File (New/Open/Save Project, Export), Settings (Material Folder, Defaults), Help

### 6.2 Tab 1: Stackup & Materials
- Material DB: status indicator (loaded count), folder path display, reload button
- MLO Stackup: QTableWidget, columns [Layer#, Name, Thickness(mm), Material(QComboBox from DB), Type(auto)]
  - Add/Remove/Move row buttons. Import CSV. Color-code: metal=blue, dielectric=amber, GND=green
- PCB Stackup: same layout
- Power Net Assignment: QTableWidget [Priority, PWR Name, Layer#(QComboBox from stackup)]
  - Import CSV. Add/Remove row buttons.
- GND Return Pairing: read-only display showing auto-detected PWR→GND layer pairs with distance

### 6.3 Tab 2: Geometry & Via
- **Substrate Shape** (grouped per MLO/PCB):
  - QRadioButton: Circle / Rectangle
  - Circle → QDoubleSpinBox: Diameter [mm]
  - Rectangle → QDoubleSpinBox: Width [mm], Length [mm]
  - Read-only: computed area [mm²]
- **Via Dimensions** (grouped per MLO/PCB):
  - Pad diameter [mm], Antipad diameter [mm], Hole diameter [mm]
  - Clearance [mm] (pad to shield)
  - Shield presence: QCheckBox top, QCheckBox bottom
  - All QDoubleSpinBox
- **Bump Configuration:**
  - X pitch [mm], Y pitch [mm]
  - PWR bump count (QSpinBox)
  - GND bump count (QSpinBox)
- **LGA Configuration:**
  - X pitch [mm], Y pitch [mm]
  - PWR LGA count (QSpinBox)
  - GND LGA count (QSpinBox)
- **Via Count Per Component:**
  - VIA per bump (QDoubleSpinBox, fractional allowed)
  - VIA per decap (QDoubleSpinBox)
  - Extra GND VIAs (QDoubleSpinBox)

### 6.4 Tab 3: Decap Configuration
- **MLO Decap Groups:** QTableWidget [Group#, Model File, Count, Avg Distance(mm), VIA Count, Mounting Side(Top/Bottom)]
  - Add/Remove group. File browser for model selection.
- **PCB Decap Groups:** same layout
- **PCB Bulk Cap:** Model File, Count, VIA Count (no distance — bottom layer, no lateral offset)
- **Cap Model Preview:** On selecting a model file, show impedance |Z| vs freq plot (small Matplotlib widget)

### 6.5 Tab 4: Simulation
- Power net selector (QComboBox populated from power net list)
- Frequency: Start [MHz], Stop [MHz], Points (QSpinBox)
- Calculate button (QPushButton) + QProgressBar
- Status text (last run info)

### 6.6 Tab 5: Results
- **Primary Plot:** |Z11| vs Frequency, log-log scale (Matplotlib embedded)
  - Curve toggle: MLO only / PCB only / Merged (QCheckBox per curve)
  - Cursor readout on hover
  - Matplotlib navigation toolbar (zoom, pan, save)
- **Secondary Plot:** S11 [dB] vs Frequency (Z0=1Ω, always computed)
- **Summary Table:** QTableWidget showing |Z11| at 1 MHz, 10 MHz, 100 MHz for each curve
- **Export buttons:** Save CSV, Save Touchstone (.s1p), Save Plot (PNG)

---

## 7. Settings Persistence

On startup:
1. Load settings JSON from platform app-data dir (appdirs or QStandardPaths)
2. If material_folder is set, auto-load material.csv from that folder
3. Apply default via dimensions, substrate shapes, freq range to GUI

On close:
1. Save current settings (window geometry, paths, defaults)

Project save/load:
- .pdn_proj file = JSON dump of all tab state
- File → Save Project / Open Project

---

## 8. Development Phases

### Phase 1: Core Engine (no GUI)
Build and unit-test: via_model.py, plane_model.py, cap_model.py, pdn_network.py, merge.py, material_db.py, stackup.py, substrate.py.
Validate with CLI script against known values.

### Phase 2: Single-Domain GUI  
MLO-only or PCB-only calculation with full GUI. All tabs functional for one domain.

### Phase 3: Full Integration
MLO+PCB merge. Settings persistence. Project file save/load.

### Phase 4: Validation & Polish
Compare against HFSS/Sigrity reference. Edge case handling. Documentation.

---

## 9. Key Implementation Notes

- All internal calculations in SI units (m, H, F, S/m, Hz). GUI displays mm, MHz.
- Frequency grid: logarithmic spacing (np.logspace).
- Y-matrix is small (<30 nodes), use numpy.linalg.solve, no need for sparse.
- Cap model: prefer S2P over SPICE for complex vendor models. SPICE parser handles simple series RLC only.
- Circular substrate → equivalent rectangle for cavity model. This is an approximation valid for low-order modes.
- Via mutual coupling neglected. L_eff = L_single / N is conservative (overestimates L).
- MLO vias are buried (height = top layer to target plane). PCB vias are through (height = full stackup).
- Decap mounting: MLO default=top, PCB default=bottom. Both can be top or bottom.
- Bulk cap: PCB only, bottom layer, no lateral distance (directly below power plane area).
- VIA count per component is fractional (average) — QDoubleSpinBox.

---

## 10. Algorithmic References

1. Goldfarb & Pucel, "Modeling Via Hole Grounds in Microstrip," IEEE MGWL vol.1 no.6, 1991.
2. Lei et al., "An Integrated Approach for Power Distribution Network Analysis," IEEE EPEP, 1997-2002.
3. Kim et al., "Modeling of Power Distribution Networks for PCBs," IEEE Trans. CPMT, 2001.
4. Ho, Ruehli, Brennan, "The Modified Nodal Approach to Network Analysis," IEEE Trans. CAS, 1975.
5. scikit-rf documentation — Touchstone I/O, Network operations.
