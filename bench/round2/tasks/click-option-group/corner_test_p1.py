import click
from click.testing import CliRunner

from click_option_group import AllOptionGroup, optgroup


def test_s6_callable_default_using_earlier_option():
    def password_default():
        return click.get_current_context().params['user'] + '-pw'

    @click.command()
    @optgroup.group('Auth', cls=AllOptionGroup)
    @optgroup.option('--user', default='me')
    @optgroup.option('--password', default=password_default)
    def cli(user, password):
        click.echo(f'{user},{password}')

    runner = CliRunner()

    given = runner.invoke(cli, ['--user', 'a', '--password', 'b'])
    assert given.exit_code == 0
    assert 'a,b' in given.output

    # None of the options is given: click's normal defaults must be used.
    result = runner.invoke(cli, [])
    assert result.exit_code == 0, repr(result.exception)
    assert 'me,me-pw' in result.output
