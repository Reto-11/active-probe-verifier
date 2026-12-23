import click
from click.testing import CliRunner

from click_option_group import AllOptionGroup, optgroup


def test_s1_whitespace_string_from_env_completes_group():
    @click.command()
    @optgroup.group('G', cls=AllOptionGroup)
    @optgroup.option('--foo', envvar='COGW_FOO')
    @optgroup.option('--bar', envvar='COGW_BAR')
    def cli(foo, bar):
        click.echo(f'RAN {foo!r},{bar!r}')

    result = CliRunner().invoke(cli, ['--foo', 'c'], env={'COGW_BAR': ' '})
    assert result.exit_code == 0, result.output
    assert "RAN 'c',' '" in result.output
