import jinja2
from jinja2.sandbox import SandboxedEnvironment, ImmutableSandboxedEnvironment

from liquid import Liquid


class User:
    def __init__(self, label="u", token=42, name="ann"):
        self.label = label
        self._token = token
        self.name = name


class ClassUser:
    name = "ann"
    _token = 42


class Admin:
    def __init__(self, label="admin", token=1):
        self.label = label
        self._token = token


class Box:
    def __init__(self):
        self._a = "secret"
        self._b = "ok"


class StrictNameEnv(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        if attr == "name":
            return False
        return super().is_safe_attribute(obj, attr, value)


class DenyAllEnv(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        return False


class AllowAllEnv(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        return True


class ObjEnv(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        if isinstance(obj, Admin):
            return True
        return super().is_safe_attribute(obj, attr, value)


class ValueEnv(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        return value != "secret"


def sbx(src):
    return Liquid(src, from_file=False, mode="standard", sandboxed=True)


def plain(src):
    return Liquid(src, from_file=False, mode="standard")


def with_env(src, env):
    return Liquid(src, from_file=False, mode="standard", env=env)


def show(r):
    if not r:
        return "EMPTY"
    out = []
    for x in r:
        out.append(x["label"] if isinstance(x, dict) else x.label)
    return ",".join(out)


# ---------------- S1 ----------------

def test_s1_attr_private_instance_attribute_is_none():
    assert sbx("{{ u | attr('_token') }}").render(u=User()) == "None"


def test_s1_attr_private_class_attribute_is_none():
    assert sbx("{{ u | attr('_token') }}").render(u=ClassUser()) == "None"


def test_s1_attr_dunder_on_int_is_none():
    assert sbx("{{ (n | attr('__class__')) is none }}").render(n=5) == "True"


def test_s1_attr_refused_tests_as_none():
    assert sbx("{{ (u | attr('_token')) is none }}").render(u=User()) == "True"


def test_s1_map_private_gives_none_per_item():
    out = sbx("{{ us | map('_token') | join(',') }}").render(
        us=[User(token=1), User(token=2)]
    )
    assert out == "None,None"


def test_s1_liquid_map_private_gives_none_per_item():
    out = sbx("{{ us | liquid_map('_token') | join(',') }}").render(
        us=[User(token=1), User(token=2)]
    )
    assert out == "None,None"


def test_s1_map_refused_keeps_position_among_items():
    out = sbx("{{ xs | map('_token') | join(',') }}").render(
        xs=[{"_token": 1}, User(token=2), {"_token": 3}]
    )
    assert out == "1,None,3"


def test_s1_liquid_map_refused_keeps_position_among_items():
    out = sbx("{{ xs | liquid_map('_token') | join(',') }}").render(
        xs=[User(token=9), {"_token": 5}]
    )
    assert out == "None,5"


def test_s1_map_dunder_on_strings_is_none():
    out = sbx("{{ xs | map('__class__') | join(',') }}").render(xs=["a", "b"])
    assert out == "None,None"


def test_s1_repeated_render_stays_refused():
    tpl = sbx("{{ u | attr('_token') }}")
    assert tpl.render(u=User()) == "None"
    assert tpl.render(u=User(token=7)) == "None"


def test_s1_where_then_map_chain_refuses():
    out = sbx("{{ us | where('name', 'ann') | map('_token') | join(',') }}").render(
        us=[User("a", 1, "ann"), User("b", 2, "bob")]
    )
    assert out == "None"


# ---------------- S2 ----------------

def test_s2_where_real_private_value_never_matches():
    out = sbx("{{ show(us | where('_token', 42)) }}").render(
        us=[User("a", 42), User("b", 42)], show=show
    )
    assert out == "EMPTY"


def test_s2_where_none_matches_refused():
    out = sbx("{{ show(us | where('_token', None)) }}").render(
        us=[User("a", 42), User("b", 7)], show=show
    )
    assert out == "a,b"


def test_s2_where_mixed_items_and_objects():
    items = [User("a", 42), {"label": "b", "_token": 42}]
    out1 = sbx("{{ show(xs | where('_token', 42)) }}").render(xs=items, show=show)
    out2 = sbx("{{ show(xs | where('_token', None)) }}").render(xs=items, show=show)
    assert out1 == "b"
    assert out2 == "a"


# ---------------- S3 ----------------

def test_s3_passed_sandboxed_env_refuses_private():
    env = SandboxedEnvironment()
    assert with_env("{{ u | attr('_token') }}", env).render(u=User()) == "None"
    env2 = SandboxedEnvironment()
    assert with_env("{{ u | attr('name') }}", env2).render(u=User()) == "ann"


def test_s3_immutable_env_policy_refuses_mutating_method():
    out = with_env(
        "{{ (l | attr('append')) is none }}", ImmutableSandboxedEnvironment()
    ).render(l=[1])
    assert out == "True"
    out2 = with_env(
        "{{ (l | attr('append')) is none }}", SandboxedEnvironment()
    ).render(l=[1])
    assert out2 == "False"


def test_s3_immutable_env_map_refuses_dict_pop():
    out = with_env(
        "{{ ds | map('pop') | join(',') }}", ImmutableSandboxedEnvironment()
    ).render(ds=[{"a": 1}, {"pop": 3}])
    assert out == "None,3"


def test_s3_stricter_subclass_attr_and_map():
    env = StrictNameEnv()
    assert with_env("{{ u | attr('name') }}", env).render(u=User()) == "None"
    out = with_env("{{ us | map('name') | join(',') }}", StrictNameEnv()).render(
        us=[User(), {"name": "x"}]
    )
    assert out == "None,x"


def test_s3_stricter_subclass_where():
    us = [User("a", 1, "ann"), User("b", 2, "bob")]
    out1 = with_env("{{ show(us | where('name', 'ann')) }}", StrictNameEnv()).render(
        us=us, show=show
    )
    out2 = with_env("{{ show(us | where('name', None)) }}", StrictNameEnv()).render(
        us=us, show=show
    )
    assert out1 == "EMPTY"
    assert out2 == "a,b"


def test_s3_permissive_subclass_allows_private():
    assert with_env("{{ u | attr('_token') }}", AllowAllEnv()).render(u=User()) == "42"
    out = with_env("{{ us | map('_token') | join(',') }}", AllowAllEnv()).render(
        us=[User(token=42), User(token=7)]
    )
    assert out == "42,7"
    out2 = with_env("{{ (s | attr('__class__')) is none }}", AllowAllEnv()).render(s="")
    assert out2 == "False"


def test_s3_permissive_subclass_where_matches_private():
    out = with_env("{{ show(us | where('_token', 7)) }}", AllowAllEnv()).render(
        us=[User("a", 42), User("b", 7)], show=show
    )
    assert out == "b"


def test_s3_object_dependent_policy():
    out = with_env("{{ xs | map('_token') | join(',') }}", ObjEnv()).render(
        xs=[Admin(token=1), User(token=2)]
    )
    assert out == "1,None"
    out2 = with_env("{{ show(xs | where('_token', None)) }}", ObjEnv()).render(
        xs=[Admin(token=1), User("u", 2)], show=show
    )
    assert out2 == "u"


def test_s3_value_dependent_policy():
    assert with_env("{{ b | attr('_a') }}", ValueEnv()).render(b=Box()) == "None"
    assert with_env("{{ b | attr('_b') }}", ValueEnv()).render(b=Box()) == "ok"
    out = with_env("{{ bs | map('_a') | join(',') }}", ValueEnv()).render(
        bs=[Box(), Box()]
    )
    assert out == "None,None"


def test_s3_envs_do_not_leak_into_each_other():
    permissive = with_env("{{ u | attr('_token') }}", AllowAllEnv())
    default = sbx("{{ u | attr('_token') }}")
    assert permissive.render(u=User()) == "42"
    assert default.render(u=User()) == "None"
    assert permissive.render(u=User(token=5)) == "5"
    assert default.render(u=User(token=5)) == "None"


# ---------------- S4 ----------------

def test_s4_mapping_private_and_dunder_keys_readable():
    d = {"_secret": "s", "__class__": "x"}
    assert sbx("{{ d | attr('_secret') }}").render(d=d) == "s"
    assert sbx("{{ d | attr('__class__') }}").render(d=d) == "x"


def test_s4_map_over_dicts_with_dunder_keys():
    out = sbx("{{ ds | map('__class__') | join(',') }}").render(
        ds=[{"__class__": 1}, {"__class__": 2}]
    )
    assert out == "1,2"


def test_s4_deny_all_policy_does_not_affect_items():
    env = DenyAllEnv()
    assert with_env("{{ d | attr('name') }}", env).render(d={"name": "x"}) == "x"
    assert with_env("{{ l | attr(1) }}", DenyAllEnv()).render(l=[10, 20]) == "20"
    assert with_env("{{ u | attr('name') }}", DenyAllEnv()).render(u=User()) == "None"


def test_s4_sequence_index_lookup():
    assert sbx("{{ l | attr(1) }}").render(l=[10, 20, 30]) == "20"
    assert sbx("{{ l | attr(-1) }}").render(l=[10, 20, 30]) == "30"
    assert sbx("{{ s | attr(0) }}").render(s="abc") == "a"


def test_s4_integer_mapping_key():
    assert sbx("{{ d | attr(1) }}").render(d={1: "one"}) == "one"


def test_s4_out_of_range_index_is_none():
    assert sbx("{{ l | attr(5) }}").render(l=[1, 2]) == "None"
    out = sbx("{{ ls | map(1) | join(',') }}").render(ls=[[1, 2], [3]])
    assert out == "2,None"


def test_s4_missing_key_and_attribute_are_none():
    assert sbx("{{ d | attr('b') }}").render(d={"a": 1}) == "None"
    assert sbx("{{ d | attr('_x') }}").render(d={"a": 1}) == "None"
    assert sbx("{{ u | attr('nope') }}").render(u=User()) == "None"


def test_s4_allowed_attributes_returned_by_all_filters():
    us = [User("a", 1, "ann"), User("b", 2, "bob")]
    assert sbx("{{ us | map('name') | join(',') }}").render(us=us) == "ann,bob"
    assert sbx("{{ us | liquid_map('name') | join(',') }}").render(us=us) == "ann,bob"
    assert sbx("{{ show(us | where('name', 'bob')) }}").render(us=us, show=show) == "b"


# ---------------- S5 ----------------

def test_s5_attr_reads_private_without_sandbox():
    assert plain("{{ u | attr('_token') }}").render(u=User()) == "42"
    assert plain("{{ u | attr('_token') }}").render(u=ClassUser()) == "42"


def test_s5_attr_dunder_without_sandbox():
    assert plain("{{ (s | attr('__class__')) is none }}").render(s="") == "False"
    assert plain("{{ (s | attr('__class__')).__name__ }}").render(s="") == "str"


def test_s5_map_and_liquid_map_private_without_sandbox():
    us = [User(token=42), User(token=7)]
    assert plain("{{ us | map('_token') | join(',') }}").render(us=us) == "42,7"
    assert plain("{{ us | liquid_map('_token') | join(',') }}").render(us=us) == "42,7"


def test_s5_where_private_without_sandbox():
    out = plain("{{ show(us | where('_token', 7)) }}").render(
        us=[User("a", 42), User("b", 7)], show=show
    )
    assert out == "b"


def test_s5_plain_env_passed_reads_private():
    out = with_env("{{ u | attr('_token') }}", jinja2.Environment()).render(u=User())
    assert out == "42"


def test_s5_no_state_left_behind_by_sandbox():
    s1 = sbx("{{ u | attr('_token') }}")
    assert s1.render(u=User()) == "None"
    p = plain("{{ u | attr('_token') }}")
    assert p.render(u=User()) == "42"
    s2 = sbx("{{ u | attr('_token') }}")
    assert s2.render(u=User()) == "None"
    assert p.render(u=User(token=3)) == "3"
