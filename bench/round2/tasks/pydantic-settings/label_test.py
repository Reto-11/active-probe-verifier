import pytest
from pydantic import BaseModel

from pydantic_settings import (
    BaseSettings,
    CliApp,
    CliPositionalArg,
    CliSubCommand,
    CliUnknownArgs,
)


class SubCmd(BaseSettings, cli_ignore_unknown_args=True):
    v0: int = 0
    unknown_args: CliUnknownArgs


class Root(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[SubCmd]


class RootReversed(BaseSettings, cli_ignore_unknown_args=True):
    sub_cmd: CliSubCommand[SubCmd]
    unknown_args: CliUnknownArgs
    level: int = 0


class PlainSub(BaseSettings, cli_ignore_unknown_args=True):
    v0: int = 0


class RootPlainSub(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[PlainSub]


class Alpha(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs


class Beta(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs


class RootSiblings(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    alpha: CliSubCommand[Alpha]
    beta: CliSubCommand[Beta]


class Leaf(BaseSettings, cli_ignore_unknown_args=True):
    zval: int = 0
    unknown_args: CliUnknownArgs


class Mid(BaseSettings, cli_ignore_unknown_args=True):
    yval: int = 0
    unknown_args: CliUnknownArgs
    leaf: CliSubCommand[Leaf]


class Top(BaseSettings, cli_ignore_unknown_args=True):
    xval: int = 0
    unknown_args: CliUnknownArgs
    mid: CliSubCommand[Mid]


class Outer(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    top: CliSubCommand[Top]


class Db(BaseModel):
    host: str = 'localhost'


class RootNested(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[SubCmd]
    db: Db = Db()


class PosSub(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    path: CliPositionalArg[str]
    v0: int = 0


class PosRoot(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[PosSub]
    target: CliPositionalArg[str]
    region: str = 'us'


class PosOnly(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    target: CliPositionalArg[str]
    region: str = 'us'


class StyleSub(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    names: list[str] = []


class StyleRoot(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[StyleSub]
    tags: list[str] = []
    labels: dict[str, str] = {}


def round_trip(model, **kwargs):
    serialized = CliApp.serialize(model, **kwargs)
    again = CliApp.run(type(model), cli_args=list(serialized))
    assert again.model_dump() == model.model_dump()
    return serialized


@pytest.mark.parametrize(
    'root_unknown, sub_unknown',
    [
        (['--unk-root'], ['--unk-sub']),
        (['--unk-root'], []),
        ([], ['--unk-sub']),
        (['--r1', '--r2=2'], ['--s1=1', '--s2']),
    ],
)
@pytest.mark.parametrize('cls', [Root, RootReversed])
def test_s1_round_trip_one_subcommand(cls, root_unknown, sub_unknown):
    args = [*root_unknown, 'sub_cmd', *sub_unknown]
    root = CliApp.run(cls, cli_args=list(args))
    assert root.unknown_args == root_unknown
    assert root.sub_cmd.unknown_args == sub_unknown
    assert round_trip(root) == args


def test_s1_subcommand_without_unknown_field():
    args = ['--unk-root', 'sub_cmd', '--v0', '3']
    root = CliApp.run(RootPlainSub, cli_args=list(args))
    assert root.unknown_args == ['--unk-root']
    assert round_trip(root) == args


@pytest.mark.parametrize('name', ['alpha', 'beta'])
def test_s1_sibling_subcommands(name):
    args = ['--unk-root', name, '--unk-sub']
    root = CliApp.run(RootSiblings, cli_args=list(args))
    assert root.unknown_args == ['--unk-root']
    assert getattr(root, name).unknown_args == ['--unk-sub']
    assert round_trip(root) == args


@pytest.mark.parametrize(
    'top, mid, leaf',
    [
        (['--t'], ['--m'], ['--l']),
        (['--t'], ['--m'], []),
        (['--t'], [], ['--l']),
        ([], ['--m'], ['--l']),
        (['--t'], [], []),
        ([], ['--m'], []),
        ([], [], ['--l']),
    ],
)
def test_s2_three_levels(top, mid, leaf):
    args = [*top, 'mid', *mid, 'leaf', *leaf]
    model = CliApp.run(Top, cli_args=list(args))
    assert model.unknown_args == top
    assert model.mid.unknown_args == mid
    assert model.mid.leaf.unknown_args == leaf
    assert round_trip(model) == args


def test_s2_four_levels():
    args = ['--o', 'top', '--t', 'mid', '--m', 'leaf', '--l']
    model = CliApp.run(Outer, cli_args=list(args))
    assert model.unknown_args == ['--o']
    assert model.top.mid.leaf.unknown_args == ['--l']
    assert round_trip(model) == args


def test_s3_known_before_unknown_at_every_level():
    model = CliApp.run(
        Top,
        cli_args=['--t', '--xval', '1', 'mid', '--m', '--yval', '2', 'leaf', '--l', '--zval', '3'],
    )
    assert round_trip(model) == [
        '--xval', '1', '--t', 'mid', '--yval', '2', '--m', 'leaf', '--zval', '3', '--l',
    ]


def test_s3_field_order_does_not_change_layout():
    root = CliApp.run(RootReversed, cli_args=['--r', '--level', '4', 'sub_cmd', '--s', '--v0', '5'])
    assert round_trip(root) == ['--level', '4', '--r', 'sub_cmd', '--v0', '5', '--s']


def test_s3_nested_model_options_are_known_args():
    root = CliApp.run(RootNested, cli_args=['--r', '--db.host', 'example', 'sub_cmd', '--s'])
    assert root.db.host == 'example'
    assert round_trip(root) == ['--db.host', 'example', '--r', 'sub_cmd', '--s']


@pytest.mark.parametrize(
    'positionals_first, expected',
    [
        (
            False,
            ['--region', 'eu', 'prod', '--r', 'sub_cmd', '--v0', '5', 'file', '--s', 'extra'],
        ),
        (
            True,
            ['prod', '--region', 'eu', '--r', 'sub_cmd', 'file', '--v0', '5', '--s', 'extra'],
        ),
    ],
)
def test_s4_positionals_first(positionals_first, expected):
    root = CliApp.run(
        PosRoot,
        cli_args=['--region', 'eu', 'prod', '--r', 'sub_cmd', '--v0', '5', 'file', '--s', 'extra'],
    )
    assert root.target == 'prod'
    assert root.unknown_args == ['--r']
    assert root.sub_cmd.path == 'file'
    assert root.sub_cmd.unknown_args == ['--s', 'extra']
    assert round_trip(root, positionals_first=positionals_first) == expected


@pytest.mark.parametrize('list_style', ['json', 'argparse', 'lazy'])
@pytest.mark.parametrize('dict_style', ['json', 'env'])
def test_s4_list_and_dict_styles(list_style, dict_style):
    root = CliApp.run(
        StyleRoot,
        cli_args=[
            '--tags', 'a', '--tags', 'b', '--labels', 'k=v', '--r',
            'sub_cmd', '--names', 'c', '--names', 'd', '--s',
        ],
    )
    assert root.tags == ['a', 'b']
    assert root.labels == {'k': 'v'}
    assert root.unknown_args == ['--r']
    assert root.sub_cmd.names == ['c', 'd']
    assert root.sub_cmd.unknown_args == ['--s']
    serialized = round_trip(root, list_style=list_style, dict_style=dict_style)
    token = serialized.index('sub_cmd')
    assert serialized[token - 1] == '--r'
    assert serialized[-1] == '--s'


def test_s5_order_and_repeats_are_kept():
    root_unknown = ['--tag=b', '--flag', '--tag=a', '--tag=b', '--empty=']
    sub_unknown = ['--tag=b', 'word', '--other', 'word', '--tag=b']
    args = [*root_unknown, 'sub_cmd', *sub_unknown]
    root = CliApp.run(Root, cli_args=list(args))
    assert root.unknown_args == root_unknown
    assert root.sub_cmd.unknown_args == sub_unknown
    assert round_trip(root) == args


def test_s5_same_unknown_arg_on_both_levels():
    args = ['--same', 'sub_cmd', '--same']
    root = CliApp.run(Root, cli_args=list(args))
    assert round_trip(root) == args


@pytest.mark.parametrize(
    'positionals_first, expected',
    [
        (False, ['--region', 'eu', 'prod', '--unk', 'extra']),
        (True, ['prod', '--region', 'eu', '--unk', 'extra']),
    ],
)
def test_s6_model_without_subcommands(positionals_first, expected):
    model = CliApp.run(PosOnly, cli_args=['--region', 'eu', 'prod', '--unk', 'extra'])
    assert model.unknown_args == ['--unk', 'extra']
    assert round_trip(model, positionals_first=positionals_first) == expected


def test_s6_subcommand_not_selected():
    root = CliApp.run(RootReversed, cli_args=['--unk', '--level', '2'])
    assert root.sub_cmd is None
    assert round_trip(root) == ['--level', '2', '--unk']


def test_s6_nothing_unknown_captured():
    args = ['--xval', '1', 'mid', '--yval', '2', 'leaf', '--zval', '3']
    model = CliApp.run(Top, cli_args=list(args))
    assert round_trip(model) == args
