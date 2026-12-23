# SFTPClient cannot log in with many ordinary private keys

`SFTPClient` accepts a private key through `private_key_path` and `private_key_password`, given either as arguments or as query parameters of the same names in the url. Whether a key works depends on how the file was written, and a bad key gives errors that callers cannot reasonably catch.

```python
# ssh-keygen -t rsa -f id_rsa      (or -t ecdsa)
from tentaclio.clients.ftp_client import SFTPClient

with SFTPClient("sftp://me@myhost/data.csv", private_key_path="id_rsa") as client:
    ...
```

This fails while connecting, although `sftp -i id_rsa me@myhost` works. A passphrase-protected Ed25519 key fails too, even with the correct password. Other files give a bare `KeyError` or some other low-level exception.

## Expected behaviour

The client should log in with the key held in the file, whichever of these it is:

- RSA or ECDSA (P-256, P-384, P-521), in either the traditional PEM format (`BEGIN RSA PRIVATE KEY`, `BEGIN EC PRIVATE KEY`) or the OpenSSH format (`BEGIN OPENSSH PRIVATE KEY`);
- Ed25519 in the OpenSSH format.

Each of them should work both unprotected and protected with a password. The password is an ordinary `str`, is taken as UTF-8, and may contain non-ASCII characters.

Supplying a password for a key that is not protected is harmless today for the keys that do load. That should stay so, and it should hold for all the keys above.

If the file can be read but no usable key can be obtained from it, connecting should raise `tentaclio.clients.exceptions.FTPError`, never an exception from an underlying library or a builtin such as `KeyError` or `TypeError`. This applies whether the contents are not a valid key, the key is of a type SFTP login does not support (X25519, for example), or the password is wrong or missing.

The rest should stay as it is: a key path that does not exist raises `FileNotFoundError`, logging in with a username and password works when no key is given, and giving neither a key nor a password raises `FTPError`.
