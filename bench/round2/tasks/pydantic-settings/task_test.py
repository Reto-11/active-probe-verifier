from pydantic_settings import BaseSettings, CliApp, CliSubCommand, CliUnknownArgs


class SubCmd(BaseSettings, cli_ignore_unknown_args=True):
    v0: int = 0
    unknown_args: CliUnknownArgs


class Root(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[SubCmd]


def test_parent_unknown_args_survive_round_trip():
    root = CliApp.run(Root, cli_args=['--unk-root', 'sub_cmd', '--v0', '3'])
    assert root.unknown_args == ['--unk-root']

    again = CliApp.run(Root, cli_args=CliApp.serialize(root))
    assert again.unknown_args == ['--unk-root']
    assert again.sub_cmd is not None
    assert again.sub_cmd.v0 == 3
    assert again.sub_cmd.unknown_args == []
