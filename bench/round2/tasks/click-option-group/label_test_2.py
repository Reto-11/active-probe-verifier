import click
import pytest
from click.testing import CliRunner

from click_option_group import AllOptionGroup, optgroup

MARK = 'BODY-EXECUTED'


def run(cmd, args=(), env=None, **extra):
    return CliRunner().invoke(cmd, list(args), env=dict(env or {}), **extra)


def assert_rejected(result):
    assert result.exit_code == 2, result.output
    assert MARK not in result.output


def assert_ran(result, expected):
    assert result.exit_code == 0, result.output
    assert MARK + ' ' + expected in result.output


@click.command()
@optgroup.group('Auth', cls=AllOptionGroup)
@optgroup.option('--user', envvar='COGS2_USER')
@optgroup.option('--password', envvar='COGS2_PASSWORD')
def auth(user, password):
    click.echo(f'{MARK} {user!r},{password!r}')


@click.command()
@optgroup.group('Conn', cls=AllOptionGroup)
@optgroup.option('--host', envvar='COGS2_HOST')
@optgroup.option('--port', type=int, envvar='COGS2_PORT')
@optgroup.option('--db', envvar='COGS2_DB')
def conn(host, port, db):
    click.echo(f'{MARK} {host!r},{port!r},{db!r}')


@click.command()
@optgroup.group('Tok', cls=AllOptionGroup)
@optgroup.option('--token', envvar=['COGS2_TOKEN_A', 'COGS2_TOKEN_B'])
@optgroup.option('--secret', envvar='COGS2_SECRET')
def tok(token, secret):
    click.echo(f'{MARK} {token!r},{secret!r}')


@click.command(context_settings={'auto_envvar_prefix': 'COGSP'})
@optgroup.group('Auto', cls=AllOptionGroup)
@optgroup.option('--user-name', 'login')
@optgroup.option('--api-key')
def autocmd(login, api_key):
    click.echo(f'{MARK} {login!r},{api_key!r}')


@click.command()
@optgroup.group('Plain', cls=AllOptionGroup)
@optgroup.option('--first')
@optgroup.option('--second')
def noprefix(first, second):
    click.echo(f'{MARK} {first!r},{second!r}')


@click.command(context_settings={'auto_envvar_prefix': 'COGSF'})
@optgroup.group('Fallback', cls=AllOptionGroup)
@optgroup.option('--user', envvar='COGS2_F_USER_EXPLICIT')
@optgroup.option('--password')
def fallback(user, password):
    click.echo(f'{MARK} {user!r},{password!r}')


@click.command(context_settings={'auto_envvar_prefix': 'COGSQ'})
@optgroup.group('Excl', cls=AllOptionGroup)
@optgroup.option('--alpha')
@optgroup.option('--beta', allow_from_autoenv=False)
def excluded(alpha, beta):
    click.echo(f'{MARK} {alpha!r},{beta!r}')


@click.group(context_settings={'auto_envvar_prefix': 'COGSG'})
def top():
    pass


@top.command('run-it')
@optgroup.group('Sub', cls=AllOptionGroup)
@optgroup.option('--user')
@optgroup.option('--password')
def run_it(user, password):
    click.echo(f'{MARK} {user!r},{password!r}')


@click.command()
@optgroup.group('Defaults', cls=AllOptionGroup)
@optgroup.option('--user', default='anon', envvar='COGS2_D_USER')
@optgroup.option('--password', envvar='COGS2_D_PASSWORD')
def withdefault(user, password):
    click.echo(f'{MARK} {user!r},{password!r}')


@click.command()
@optgroup.group('A', cls=AllOptionGroup)
@optgroup.option('--user', envvar='COGS2_T_USER')
@optgroup.option('--password', envvar='COGS2_T_PASSWORD')
@optgroup.group('B', cls=AllOptionGroup)
@optgroup.option('--host', envvar='COGS2_T_HOST')
@optgroup.option('--port', envvar='COGS2_T_PORT')
def twogroups(user, password, host, port):
    click.echo(f'{MARK} {user!r},{password!r},{host!r},{port!r}')


def make_kind(grouped, decls, attrs):
    if grouped:
        def build(f):
            f = optgroup.option(*decls, envvar='COGSK_VALUE', **attrs)(f)
            f = optgroup.option('--name', envvar='COGSK_NAME')(f)
            return optgroup.group('K', cls=AllOptionGroup)(f)
    else:
        def build(f):
            f = click.option(*decls, envvar='COGSK_VALUE', **attrs)(f)
            return click.option('--name', envvar='COGSK_NAME')(f)

    def body(name, value):
        click.echo(f'{MARK} {name!r} {value!r}')

    return click.command()(build(body))


