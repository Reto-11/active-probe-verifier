import json

import click
import pytest
from click.testing import CliRunner

from click_option_group import AllOptionGroup, optgroup


def _body(**kw):
    click.echo("RAN " + json.dumps(kw, sort_keys=True, default=str))


def build(groups, extra=None, settings=None, name="cli"):
    """groups: list of lists of (names, kwargs). extra: ungrouped (names, kwargs)."""
    decos = []
    for gi, opts in enumerate(groups):
        decos.append(optgroup.group(f"G{gi}", cls=AllOptionGroup))
        for names, kw in opts:
            decos.append(optgroup.option(*names, **kw))
    for names, kw in extra or []:
        decos.append(click.option(*names, **kw))

    def cli(**kw):
        _body(**kw)

    for d in reversed(decos):
        cli = d(cli)
    return click.command(name, context_settings=settings or {})(cli)


def run(cmd, args=(), env=None, **kw):
    return CliRunner().invoke(cmd, list(args), env=env or {}, **kw)


def ran(res):
    return res.exit_code == 0 and "RAN " in res.output


def values(res):
    line = [ln for ln in res.output.splitlines() if ln.startswith("RAN ")][0]
    return json.loads(line[4:])


def rejected(res):
    return res.exit_code == 2 and "RAN " not in res.output


def two(**kw):
    return build(
        [[(["--user"], dict(envvar="T_USER", **kw)), (["--password"], dict(envvar="T_PASSWORD", **kw))]]
    )


def two_reversed():
    return build(
        [[(["--password"], dict(envvar="T_PASSWORD")), (["--user"], dict(envvar="T_USER"))]]
    )


# ---------- reported case ----------

def test_password_env_user_cli_runs():
    r = run(two(), ["--user", "me"], {"T_PASSWORD": "secret"})
    assert ran(r)
    assert values(r) == {"user": "me", "password": "secret"}


def test_user_env_password_cli_runs():
    r = run(two(), ["--password", "pw"], {"T_USER": "me"})
    assert ran(r)
    assert values(r) == {"user": "me", "password": "pw"}


def test_only_user_env_rejected():
    assert rejected(run(two(), [], {"T_USER": "me"}))


def test_only_password_env_rejected():
    assert rejected(run(two(), [], {"T_PASSWORD": "x"}))


def test_both_env_runs():
    r = run(two(), [], {"T_USER": "me", "T_PASSWORD": "pw"})
    assert ran(r)
    assert values(r) == {"user": "me", "password": "pw"}


def test_none_given_runs():
    r = run(two(), [])
    assert ran(r)
    assert values(r) == {"user": None, "password": None}


def test_both_cli_runs():
    r = run(two(), ["--user", "a", "--password", "b"])
    assert ran(r)
    assert values(r) == {"user": "a", "password": "b"}


def test_only_cli_one_rejected():
    assert rejected(run(two(), ["--user", "a"]))


# ---------- declaration order ----------

@pytest.mark.parametrize(
    "args,env,ok",
    [
        ([], {"T_USER": "u"}, False),
        ([], {"T_PASSWORD": "p"}, False),
        (["--user", "u"], {"T_PASSWORD": "p"}, True),
        (["--password", "p"], {"T_USER": "u"}, True),
        ([], {"T_USER": "u", "T_PASSWORD": "p"}, True),
        ([], {}, True),
    ],
)
def test_reversed_declaration_order(args, env, ok):
    r = run(two_reversed(), args, env)
    assert (ran(r) if ok else rejected(r))


# ---------- precedence ----------

def test_cli_wins_over_env():
    r = run(two(), ["--user", "cli"], {"T_USER": "env", "T_PASSWORD": "pw"})
    assert ran(r)
    assert values(r) == {"user": "cli", "password": "pw"}


def test_cli_both_override_env_both():
    r = run(two(), ["--user", "a", "--password", "b"], {"T_USER": "x", "T_PASSWORD": "y"})
    assert values(r) == {"user": "a", "password": "b"}


# ---------- empty strings ----------

def test_empty_env_counts_as_not_set_none_given():
    r = run(two(), [], {"T_USER": "", "T_PASSWORD": ""})
    assert ran(r)
    assert values(r) == {"user": None, "password": None}


