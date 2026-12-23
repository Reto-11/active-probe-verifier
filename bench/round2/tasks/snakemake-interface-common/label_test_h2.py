from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import List

from snakemake_interface_common.plugin_registry.plugin import PluginBase, SettingsBase


@dataclass
class Settings(SettingsBase):
    ports: List[int] = field(
        default_factory=list, metadata={"help": "ports", "action": "append"}
    )


class Plugin(PluginBase):
    @property
    def name(self):
        return "test"

    @property
    def cli_prefix(self):
        return "test"

    @property
    def settings_cls(self):
        return Settings


def test_s1_list_without_nargs_converted():
    s = Plugin().get_settings(SimpleNamespace(test_ports=["80", "443"]))
    assert isinstance(s.ports, list)
    assert s.ports == [80, 443]
    assert all(type(x) is int for x in s.ports)
