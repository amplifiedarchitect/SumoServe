# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Ed25519 signature checks: with OpenSSL (libcrypto), and on the Mac with the cryptography package, which holds an OpenSSL of its own."""
import base64
import ctypes
import ctypes.util
import os
import sys
from pathlib import Path

# SumoServe's update key and its spare (public halves, base64)
PUBLIC_KEYS = ("rbr8RcwgZHRi03HZ+IACsn4H2fUdUFiNR7dPEMcRMvI=", "Rnwb9tpJ4pQevG7UfB0hPGdbTsI7Ey5gFdYnszxELfU=")
_ED25519 = 1087                     # OpenSSL's NID_ED25519
_lib = None


def _crypto():
    global _lib
    if _lib is None:
        if os.name == "nt":
            import _ssl             # its folder holds the libcrypto it was built with
            name = str(Path(_ssl.__file__).with_name("libcrypto-3.dll"))
        else:
            name = ctypes.util.find_library("crypto")
        lib = ctypes.CDLL(name)
        lib.EVP_PKEY_new_raw_public_key.restype = ctypes.c_void_p
        lib.EVP_PKEY_new_raw_public_key.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
        lib.EVP_PKEY_free.argtypes = [ctypes.c_void_p]
        lib.EVP_MD_CTX_new.restype = ctypes.c_void_p
        lib.EVP_MD_CTX_free.argtypes = [ctypes.c_void_p]
        lib.EVP_DigestVerifyInit.argtypes = [ctypes.c_void_p] * 5
        lib.EVP_DigestVerify.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]
        _lib = lib
    return _lib


def _verify_mac(key: bytes, data: bytes, sig: bytes) -> bool:
    """macOS ends a program that loads the system's libcrypto."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        Ed25519PublicKey.from_public_bytes(key).verify(sig, data)
        return True
    except InvalidSignature:
        return False


def _verify_one(key: bytes, data: bytes, sig: bytes) -> bool:
    if sys.platform == "darwin":
        return _verify_mac(key, data, sig)
    lib = _crypto()
    pkey = lib.EVP_PKEY_new_raw_public_key(_ED25519, None, key, len(key))
    if not pkey:
        return False
    ctx = lib.EVP_MD_CTX_new()
    try:
        return bool(ctx) and lib.EVP_DigestVerifyInit(ctx, None, None, None, pkey) == 1 \
            and lib.EVP_DigestVerify(ctx, sig, len(sig), data, len(data)) == 1
    finally:
        lib.EVP_MD_CTX_free(ctx)
        lib.EVP_PKEY_free(pkey)


def verify(data: bytes, signature: str | bytes) -> bool:
    """True when one of PUBLIC_KEYS made this base64 signature over exactly these bytes."""
    try:
        sig = base64.b64decode(signature.strip(), validate=True)
    except (ValueError, AttributeError):
        return False
    if len(sig) != 64:
        return False
    return any(_verify_one(base64.b64decode(k), data, sig) for k in PUBLIC_KEYS)
