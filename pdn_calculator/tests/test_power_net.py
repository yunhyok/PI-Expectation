"""Tests for power_net.py."""

import tempfile
from pathlib import Path

import pytest

from pdn_calculator.power_net import PowerNetConfig, GND_NAMES


class TestPowerNetConfig:
    def _write_csv(self, content: str) -> Path:
        f = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False)
        f.write(content)
        f.close()
        return Path(f.name)

    def test_load_and_query(self):
        csv = "priority,pwr_name,layer_number\n1,VDD,5\n1,VDD,8\n2,VDDQ,6\n"
        path = self._write_csv(csv)
        config = PowerNetConfig()
        config.load_csv(path)
        assert len(config.entries) == 3
        assert config.layers_for_net('VDD') == [5, 8]
        assert config.layers_for_net('VDDQ') == [6]
        path.unlink()

    def test_power_net_names_ordered_by_priority(self):
        csv = "priority,pwr_name,layer_number\n2,VDDQ,6\n1,VDD,5\n"
        path = self._write_csv(csv)
        config = PowerNetConfig()
        config.load_csv(path)
        names = config.power_net_names()
        assert names == ['VDD', 'VDDQ']
        path.unlink()

    def test_gnd_unification(self):
        csv = "priority,pwr_name,layer_number\n0,GND,3\n0,DGND,7\n0,AGND,9\n1,VDD,5\n"
        path = self._write_csv(csv)
        config = PowerNetConfig()
        config.load_csv(path)
        gnd = config.gnd_layers()
        assert set(gnd) == {3, 7, 9}
        # GND should not appear in power_net_names
        names = config.power_net_names()
        assert 'GND' not in names
        assert 'DGND' not in names
        assert 'AGND' not in names
        assert 'VDD' in names
        path.unlink()

    def test_gnd_names_constant(self):
        assert 'GND' in GND_NAMES
        assert 'DGND' in GND_NAMES
        assert 'AGND' in GND_NAMES
