# AllOptionGroup ignores options supplied through environment variables

I use `AllOptionGroup` for options that only make sense together. It works when everything is typed on the command line, but values coming from the environment are not taken into account.

```python
import click
from click_option_group import AllOptionGroup, optgroup

@click.command()
@optgroup.group("Auth", cls=AllOptionGroup)
@optgroup.option("--user", envvar="APP_USER")
@optgroup.option("--password", envvar="APP_PASSWORD")
def cli(user, password):
    click.echo(f"{user},{password}")
```

- `APP_PASSWORD=secret cli --user me` fails with a usage error, although both options have been supplied.
- `APP_USER=me cli` runs with `me,None`, although only half of the group has been supplied.

**Expected behaviour**

An option of the group counts as given if it is on the command line, or if click itself would take its value from the environment. That means click's own rules for reading option values from the environment decide, for every way click offers to connect an option to a variable (including automatic prefixes, also in subcommands) and for every kind of option value. For instance, click treats a variable holding an empty string as not set, whereas a variable that switches a boolean flag off, or holds `0` for a number, does supply a value.

The group is then all-or-none over the given options, however they are split between the two sources and whatever order they are declared in. If all or none of them are given, the command runs with the values click would normally produce. If only some are given, the command is rejected with the usual usage error (exit code 2) and its body does not run.

Everything else about `AllOptionGroup` should stay as it is: the command line still wins over the environment, a value that comes only from an option's `default` does not count as given, and each group in a command is judged on its own options only.
