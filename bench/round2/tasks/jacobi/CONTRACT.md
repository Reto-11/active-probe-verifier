# Contract: jacobi

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. An output, whether a single number or any element of an array of any shape, is not given up because its error estimate failed to improve before an estimate of degree maxgrad was made, independently of the other outputs.
- S2. The degree that must be reached is the maxgrad passed by the caller, and an estimate of exactly that degree must have been made.
- S3. The rule holds for scalar and array x, mask, diagonal, custom step, central, forward and backward derivatives (explicit or auto-detected), and outputs of any magnitude.
- S4. The returned derivative and error are the pair with the smallest error estimate found for that output, also when maxiter runs out early.
- S5. With rtol > 0 an output is finished as soon as its error estimate meets the tolerance while the others carry on, and maxiter remains a hard limit.
- S6. Once degree maxgrad has been reached, iteration ends when the error estimate no longer improves, and functions that already gave accurate results still do.

Left open (no label may depend on these):
- O1. The exact threshold at which an error estimate counts as being at machine precision, and whether such outputs are really finished early.
- O2. What happens when two early estimates agree exactly by accident, so that the error estimate is zero although the derivative is wrong.
- O3. The exact contents of the diagnostic dict, such as the iteration and call counts.
- O4. How outputs that are NaN or infinite are treated next to finite ones.
