from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import List, Optional

from snakemake_interface_common.plugin_registry.plugin import PluginBase, SettingsBase


@dataclass
class Settings(SettingsBase):
    one: Optional[Path] = field(default=None, metadata={"help": "one"})
    many: List[Path] = field(
        default_factory=list, metadata={"help": "many", "nargs": "+"}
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


def test_s3_path_items_match_single_value_treatment(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SMK_WITNESS_DATA", "~/data")
    raw = "$SMK_WITNESS_DATA/f"
    s = Plugin().get_settings(SimpleNamespace(test_one=raw, test_many=[raw]))
    assert s.many == [s.one]
