import click
from click.testing import CliRunner

from click_option_group import AllOptionGroup, optgroup


def test_s3_tuple_of_envvars_completes_group():
    @click.command()
    @optgroup.group('G', cls=AllOptionGroup)
    @optgroup.option('--foo')
    @optgroup.option('--bar', envvar=('COGW_ONE', 'COGW_TWO'))
    def cli(foo, bar):
        click.echo(f'RAN {foo!r},{bar!r}')

    result = CliRunner().invoke(cli, ['--foo', 'c'], env={'COGW_TWO': 'e'})
    assert result.exit_code == 0, result.output
    assert "RAN 'c','e'" in result.output
