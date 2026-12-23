# Test vectors

`src/vectors.rt` was written by these scripts, run in an empty directory on the dev machine
(OpenSSL 3, Python `cryptography` 43):

```sh
python3 gen.py                         # keys and certificates, *.der
python3 gen_tests.py ../src/vectors.rt # DER, fields from OpenSSL's dump, verified signatures
python3 gen_bad.py ../src/vectors.rt   # malformed variants of the leaf (appends)
```

Keys are random, so a rerun gives different bytes; the checked-in `vectors.rt` is the data the
tests use.
