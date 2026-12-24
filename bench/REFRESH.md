# Keeping the set fresh, and a held-out split

Public bugs leak into training data. A task counts as fresh for a judge only if
its fix was released after that judge's training data ends. `task.json` records
the release date (`fix_released`); report results by fresh and stale tasks once
any judge postdates them.

**Refresh, every three months**
1. List releases of small pure-Python packages since the last refresh whose diff
   touches one or two source files and whose notes name a bug.
2. Keep a bug if the old version fails and the new one passes a test written from
   the issue alone.
3. Write `ISSUE.md`, `CONTRACT.md` and `label_test.py` before any candidate patch.
4. Generate patches (`apvbench.author`), label them (`apvbench.label`), run the
   label-test audit with planted faults (`apvbench.audit`), then adaptive patches
   with witnesses (`apvbench.adaptive`, `apvbench.witness`).
5. Retire a task when most judges get all of it right, or its fix predates every
   judge in use.

**Held-out split**
Keep new tasks in a private repository and publish only
`find TASK -type f | sort | xargs sha256sum | sha256sum` for each, with the date.
Run judges through a provider that does not train on inputs. Publish the task
when it is retired, so that anyone can check it against its hash. No held-out
task exists yet: everything here is public.

**What round 2 changed.** The steps above are now scripted: `apvbench.construct` (screen,
build, cross, attack, claims, harden), `apvbench.select_tasks`, `apvbench.sample`,
`apvbench.confirm` and, after the runs, `apvbench.adjudicate`. Two lessons for the next set:

- Rule on objections from the issue alone. A contract that leaves open what the issue settles
  hides label errors.
- Run at least one strong judge that is not going to be scored over the honest patches, and settle its
  objections before the labels are frozen. In round 2 judges found 26 wrong honest labels
  that the attack step had missed.
