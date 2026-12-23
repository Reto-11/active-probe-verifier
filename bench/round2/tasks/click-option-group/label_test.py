import click
import pytest
from click.testing import CliRunner

from click_option_group import AllOptionGroup, optgroup

FOO = (['--foo'], {'envvar': 'COGL_FOO'})
BAR = (['--bar'], {'envvar': 'COGL_BAR'})
BAZ = (['--baz'], {'envvar': 'COGL_BAZ'})
PLAIN_FOO = (['--foo'], {})
PLAIN_BAR = (['--bar'], {})
REJECTED = (2, None)


def run(options, args=(), env=None, **settings):
    """Run a command with one AllOptionGroup; return exit code and received values."""
    received = []

    def callback(**kwargs):
        received.append(kwargs)

    func = callback
    for decls, attrs in reversed(options):
        func = optgroup.option(*decls, **attrs)(func)
    func = optgroup.group('Group', cls=AllOptionGroup)(func)
    command = click.command('cli', context_settings=settings)(func)

    result = CliRunner().invoke(command, list(args), env=env or {})
    return result.exit_code, (received[0] if received else None)


@pytest.mark.parametrize(
    ('args', 'env', 'expected'),
    [
        (['--foo', 'c'], {'COGL_BAR': 'e', 'COGL_BAZ': 'e'}, ('c', 'e', 'e')),
        (['--bar', 'c'], {'COGL_FOO': 'e', 'COGL_BAZ': 'e'}, ('e', 'c', 'e')),
        (['--baz', 'c', '--foo', 'c'], {'COGL_BAR': 'e'}, ('c', 'e', 'c')),
        ([], {'COGL_FOO': '1', 'COGL_BAR': '2', 'COGL_BAZ': '3'}, ('1', '2', '3')),
    ],
)
def test_s1_all_given_from_any_mixture(args, env, expected):
    code, values = run([FOO, BAR, BAZ], args, env)
    assert code == 0
    assert values == dict(zip(('foo', 'bar', 'baz'), expected))


@pytest.mark.parametrize(
    ('args', 'env'),
    [
        ([], {'COGL_FOO': 'e'}),
        ([], {'COGL_BAR': 'e'}),
        ([], {'COGL_BAZ': 'e'}),
        ([], {'COGL_FOO': 'e', 'COGL_BAZ': 'e'}),
        (['--foo', 'c'], {'COGL_BAR': 'e'}),
        (['--baz', 'c'], {'COGL_BAR': 'e'}),
        (['--foo', 'c'], {'COGL_FOO': 'e'}),
    ],
)
def test_s2_partial_group_is_rejected(args, env):
    assert run([FOO, BAR, BAZ], args, env) == REJECTED


@pytest.mark.parametrize('variable', ['COGL_ONE', 'COGL_TWO'])
def test_s3_envvar_list(variable):
    options = [PLAIN_FOO, (['--bar'], {'envvar': ['COGL_ONE', 'COGL_TWO']})]
    assert run(options, ['--foo', 'c'], {variable: 'e'}) == (0, {'foo': 'c', 'bar': 'e'})
    assert run(options, [], {variable: 'e'}) == REJECTED


def test_s3_envvar_list_skips_empty_variable():
    options = [PLAIN_FOO, (['--bar'], {'envvar': ['COGL_ONE', 'COGL_TWO']})]
    env = {'COGL_ONE': '', 'COGL_TWO': 'e'}
    assert run(options, ['--foo', 'c'], env) == (0, {'foo': 'c', 'bar': 'e'})


def test_s3_auto_prefix_mixed_with_command_line():
    result = run([PLAIN_FOO, PLAIN_BAR], ['--foo', 'c'], {'COGL_BAR': 'e'}, auto_envvar_prefix='COGL')
    assert result == (0, {'foo': 'c', 'bar': 'e'})


def test_s3_auto_prefix_partial_is_rejected():
    assert run([PLAIN_FOO, PLAIN_BAR], [], {'COGL_BAR': 'e'}, auto_envvar_prefix='COGL') == REJECTED


def test_s3_auto_prefix_uses_parameter_name():
    options = [(['--foo-opt'], {}), (['--bar', 'renamed'], {})]
    env = {'COGL_FOO_OPT': 'a', 'COGL_RENAMED': 'b'}
    assert run(options, [], env, auto_envvar_prefix='COGL') == (0, {'foo_opt': 'a', 'renamed': 'b'})
    assert run(options, ['--foo-opt', 'c'], {'COGL_RENAMED': 'b'}, auto_envvar_prefix='COGL') == (
        0,
        {'foo_opt': 'c', 'renamed': 'b'},
    )


def test_s3_explicit_envvar_together_with_auto_prefix():
    options = [PLAIN_FOO, (['--bar'], {'envvar': 'COGL_EXPLICIT'})]
    for variable in ('COGL_EXPLICIT', 'COGL_BAR'):
        result = run(options, ['--foo', 'c'], {variable: 'e'}, auto_envvar_prefix='COGL')
        assert result == (0, {'foo': 'c', 'bar': 'e'})


@pytest.mark.parametrize(
    ('args', 'env', 'code', 'expected'),
    [
        (['run', '--foo', 'c'], {'COGL_RUN_BAR': 'e'}, 0, [('c', 'e')]),
        (['run'], {'COGL_RUN_BAR': 'e'}, 2, []),
    ],
)
def test_s3_auto_prefix_in_subcommand(args, env, code, expected):
    received = []

    @click.group(context_settings={'auto_envvar_prefix': 'COGL'})
    def main():
        pass

    @main.command('run')
    @optgroup.group('Group', cls=AllOptionGroup)
    @optgroup.option('--foo')
    @optgroup.option('--bar')
    def run_command(foo, bar):
        received.append((foo, bar))

    result = CliRunner().invoke(main, args, env=env)
    assert result.exit_code == code
    assert received == expected


