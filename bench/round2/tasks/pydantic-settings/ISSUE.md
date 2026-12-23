# Unknown CLI args move to a different command after `CliApp.serialize`

On 2.16.2, serializing a settings object that has a subcommand and captured unknown args (`CliUnknownArgs`) gives a command line that parses back into a different object.

```python
from pydantic_settings import BaseSettings, CliApp, CliSubCommand, CliUnknownArgs

class SubCmd(BaseSettings, cli_ignore_unknown_args=True):
    v0: int = 0
    unknown_args: CliUnknownArgs

class Root(BaseSettings, cli_ignore_unknown_args=True):
    unknown_args: CliUnknownArgs
    sub_cmd: CliSubCommand[SubCmd]

root = CliApp.run(Root, cli_args=['--unk-root', 'sub_cmd', '--unk-sub'])
# root.unknown_args == ['--unk-root'], root.sub_cmd.unknown_args == ['--unk-sub']

CliApp.serialize(root)
# ['sub_cmd', '--unk-root', '--unk-sub']
```

Running `Root` on that output puts both args on `sub_cmd.unknown_args` and leaves `root.unknown_args` empty.

## Expected

Parsing the serialized args should give back the same values, with every unknown arg on the command that originally captured it. This applies at any depth of nested subcommands, whichever of the levels have unknown args, and whatever order the fields are declared in.

The layout should be the same for every command in the chain: first its own known args (options and positionals), then its own unknown args, then the subcommand token, followed by everything belonging to that subcommand laid out by the same rule. The example should therefore serialize to `['--unk-root', 'sub_cmd', '--unk-sub']`.

Unknown args should be replayed exactly as captured: same strings, same order, repeats kept.

This should hold for all the `list_style`, `dict_style` and `positionals_first` options. `positionals_first` should keep deciding only whether positionals or options come first among a command's known args.

Output that is already right should not change: when no subcommand is selected, unknown args still come after all the known args, and when nothing unknown was captured the result is the same as today.
