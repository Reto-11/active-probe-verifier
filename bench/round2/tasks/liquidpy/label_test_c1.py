from jinja2.sandbox import SandboxedEnvironment

from liquid import Liquid


class User:
    def __init__(self, name):
        self.name = name


class RefuseSecretValues(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        if value == 'secret':
            return False
        return super().is_safe_attribute(obj, attr, value)


def test_s3_value_dependent_policy_applies_to_every_mapped_item():
    users = [User('ann') for _ in range(16)] + [User('secret')]
    tpl = Liquid(
        "{{ users | liquid_map('name') }}",
        from_file=False,
        mode='standard',
        env=RefuseSecretValues(),
    )
    assert tpl.render(users=users) == str(['ann'] * 16 + [None])
