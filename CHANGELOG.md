# Changelog

## Phase 4: Validation & Polish (2026-03-13)

### Added
- Input validation with descriptive error messages in `via_model`, `plane_model`, `substrate`
- Y-matrix condition number check with warning for ill-conditioned systems
- S2P extrapolation warning when target frequencies exceed data range
- GUI pre-calculation validation (stackup, materials, via params, power net)
- Edge case test suite (`test_edge_cases.py`) — 34 tests
- Stackup cross-section visualization widget
- Result plot improvements: MHz axis, frequency markers, resonance annotations
- Status bar with calculation result summary
- Keyboard shortcuts: Ctrl+N/O/S/R
- README.md and CHANGELOG.md

## Phase 3: Full Integration (2026-03-13)

### Added
- MLO+PCB merge via ABCD matrix cascade
- LGA ball model (SAC305 solder conductivity)
- Differential 2-port Z-matrix solver (`solve_z_2port_diff`)
- Project save/load (.pdn_proj JSON format)
- Settings persistence via QStandardPaths
- LGA ball height/diameter configuration in Geometry tab

## Phase 2: Single-Domain GUI (2026-03-13)

### Added
- Complete PySide6 GUI with 5 tabs
- Stackup & Materials tab with CSV import, color-coded layer types
- Geometry & Via tab with substrate shape, via dimensions, bump/LGA config
- Decap Configuration tab with SPICE/S2P model browser
- Simulation tab with domain selection and frequency range
- Results tab with |Z11| and S11 plots, summary table, CSV/S1P/PNG export
- Material database management with auto-load

## Phase 1: Core Engine (2026-03-13)

### Added
- Via inductance/resistance model (Goldfarb-Pucel)
- Parallel-plate capacitance and cavity resonance model
- Spreading inductance model
- SPICE netlist parser for RLC elements
- S2P Touchstone reader with 1-port conversion
- MNA-based circuit solver (1-port Z11, 2-port Z-matrix)
- ABCD matrix cascade for multi-section merge
- Material database CSV parser
- Stackup CSV parser with GND return layer auto-detection
- Power net CSV parser with GND unification
- Substrate shape calculations (circle/rectangle)
- Unit test suite — 80+ tests
