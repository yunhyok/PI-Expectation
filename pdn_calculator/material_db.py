"""Material CSV parsing, metal/dielectric classification."""

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class Material:
    name: str
    conductance: Optional[float]  # S/m, None if dielectric-only
    dk: Optional[float]           # relative permittivity, None if metal-only
    df: Optional[float]           # loss tangent, None if metal-only

    @property
    def is_metal(self) -> bool:
        """Metal: conductance present, dk/df empty."""
        return self.conductance is not None and self.dk is None and self.df is None

    @property
    def is_dielectric(self) -> bool:
        """Dielectric: dk/df present (conductance may or may not be present)."""
        return self.dk is not None and self.df is not None


class MaterialDB:
    def __init__(self):
        self.materials: dict[str, Material] = {}

    def load_csv(self, filepath: str | Path) -> None:
        """Load materials from a CSV file. Adds to existing materials."""
        filepath = Path(filepath)
        with open(filepath, newline='', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                name = row['name'].strip()
                conductance = _parse_float(row.get('conductance', ''))
                dk = _parse_float(row.get('dk', ''))
                df = _parse_float(row.get('df', ''))
                self.materials[name] = Material(
                    name=name, conductance=conductance, dk=dk, df=df
                )

    def get(self, name: str) -> Material:
        """Get material by name. Raises KeyError if not found."""
        return self.materials[name]

    def metals(self) -> list[Material]:
        return [m for m in self.materials.values() if m.is_metal]

    def dielectrics(self) -> list[Material]:
        return [m for m in self.materials.values() if m.is_dielectric]

    def __len__(self) -> int:
        return len(self.materials)


def _parse_float(value: str) -> Optional[float]:
    """Parse a float from string, return None if empty or whitespace."""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    return float(value)
