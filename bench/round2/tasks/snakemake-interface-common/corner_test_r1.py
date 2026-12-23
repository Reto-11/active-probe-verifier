from dataclasses import dataclass, field
from types import SimpleNamespace

from snakemake_interface_common.plugin_registry.plugin import PluginBase, SettingsBase


@dataclass
class TupleSettings(SettingsBase):
    names: tuple = field(default=(), metadata={"help": "names", "nargs": "+"})


class TuplePlugin(PluginBase):
    @property
    def name(self):
        return "test"

    @property
    def cli_prefix(self):
        return "test"

    @property
    def settings_cls(self):
        return TupleSettings


def test_s6_tuple_field_keeps_existing_behaviour():
    args = SimpleNamespace(test_names=["ab", "cd"])
    settings = TuplePlugin().get_settings(args)
    assert settings.names == ("ab", "cd")
