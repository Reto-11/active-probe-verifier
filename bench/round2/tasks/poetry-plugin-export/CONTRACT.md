# Contract: poetry-plugin-export

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. For a package from an index, `wheels` contains every locked wheel exactly once, wherever the sdist sits in the locked file list and however many wheels there are.
- S2. The package's source distribution (`.tar.gz` or `.zip`) is exported as `sdist` wherever it sits in the list, and never appears in `wheels`.
- S3. The wheels keep the relative order they have in `poetry.lock`.
- S4. Every sdist and wheel entry carries its own file's name, URL and hash, plus size and upload time where the index provides them.
- S5. Packages whose wheels are already contiguous export the same data as before, with no `sdist` key for wheel-only packages and no `wheels` key for sdist-only packages.
- S6. The rule holds for each package in the lock file and for PyPI and other configured sources alike, while direct URL packages keep a single `archive` entry and the `requirements.txt` export keeps listing all file hashes.

Left open (no label may depend on these):
- O1. Which file is exported as `sdist` when a package has more than one non-wheel file locked.
- O2. How files that are neither wheels nor `.tar.gz`/`.zip` source distributions, such as eggs, are treated.
- O3. What happens when a locked file is no longer offered by the index.
- O4. The textual layout of the exported file, such as whitespace and the order of keys within a package.
