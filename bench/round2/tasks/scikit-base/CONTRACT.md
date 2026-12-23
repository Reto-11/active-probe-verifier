# Contract: scikit-base

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. s1: Two object-dtype arrays of the same shape are equal exactly when all elements at the same indices are equal, for any position of the difference, number of dimensions, size and memory layout.
- S2. s2: Elements at every position are compared as deep_equals compares them on their own: different types are unequal, NaN equals NaN, nested lists, dicts and arrays are compared by contents, and user-supplied plugins apply.
- S3. s3: The result is also correct when the object array is inside a list, tuple, dict or another object array.
- S4. s4: With return_msg=True, unequal object arrays of the same shape give False and a message starting with [i], where i is the row-major position of the first differing element; equal arrays give (True, "").
- S5. s5: Existing array behaviour is unchanged: different ndim, shape or dtype is unequal, empty object arrays of the same shape are equal, zero-dimensional object arrays compare by their element, and numeric and string arrays compare as before, with NaN equal to NaN in float arrays.

Left open (no label may depend on these):
- O1. The text of the message after the leading [i], including how positions inside nested elements are written.
- O2. The message wording for differences in number of dimensions, shape or dtype.
- O3. How arrays that contain themselves, directly or through a nested container, are handled.
- O4. How structured arrays with object fields, masked arrays and other ndarray subclasses are compared.
- O5. Whether elements after the first differing one are still compared.
