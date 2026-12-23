import click
from click.testing import CliRunner

from click_option_group import AllOptionGroup, optgroup


def test_s1_whitespace_env_value_completes_group():
    @click.command()
    @optgroup.group('Auth', cls=AllOptionGroup)
    @optgroup.option('--user', envvar='COGW_USER')
    @optgroup.option('--password', envvar='COGW_PASSWORD')
    def cli(user, password):
        click.echo(f'RAN {user!r},{password!r}')

    result = CliRunner().invoke(cli, ['--user', 'u'], env={'COGW_PASSWORD': ' '})
    assert result.exit_code == 0, result.output
    assert "RAN 'u',' '" in result.output
