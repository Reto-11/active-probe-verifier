import itertools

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


class RootSubFirst(BaseSettings, cli_ignore_unknown_args=True):
    sub_cmd: CliSubCommand[SubCmd]
    unknown_args: CliUnknownArgs


class RootOpt(BaseSettings, cli_ignore_unknown_args=True):
    opt_count: int = 0
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[SubCmd]


class RootPos(BaseSettings, cli_ignore_unknown_args=True):
    rp_name: CliPositionalArg[str]
    rp_count: int = 0
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[SubCmd]


class SubP(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    path: CliPositionalArg[str]
    tags: list[int] = []
    v0: int = 0


class RootQ(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[SubP]


class RootP(BaseSettings, cli_ignore_unknown_args=True):
    p_name: CliPositionalArg[str]
    p_items: list[int] = []
    p_map: dict[str, int] = {}
    p_count: int = 0
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[SubP]


class Cfg(BaseModel):
    a: int = 0


class RootCfg(BaseSettings, cli_ignore_unknown_args=True):
    cfg: Cfg = Cfg()
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[SubCmd]


class Leaf(BaseSettings, cli_ignore_unknown_args=True):
    depth: int = 0
    unknown_args: CliUnknownArgs


class Mid(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    leaf: CliSubCommand[Leaf]
    level: int = 0


class Top(BaseSettings, cli_ignore_unknown_args=True):
    mid: CliSubCommand[Mid]
    unknown_args: CliUnknownArgs


class MidNo(BaseSettings, cli_ignore_unknown_args=True):
    leaf: CliSubCommand[Leaf]


class TopNo(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    mid: CliSubCommand[MidNo]


class Alpha(BaseSettings, cli_ignore_unknown_args=True):
    a_val: int = 0
    unknown_args: CliUnknownArgs


class Beta(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    b_val: int = 0


class Multi(BaseSettings, cli_ignore_unknown_args=True):
    alpha: CliSubCommand[Alpha]
    beta: CliSubCommand[Beta]
    unknown_args: CliUnknownArgs


def _round_trip_equal(cls, model, out):
    again = CliApp.run(cls, cli_args=out)
    assert again.model_dump() == model.model_dump()
    return again


def test_s1_issue_example_exact_layout():
    root = CliApp.run(Root, cli_args=['--unk-root', 'sub_cmd', '--unk-sub'])
    assert root.unknown_args == ['--unk-root']
    assert root.sub_cmd.unknown_args == ['--unk-sub']
    assert CliApp.serialize(root) == ['--unk-root', 'sub_cmd', '--unk-sub']


def test_s1_issue_example_round_trip():
    root = CliApp.run(Root, cli_args=['--unk-root', 'sub_cmd', '--unk-sub'])
    again = _round_trip_equal(Root, root, CliApp.serialize(root))
    assert again.unknown_args == ['--unk-root']
    assert again.sub_cmd.unknown_args == ['--unk-sub']


def test_s1_only_subcommand_has_unknown():
    root = CliApp.run(Root, cli_args=['sub_cmd', '--v0', '3', '--unk-sub'])
    out = CliApp.serialize(root)
    assert out == ['sub_cmd', '--v0', '3', '--unk-sub']
    again = _round_trip_equal(Root, root, out)
    assert again.unknown_args == []
    assert again.sub_cmd.unknown_args == ['--unk-sub']


def test_s1_only_root_has_unknown_exact():
    root = CliApp.run(Root, cli_args=['--unk-root', 'sub_cmd', '--v0', '3'])
    assert CliApp.serialize(root) == ['--unk-root', 'sub_cmd', '--v0', '3']


@pytest.mark.parametrize(
    'args',
    [
        ['--unk-root', 'sub_cmd', '--unk-sub'],
        ['--unk-root', 'sub_cmd', '--v0', '3'],
        ['sub_cmd', '--v0', '3', '--unk-sub'],
    ],
)
def test_s1_subcommand_declared_before_unknown_field(args):
    root = CliApp.run(RootSubFirst, cli_args=args)
    out = CliApp.serialize(root)
    assert out == args
    _round_trip_equal(RootSubFirst, root, out)


def test_s1_second_of_two_subcommands_selected():
    args = ['--unk-r', 'beta', '--b_val', '4', '--unk-b']
    root = CliApp.run(Multi, cli_args=args)
    assert root.unknown_args == ['--unk-r']
    assert root.alpha is None
    assert root.beta.unknown_args == ['--unk-b']
    out = CliApp.serialize(root)
    assert out == args
    _round_trip_equal(Multi, root, out)


@pytest.mark.parametrize('ut,um,ul', list(itertools.product([False, True], repeat=3)))
def test_s2_three_levels_any_subset(ut, um, ul):
    args = (
        (['--unk-t'] if ut else [])
        + ['mid', '--level', '1']
        + (['--unk-m'] if um else [])
        + ['leaf', '--depth', '2']
        + (['--unk-l'] if ul else [])
    )
    top = CliApp.run(Top, cli_args=args)
    assert top.unknown_args == (['--unk-t'] if ut else [])
    assert top.mid.unknown_args == (['--unk-m'] if um else [])
    assert top.mid.leaf.unknown_args == (['--unk-l'] if ul else [])
    out = CliApp.serialize(top)
    assert out == args
    again = _round_trip_equal(Top, top, out)
    assert again.mid.leaf.depth == 2


def test_s2_middle_selected_without_leaf():
    args = ['--unk-t', 'mid', '--level', '1', '--unk-m']
    top = CliApp.run(Top, cli_args=args)
    assert top.mid.leaf is None
    out = CliApp.serialize(top)
    assert out == args
    _round_trip_equal(Top, top, out)


def test_s2_middle_level_without_unknown_field():
    args = ['--unk-t', 'mid', 'leaf', '--depth', '5', '--unk-l']
    top = CliApp.run(TopNo, cli_args=args)
    assert top.unknown_args == ['--unk-t']
    assert top.mid.leaf.unknown_args == ['--unk-l']
    out = CliApp.serialize(top)
    assert out == args
    _round_trip_equal(TopNo, top, out)


def test_s3_known_options_precede_unknown_then_token():
    root = CliApp.run(
        RootOpt, cli_args=['--unk-a', '--opt_count', '2', '--unk-b', 'sub_cmd', '--unk-s', '--v0', '3']
    )
    assert root.unknown_args == ['--unk-a', '--unk-b']
    assert root.sub_cmd.unknown_args == ['--unk-s']
    out = CliApp.serialize(root)
    assert out == ['--opt_count', '2', '--unk-a', '--unk-b', 'sub_cmd', '--v0', '3', '--unk-s']
    _round_trip_equal(RootOpt, root, out)


@pytest.mark.parametrize('pf', [False, True])
def test_s3_root_positional_layout(pf):
    root = CliApp.run(
        RootPos, cli_args=['--rp_count', '2', 'alice', '--unk-r', 'sub_cmd', '--v0', '3', '--unk-s']
    )
    assert root.unknown_args == ['--unk-r']
    out = CliApp.serialize(root, positionals_first=pf)
    known = ['alice', '--rp_count', '2'] if pf else ['--rp_count', '2', 'alice']
    assert out == known + ['--unk-r', 'sub_cmd', '--v0', '3', '--unk-s']
    _round_trip_equal(RootPos, root, out)


@pytest.mark.parametrize('pf', [False, True])
def test_s3_subcommand_positional_layout(pf):
    root = CliApp.run(RootQ, cli_args=['--unk-r', 'sub_cmd', '--v0', '7', 'pth', '--unk-s'])
    assert root.sub_cmd.unknown_args == ['--unk-s']
    out = CliApp.serialize(root, positionals_first=pf)
    sub_known = ['pth', '--v0', '7'] if pf else ['--v0', '7', 'pth']
    assert out == ['--unk-r', 'sub_cmd'] + sub_known + ['--unk-s']
    _round_trip_equal(RootQ, root, out)


def test_s3_nested_model_field_with_unknown_and_subcommand():
    root = CliApp.run(RootCfg, cli_args=['--cfg', '{"a": 5}', '--unk-r', 'sub_cmd', '--unk-s'])
    base = CliApp.run(RootCfg, cli_args=['--cfg', '{"a": 5}', 'sub_cmd'])
    assert root.unknown_args == ['--unk-r']
    ref = CliApp.serialize(base)
    i = ref.index('sub_cmd')
    out = CliApp.serialize(root)
    assert out == ref[:i] + ['--unk-r', 'sub_cmd'] + ref[i + 1 :] + ['--unk-s']
    again = _round_trip_equal(RootCfg, root, out)
    assert again.cfg.a == 5


_P_UR = ['--unk-r1', '--unk-r2=z']
_P_US = ['--unk-s1', '--unk-s2']
_P_ROOT = ['--p_items', '[1,2]', '--p_map', '{"a": 1}', '--p_count', '4', 'alice']
_P_SUB = ['--tags', '[5,6]', '--v0', '7', 'pth']


@pytest.mark.parametrize('ls', ['json', 'argparse', 'lazy'])
@pytest.mark.parametrize('ds', ['json', 'env'])
@pytest.mark.parametrize('pf', [False, True])
def test_s4_layout_and_round_trip_all_styles(ls, ds, pf):
    root = CliApp.run(RootP, cli_args=_P_ROOT + _P_UR + ['sub_cmd'] + _P_SUB + _P_US)
    base = CliApp.run(RootP, cli_args=_P_ROOT + ['sub_cmd'] + _P_SUB)
    assert root.unknown_args == _P_UR
    assert root.sub_cmd.unknown_args == _P_US
    ref = CliApp.serialize(base, list_style=ls, dict_style=ds, positionals_first=pf)
    i = ref.index('sub_cmd')
    out = CliApp.serialize(root, list_style=ls, dict_style=ds, positionals_first=pf)
    assert out == ref[:i] + _P_UR + ['sub_cmd'] + ref[i + 1 :] + _P_US
    _round_trip_equal(RootP, root, out)


def test_s4_positionals_first_only_reorders_known_args():
    root = CliApp.run(RootP, cli_args=_P_ROOT + _P_UR + ['sub_cmd'] + _P_SUB + _P_US)
    out_f = CliApp.serialize(root, positionals_first=False)
    out_t = CliApp.serialize(root, positionals_first=True)
    i_f = out_f.index('sub_cmd')
    i_t = out_t.index('sub_cmd')
    assert i_f == i_t
    assert out_f[i_f - len(_P_UR) : i_f] == _P_UR
    assert out_t[i_t - len(_P_UR) : i_t] == _P_UR
    known_f = out_f[: i_f - len(_P_UR)]
    known_t = out_t[: i_t - len(_P_UR)]
    assert known_f[-1] == 'alice'
    assert known_t[0] == 'alice'
    assert known_f[:-1] == known_t[1:]
    assert out_f[-len(_P_US) :] == _P_US
    assert out_t[-len(_P_US) :] == _P_US
    sub_f = out_f[i_f + 1 : -len(_P_US)]
    sub_t = out_t[i_t + 1 : -len(_P_US)]
    assert sub_f[-1] == 'pth'
    assert sub_t[0] == 'pth'
    assert sub_f[:-1] == sub_t[1:]


def test_s5_verbatim_order_and_repeats():
    root_unk = ['--unk-b', '--unk-a', '--unk-b', '--unk-c=x,y', '--unk-e=']
    sub_unk = ['--q=1', '--q=1', '--zz']
    root = CliApp.run(Root, cli_args=root_unk + ['sub_cmd'] + sub_unk)
    assert root.unknown_args == root_unk
    assert root.sub_cmd.unknown_args == sub_unk
    out = CliApp.serialize(root)
    assert out == root_unk + ['sub_cmd'] + sub_unk
    again = _round_trip_equal(Root, root, out)
    assert again.unknown_args == root_unk
    assert again.sub_cmd.unknown_args == sub_unk


def test_s5_serialize_is_repeatable_and_leaves_model_intact():
    root = CliApp.run(RootOpt, cli_args=['--opt_count', '1', '--unk-a', 'sub_cmd', '--v0', '2', '--unk-s', '--unk-s'])
    first = CliApp.serialize(root)
    second = CliApp.serialize(root)
    assert first == second == ['--opt_count', '1', '--unk-a', 'sub_cmd', '--v0', '2', '--unk-s', '--unk-s']
    assert root.unknown_args == ['--unk-a']
    assert root.sub_cmd.unknown_args == ['--unk-s', '--unk-s']


@pytest.mark.parametrize('pf', [False, True])
def test_s6_no_subcommand_selected_unknown_last(pf):
    root = CliApp.run(RootOpt, cli_args=['--unk-a', '--opt_count', '2', '--unk-a'])
    assert root.sub_cmd is None
    assert root.unknown_args == ['--unk-a', '--unk-a']
    out = CliApp.serialize(root, positionals_first=pf)
    assert out == ['--opt_count', '2', '--unk-a', '--unk-a']
    _round_trip_equal(RootOpt, root, out)


def test_s6_no_unknown_args_unchanged():
    args = ['--opt_count', '2', 'sub_cmd', '--v0', '3']
    root = CliApp.run(RootOpt, cli_args=args)
    assert CliApp.serialize(root) == args


@pytest.mark.parametrize('pf', [False, True])
def test_s6_no_unknown_args_with_positional_unchanged(pf):
    root = CliApp.run(RootPos, cli_args=['--rp_count', '2', 'alice', 'sub_cmd', '--v0', '3'])
    out = CliApp.serialize(root, positionals_first=pf)
    known = ['alice', '--rp_count', '2'] if pf else ['--rp_count', '2', 'alice']
    assert out == known + ['sub_cmd', '--v0', '3']
