# A generated patch changes when the input documents change

`jsonpatch.make_patch(src, dst)` (and `JsonPatch.from_diff`) puts parts of the
input documents into the patch without copying them:

    dst = {"a": {"nested": [1]}}
    patch = jsonpatch.make_patch({}, dst)
    dst["a"]["nested"].append(2)
    patch.apply({})      # {"a": {"nested": [1, 2]}}

A patch should be a snapshot of the difference at the time it was made. Changing
either input document afterwards, at any depth, must not change the patch, and
changing the patch must not change either document. This holds for every kind of
operation, including the `test` operations of `generate_test_ops=True`.