def test_empty_env_other_set_rejected():
    assert rejected(run(two(), [], {"T_USER": "", "T_PASSWORD": "pw"}))


def test_empty_env_other_cli_rejected():
    assert rejected(run(two(), ["--password", "pw"], {"T_USER": ""}))


def test_empty_env_one_set_other_empty_with_cli_ok():
    r = run(two(), ["--user", "a"], {"T_USER": "", "T_PASSWORD": "pw"})
    assert ran(r)
    assert values(r) == {"user": "a", "password": "pw"}


# ---------- boolean flags / numbers ----------

def flagcmd():
    return build(
        [[(["--shout/--no-shout"], dict(envvar="T_SHOUT")), (["--name"], dict(envvar="T_NAME"))]]
    )


@pytest.mark.parametrize("val,expected", [("0", False), ("false", False), ("1", True), ("true", True)])
def test_flag_env_with_other_cli_runs(val, expected):
    r = run(flagcmd(), ["--name", "n"], {"T_SHOUT": val})
    assert ran(r)
    assert values(r) == {"shout": expected, "name": "n"}


@pytest.mark.parametrize("val", ["0", "false", "1"])
def test_flag_env_alone_rejected(val):
    assert rejected(run(flagcmd(), [], {"T_SHOUT": val}))


def test_flag_off_env_and_other_env_runs():
    r = run(flagcmd(), [], {"T_SHOUT": "0", "T_NAME": "n"})
    assert ran(r)
    assert values(r) == {"shout": False, "name": "n"}


def test_flag_not_given_default_does_not_count():
    r = run(flagcmd(), ["--name", "n"])
    assert rejected(r)


def test_flag_empty_env_not_given():
    r = run(flagcmd(), [], {"T_SHOUT": ""})
    assert ran(r)


def numcmd():
    return build(
        [[(["--count"], dict(type=int, envvar="T_COUNT")), (["--name"], dict(envvar="T_NAME"))]]
    )


def test_zero_number_env_counts():
    r = run(numcmd(), ["--name", "x"], {"T_COUNT": "0"})
    assert ran(r)
    assert values(r) == {"count": 0, "name": "x"}


def test_zero_number_env_alone_rejected():
    assert rejected(run(numcmd(), [], {"T_COUNT": "0"}))


def test_zero_number_cli_and_env_name_runs():
    r = run(numcmd(), ["--count", "0"], {"T_NAME": "x"})
    assert ran(r)
    assert values(r) == {"count": 0, "name": "x"}


def test_is_flag_with_envvar():
    cmd = build([[(["--verbose"], dict(is_flag=True, envvar="T_V")), (["--name"], dict(envvar="T_NAME"))]])
    r = run(cmd, ["--name", "n"], {"T_V": "1"})
    assert ran(r)
    assert values(r) == {"verbose": True, "name": "n"}
    assert rejected(run(cmd, [], {"T_V": "1"}))


# ---------- other value kinds ----------

def test_multiple_option_from_env():
    cmd = build([[(["--tag"], dict(multiple=True, envvar="T_TAG")), (["--name"], dict(envvar="T_NAME"))]])
    r = run(cmd, ["--name", "n"], {"T_TAG": "a b"})
    assert ran(r)
    assert values(r) == {"tag": ["a", "b"], "name": "n"}
    assert rejected(run(cmd, [], {"T_TAG": "a b"}))


def test_nargs_option_from_env():
    cmd = build(
        [[(["--pt"], dict(nargs=2, type=int, envvar="T_PT")), (["--name"], dict(envvar="T_NAME"))]]
    )
    r = run(cmd, ["--name", "n"], {"T_PT": "1 2"})
    assert ran(r)
    assert values(r) == {"pt": [1, 2], "name": "n"}
    assert rejected(run(cmd, [], {"T_PT": "1 2"}))


def test_envvar_list_uses_any_name():
    cmd = build(
        [[(["--user"], dict(envvar=["T_U1", "T_U2"])), (["--password"], dict(envvar="T_PASSWORD"))]]
    )
    for name in ("T_U1", "T_U2"):
        r = run(cmd, [], {name: "me", "T_PASSWORD": "pw"})
        assert ran(r)
        assert values(r) == {"user": "me", "password": "pw"}
        assert rejected(run(cmd, [], {name: "me"}))


