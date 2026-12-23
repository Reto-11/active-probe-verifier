import pytest
from jinja2.sandbox import SandboxedEnvironment

from liquid import Liquid


class User:
    name = "ann"
    _token = 42
    __secret = 7

    def __init__(self, name=None, token=None):
        if name is not None:
            self.name = name
        if token is not None:
            self._token = token
        self.age = 30
        self._hidden = "h"


class StrictEnv(SandboxedEnvironment):
    """Refuses every attribute named 'name' in addition to the defaults."""

    def is_safe_attribute(self, obj, attr, value):
        if attr == "name":
            return False
        return super().is_safe_attribute(obj, attr, value)


class PermissiveEnv(SandboxedEnvironment):
    """Allows everything."""

    def is_safe_attribute(self, obj, attr, value):
        return True


class UserOnlyPermissiveEnv(SandboxedEnvironment):
    """Allows private attributes only on User objects."""

    def is_safe_attribute(self, obj, attr, value):
        if isinstance(obj, User):
            return True
        return super().is_safe_attribute(obj, attr, value)


class DenyAllEnv(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        return False


def make(text, kind="flag", env=None):
    if kind == "flag":
        return Liquid(text, from_file=False, mode="standard", sandboxed=True)
    if kind == "env":
        return Liquid(
            text,
            from_file=False,
            mode="standard",
            env=env if env is not None else SandboxedEnvironment(),
        )
    if kind == "plain":
        return Liquid(text, from_file=False, mode="standard")
    raise ValueError(kind)


def render(text, kind="flag", env=None, **ctx):
    return make(text, kind, env).render(**ctx)


SANDBOX_KINDS = ["flag", "env"]


# ---------------------------------------------------------------- attr

@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_hides_private_attribute(kind):
    assert render("{{ user | attr('_token') }}", kind, user=User()) == "None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_hides_dunder_class_on_str(kind):
    assert render("{{ '' | attr('__class__') }}", kind) == "None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
@pytest.mark.parametrize(
    "attrname", ["__class__", "__dict__", "__init__", "__doc__", "__module__"]
)
def test_attr_hides_dunders_on_object(kind, attrname):
    out = render("{{ user | attr(n) }}", kind, user=User(), n=attrname)
    assert out == "None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_hides_dunder_on_various_types(kind):
    for value in ([1, 2], {"a": 1}, 5, "abc", (1,)):
        assert render("{{ v | attr('__class__') }}", kind, v=value) == "None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_hides_single_underscore_private(kind):
    assert render("{{ user | attr('_hidden') }}", kind, user=User()) == "None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_hides_name_mangled(kind):
    out = render("{{ user | attr('_User__secret') }}", kind, user=User())
    assert out == "None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_public_attribute_still_readable(kind):
    assert render("{{ user | attr('name') }}", kind, user=User()) == "ann"
    assert render("{{ user | attr('age') }}", kind, user=User()) == "30"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_missing_attribute_is_none(kind):
    assert render("{{ user | attr('nope') }}", kind, user=User()) == "None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_refused_equals_missing(kind):
    a = render("{{ user | attr('_token') }}", kind, user=User())
    b = render("{{ user | attr('does_not_exist') }}", kind, user=User())
    assert a == b == "None"


def test_attr_does_not_raise_on_refused():
    # rendering must succeed, not raise
    assert render("a{{ user | attr('__class__') }}b", user=User()) == "aNoneb"


# ----------------------------------------------------- item lookup kept

@pytest.mark.parametrize("kind", SANDBOX_KINDS)
@pytest.mark.parametrize(
    "key", ["_token", "__class__", "__secret", "_x", "__dict__", "name"]
)
def test_attr_dict_keys_with_any_name_work(kind, key):
    out = render("{{ d | attr(k) }}", kind, d={key: "val"}, k=key)
    assert out == "val"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_dict_missing_key_none(kind):
    assert render("{{ d | attr('_zzz') }}", kind, d={"a": 1}) == "None"
    assert render("{{ d | attr('zzz') }}", kind, d={"a": 1}) == "None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_dict_key_shadows_private_attr(kind):
    # dict has an item named like a dunder: item lookup wins
    out = render("{{ d | attr('__doc__') }}", kind, d={"__doc__": "mine"})
    assert out == "mine"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_sequence_index(kind):
    assert render("{{ l | attr(i) }}", kind, l=["a", "b", "c"], i=1) == "b"
    assert render("{{ l | attr(i) }}", kind, l=["a", "b", "c"], i=-1) == "c"
    assert render("{{ s | attr(i) }}", kind, s="xyz", i=2) == "z"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_out_of_range_index_none(kind):
    assert render("{{ l | attr(i) }}", kind, l=["a"], i=5) == "None"
    assert render("{{ l | attr(i) }}", kind, l=[], i=0) == "None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_string_name_on_list_hides_private(kind):
    assert render("{{ l | attr('__len__') }}", kind, l=[1, 2]) == "None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_attr_integer_key_in_dict(kind):
    assert render("{{ d | attr(k) }}", kind, d={3: "three"}, k=3) == "three"


# ------------------------------------------------------------------ map

@pytest.mark.parametrize("kind", SANDBOX_KINDS)
@pytest.mark.parametrize("fname", ["map", "liquid_map"])
def test_map_hides_private_attribute(kind, fname):
    users = [User("a"), User("b")]
    out = render(
        "{{ users | %s('_token') | join(',') }}" % fname, kind, users=users
    )
    assert out == "None,None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
@pytest.mark.parametrize("fname", ["map", "liquid_map"])
def test_map_public_attribute(kind, fname):
    users = [User("a"), User("b")]
    out = render(
        "{{ users | %s('name') | join(',') }}" % fname, kind, users=users
    )
    assert out == "a,b"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_map_dunder_class_hidden(kind):
    out = render("{{ xs | map('__class__') | join(',') }}", kind, xs=["a", 1])
    assert out == "None,None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_map_dict_private_keys_work(kind):
    xs = [{"_a": 1}, {"_a": 2}]
    assert render("{{ xs | map('_a') | join(',') }}", kind, xs=xs) == "1,2"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_map_mixed_items_keeps_position(kind):
    xs = [{"_token": "k"}, User(), {"other": 1}]
    out = render("{{ xs | map('_token') | join(',') }}", kind, xs=xs)
    assert out == "k,None,None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_map_missing_gives_none(kind):
    out = render("{{ xs | map('zzz') | join(',') }}", kind, xs=[User(), {"a": 1}])
    assert out == "None,None"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_map_index_over_nested_lists(kind):
    xs = [[1, 2], [3], [5, 6]]
    out = render("{{ xs | map(i) | join(',') }}", kind, xs=xs, i=1)
    assert out == "2,None,6"


def test_map_large_input():
    users = [User(str(i)) for i in range(3000)]
    out = render("{{ users | map('_token') | join(',') }}", users=users)
    assert out == ",".join(["None"] * 3000)
    out = render("{{ users | map('name') | join(',') }}", users=users)
    assert out == ",".join(str(i) for i in range(3000))


# ---------------------------------------------------------------- where

@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_where_private_attribute_not_matched(kind):
    users = [User("a", 42), User("b", 42)]
    out = render(
        "{% if users | where('_token', 42) %}F{% else %}E{% endif %}",
        kind,
        users=users,
    )
    assert out == "E"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_where_private_compared_with_none(kind):
    users = [User("a", 42), User("b", 43)]
    out = render(
        "{{ users | where('_token', val) | map('name') | join(',') }}",
        kind,
        users=users,
        val=None,
    )
    assert out == "a,b"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_where_public_attribute(kind):
    users = [User("a"), User("b"), User("a")]
    out = render(
        "{{ users | where('name', 'a') | map('age') | join(',') }}",
        kind,
        users=users,
    )
    assert out == "30,30"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_where_dict_private_keys_work(kind):
    xs = [{"_k": 1, "n": "x"}, {"_k": 2, "n": "y"}, {"_k": 1, "n": "z"}]
    out = render(
        "{{ xs | where('_k', 1) | map('n') | join(',') }}", kind, xs=xs
    )
    assert out == "x,z"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_where_dunder_class_not_matched(kind):
    out = render(
        "{% if xs | where('__class__', c) %}F{% else %}E{% endif %}",
        kind,
        xs=["a", "b"],
        c=str,
    )
    assert out == "E"


@pytest.mark.parametrize("kind", SANDBOX_KINDS)
def test_where_no_match_is_falsy(kind):
    out = render(
        "{% if xs | where('name', 'zzz') %}F{% else %}E{% endif %}",
        kind,
        xs=[User("a")],
    )
    assert out == "E"


# ------------------------------------------------- custom env policies

def test_strict_env_hides_normally_safe_attribute():
    env = StrictEnv()
    assert render("{{ u | attr('name') }}", "env", env, u=User()) == "None"
    assert render("{{ u | attr('age') }}", "env", env, u=User()) == "30"


def test_strict_env_map_and_where():
    env = StrictEnv()
    users = [User("a"), User("b")]
    assert (
        render("{{ us | map('name') | join(',') }}", "env", env, us=users)
        == "None,None"
    )
    out = render(
        "{{ us | where('name', v) | map('age') | join(',') }}",
        "env",
        env,
        us=users,
        v=None,
    )
    assert out == "30,30"


def test_strict_env_still_hides_private():
    env = StrictEnv()
    assert render("{{ u | attr('_token') }}", "env", env, u=User()) == "None"


def test_strict_env_item_lookup_unaffected():
    env = StrictEnv()
    assert render("{{ d | attr('name') }}", "env", env, d={"name": "k"}) == "k"


def test_permissive_env_allows_private_attr():
    env = PermissiveEnv()
    assert render("{{ u | attr('_token') }}", "env", env, u=User()) == "42"
    out = render("{{ us | map('_token') | join(',') }}", "env", env, us=[User()])
    assert out == "42"


def test_permissive_env_allows_dunder():
    env = PermissiveEnv()
    out = render("{{ '' | attr('__class__') }}", "env", env)
    assert "str" in out and out != "None"


def test_permissive_env_where():
    env = PermissiveEnv()
    users = [User("a", 1), User("b", 2)]
    out = render(
        "{{ us | where('_token', 2) | map('name') | join(',') }}",
        "env",
        env,
        us=users,
    )
    assert out == "b"


def test_policy_is_per_object():
    env = UserOnlyPermissiveEnv()
    assert render("{{ u | attr('_token') }}", "env", env, u=User()) == "42"
    assert render("{{ '' | attr('__class__') }}", "env", env) == "None"
    out = render(
        "{{ xs | map('_token') | join(',') }}", "env", env, xs=[User(), "s"]
    )
    assert out == "42,None"


def test_deny_all_env_hides_attrs_but_not_items():
    env = DenyAllEnv()
    assert render("{{ u | attr('name') }}", "env", env, u=User()) == "None"
    assert render("{{ d | attr('name') }}", "env", env, d={"name": "k"}) == "k"
    assert render("{{ l | attr(i) }}", "env", env, l=[7, 8], i=1) == "8"


# ------------------------------------------------------- non-sandboxed

def test_unsandboxed_private_attr_readable():
    assert render("{{ u | attr('_token') }}", "plain", u=User()) == "42"


def test_unsandboxed_default_no_flag_private_attr_readable():
    tpl = Liquid("{{ u | attr('_token') }}", from_file=False)
    assert tpl.render(u=User()) == "42"


def test_unsandboxed_dunder_readable():
    out = render("{{ '' | attr('__class__') }}", "plain")
    assert "str" in out and out != "None"


def test_unsandboxed_map_and_where_private():
    users = [User("a", 1), User("b", 2)]
    assert (
        render("{{ us | map('_token') | join(',') }}", "plain", us=users)
        == "1,2"
    )
    out = render(
        "{{ us | where('_token', 2) | map('name') | join(',') }}",
        "plain",
        us=users,
    )
    assert out == "b"


def test_unsandboxed_missing_and_items_still_none_or_value():
    assert render("{{ u | attr('zzz') }}", "plain", u=User()) == "None"
    assert render("{{ d | attr('_k') }}", "plain", d={"_k": 3}) == "3"
    assert render("{{ l | attr(i) }}", "plain", l=[1], i=4) == "None"


def test_unsandboxed_plain_jinja_env_private_readable():
    # a non-sandboxed explicit env behaves as before
    from jinja2 import Environment

    out = render("{{ u | attr('_token') }}", "env", Environment(), u=User())
    assert out == "42"


# ------------------------------------------------------------ stability

def test_repeated_renders_same_template_consistent():
    tpl = make("{{ u | attr('_token') }}|{{ u | attr('name') }}")
    for _ in range(50):
        assert tpl.render(u=User()) == "None|ann"


def test_sandbox_and_plain_templates_do_not_leak_state():
    sb = make("{{ u | attr('_token') }}", "flag")
    pl = make("{{ u | attr('_token') }}", "plain")
    assert sb.render(u=User()) == "None"
    assert pl.render(u=User()) == "42"
    assert sb.render(u=User()) == "None"
