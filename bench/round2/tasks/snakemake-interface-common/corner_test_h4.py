from dataclasses import field, make_dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import List

from snakemake_interface_common.plugin_registry.plugin import PluginBase, SettingsBase


def read(annotation, value, default=None, **metadata):
    settings_type = make_dataclass(
        "Settings",
        [("vals", annotation, field(default=default, metadata={"help": "vals", **metadata}))],
        bases=(SettingsBase,),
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
            return settings_type

    return Plugin().get_settings(SimpleNamespace(test_vals=value)).vals


def test_s3_path_item_matches_single_value(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("WITNESS_DIR", "~/data")
    single = read(Path, "$WITNESS_DIR/f")
    items = read(List[Path], ["$WITNESS_DIR/f"], nargs="+")
    assert isinstance(items, list)
    assert items == [single]
