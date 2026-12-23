# Contract: cloakbrowser

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. Every directory directly in the cache directory whose name starts with `chromium-` is removed with all its contents, whatever follows the prefix and whether or not the build is complete.
- S2. Everything else in the cache directory, files and directories, hidden or not, at any depth outside a build, stays unchanged, including the license key and GeoIP database.
- S3. A regular file whose name starts with `chromium-` is not a build: it stays unchanged and does not prevent the builds from being removed.
- S4. The cache directory itself stays, even when nothing is left in it.
- S5. With no builds present, or with no cache directory, the call raises nothing, changes nothing and creates no directory.

Left open (no label may depend on these):
- O1. What happens to a symbolic link in the cache directory whose name starts with `chromium-`.
- O2. Whether the remaining builds are still removed when one build cannot be deleted, and what is logged in that case.
- O3. Whether directory names that differ only in letter case, such as `Chromium-145`, count as builds.
- O4. What the function logs or the command line prints when there was nothing to clear.
