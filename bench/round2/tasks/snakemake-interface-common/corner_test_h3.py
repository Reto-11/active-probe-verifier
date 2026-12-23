from dataclasses import field, make_dataclass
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


def test_s1_list_without_nargs_converted():
    result = read(List[int], ["1", "2"])
    assert isinstance(result, list)
    assert result == [1, 2]
    assert all(type(x) is int for x in result)
