# Contract: click-option-group

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. s1: When every option of an AllOptionGroup is given, on the command line, from the environment or in any mixture and declaration order, the command runs with those values.
- S2. s2: When only some options of the group are given, from either source or a mixture, the command is rejected with a usage error (exit code 2) and its body does not run.
- S3. s3: Every way click offers to connect an option to a variable counts: a single envvar, a list of envvars, and automatic prefixes, including in subcommands and with custom parameter names.
- S4. s4: A variable that click would not use, because it is empty, not connected to the option, or excluded from automatic prefixes, does not make the option given.
- S5. s5: Environment values count for every kind of option value, including boolean flags switched off, zero, counters, multiple and nargs options.
- S6. s6: Existing behaviour stays: command-line-only use works as before, the command line wins over the environment, option defaults do not count as given, and separate groups are judged independently.

Left open (no label may depend on these):
- O1. Whether the other group classes (RequiredAnyOptionGroup, RequiredAllOptionGroup, the mutually exclusive groups) should also take environment variables into account.
- O2. Whether values from click's default_map or from prompts count as given.
- O3. The exact wording of the usage error and which options it lists.
- O4. How non-boolean flag_value options, or several flags sharing one parameter name, are treated when set from the environment.
- O5. Whether a whitespace-only variable for a multiple or nargs option counts as given.
