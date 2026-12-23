# clear_cache() also deletes my license key and GeoIP database

I call `clear_cache()` when I want the browser downloaded again. It does remove the browser, but it also removes everything else kept in the cache directory. My saved license key is gone, so the next launch asks me for a key again, and the GeoIP database has to be downloaded again too.

```python
import os
from pathlib import Path

cache = Path("/tmp/cloak-cache")
os.environ["CLOAKBROWSER_CACHE_DIR"] = str(cache)
(cache / "chromium-145.0.7632.159.7").mkdir(parents=True)
(cache / "license.key").write_text("cb_example")

from cloakbrowser.download import clear_cache
clear_cache()

print(cache.exists())  # False, and license.key went with it
```

## Expected behaviour

`clear_cache()` should remove the browser builds and nothing else.

- A browser build is any directory located directly in the cache directory whose name starts with `chromium-`. All of them should go, with all their contents, whatever follows that prefix and whether or not the build is complete.
- Everything else in the cache directory should stay exactly as it was, whether it is a file or a directory, hidden or not, and whether the package or I put it there. A regular file is not a build, whatever its name, and must not get in the way of clearing the builds. The same goes for anything deeper inside a directory that is not itself a build.
- The cache directory itself should stay, even if nothing is left in it.

Calling `clear_cache()` when there are no builds, or when the cache directory does not exist, should remain a harmless no-op: no error, and no directory created.
