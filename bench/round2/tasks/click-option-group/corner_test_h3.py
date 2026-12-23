import click
from click.testing import CliRunner

from click_option_group import AllOptionGroup, optgroup


def test_s3_explicit_envvar_counts_when_autoenv_disabled():
    @click.command()
    @optgroup.group('G', cls=AllOptionGroup)
    @optgroup.option('--foo')
    @optgroup.option('--bar', envvar='COGW_BAR', allow_from_autoenv=False)
    def cli(foo, bar):
        click.echo(f'RAN {foo!r},{bar!r}')

    result = CliRunner().invoke(cli, ['--foo', 'c'], env={'COGW_BAR': 'e'})
    assert result.exit_code == 0, result.output
    assert "RAN 'c','e'" in result.output
