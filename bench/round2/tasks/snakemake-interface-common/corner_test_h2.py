from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import List

from snakemake_interface_common.plugin_registry.plugin import PluginBase, SettingsBase


@dataclass
class Settings(SettingsBase):
    vals: List[float] = field(
        default_factory=list, metadata={"help": "vals", "nargs": "+"}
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


def test_s1_non_string_items_converted():
    s = Plugin().get_settings(SimpleNamespace(test_vals=[1, 2]))
    assert isinstance(s.vals, list)
    assert s.vals == [1.0, 2.0]
    assert all(type(x) is float for x in s.vals)
