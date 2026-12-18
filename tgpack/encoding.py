"""
String encoding/decoding utilities for converting binary data to Telegram-safe
callback data.

Telegram ``callback_data`` is limited to 64 **bytes** of UTF-8. Supported
encodings (:data:`SUPPORTED_ENCODINGS`):

- ``"base64"`` (default): URL-safe Base64 without padding (~75% efficiency, 48 raw bytes).
- ``"base85"``: RFC 1924 Base85 (~80% efficiency, 51 raw bytes).
- ``"hex"``: Lowercase hexadecimal (50% efficiency, 32 raw bytes).

Use :func:`set_default_encoding` / :func:`get_default_encoding` to configure the
global default encoding, and :func:`binary_capacity` to query the raw-byte
budget for an encoding.
"""

from __future__ import annotations

import base64
import warnings
from typing import Any

CALLBACK_DATA_MAX_BYTES: int = 64
"""Telegram's maximum size of ``callback_data`` in bytes."""

SUPPORTED_ENCODINGS: tuple[str, ...] = ("base64", "base85", "hex")
"""Names of the supported encodings."""

ENCODING_CAPACITIES: dict[str, int] = {
    "base64": 48,
    "base85": 51,
    "hex": 32
}
"""Maximum raw byte count per encoding that fits in :data:`CALLBACK_DATA_MAX_BYTES`."""

_B64_PAD: tuple[str, ...] = ("", "===", "==", "=")

_default_encoding: str = "base64"


def __getattr__(name: str) -> Any:
    if name == "BINARY_CAPACITY":
        warnings.warn(
            "BINARY_CAPACITY is deprecated and will be removed in a future release "
            "use binary_capacity() instead.",
            DeprecationWarning,
            stacklevel=2
        )
        return 48
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def get_default_encoding() -> str:
    """
    Return the current global default encoding.

    Returns
    -------
    str
        One of :data:`SUPPORTED_ENCODINGS`.
    """
    return _default_encoding


def set_default_encoding(encoding: str) -> None:
    """
    Set the global default encoding used by ``pack()``, ``unpack()``, ``fits()``,
    ``encode()``, ``decode()``, and :class:`~tgpack.registry.CallbackRouter`.

    Parameters
    ----------
    encoding : str
        One of :data:`SUPPORTED_ENCODINGS`.

    Raises
    ------
    ValueError
        If *encoding* is not recognized.
    """
    global _default_encoding
    if encoding not in SUPPORTED_ENCODINGS:
        raise ValueError(f"Unknown encoding: {encoding!r}")
    _default_encoding = encoding


def binary_capacity(encoding: str | None = None) -> int:
    """
    Return the maximum raw binary byte count that fits in Telegram's 64-byte 
    ``callback_data`` limit for *encoding*.

    Parameters
    ----------
    encoding : str, optional
        One of :data:`SUPPORTED_ENCODINGS`. Defaults to
        :func:`get_default_encoding`.

    Returns
    -------
    int
        Maximum raw byte capacity (``48`` for base64, ``51`` for base85,
        ``32`` for hex).

    Raises
    ------
    ValueError
        If *encoding* is not recognized.
    """
    if encoding is None:
        encoding = _default_encoding
    if encoding not in ENCODING_CAPACITIES:
        raise ValueError(f"Unknown encoding: {encoding!r}")
    return ENCODING_CAPACITIES[encoding]


def encode_base64(data: bytes) -> str:
    """
    Encode bytes to URL-safe Base64 without padding.

    Parameters
    ----------
    data : bytes
        Raw binary data.

    Returns
    -------
    str
        URL-safe Base64 string (no ``=`` padding).

    Examples
    --------
    >>> encode_base64(b"\\x01\\x02\\x03")
    'AQID'
    """
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def decode_base64(text: str) -> bytes:
    """
    Decode a URL-safe Base64 string (with or without padding).

    Parameters
    ----------
    text : str
        Base64-encoded string.

    Returns
    -------
    bytes
        Original binary data.

    Examples
    --------
    >>> decode_base64('AQID')
    b'\\x01\\x02\\x03'
    """
    padded = text + _B64_PAD[len(text) & 3]
    return base64.b64decode(padded, altchars=b"-_", validate=True)


def encode_hex(data: bytes) -> str:
    """
    Encode bytes to lowercase hexadecimal.

    Parameters
    ----------
    data : bytes
        Raw binary data.

    Returns
    -------
    str
        Hex string (2 characters per byte).

    Examples
    --------
    >>> encode_hex(b"\\xDE\\xAD")
    'dead'
    """
    return data.hex()


def decode_hex(text: str) -> bytes:
    """
    Decode a hexadecimal string to bytes.

    Parameters
    ----------
    text : str
        Hex-encoded string.

    Returns
    -------
    bytes
        Original binary data.

    Examples
    --------
    >>> decode_hex('dead')
    b'\\xde\\xad'
    """
    return bytes.fromhex(text)


def encode_base85(data: bytes) -> str:
    """
    Encode bytes to RFC 1924 / git-style Base85.

    Achieves ~80% efficiency (up to 51 raw bytes in Telegram's 64-byte limit).

    Parameters
    ----------
    data : bytes
        Raw binary data.

    Returns
    -------
    str
        ASCII Base85 string.
    """
    return base64.b85encode(data).decode("ascii")


def decode_base85(text: str) -> bytes:
    """
    Decode a Base85 string to bytes.

    Parameters
    ----------
    text : str
        Base85-encoded string.

    Returns
    -------
    bytes
        Original binary data.
    """
    return base64.b85decode(text)


def encode(data: bytes, encoding: str | None = None) -> str:
    """
    Encode binary data using the specified encoding.

    Parameters
    ----------
    data : bytes
        Raw binary data.
    encoding : str, optional
        One of :data:`SUPPORTED_ENCODINGS`. Defaults to
        :func:`get_default_encoding`.

    Returns
    -------
    str
        Encoded string.

    Raises
    ------
    ValueError
        If *encoding* is not recognized.
    """
    if encoding is None:
        encoding = _default_encoding
    if encoding == "base64":
        return encode_base64(data)
    elif encoding == "base85":
        return encode_base85(data)
    elif encoding == "hex":
        return encode_hex(data)
    else:
        raise ValueError(f"Unknown encoding: {encoding!r}")


def check_size(encoded: str, limit: int = CALLBACK_DATA_MAX_BYTES) -> bool:
    """
    Check if an encoded string fits within the Telegram byte limit (1-64).

    Parameters
    ----------
    encoded : str
        The encoded callback data string.
    limit : int, optional
        Maximum UTF-8 byte count (default ``64``).

    Returns
    -------
    bool
        ``True`` if the string is between 1 and *limit* UTF-8 bytes.
    """
    if encoded.isascii():
        return 1 <= len(encoded) <= limit
    return 1 <= len(encoded.encode("utf-8")) <= limit


def decode(text: str, encoding: str | None = None) -> bytes:
    """
    Decode a string back to binary data.

    Parameters
    ----------
    text : str
        Encoded string.
    encoding : str, optional
        One of :data:`SUPPORTED_ENCODINGS`.

    Returns
    -------
    bytes
        Original binary data.

    Raises
    ------
    ValueError
        If *encoding* is not recognized.
    """
    if encoding is None:
        encoding = _default_encoding
    if encoding == "base64":
        return decode_base64(text)
    elif encoding == "base85":
        return decode_base85(text)
    elif encoding == "hex":
        return decode_hex(text)
    else:
        raise ValueError(f"Unknown encoding: {encoding!r}")
