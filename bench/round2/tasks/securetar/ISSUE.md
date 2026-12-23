# atomic_contents_add aborts when something is deleted while the backup is running

I use `atomic_contents_add` to back up a live directory. Other processes keep creating and deleting temporary files and folders in it. If one of them is deleted at the wrong moment, the whole backup fails with `AddFileError`, although there is nothing left to back up for that item.

Example, using the filter callback to get the timing right every time:

```python
import tarfile
from pathlib import Path
from securetar import atomic_contents_add

src = Path("data")
src.mkdir()
(src / "keep.txt").write_text("keep")
(src / "temp.txt").write_text("temp")

def file_filter(path):
    if path.name == "temp.txt":
        (src / "temp.txt").unlink()  # another process deletes it now
    return False

with tarfile.open("backup.tar", "w") as tar:
    atomic_contents_add(tar, src, file_filter, arcname=".")
# securetar.AddFileError: Error adding data/temp.txt to tarfile ...
```

## Expected behaviour

Anything below the origin directory, at any depth, may disappear at any moment during the call. That goes for files, symlinks and directories (empty or with contents), and it includes the time while the item itself is being added or a directory is being processed. A disappeared item is skipped without an error, and it must not cost me anything else: everything that is still there when its turn comes is archived completely, and files already archived from a directory that then disappears stay in the archive. The result must be a readable tar file.

The rest should stay as it is:

- Failures other than something having disappeared, such as permission denied, I/O errors or tar errors, still raise `AddFileError`, with `path` being the item that failed, however deep it is and whether it is a file or a directory.
- If the origin directory I pass in does not exist when I make the call, that is still an `AddFileError` for that path, not an empty backup.
- When nothing disappears, the archive is the same as today. This includes empty directories, excluded items, and symlinks, which are stored as links even if their target does not exist.
