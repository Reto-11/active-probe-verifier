# Contract: vicinity

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A float16 array (1-D vector or 2-D matrix of rows, any number of rows or dimensions) whose vectors are unit length up to float16 rounding is returned as the same object, whether it was normalized in float16 or in higher precision and cast down.
- S2. All-zero vectors are ignored in the decision: float16 input made of unit rows and zero rows, or only of zeros, is returned as the same object.
- S3. If any non-zero float16 vector has a length off by 1% or more, a new float16 array is returned in which non-zero vectors have unit length and zero rows stay zero, and the input is not modified.
- S4. float32 and float64 behaviour is unchanged: normalized input is returned as the same object, and vectors whose length is off by 0.0001 or more are normalized into a new array of the same dtype.
- S5. Integer behaviour is unchanged: input whose rows have length 1 is returned as the same object, and other non-zero vectors are normalized into a new floating-point array.

Left open (no label may depend on these):
- O1. What happens to float16 vectors whose length is off by more than rounding but by less than 1%.
- O2. Behaviour for arrays that are not C-ordered, such as Fortran-ordered or strided views.
- O3. float16 vectors so large or so small that their squared length overflows or underflows in float16.
- O4. Arrays with more than two dimensions, empty arrays, and other dtypes such as longdouble or complex.
- O5. The result dtype and values for integer matrices that mix zero rows with non-unit rows.