KINDS = [
    ('flag_off', ('--value/--no-value',), {'default': True}, 'false'),
    ('int_zero', ('--value',), {'type': int}, '0'),
    ('count_zero', ('--value', '-v'), {'count': True}, '0'),
    ('multiple', ('--value',), {'multiple': True}, 'a b'),
    ('nargs', ('--value',), {'nargs': 2, 'type': int}, '1 2'),
    ('multiple_nargs', ('--value',), {'multiple': True, 'nargs': 2}, 'a b c d'),
]


# ---- S1 ----

def test_s1_all_options_from_environment():
    result = run(auth, [], {'COGS2_USER': 'me', 'COGS2_PASSWORD': 'secret'})
    assert_ran(result, repr('me') + ',' + repr('secret'))


@pytest.mark.parametrize('args,env,expected', [
    (['--db', 'x', '--port', '5'], {'COGS2_HOST': 'h'}, ("'h'", '5', "'x'")),
    (['--port', '5', '--host', 'h'], {'COGS2_DB': 'd'}, ("'h'", '5', "'d'")),
    (['--port', '0'], {'COGS2_HOST': 'h', 'COGS2_DB': 'd'}, ("'h'", '0', "'d'")),
])
def test_s1_mixture_in_any_position(args, env, expected):
    result = run(conn, args, env)
    assert_ran(result, ','.join(expected))


# ---- S2 ----

@pytest.mark.parametrize('env', [
    {'COGS2_HOST': 'h'},
    {'COGS2_PORT': '0'},
    {'COGS2_DB': 'd'},
])
def test_s2_partial_from_environment_only(env):
    assert_rejected(run(conn, [], env))


@pytest.mark.parametrize('args,env', [
    (['--host', 'h'], {'COGS2_PORT': '1'}),
    (['--db', 'd'], {'COGS2_HOST': 'h'}),
])
def test_s2_partial_mixture(args, env):
    assert_rejected(run(conn, args, env))


def test_s2_repeated_invocations_no_state_left_behind():
    assert_ran(run(auth, [], {'COGS2_USER': 'a', 'COGS2_PASSWORD': 'b'}), "'a','b'")
    assert_rejected(run(auth, [], {'COGS2_PASSWORD': 'b'}))
    assert_ran(run(auth, [], {}), 'None,None')
    assert_rejected(run(auth, ['--user', 'a'], {}))
    assert_ran(run(auth, ['--password', 'b'], {'COGS2_USER': 'a'}), "'a','b'")


# ---- S3 ----

@pytest.mark.parametrize('env', [
    {'COGS2_TOKEN_B': 't'},
    {'COGS2_TOKEN_A': '', 'COGS2_TOKEN_B': 't'},
    {'COGS2_TOKEN_A': 't'},
])
def test_s3_list_of_envvars(env):
    env = dict(env, COGS2_SECRET='s')
    assert_ran(run(tok, [], env), "'t','s'")


def test_s3_list_of_envvars_partial():
    assert_rejected(run(tok, [], {'COGS2_TOKEN_B': 't'}))
    assert_rejected(run(tok, ['--secret', 's'], {'COGS2_TOKEN_A': '', 'COGS2_TOKEN_B': ''}))


def test_s3_auto_prefix_with_custom_name():
    assert_ran(run(autocmd, [], {'COGSP_LOGIN': 'l', 'COGSP_API_KEY': 'k'}), "'l','k'")
    assert_ran(run(autocmd, ['--api-key', 'k'], {'COGSP_LOGIN': 'l'}), "'l','k'")
    assert_rejected(run(autocmd, [], {'COGSP_LOGIN': 'l'}))
    assert_rejected(run(autocmd, [], {'COGSP_API_KEY': 'k'}))


def test_s3_auto_prefix_given_to_main():
    assert_ran(
        run(noprefix, ['--second', 's'], {'COGSR_FIRST': 'f'}, auto_envvar_prefix='COGSR'),
        "'f','s'",
    )
    assert_rejected(run(noprefix, [], {'COGSR_SECOND': 's'}, auto_envvar_prefix='COGSR'))


def test_s3_auto_prefix_in_subcommand():
    env = {'COGSG_RUN_IT_USER': 'u', 'COGSG_RUN_IT_PASSWORD': 'p'}
    assert_ran(run(top, ['run-it'], env), "'u','p'")
    assert_ran(run(top, ['run-it', '--user', 'u'], {'COGSG_RUN_IT_PASSWORD': 'p'}), "'u','p'")
    assert_rejected(run(top, ['run-it'], {'COGSG_RUN_IT_USER': 'u'}))


