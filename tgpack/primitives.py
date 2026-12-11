"""
Low-level standalone pack/unpack functions for every primitive type.

These functions work directly with ``bytes`` object and byte offsets, without requiring
schema definitions.

All ``unpack_*`` functions return ``(value, new_offset)`` tuples so they can be chained
sequentially over a byte buffer.
"""

from __future__ import annotations

import struct
from typing import Any


def _unpack_struct(
    fmt: str, data: bytes | bytearray | memoryview, offset: int
) -> tuple[Any, int]:
    """
    Unpack a fixed-width struct value, rejecting negative/truncated offsets.

    Parameters
    ----------
    fmt : str
        Struct format string.
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int
        Byte offset.

    Returns
    -------
    tuple[Any, int]
        ``(value, new_offset)``.
    """
    if offset < 0:
        raise ValueError(f"Offset must be >= 0, got {offset}")
    try:
        (val,) = struct.unpack_from(fmt, data, offset)
    except struct.error as exc:
        raise ValueError(f"Truncated or invalid buffer: {exc}") from exc
    return val, offset + struct.calcsize(fmt)


def pack_uint8(value: int) -> bytes:
    """
    Pack an unsigned 8-bit integer.

    Parameters
    ----------
    value : int
        Value in range 0 to 255.

    Returns
    -------
    bytes
        1-byte unsigned representation.
    """
    return struct.pack("!B", value)


