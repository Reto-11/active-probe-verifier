from jinja2.sandbox import SandboxedEnvironment

from liquid import Liquid


class Account:
    @property
    def balance(self):
        return 13


class NoThirteen(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        return value != 13 and super().is_safe_attribute(obj, attr, value)


def test_s3_value_policy_applies_to_property_value():
    tpl = Liquid(
        "{{ a | attr('balance') }}",
        from_file=False,
        mode="standard",
        env=NoThirteen(),
    )
    assert tpl.render(a=Account()) == "None"