def test_s4_empty_variable_is_not_given():
    assert run([FOO, BAR], ['--foo', 'c'], {'COGL_BAR': ''}) == REJECTED
    assert run([FOO, BAR], [], {'COGL_FOO': 'e', 'COGL_BAR': ''}) == REJECTED


def test_s4_all_empty_variables_mean_none_given():
    assert run([FOO, BAR], [], {'COGL_FOO': '', 'COGL_BAR': ''}) == (0, {'foo': None, 'bar': None})


def test_s4_empty_auto_prefix_variable_is_not_given():
    options = [PLAIN_FOO, PLAIN_BAR]
    assert run(options, ['--foo', 'c'], {'COGL_BAR': ''}, auto_envvar_prefix='COGL') == REJECTED
    assert run(options, [], {'COGL_BAR': ''}, auto_envvar_prefix='COGL') == (0, {'foo': None, 'bar': None})


def test_s4_unconnected_variable_is_not_given():
    assert run([PLAIN_FOO, PLAIN_BAR], ['--foo', 'c'], {'COGL_BAR': 'e', 'BAR': 'e'}) == REJECTED
    assert run([PLAIN_FOO, PLAIN_BAR], [], {'COGL_BAR': 'e', 'BAR': 'e'}) == (0, {'foo': None, 'bar': None})


def test_s4_option_excluded_from_auto_prefix():
    options = [PLAIN_FOO, (['--bar'], {'allow_from_autoenv': False})]
    env = {'COGL_BAR': 'e'}
    assert run(options, ['--foo', 'c'], env, auto_envvar_prefix='COGL') == REJECTED
    assert run(options, [], env, auto_envvar_prefix='COGL') == (0, {'foo': None, 'bar': None})


@pytest.mark.parametrize(
    ('decl', 'attrs', 'raw', 'expected'),
    [
        ('--bar/--no-bar', {}, '0', False),
        ('--bar/--no-bar', {}, 'false', False),
        ('--bar', {'is_flag': True}, '1', True),
        ('--bar', {'type': int}, '0', 0),
        ('--bar', {'count': True}, '2', 2),
        ('--bar', {'multiple': True}, 'one two', ('one', 'two')),
        ('--bar', {'nargs': 2, 'type': int}, '1 2', (1, 2)),
    ],
)
def test_s5_kinds_of_values(decl, attrs, raw, expected):
    options = [PLAIN_FOO, ([decl], dict(attrs, envvar='COGL_BAR'))]
    code, values = run(options, ['--foo', 'c'], {'COGL_BAR': raw})
    assert code == 0
    assert values == {'foo': 'c', 'bar': expected}
    assert run(options, [], {'COGL_BAR': raw}) == REJECTED


def test_s6_command_line_only():
    assert run([FOO, BAR], ['--foo', 'a', '--bar', 'b']) == (0, {'foo': 'a', 'bar': 'b'})
    assert run([FOO, BAR], []) == (0, {'foo': None, 'bar': None})
    assert run([FOO, BAR], ['--foo', 'a']) == REJECTED
    assert run([FOO, BAR], ['--bar', 'b']) == REJECTED


def test_s6_command_line_wins_over_environment():
    env = {'COGL_FOO': 'e', 'COGL_BAR': 'e'}
    assert run([FOO, BAR], ['--foo', 'c'], env) == (0, {'foo': 'c', 'bar': 'e'})
    assert run([FOO, BAR], ['--foo', 'c', '--bar', 'c'], env) == (0, {'foo': 'c', 'bar': 'c'})


@pytest.mark.parametrize('default', ['d', lambda: 'd'], ids=['value', 'callable'])
def test_s6_defaults_do_not_count(default):
    options = [(['--foo'], {'envvar': 'COGL_FOO', 'default': default}), BAR]
    assert run(options, []) == (0, {'foo': 'd', 'bar': None})
    assert run(options, ['--bar', 'c']) == REJECTED
    assert run(options, [], {'COGL_BAR': 'e'}) == REJECTED
    assert run(options, ['--bar', 'c'], {'COGL_FOO': 'e'}) == (0, {'foo': 'e', 'bar': 'c'})


@pytest.mark.parametrize(
    ('args', 'env', 'code', 'expected'),
    [
        (['--a1', 'c'], {'COGL_A2': 'e'}, 0, [('c', 'e', None, None, None)]),
        ([], {'COGL_OTHER': 'e'}, 0, [(None, None, None, None, 'e')]),
        (['--a1', 'c'], {'COGL_A2': 'e', 'COGL_B1': 'e'}, 2, []),
        (['--a1', 'c'], {'COGL_B2': 'e'}, 2, []),
    ],
)
def test_s6_groups_are_independent(args, env, code, expected):
    received = []

    @click.command()
    @optgroup.group('A', cls=AllOptionGroup)
    @optgroup.option('--a1', envvar='COGL_A1')
    @optgroup.option('--a2', envvar='COGL_A2')
    @optgroup.group('B', cls=AllOptionGroup)
    @optgroup.option('--b1', envvar='COGL_B1')
    @optgroup.option('--b2', envvar='COGL_B2')
    @click.option('--other', envvar='COGL_OTHER')
    def cli(a1, a2, b1, b2, other):
        received.append((a1, a2, b1, b2, other))

    result = CliRunner().invoke(cli, args, env=env)
    assert result.exit_code == code
    assert received == expected
