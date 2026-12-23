import pytest

from pydantic_settings import BaseSettings, CliApp, CliPositionalArg, CliSubCommand, CliUnknownArgs


# ---------------------------------------------------------------- models
class SubCmd(BaseSettings, cli_ignore_unknown_args=True):
    v0: int = 0
    unknown_args: CliUnknownArgs


class Root(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[SubCmd]


class RootSubFirst(BaseSettings, cli_ignore_unknown_args=True):
    sub_cmd: CliSubCommand[SubCmd]
    unknown_args: CliUnknownArgs


class Leaf(BaseSettings, cli_ignore_unknown_args=True):
    x: int = 0
    unknown_args: CliUnknownArgs


class Mid(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    m: int = 0
    leaf: CliSubCommand[Leaf]


class Top(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    mid: CliSubCommand[Mid]


class LeafR(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    x: int = 0


class MidR(BaseSettings, cli_ignore_unknown_args=True):
    leaf: CliSubCommand[LeafR]
    unknown_args: CliUnknownArgs
    m: int = 0


class TopR(BaseSettings, cli_ignore_unknown_args=True):
    mid: CliSubCommand[MidR]
    unknown_args: CliUnknownArgs


class NoSub(BaseSettings, cli_ignore_unknown_args=True):
    opt: int = 0
    unknown_args: CliUnknownArgs


class PosSub(BaseSettings, cli_ignore_unknown_args=True):
    pos: CliPositionalArg[str]
    opt: int = 0
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[SubCmd]


class ColSub(BaseSettings, cli_ignore_unknown_args=True):
    items: list[int] = []
    d: dict[str, int] = {}
    v0: int = 0
    unknown_args: CliUnknownArgs


class ColRoot(BaseSettings, cli_ignore_unknown_args=True):
    items: list[int] = []
    d: dict[str, int] = {}
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[ColSub]


def run(cls, args):
    return CliApp.run(cls, cli_args=args)


# ---------------------------------------------------------------- reported case
def test_issue_example_serialization():
    root = run(Root, ['--unk-root', 'sub_cmd', '--unk-sub'])
    assert root.unknown_args == ['--unk-root']
    assert root.sub_cmd.unknown_args == ['--unk-sub']
    assert CliApp.serialize(root) == ['--unk-root', 'sub_cmd', '--unk-sub']


def test_issue_example_round_trip():
    root = run(Root, ['--unk-root', 'sub_cmd', '--unk-sub'])
    again = run(Root, CliApp.serialize(root))
    assert again.unknown_args == ['--unk-root']
    assert again.sub_cmd.unknown_args == ['--unk-sub']
    assert again.model_dump() == root.model_dump()


def test_issue_example_field_order_swapped():
    root = run(RootSubFirst, ['--unk-root', 'sub_cmd', '--unk-sub'])
    assert CliApp.serialize(root) == ['--unk-root', 'sub_cmd', '--unk-sub']
    again = run(RootSubFirst, CliApp.serialize(root))
    assert again.unknown_args == ['--unk-root']
    assert again.sub_cmd.unknown_args == ['--unk-sub']


def test_serialize_is_idempotent():
    root = run(Root, ['--unk-root', 'sub_cmd', '--v0', '3', '--unk-sub'])
    first = CliApp.serialize(root)
    second = CliApp.serialize(run(Root, first))
    assert first == second


def test_only_parent_unknown():
    root = run(Root, ['--unk-root', 'sub_cmd'])
    assert CliApp.serialize(root) == ['--unk-root', 'sub_cmd']
    again = run(Root, CliApp.serialize(root))
    assert again.unknown_args == ['--unk-root']
    assert again.sub_cmd.unknown_args == []


def test_only_child_unknown():
    root = run(Root, ['sub_cmd', '--unk-sub'])
    assert CliApp.serialize(root) == ['sub_cmd', '--unk-sub']
    again = run(Root, CliApp.serialize(root))
    assert again.unknown_args == []
    assert again.sub_cmd.unknown_args == ['--unk-sub']


def test_child_known_then_unknown():
    root = run(Root, ['--unk-root', 'sub_cmd', '--v0', '3', '--unk-sub'])
    out = CliApp.serialize(root)
    assert out == ['--unk-root', 'sub_cmd', '--v0', '3', '--unk-sub']
    again = run(Root, out)
    assert again.sub_cmd.v0 == 3
    assert again.unknown_args == ['--unk-root']
    assert again.sub_cmd.unknown_args == ['--unk-sub']


# ---------------------------------------------------------------- unchanged behaviour
def test_no_unknown_captured_output_unchanged():
    root = run(Root, ['sub_cmd', '--v0', '3'])
    assert CliApp.serialize(root) == ['sub_cmd', '--v0', '3']


def test_no_subcommand_unknown_last():
    m = run(NoSub, ['--opt', '5', '--unk'])
    assert CliApp.serialize(m) == ['--opt', '5', '--unk']


def test_no_subcommand_unknown_last_positionals_first_flag():
    m = run(NoSub, ['--opt', '5', '--unk'])
    assert CliApp.serialize(m, positionals_first=True) == ['--opt', '5', '--unk']


def test_no_subcommand_only_unknown():
    m = run(NoSub, ['--unk=1'])
    assert CliApp.serialize(m) == ['--unk=1']


def test_no_subcommand_nothing_set():
    m = run(NoSub, [])
    assert CliApp.serialize(m) == []


def test_subcommand_not_selected_with_unknown():
    root = run(Root, ['--unk-root'])
    assert root.sub_cmd is None
    assert CliApp.serialize(root) == ['--unk-root']


# ---------------------------------------------------------------- verbatim replay
def test_repeats_and_order_preserved():
    root_unk = ['--a=1', '--b=2', '--a=1']
    sub_unk = ['--c=3', '--c=3', '--a=1']
    root = run(Root, root_unk + ['sub_cmd'] + sub_unk)
    assert root.unknown_args == root_unk
    assert root.sub_cmd.unknown_args == sub_unk
    out = CliApp.serialize(root)
    assert out == root_unk + ['sub_cmd'] + sub_unk
    again = run(Root, out)
    assert again.unknown_args == root_unk
    assert again.sub_cmd.unknown_args == sub_unk


def test_same_unknown_string_in_both_levels():
    root = run(Root, ['--same', 'sub_cmd', '--same'])
    assert CliApp.serialize(root) == ['--same', 'sub_cmd', '--same']
    again = run(Root, CliApp.serialize(root))
    assert again.unknown_args == ['--same']
    assert again.sub_cmd.unknown_args == ['--same']


def test_large_number_of_unknown_args():
    ru = [f'--r{i}=v{i}' for i in range(200)]
    su = [f'--s{i}=v{i}' for i in range(200)]
    root = run(Root, ru + ['sub_cmd'] + su)
    out = CliApp.serialize(root)
    assert out == ru + ['sub_cmd'] + su
    again = run(Root, out)
    assert again.unknown_args == ru
    assert again.sub_cmd.unknown_args == su


# ---------------------------------------------------------------- nested depth
LEVELS = [
    (True, True, True),
    (True, True, False),
    (True, False, True),
    (False, True, True),
    (True, False, False),
    (False, True, False),
    (False, False, True),
    (False, False, False),
]


def _build(top, mid, leaf):
    args = []
    if top:
        args += ['--unk-top', '--unk-top2=2']
    args.append('mid')
    if mid:
        args += ['--unk-mid']
    args.append('leaf')
    if leaf:
        args += ['--unk-leaf', '--unk-leaf']
    return args


@pytest.mark.parametrize('classes', [(Top, Mid, Leaf), (TopR, MidR, LeafR)])
@pytest.mark.parametrize('top,mid,leaf', LEVELS)
def test_three_levels_unknown_subsets(classes, top, mid, leaf):
    top_cls = classes[0]
    args = _build(top, mid, leaf)
    obj = run(top_cls, args)
    assert obj.unknown_args == (['--unk-top', '--unk-top2=2'] if top else [])
    assert obj.mid.unknown_args == (['--unk-mid'] if mid else [])
    assert obj.mid.leaf.unknown_args == (['--unk-leaf', '--unk-leaf'] if leaf else [])
    out = CliApp.serialize(obj)
    assert out == args
    again = run(top_cls, out)
    assert again.model_dump() == obj.model_dump()


@pytest.mark.parametrize('classes', [(Top, Mid, Leaf), (TopR, MidR, LeafR)])
def test_three_levels_with_known_args(classes):
    top_cls = classes[0]
    args = ['--unk-top', 'mid', '--m', '4', '--unk-mid', 'leaf', '--x', '7', '--unk-leaf']
    obj = run(top_cls, args)
    assert obj.mid.m == 4
    assert obj.mid.leaf.x == 7
    out = CliApp.serialize(obj)
    assert out == args
    again = run(top_cls, out)
    assert again.unknown_args == ['--unk-top']
    assert again.mid.m == 4
    assert again.mid.unknown_args == ['--unk-mid']
    assert again.mid.leaf.x == 7
    assert again.mid.leaf.unknown_args == ['--unk-leaf']


def test_middle_level_only_stops_at_middle():
    obj = run(Top, ['mid', '--m', '2', '--unk-mid'])
    assert obj.mid.leaf is None
    out = CliApp.serialize(obj)
    assert out == ['mid', '--m', '2', '--unk-mid']
    again = run(Top, out)
    assert again.mid.unknown_args == ['--unk-mid']
    assert again.mid.m == 2


def test_two_levels_unknown_at_top_and_leaf_only():
    args = ['--unk-top', 'mid', 'leaf', '--unk-leaf']
    obj = run(Top, args)
    out = CliApp.serialize(obj)
    assert out == args
    again = run(Top, out)
    assert again.unknown_args == ['--unk-top']
    assert again.mid.unknown_args == []
    assert again.mid.leaf.unknown_args == ['--unk-leaf']


# ---------------------------------------------------------------- known arg layout / positionals_first
def test_known_then_unknown_then_subcommand_default_order():
    root = run(PosSub, ['abc', '--opt', '5', '--unk', 'sub_cmd', '--v0', '2', '--unk-sub'])
    assert root.pos == 'abc'
    out = CliApp.serialize(root)
    assert out == ['--opt', '5', 'abc', '--unk', 'sub_cmd', '--v0', '2', '--unk-sub']
    again = run(PosSub, out)
    assert again.pos == 'abc'
    assert again.opt == 5
    assert again.unknown_args == ['--unk']
    assert again.sub_cmd.v0 == 2
    assert again.sub_cmd.unknown_args == ['--unk-sub']


def test_positionals_first_layout():
    root = run(PosSub, ['abc', '--opt', '5', '--unk', 'sub_cmd', '--v0', '2', '--unk-sub'])
    out = CliApp.serialize(root, positionals_first=True)
    assert out == ['abc', '--opt', '5', '--unk', 'sub_cmd', '--v0', '2', '--unk-sub']
    again = run(PosSub, out)
    assert again.pos == 'abc'
    assert again.opt == 5
    assert again.unknown_args == ['--unk']
    assert again.sub_cmd.v0 == 2
    assert again.sub_cmd.unknown_args == ['--unk-sub']


@pytest.mark.parametrize('positionals_first', [False, True])
def test_positionals_first_round_trip_no_unknown_in_sub(positionals_first):
    root = run(PosSub, ['abc', '--opt', '5', '--unk', 'sub_cmd', '--v0', '2'])
    out = CliApp.serialize(root, positionals_first=positionals_first)
    assert out.index('--unk') < out.index('sub_cmd')
    again = run(PosSub, out)
    assert again.unknown_args == ['--unk']
    assert again.sub_cmd.unknown_args == []
    assert again.sub_cmd.v0 == 2


@pytest.mark.parametrize('positionals_first', [False, True])
def test_unknown_relative_positions(positionals_first):
    root = run(PosSub, ['abc', '--opt', '5', '--unk', 'sub_cmd', '--v0', '2', '--unk-sub'])
    out = CliApp.serialize(root, positionals_first=positionals_first)
    assert out.index('abc') < out.index('--unk')
    assert out.index('5') < out.index('--unk')
    assert out.index('--unk') < out.index('sub_cmd') < out.index('--v0') < out.index('--unk-sub')
    assert out[-1] == '--unk-sub'


def test_positional_only_with_sub_unknowns():
    root = run(PosSub, ['abc', 'sub_cmd', '--unk-sub'])
    out = CliApp.serialize(root)
    assert out == ['abc', 'sub_cmd', '--unk-sub']
    again = run(PosSub, out)
    assert again.pos == 'abc'
    assert again.unknown_args == []
    assert again.sub_cmd.unknown_args == ['--unk-sub']


# ---------------------------------------------------------------- list / dict styles
@pytest.mark.parametrize('list_style', ['json', 'argparse', 'lazy'])
@pytest.mark.parametrize('dict_style', ['json', 'env'])
@pytest.mark.parametrize('positionals_first', [False, True])
def test_styles_round_trip(list_style, dict_style, positionals_first):
    root = run(
        ColRoot,
        [
            '--items',
            '[1,2]',
            '--d',
            '{"a":1}',
            '--unk-root',
            'sub_cmd',
            '--items',
            '[3,4,5]',
            '--d',
            '{"b":2,"c":3}',
            '--v0',
            '9',
            '--unk-sub',
        ],
    )
    assert root.items == [1, 2]
    assert root.sub_cmd.items == [3, 4, 5]
    out = CliApp.serialize(root, list_style=list_style, dict_style=dict_style, positionals_first=positionals_first)
    assert out.index('--unk-root') < out.index('sub_cmd')
    assert out[-1] == '--unk-sub'
    assert out.count('--unk-root') == 1
    assert out.count('--unk-sub') == 1
    again = run(ColRoot, out)
    assert again.items == [1, 2]
    assert again.d == {'a': 1}
    assert again.unknown_args == ['--unk-root']
    assert again.sub_cmd.items == [3, 4, 5]
    assert again.sub_cmd.d == {'b': 2, 'c': 3}
    assert again.sub_cmd.v0 == 9
    assert again.sub_cmd.unknown_args == ['--unk-sub']


@pytest.mark.parametrize('list_style', ['json', 'argparse', 'lazy'])
def test_styles_known_args_precede_own_unknown(list_style):
    root = run(ColRoot, ['--items', '[1,2]', '--unk-root', 'sub_cmd', '--unk-sub'])
    out = CliApp.serialize(root, list_style=list_style)
    sub_idx = out.index('sub_cmd')
    assert out.index('--items') < out.index('--unk-root') < sub_idx
    assert out[sub_idx + 1 :] == ['--unk-sub']


@pytest.mark.parametrize('list_style', ['json', 'argparse', 'lazy'])
def test_styles_no_unknown_unchanged_shape(list_style):
    root = run(ColRoot, ['--items', '[1,2]', 'sub_cmd', '--v0', '1'])
    out = CliApp.serialize(root, list_style=list_style)
    assert out.index('--items') < out.index('sub_cmd') < out.index('--v0')
    again = run(ColRoot, out)
    assert again.items == [1, 2]
    assert again.sub_cmd.v0 == 1
    assert again.unknown_args == []
    assert again.sub_cmd.unknown_args == []
