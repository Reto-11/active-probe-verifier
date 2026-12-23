# Contract: pydantic-settings

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. s1: For a command with a selected subcommand, serializing and re-parsing returns every unknown arg to the command that captured it, whichever of the two has unknown args and whatever the field declaration order.
- S2. s2: The same holds at any depth of nested subcommands, including when some levels have no unknown args.
- S3. s3: Each command is laid out as its own known args (options and positionals), then its own unknown args, then the subcommand token followed by the subcommand's args under the same rule.
- S4. s4: The rule and the round trip hold for every list_style, dict_style and positionals_first value; positionals_first only changes the order of positionals and options among a command's known args.
- S5. s5: Unknown args are replayed verbatim: same strings, same order, repeats kept.
- S6. s6: Output is unchanged when no subcommand is selected (known args, then unknown args) or when no unknown args were captured.

Left open (no label may depend on these):
- O1. How an end-of-options marker ('--') among the unknown args is captured or replayed.
- O2. What happens to unknown args given to a subcommand that has no CliUnknownArgs field.
- O3. What to do with hand-assigned unknown args that no command line could have produced, such as a bare word on a command that also has a subcommand.
- O4. How unknown args are shared out when one command has several CliUnknownArgs fields, for example through a nested model.
