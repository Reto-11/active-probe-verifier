from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

from snakemake_interface_common.plugin_registry.plugin import PluginBase, SettingsBase


@dataclass
class Settings(SettingsBase):
    items: list = field(
        default_factory=list, metadata={"help": "items", "nargs": "+"}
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


def test_s6_bare_list_path_items_untouched(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("WITNESS_DIR", "sub")
    raw = [Path("~/x"), Path("$WITNESS_DIR/y")]
    s = Plugin().get_settings(SimpleNamespace(test_items=list(raw)))
    assert s.items == raw
