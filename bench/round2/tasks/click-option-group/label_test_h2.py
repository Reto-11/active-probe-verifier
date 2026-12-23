import click
from click.testing import CliRunner

from click_option_group import AllOptionGroup, optgroup


def test_s6_unnamed_groups_judged_independently():
    @click.command()
    @optgroup.group(cls=AllOptionGroup)
    @optgroup.option('--user', envvar='COGW_USER')
    @optgroup.option('--password', envvar='COGW_PASSWORD')
    @optgroup.group(cls=AllOptionGroup)
    @optgroup.option('--host')
    @optgroup.option('--port')
    def cli(user, password, host, port):
        click.echo(f'RAN {user!r},{password!r},{host!r},{port!r}')

    result = CliRunner().invoke(cli, ['--user', 'u'], env={'COGW_PASSWORD': 'p'})
    assert result.exit_code == 0, result.output
    assert "RAN 'u','p',None,None" in result.output
