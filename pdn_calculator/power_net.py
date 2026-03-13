"""Power plane CSV parsing, GND unification."""

import csv
from dataclasses import dataclass, field
from pathlib import Path

# GND net names that are unified as a single GND net
GND_NAMES = frozenset({'GND', 'DGND', 'AGND'})


@dataclass
class PowerNetEntry:
    priority: int
    pwr_name: str
    layer_number: int


@dataclass
class PowerNetConfig:
    entries: list[PowerNetEntry] = field(default_factory=list)

    def load_csv(self, filepath: str | Path) -> None:
        """Load power plane assignments from CSV."""
        filepath = Path(filepath)
        self.entries.clear()
        with open(filepath, newline='', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                self.entries.append(PowerNetEntry(
                    priority=int(row['priority']),
                    pwr_name=row['pwr_name'].strip(),
                    layer_number=int(row['layer_number']),
                ))

    def power_net_names(self) -> list[str]:
        """Unique non-GND power net names, ordered by priority."""
        seen = set()
        result = []
        for entry in sorted(self.entries, key=lambda e: e.priority):
            name = self._unify_name(entry.pwr_name)
            if name not in GND_NAMES and name not in seen:
                seen.add(name)
                result.append(name)
        return result

    def layers_for_net(self, net_name: str) -> list[int]:
        """Get all layer numbers assigned to a power net name."""
        unified = self._unify_name(net_name)
        return [
            e.layer_number for e in self.entries
            if self._unify_name(e.pwr_name) == unified
        ]

    def gnd_layers(self) -> list[int]:
        """Get all layer numbers that are GND (unified)."""
        result = []
        for e in self.entries:
            if self._unify_name(e.pwr_name) in GND_NAMES:
                if e.layer_number not in result:
                    result.append(e.layer_number)
        return result

    @staticmethod
    def _unify_name(name: str) -> str:
        """Unify GND variants to 'GND'."""
        upper = name.strip().upper()
        if upper in GND_NAMES:
            return 'GND'
        return name.strip()