def test_envvar_list_first_empty_second_set():
    cmd = build(
        [[(["--user"], dict(envvar=["T_U1", "T_U2"])), (["--password"], dict(envvar="T_PASSWORD"))]]
    )
    r = run(cmd, [], {"T_U1": "", "T_U2": "me", "T_PASSWORD": "pw"})
    assert ran(r)
    assert values(r)["user"] == "me"


def test_choice_type_from_env():
    cmd = build(
        [[(["--mode"], dict(type=click.Choice(["a", "b"]), envvar="T_MODE")), (["--name"], dict(envvar="T_NAME"))]]
    )
    r = run(cmd, ["--name", "n"], {"T_MODE": "b"})
    assert ran(r)
    assert values(r) == {"mode": "b", "name": "n"}


def test_invalid_env_value_is_usage_error():
    r = run(numcmd(), ["--name", "x"], {"T_COUNT": "abc"})
    assert r.exit_code == 2
    assert "RAN " not in r.output


# ---------- defaults ----------

def defcmd():
    return build(
        [[(["--user"], dict(envvar="T_USER", default="dflt")), (["--password"], dict(envvar="T_PASSWORD"))]]
    )


def test_default_only_does_not_count_none_given():
    r = run(defcmd(), [])
    assert ran(r)
    assert values(r) == {"user": "dflt", "password": None}


def test_default_does_not_complete_group_cli():
    assert rejected(run(defcmd(), ["--password", "p"]))


def test_default_does_not_complete_group_env():
    assert rejected(run(defcmd(), [], {"T_PASSWORD": "p"}))


def test_default_overridden_by_env_both():
    r = run(defcmd(), [], {"T_USER": "u", "T_PASSWORD": "p"})
    assert ran(r)
    assert values(r) == {"user": "u", "password": "p"}


def test_default_option_given_alone_rejected():
    assert rejected(run(defcmd(), [], {"T_USER": "u"}))


# ---------- multiple groups / ungrouped ----------

def multigroup():
    return build(
        [
            [(["--a1"], dict(envvar="T_A1")), (["--a2"], dict(envvar="T_A2"))],
            [(["--b1"], dict(envvar="T_B1")), (["--b2"], dict(envvar="T_B2"))],
        ],
        extra=[(["--free"], dict(envvar="T_FREE"))],
    )


def test_groups_independent_one_full_other_empty():
    r = run(multigroup(), [], {"T_A1": "1", "T_A2": "2"})
    assert ran(r)
    assert values(r) == {"a1": "1", "a2": "2", "b1": None, "b2": None, "free": None}


def test_groups_both_full_mixed_sources():
    r = run(multigroup(), ["--b1", "x", "--a2", "y"], {"T_A1": "1", "T_B2": "2"})
    assert ran(r)
    assert values(r) == {"a1": "1", "a2": "y", "b1": "x", "b2": "2", "free": None}


def test_second_group_partial_rejected_even_if_first_full():
    assert rejected(run(multigroup(), [], {"T_A1": "1", "T_A2": "2", "T_B1": "x"}))


def test_first_group_partial_rejected_even_if_second_full():
    assert rejected(run(multigroup(), ["--b1", "x", "--b2", "y"], {"T_A2": "2"}))


def test_cross_group_options_do_not_complete():
    assert rejected(run(multigroup(), [], {"T_A1": "1", "T_B1": "2"}))


def test_ungrouped_env_does_not_affect_groups():
    r = run(multigroup(), [], {"T_FREE": "f"})
    assert ran(r)
    assert values(r)["free"] == "f"


def test_ungrouped_env_does_not_complete_group():
    assert rejected(run(multigroup(), [], {"T_A1": "1", "T_FREE": "f"}))


# ---------- auto envvar prefix ----------

def sub_app(settings=None):
    @click.group(context_settings=settings or {})
    def main():
        pass

    @main.command()
    @optgroup.group("Auth", cls=AllOptionGroup)
    @optgroup.option("--user")
    @optgroup.option("--api-key")
    def sub(user, api_key):
        _body(user=user, api_key=api_key)

    return main


