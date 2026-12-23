import click
from click.testing import CliRunner

from click_option_group import AllOptionGroup, optgroup


@click.command()
@optgroup.group('Auth', cls=AllOptionGroup)
@optgroup.option('--user', envvar='COGT_S3_USER')
@optgroup.option('--password', envvar=['COGT_S3_A_PW', 'COGT_S3_B_PW', 'COGT_S3_C_PW'])
def cli(user, password):
    click.echo(f'{user},{password}')


def test_s3_envvar_list_later_entry_counts_as_given():
    env = {
        'COGT_S3_USER': None,
        'COGT_S3_A_PW': None,
        'COGT_S3_B_PW': None,
        'COGT_S3_C_PW': 'secret',
    }
    result = CliRunner().invoke(cli, ['--user', 'me'], env=env)
    assert result.exit_code == 0, result.output
    assert 'me,secret' in result.output
