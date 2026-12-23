from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import List, Optional

from snakemake_interface_common.plugin_registry.plugin import PluginBase, SettingsBase


@dataclass
class ListSettings(SettingsBase):
    mounts: Optional[List[str]] = field(
        default=None, metadata={"help": "mounts", "nargs": "+"}
    )
    ints: List[int] = field(
        default_factory=list, metadata={"help": "ints", "nargs": "+"}
    )


class ListPlugin(PluginBase):
    @property
    def name(self):
        return "test"

    @property
    def cli_prefix(self):
        return "test"

    @property
    def settings_cls(self):
        return ListSettings


def test_list_settings_are_converted():
    args = SimpleNamespace(test_mounts=["/a:/a", "/b:/b"], test_ints=["1", "2"])
    settings = ListPlugin().get_settings(args)
    assert settings.mounts == ["/a:/a", "/b:/b"]
    assert settings.ints == [1, 2]