def test_auto_prefix_subcommand_both_env():
    r = run(sub_app(), ["sub"], {"APP_SUB_USER": "u", "APP_SUB_API_KEY": "k"}, auto_envvar_prefix="APP")
    assert ran(r)
    assert values(r) == {"user": "u", "api_key": "k"}


def test_auto_prefix_subcommand_partial_rejected():
    r = run(sub_app(), ["sub"], {"APP_SUB_USER": "u"}, auto_envvar_prefix="APP")
    assert rejected(r)


def test_auto_prefix_subcommand_mixed_with_cli():
    r = run(sub_app(), ["sub", "--user", "u"], {"APP_SUB_API_KEY": "k"}, auto_envvar_prefix="APP")
    assert ran(r)
    assert values(r) == {"user": "u", "api_key": "k"}


def test_auto_prefix_none_given_runs():
    r = run(sub_app(), ["sub"], {}, auto_envvar_prefix="APP")
    assert ran(r)


def test_auto_prefix_not_applied_without_prefix():
    r = run(sub_app(), ["sub"], {"APP_SUB_USER": "u"})
    assert ran(r)
    assert values(r) == {"user": None, "api_key": None}


def test_auto_prefix_via_context_settings():
    r = run(sub_app({"auto_envvar_prefix": "XY"}), ["sub"], {"XY_SUB_USER": "u"})
    assert rejected(r)
    r = run(sub_app({"auto_envvar_prefix": "XY"}), ["sub"], {"XY_SUB_USER": "u", "XY_SUB_API_KEY": "k"})
    assert ran(r)


def test_auto_prefix_top_level_command():
    cmd = build(
        [[(["--user"], {}), (["--api-key"], {})]],
        settings={"auto_envvar_prefix": "TOP"},
    )
    assert rejected(run(cmd, [], {"TOP_USER": "u"}))
    r = run(cmd, [], {"TOP_USER": "u", "TOP_API_KEY": "k"})
    assert ran(r)
    assert values(r) == {"user": "u", "api_key": "k"}


def test_auto_prefix_empty_value_not_set():
    r = run(sub_app(), ["sub"], {"APP_SUB_USER": ""}, auto_envvar_prefix="APP")
    assert ran(r)


# ---------- larger / misc ----------

def big(n=25):
    return build([[([f"--opt{i}"], dict(envvar=f"T_BIG{i}")) for i in range(n)]])


def test_large_group_all_split_between_sources():
    n = 25
    args = []
    env = {}
    for i in range(n):
        if i % 3 == 0:
            args += [f"--opt{i}", f"v{i}"]
        else:
            env[f"T_BIG{i}"] = f"v{i}"
    r = run(big(n), args, env)
    assert ran(r)
    assert values(r) == {f"opt{i}": f"v{i}" for i in range(n)}


@pytest.mark.parametrize("missing", [0, 12, 24])
def test_large_group_one_missing_rejected(missing):
    n = 25
    env = {f"T_BIG{i}": "v" for i in range(n) if i != missing}
    assert rejected(run(big(n), [], env))


def test_large_group_single_given_rejected():
    assert rejected(run(big(), ["--opt7", "x"]))


def test_large_group_none_given():
    assert ran(run(big(), []))


def test_help_still_works_with_partial_env():
    r = run(two(), ["--help"], {"T_USER": "me"})
    assert r.exit_code == 0
    assert "--user" in r.output


def test_value_containing_spaces_and_unicode():
    r = run(two(), ["--user", "jö hn"], {"T_PASSWORD": "pa ss"})
    assert ran(r)
    assert values(r) == {"user": "jö hn", "password": "pa ss"}


def test_repeated_invocations_do_not_leak_state():
    cmd = two()
    assert rejected(run(cmd, [], {"T_USER": "me"}))
    assert ran(run(cmd, []))
    assert ran(run(cmd, [], {"T_USER": "me", "T_PASSWORD": "p"}))
    assert rejected(run(cmd, [], {"T_PASSWORD": "p"}))
