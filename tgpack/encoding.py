"""
String encoding/decoding utilities for converting binary data to Telegram-safe
callback data.

Telegram ``callback_data`` is limited to 64 **bytes** of UTF-8. URL-safe Base64
(without padding) is the default encoding because it achieves ~75% efficiency
(48 usable binary bytes).
"""

from __future__ import annotations

import base64

CALLBACK_DATA_MAX_BYTES: int = 64
BINARY_CAPACITY: int = 48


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
    padded = text + "=" * (-len(text) % 4)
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


def encode(data: bytes, encoding: str = "base64") -> str:
    """
    Encode binary data using the specified encoding.

    Parameters
    ----------
    data : bytes
        Raw binary data.
    encoding : str, optional
        ``"base64"`` (default) or ``"hex"``.

    Returns
    -------
    str
        Encoded string.

    Raises
    ------
    ValueError
        If *encoding* is not recognized.
    """
    if encoding == "base64":
        return encode_base64(data)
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
    return 1 <= len(encoded.encode("utf-8")) <= limit


def decode(text: str, encoding: str = "base64") -> bytes:
    """
    Decode a string back to binary data.

    Parameters
    ----------
    text : str
        Encoded string.
    encoding : str optional
        ``"base64"`` (default) or ``"hex"``.

    Returns
    -------
    bytes
        Original binary data.

    Raises
    ------
    ValueError
        If *encoding* is not recognized.
    """
    if encoding == "base64":
        return decode_base64(text)
    elif encoding == "hex":
        return decode_hex(text)
    else:
        raise ValueError(f"Unknown encoding: {encoding!r}")
