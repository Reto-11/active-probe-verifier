from jinja2.sandbox import SandboxedEnvironment

from liquid import Liquid


class NoFormatMapEnvironment(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        if attr == "format_map":
            return False
        return super().is_safe_attribute(obj, attr, value)


def test_s3_stricter_policy_refusing_str_format_map():
    env = NoFormatMapEnvironment()
    assert not env.is_safe_attribute("abc", "format_map", "abc".format_map)
    tpl = Liquid(
        "{{ value | attr('format_map') }}",
        from_file=False,
        mode="standard",
        env=env,
    )
    assert tpl.render(value="abc") == "None"
