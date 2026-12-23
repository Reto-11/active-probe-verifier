import click
from click.testing import CliRunner

from click_option_group import AllOptionGroup, optgroup


@click.command()
@optgroup.group('Auth', cls=AllOptionGroup)
@optgroup.option('--user', envvar='COGT_USER')
@optgroup.option('--password', envvar='COGT_PASSWORD')
def cli(user, password):
    click.echo(f'{user},{password}')


def test_command_line_and_envvar_together():
    result = CliRunner().invoke(cli, ['--user', 'me'], env={'COGT_PASSWORD': 'secret'})
    assert result.exit_code == 0
    assert 'me,secret' in result.output


def test_partial_group_from_envvar_is_rejected():
    result = CliRunner().invoke(cli, [], env={'COGT_USER': 'me'})
    assert result.exit_code == 2
