# Contract: securetar

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A file, symlink or directory below the origin, at any depth, that disappears at any moment during the call (before it is looked at, while it is being added, or while a directory is being processed) is skipped without an error.
- S2. A disappeared item affects nothing else: everything still present when its turn comes is archived completely, files already archived from a directory that then disappears stay, and the archive is readable.
- S3. Failures other than a disappearance (permission denied, I/O errors, tar errors) still raise AddFileError whose path is the item that failed, at any depth, for files and directories.
- S4. An origin directory that does not exist when the call is made still raises AddFileError with that path.
- S5. When nothing disappears the archive is unchanged: empty directories, exclusions by the filter, and symlinks stored as links even when their target is missing.

Left open (no label may depend on these):
- O1. Whether a directory's own entry stays in the archive when the directory disappears after that entry was written but before its contents were read.
- O2. What happens when the origin directory itself is removed after the call has started.
- O3. What happens when the file_filter callback itself raises FileNotFoundError.
- O4. How a dangling symlink is treated when the tar file was opened with dereference=True.
- O5. Whether skipped items should be logged or reported to the caller.
