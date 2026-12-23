from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import List

from snakemake_interface_common.plugin_registry.plugin import PluginBase, SettingsBase


@dataclass
class Settings(SettingsBase):
    pair: List[int] = field(
        default_factory=list, metadata={"help": "pair", "nargs": 2}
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


def test_s1_fixed_count_list_converted():
    s = Plugin().get_settings(SimpleNamespace(test_pair=["80", "443"]))
    assert isinstance(s.pair, list)
    assert s.pair == [80, 443]
    assert all(type(x) is int for x in s.pair)
