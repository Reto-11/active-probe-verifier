# Contract: pytest-env

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. Under merge_nested, a skip_if_set entry whose variable is already set (by the shell, by env_files of any merged table, or by --envfile, including to an empty string) keeps that value, and its template's references cause no cycle error.
- S2. This holds whichever merged tables the entries are in and however many entries are involved, and every template that is expanded sees the final values of the variables it names.
- S3. A skip_if_set template whose variable is not set still has its references counted: it is applied after the variables it names, and a real cycle among templates that would be expanded is a usage error even when other entries are skipped.
- S4. An entry without skip_if_set has its references counted even if its variable is already set, for both ordering and cycles, while a template naming its own variable is not a cycle.
- S5. --pytest-env-verbose still lists the skipped entry as SKIP with the value it kept.
- S6. Without merge_nested, entries are applied in the order they are written.

Left open (no label may depend on these):
- O1. The relative order in which --pytest-env-verbose lists entries that do not depend on each other.
- O2. Whether a malformed template in a skipped entry should be reported.
- O3. Whether a name listed in an env file without any value counts as set.
- O4. The exact wording of the cycle error and which variable it starts from.
- O5. Which error is reported first when a real cycle and an env file problem occur together.