def test_s3_explicit_envvar_with_auto_prefix_fallback():
    assert_ran(run(fallback, [], {'COGSF_USER': 'u', 'COGSF_PASSWORD': 'p'}), "'u','p'")
    assert_ran(run(fallback, [], {'COGS2_F_USER_EXPLICIT': 'x', 'COGSF_PASSWORD': 'p'}), "'x','p'")
    assert_rejected(run(fallback, [], {'COGSF_PASSWORD': 'p'}))


# ---- S4 ----

def test_s4_empty_variable_is_not_given():
    assert_rejected(run(auth, [], {'COGS2_USER': '', 'COGS2_PASSWORD': 's'}))
    assert_rejected(run(auth, ['--password', 's'], {'COGS2_USER': ''}))


def test_s4_all_variables_empty_runs_as_none_given():
    assert_ran(run(auth, [], {'COGS2_USER': '', 'COGS2_PASSWORD': ''}), 'None,None')


def test_s4_unconnected_variables_do_not_count():
    assert_rejected(run(auth, ['--user', 'u'], {'COGS2_PASS': 'x', 'COGS2_PASSWORD_X': 'x'}))
    assert_ran(run(noprefix, [], {'COGSR_FIRST': 'f'}), 'None,None')
    assert_rejected(run(noprefix, ['--second', 's'], {'COGSR_FIRST': 'f', 'FIRST': 'f'}))


def test_s4_option_excluded_from_auto_prefix():
    assert_rejected(run(excluded, [], {'COGSQ_ALPHA': 'a', 'COGSQ_BETA': 'b'}))
    assert_ran(run(excluded, [], {'COGSQ_BETA': 'b'}), 'None,None')
    assert_ran(run(excluded, ['--beta', 'b'], {'COGSQ_ALPHA': 'a'}), "'a','b'")


def test_s4_parent_prefix_variable_not_used_in_subcommand():
    assert_rejected(run(top, ['run-it'], {'COGSG_USER': 'u', 'COGSG_RUN_IT_PASSWORD': 'p'}))
    assert_ran(run(top, ['run-it'], {'COGSG_USER': 'u', 'COGSG_PASSWORD': 'p'}), 'None,None')


# ---- S5 ----

@pytest.mark.parametrize('decls,attrs,value', [k[1:] for k in KINDS], ids=[k[0] for k in KINDS])
def test_s5_kind_from_env_completes_group(decls, attrs, value):
    grouped = make_kind(True, decls, attrs)
    plain = make_kind(False, decls, attrs)
    env = {'COGSK_VALUE': value}
    result = run(grouped, ['--name', 'n'], env)
    reference = run(plain, ['--name', 'n'], env)
    assert reference.exit_code == 0, reference.output
    assert result.exit_code == 0, result.output
    assert result.output == reference.output


@pytest.mark.parametrize('decls,attrs,value', [k[1:] for k in KINDS], ids=[k[0] for k in KINDS])
def test_s5_kind_from_env_alone_is_partial(decls, attrs, value):
    grouped = make_kind(True, decls, attrs)
    assert_rejected(run(grouped, [], {'COGSK_VALUE': value}))


# ---- S6 ----

def test_s6_command_line_only_unchanged():
    assert_ran(run(auth, ['--password', 'p', '--user', 'u'], {}), "'u','p'")
    assert_rejected(run(auth, ['--user', 'u'], {}))
    assert_rejected(run(auth, ['--password', 'p'], {}))
    assert_ran(run(auth, [], {}), 'None,None')


def test_s6_command_line_wins_over_environment():
    env = {'COGS2_USER': 'envuser', 'COGS2_PASSWORD': 'envpass'}
    assert_ran(run(auth, ['--user', 'cliuser'], env), "'cliuser','envpass'")
    assert_ran(run(auth, ['--password', 'clipass', '--user', 'cliuser'], env), "'cliuser','clipass'")


def test_s6_defaults_do_not_count_as_given():
    assert_rejected(run(withdefault, [], {'COGS2_D_PASSWORD': 'p'}))
    assert_rejected(run(withdefault, ['--password', 'p'], {}))
    assert_ran(run(withdefault, [], {}), "'anon',None")
    assert_ran(run(withdefault, [], {'COGS2_D_USER': 'u', 'COGS2_D_PASSWORD': 'p'}), "'u','p'")


def test_s6_groups_judged_independently():
    full_a = {'COGS2_T_USER': 'u', 'COGS2_T_PASSWORD': 'p'}
    assert_ran(run(twogroups, [], full_a), "'u','p',None,None")
    assert_rejected(run(twogroups, [], dict(full_a, COGS2_T_PORT='1')))
    assert_rejected(run(twogroups, ['--host', 'h', '--port', '1'], {'COGS2_T_USER': 'u'}))
    assert_ran(
        run(twogroups, ['--host', 'h'], {'COGS2_T_PORT': '1'}),
        "None,None,'h','1'",
    )
