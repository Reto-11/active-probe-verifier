# Contract: tentaclio

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. s1: Connecting logs in with the key in the file for unprotected RSA and ECDSA (P-256, P-384, P-521) keys in traditional PEM or OpenSSH format, and for Ed25519 keys in OpenSSH format.
- S2. s2: The same key types and formats work when protected with a password, given as a str argument or url query parameter and taken as UTF-8, including non-ASCII characters.
- S3. s3: Supplying a password for a key that is not protected is harmless for every supported key type and format.
- S4. s4: A readable file that holds no valid key, or a key of an unsupported type such as X25519, makes connecting raise FTPError.
- S5. s5: A protected key with a missing or wrong password makes connecting raise FTPError.
- S6. s6: Unchanged: a key path that does not exist raises FileNotFoundError, username and password login works without a key, and giving neither a key nor a password raises FTPError.

Left open (no label may depend on these):
- O1. Whether DSA keys are accepted or rejected.
- O2. Whether PKCS#8 files (BEGIN PRIVATE KEY or BEGIN ENCRYPTED PRIVATE KEY) holding RSA, ECDSA or Ed25519 keys are accepted.
- O3. The wording of the error messages, and whether the different failures can be told apart.
- O4. Whether ~ in the key path is expanded, and whether an OpenSSH certificate next to the key is used.
- O5. Which exception is raised when the key loads correctly but the server rejects it.