def unpack_uint8(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[int, int]:
    """
    Unpack an unsigned 8-bit integer.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[int, int]
        ``(value, new_offset)``.
    """
    return _unpack_struct("!B", data, offset)


def pack_uint16(value: int) -> bytes:
    """
    Pack an unsigned 16-bit integer.

    Parameters
    ----------
    value : int
        Value in range 0 to 65,535.

    Returns
    -------
    bytes
        2-byte big-endian representation.
    """
    return struct.pack("!H", value)


def unpack_uint16(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[int, int]:
    """
    Unpack an unsigned 16-bit integer.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[int, int]
        ``(value, new_offset)``.
    """
    return _unpack_struct("!H", data, offset)


def pack_uint32(value: int) -> bytes:
    """
    Pack an unsigned 32-bit integer.

    Parameters
    ----------
    value : int
        Value in range 0 to 4,294,967,295.

    Returns
    -------
    bytes
        4-byte big-endian representation.
    """
    return struct.pack("!I", value)


def unpack_uint32(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[int, int]:
    """
    Unpack an unsigned 32-bit integer.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[int, int]
        ``(value, new_offset)``.
    """
    return _unpack_struct("!I", data, offset)


def pack_uint64(value: int) -> bytes:
    """
    Pack an unsigned 64-bit integer.

    Parameters
    ----------
    value : int
        Value in range 0 to 18,446,744,073,709,551,615.

    Returns
    -------
    bytes
        8-byte big-endian representation.
    """
    return struct.pack("!Q", value)


def unpack_uint64(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[int, int]:
    """
    Unpack an unsigned 64-bit integer.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[int, int]
        ``(value, new_offset)``.
    """
    return _unpack_struct("!Q", data, offset)


def pack_int8(value: int) -> bytes:
    """
    Pack a signed 8-bit integer.

    Parameters
    ----------
    value : int
        Value in range -128 to 127.

    Returns
    -------
    bytes
        1-byte two's complement representation.
    """
    return struct.pack("!b", value)


def unpack_int8(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[int, int]:
    """
    Unpack a signed 8-bit integer.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[int, int]
        ``(value, new_offset)``.
    """
    return _unpack_struct("!b", data, offset)


def pack_int16(value: int) -> bytes:
    """
    Pack a signed 16-bit integer.

    Parameters
    ----------
    value : int
        Value in range -32,768 to 32,767.

    Returns
    -------
    bytes
        2-byte big-endian two's complement.
    """
    return struct.pack("!h", value)


def unpack_int16(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[int, int]:
    """
    Unpack a signed 16-bit integer.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[int, int]
        ``(value, new_offset)``.
    """
    return _unpack_struct("!h", data, offset)


def pack_int32(value: int) -> bytes:
    """
    Pack a signed 32-bit integer.

    Parameters
    ----------
    value : int
        Value in range -2,147,483,648 to 2,147,483,647.

    Returns
    -------
    bytes
        4-byte big-endian two's complement.
    """
    return struct.pack("!i", value)


def unpack_int32(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[int, int]:
    """
    Unpack a signed 32-bit integer.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[int, int]
        ``(value, new_offset)``.
    """
    return _unpack_struct("!i", data, offset)


def pack_int64(value: int) -> bytes:
    """
    Pack a signed 64-bit integer.

    Parameters
    ----------
    value : int
        Value in range -9,223,372,036,854,775,808 to 9,223,372,036,854,775,807.

    Returns
    -------
    bytes
        8-byte big-endian two's complement.
    """
    return struct.pack("!q", value)


def unpack_int64(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[int, int]:
    """
    Unpack a signed 64-bit integer.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[int, int]
        ``(value, new_offset)``.
    """
    return _unpack_struct("!q", data, offset)


def pack_varint(value: int) -> bytes:
    """
    Pack a non-negative integer as a variable-length integer.

    Uses the LEB128-style encoding: 7 data bits per byte, with the high bit set on all
    bytes except the last.

    Parameters
    ----------
    value : int
        Non-negative integer to pack (0 to 4,294,967,295).

    Returns
    -------
    bytes
        1-5 byte varint encoding.

    Raises
    ------
    ValueError
        If the value is negative, exceeds 4,294,967,295, or is not an integer.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Expected int, got {type(value).__name__}")
    if value < 0 or value > 0xFFFFFFFF:
        raise ValueError("VarInt value out of range 0 to 4,294,967,295")
    parts: list[int] = []
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            parts.append(byte | 0x80)
        else:
            parts.append(byte)
            break
    return bytes(parts)


def unpack_varint(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[int, int]:
    """
    Unpack a variable-length integer.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[int, int]
        ``(value, new_offset)``

    Raises
    ------
    ValueError
        If the varint is truncated or exceeds 4,294,967,295.
    """
    result = 0
    shift = 0
    pos = offset
    while True:
        if shift > 28:
            raise ValueError("VarInt exceeds 5 bytes")
        if pos < 0 or pos >= len(data):
            raise ValueError("VarInt truncated")
        byte = data[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            if result > 0xFFFFFFFF:
                raise ValueError("VarInt exceeds 4,294,967,295")
            break
        shift += 7
    return result, pos


def pack_bool(value: bool) -> bytes:
    """
    Pack a boolean as a single byte (0x00 for `False`, 0x01 for `True`).

    Parameters
    ----------
    value : bool
        Boolean value.

    Returns
    -------
    bytes
        1-byte representation.
    """
    return b"\x01" if value else b"\x00"


def unpack_bool(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[bool, int]:
    """
    Unpack a boolean from a single byte.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[bool, int]
        ``(value, new_offset)``.
    """
    chunk, end = _slice_exact(data, offset, 1)
    return bool(chunk[0]), end


def pack_float16(value: float) -> bytes:
    """
    Pack a half-precision (16-bit) float.

    Parameters
    ----------
    value : float
        Floating-point value.

    Returns
    -------
    bytes
        2-byte IEEE 754 half-precision.
    """
    return struct.pack("!e", value)


def unpack_float16(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[float, int]:
    """
    Unpack a half-precision (16-bit) float.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[float, int]
        ``(value, new_offset)``.
    """
    return _unpack_struct("!e", data, offset)


def pack_float32(value: float) -> bytes:
    """
    Pack a single-precision (32-bit) float.

    Parameters
    ----------
    value : float
        Floating-point value.

    Returns
    -------
    bytes
        4-byte IEEE 754 single-precision.
    """
    return struct.pack("!f", value)


def unpack_float32(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[float, int]:
    """
    Unpack a single-precision (32-bit) float.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[float, int]
        ``(value, new_offset)``.
    """
    return _unpack_struct("!f", data, offset)


def _slice_exact(
    data: bytes | bytearray | memoryview, offset: int, length: int
) -> tuple[bytes, int]:
    """
    Slice *length* bytes starting at *offset* from *data*.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int
        Byte offset.
    length : int
        Number of bytes to slice.

    Returns
    -------
    tuple[bytes, int]
        ``(value, new_offset)``.
    """
    if offset < 0:
        raise ValueError(f"Offset must be >= 0, got {offset}")
    if length < 0 or offset + length > len(data):
        raise ValueError(
            f"Truncated buffer: need {length} bytes at offset {offset}, "
            f"have {max(0, len(data) - offset)}"
        )
    end = offset + length
    return bytes(data[offset:end]), end


def pack_string(value: str) -> bytes:
    """
    Pack a UTF-8 string with a varint length prefix.

    Parameters
    ----------
    value : str
        String to pack.

    Returns
    -------
    bytes
        Varint-prefixed UTF-8 bytes.
    """
    encoded = value.encode("utf-8")
    return pack_varint(len(encoded)) + encoded


def unpack_string(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[str, int]:
    """
    Unpack a varint-prefixed UTF-8 string.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[str, int]
        ``(value, new_offset)``.
    """
    length, offset = unpack_varint(data, offset)
    chunk, end = _slice_exact(data, offset, length)
    return chunk.decode("utf-8"), end


def pack_fixed_string(value: str, size: int) -> bytes:
    """
    Pack a string into exactly *size* bytes (zero-padded).

    Parameters
    ----------
    value : str
        String to pack.
    size : int
        Fixed byte width.

    Returns
    -------
    bytes
        Exactly *size* bytes.

    Raises
    ------
    ValueError
        If the UTF-8 encoding exceeds *size* bytes.
    """
    encoded = value.encode("utf-8")
    if len(encoded) > size:
        raise ValueError(
            f"String encodes to {len(encoded)} bytes, exceeds fixed size {size}"
        )
    return encoded.ljust(size, b"\x00")


def unpack_fixed_string(
    data: bytes | bytearray | memoryview, size: int, offset: int = 0
) -> tuple[str, int]:
    """
    Unpack a fixed-width string (strips trailing NUL bytes).

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    size : int
        Fixed byte width.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[str, int]
        ``(value, new_offset)``.
    """
    chunk, end = _slice_exact(data, offset, size)
    return chunk.rstrip(b"\x00").decode("utf-8"), end


def pack_raw_bytes(value: bytes | bytearray | memoryview) -> bytes:
    """
    Pack raw bytes with a varint length prefix.

    Parameters
    ----------
    value : bytes | bytearray | memoryview
        Bytes to pack.

    Returns
    -------
    bytes
        Varint-prefixed bytes.
    """
    raw = value if isinstance(value, bytes) else bytes(value)
    return pack_varint(len(raw)) + raw


def unpack_raw_bytes(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[bytes, int]:
    """
    Unpack varint-prefixed raw bytes.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[bytes, int]
        ``(value, new_offset)``.
    """
    length, offset = unpack_varint(data, offset)
    return _slice_exact(data, offset, length)


def pack_fixed_bytes(value: bytes | bytearray | memoryview, size: int) -> bytes:
    """
    Pack bytes into exactly *size* bytes (zero-padded).

    Parameters
    ----------
    value : bytes | bytearray | memoryview
        Bytes to pack.
    size : int
        Fixed byte width.

    Returns
    -------
    bytes
        Exactly *size* bytes.

    Raises
    ------
    ValueError
        If *value* exceeds *size* bytes.
    """
    raw = value if isinstance(value, bytes) else bytes(value)
    if len(raw) > size:
        raise ValueError(f"Data is {len(raw)} bytes, exceeds fixed size {size}")
    return raw.ljust(size, b"\x00")


def unpack_fixed_bytes(
    data: bytes | bytearray | memoryview, size: int, offset: int = 0
) -> tuple[bytes, int]:
    """
    Unpack exactly *size* bytes.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    size : int
        Fixed byte width.
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[bytes, int]
        ``(value, new_offset)``.
    """
    return _slice_exact(data, offset, size)


def pack_bitflags(**flags: bool) -> bytes:
    """
    Pack named boolean flags into a single byte.

    Parameters
    ----------
    **flags : bool
        Named flags (up to 8).

    Returns
    -------
    bytes
        1-byte bitmask.

    Raises
    ------
    ValueError
        If more than 8 flags are passed or a flag value is not ``bool`` or ``int``.

    Examples
    --------
    >>> pack_bitflags(a=True, b=False, c=True)
    b'\\x05'
    """
    if len(flags) > 8:
        raise ValueError(f"pack_bitflags supports up to 8 flags, got {len(flags)}")
    result = 0
    for i, (name, val) in enumerate(flags.items()):
        if not isinstance(val, (bool, int)):
            raise ValueError(
                f"Flag {name!r} must be bool or int, got {type(val).__name__}"
            )
        if val:
            result |= 1 << i
    return bytes([result])


def unpack_bitflags(
    data: bytes | bytearray | memoryview, names: list[str], offset: int = 0
) -> tuple[dict[str, bool], int]:
    """
    Unpack a bitmask byte into named boolean flags.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    names : list[str]
        Flag names in bit order (LSB first, up to 8 unique names).
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[dict[str, bool], int]
        ``(flags_dict, new_offset)``

    Raises
    ------
    ValueError
        If *names* has more than 8 items, contains duplicates, or the
        buffer is truncated.
    """
    if len(names) > 8:
        raise ValueError(f"unpack_bitflags supports up to 8 flags, got {len(names)}")
    if len(set(names)) != len(names):
        raise ValueError("Flag names must be unique")
    chunk, end = _slice_exact(data, offset, 1)
    byte = chunk[0]
    result = {name: bool(byte & (1 << i)) for i, name in enumerate(names)}
    return result, end


def pack_many(*items: tuple) -> bytes:
    """
    Pack multiple values by calling their pack functions.

    Parameters
    ----------
    *items : tuple
        Each item is ``(pack_func, value)`` or
        ``(pack_func, value, extra_arg)``.

    Returns
    -------
    bytes
        Concatenated packed bytes.

    Examples
    --------
    >>> data = pack_many(
    ...    (pack_uint8, 0x01),
    ...    (pack_uint16, 1000),
    ...    (pack_bool, True)
    ... )
    """
    parts: list[bytes] = []
    for item in items:
        func = item[0]
        args = item[1:]
        parts.append(func(*args))
    return b"".join(parts)
