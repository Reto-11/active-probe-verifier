from jinja2.sandbox import SandboxedEnvironment

from liquid import Liquid


class NoFormatEnvironment(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        if attr == "format":
            return False
        return super().is_safe_attribute(obj, attr, value)


def test_s3_stricter_policy_refusing_str_format():
    env = NoFormatEnvironment()
    # The environment's own policy refuses this attribute.
    assert not env.is_safe_attribute("abc", "format", "abc".format)

    tpl = Liquid(
        "{{ value | attr('format') }}",
        from_file=False,
        mode="standard",
        env=env,
    )
    assert tpl.render(value="abc") == "None"
