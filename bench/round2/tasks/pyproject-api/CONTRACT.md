# Contract: pyproject-api

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A backend path whose full path contains os.pathsep, at any position and any number of times, in the entry or in the project's own location, is used as one literal directory; this holds for every hook, repeated calls, absolute and relative project folders, and paths given directly to the constructor.
- S2. With several backend paths all are importable and searched in the listed order, ahead of the caller's PYTHONPATH and of installed packages, whichever of them contain a separator.
- S3. Nothing else becomes importable because of a backend path: the parts of a name around a separator are not searched, and the project folder is importable only if it is listed.
- S4. The caller's PYTHONPATH is still a separated list whose entries stay importable in order, with or without a backend-path, and calling the frontend leaves the caller's os.environ and sys.path unchanged.
- S5. Projects with ordinary directory names or with no backend-path keep working as before.

Left open (no label may depend on these):
- O1. Whether Python processes started by the backend itself can also import from the backend paths.
- O2. What value of PYTHONPATH, or which additional environment variables, the backend sees in its own environment.
- O3. How backend paths that do not exist or are listed twice are treated.
- O4. The exception details and output when the backend module is really missing.
