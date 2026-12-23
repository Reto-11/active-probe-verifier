import click
from click.testing import CliRunner

from click_option_group import AllOptionGroup, optgroup


def test_s5_plain_flag_switched_off_from_env_completes_group():
    @click.command()
    @optgroup.group('G', cls=AllOptionGroup)
    @optgroup.option('--name')
    @optgroup.option('--verbose', is_flag=True, envvar='COGW_VERBOSE')
    def cli(name, verbose):
        click.echo(f'RAN {name!r},{verbose!r}')

    result = CliRunner().invoke(cli, ['--name', 'n'], env={'COGW_VERBOSE': 'false'})
    assert result.exit_code == 0, result.output
    assert "RAN 'n',False" in result.output
