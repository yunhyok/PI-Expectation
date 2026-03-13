"""Stackup CSV parsing, GND return layer auto-detection."""

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .material_db import MaterialDB


@dataclass
class Layer:
    number: int
    name: str
    thickness: float      # mm (as stored in CSV)
    material_name: str
    is_metal: bool = False
    is_dielectric: bool = False


@dataclass
class Stackup:
    layers: list[Layer] = field(default_factory=list)

    def load_csv(self, filepath: str | Path, material_db: MaterialDB) -> None:
        """Load stackup from CSV and classify layers using the material DB."""
        filepath = Path(filepath)
        self.layers.clear()
        with open(filepath, newline='', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                mat_name = row['material'].strip()
                mat = material_db.get(mat_name)
                layer = Layer(
                    number=int(row['number']),
                    name=row['name'].strip(),
                    thickness=float(row['thickness']),
                    material_name=mat_name,
                    is_metal=mat.is_metal,
                    is_dielectric=mat.is_dielectric,
                )
                self.layers.append(layer)

    def get_layer(self, number: int) -> Layer:
        """Get layer by number. Raises ValueError if not found."""
        for layer in self.layers:
            if layer.number == number:
                return layer
        raise ValueError(f"Layer {number} not found in stackup")

    def metal_layers(self) -> list[Layer]:
        return [l for l in self.layers if l.is_metal]

    def get_layer_position(self, layer_number: int) -> float:
        """
        Get z-position (mm) of a layer's center, measured from top.
        Top of stackup = 0.
        """
        z = 0.0
        for layer in self.layers:
            if layer.number == layer_number:
                return z + layer.thickness / 2.0
            z += layer.thickness
        raise ValueError(f"Layer {layer_number} not found in stackup")

    def dielectric_between(self, layer_num_a: int, layer_num_b: int,
                           material_db: MaterialDB) -> tuple[float, float, float]:
        """
        Get the total dielectric thickness, average Dk, and average Df
        between two metal layers.
        Returns: (thickness_mm, avg_dk, avg_df)
        """
        pos_a = self.get_layer_position(layer_num_a)
        pos_b = self.get_layer_position(layer_num_b)
        if pos_a > pos_b:
            layer_num_a, layer_num_b = layer_num_b, layer_num_a

        in_range = False
        total_thickness = 0.0
        weighted_dk = 0.0
        weighted_df = 0.0
        for layer in self.layers:
            if layer.number == layer_num_a:
                in_range = True
                continue
            if layer.number == layer_num_b:
                break
            if in_range and layer.is_dielectric:
                mat = material_db.get(layer.material_name)
                total_thickness += layer.thickness
                weighted_dk += mat.dk * layer.thickness
                weighted_df += mat.df * layer.thickness

        if total_thickness == 0:
            return 0.0, 0.0, 0.0
        avg_dk = weighted_dk / total_thickness
        avg_df = weighted_df / total_thickness
        return total_thickness, avg_dk, avg_df

    def via_height(self, from_layer: int, to_layer: int) -> float:
        """
        Total thickness (mm) between two layers (inclusive of layer thicknesses
        at endpoints' half-thickness, i.e. center-to-center).
        """
        pos_a = self.get_layer_position(from_layer)
        pos_b = self.get_layer_position(to_layer)
        return abs(pos_b - pos_a)

    def total_thickness(self) -> float:
        """Total stackup thickness in mm."""
        return sum(l.thickness for l in self.layers)


def find_gnd_return_layer(stackup: Stackup, pwr_layer_num: int,
                          gnd_layer_nums: list[int],
                          device_side: str = 'top') -> Optional[int]:
    """
    Find nearest GND layer to a given PWR layer.
    Tie-break: prefer device-side (lower number for MLO, higher for PCB).
    device_side: 'top' for MLO (device at top), 'bottom' for PCB (device at bottom).
    """
    if not gnd_layer_nums:
        return None

    pwr_pos = stackup.get_layer_position(pwr_layer_num)
    best = None
    min_dist = float('inf')

    for gnd_num in gnd_layer_nums:
        gnd_pos = stackup.get_layer_position(gnd_num)
        dist = abs(gnd_pos - pwr_pos)
        if dist < min_dist:
            min_dist = dist
            best = gnd_num
        elif dist == min_dist:
            # Tie-break: prefer device side
            if device_side == 'top' and gnd_num < best:
                best = gnd_num
            elif device_side == 'bottom' and gnd_num > best:
                best = gnd_num

    return best
