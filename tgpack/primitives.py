"""
Low-level standalone pack/unpack functions for every primitive type.

These functions work directly with ``bytes`` object and byte offsets, without requiring
schema definitions.

All ``unpack_*`` functions return ``(value, new_offset)`` tuples so they can be chained
sequentially over a byte buffer.
"""

from __future__ import annotations

import struct
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

_STRUCT_B = struct.Struct("!B")
_STRUCT_H = struct.Struct("!H")
_STRUCT_I = struct.Struct("!I")
_STRUCT_Q = struct.Struct("!Q")
_STRUCT_b = struct.Struct("!b")
_STRUCT_h = struct.Struct("!h")
_STRUCT_i = struct.Struct("!i")
_STRUCT_q = struct.Struct("!q")
_STRUCT_e = struct.Struct("!e")
_STRUCT_f = struct.Struct("!f")


def _as_byte_view(
    data: bytes | bytearray | memoryview
) -> bytes | bytearray | memoryview:
    """
    Normalize a ``memoryview`` with non-byte format to a byte view.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Input buffer.

    Returns
    -------
    bytes | bytearray | memoryview
        The original buffer, or a 1-D byte-oriented view/copy if *data* is a
        ``memoryview`` whose ``ndim != 1``, ``itemsize != 1``, ``format != "B"``,
        or is non-contiguous (copied via ``tobytes()``).
    """
    if isinstance(data, memoryview) and (
        data.ndim != 1
        or data.itemsize != 1
        or data.format != "B"
        or not data.c_contiguous
    ):
        return (
            data.cast("B")
            if (data.ndim == 1 and data.c_contiguous)
            else data.tobytes()
        )
    return data


def _unpack_struct(
    st: struct.Struct, data: bytes | bytearray | memoryview, offset: int
) -> tuple[Any, int]:
    """
    Unpack a fixed-width struct value, rejecting negative/truncated offsets.

    Parameters
    ----------
    st : struct.Struct
        Precompiled struct instance.
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int
        Byte offset.

    Returns
    -------
    tuple[Any, int]
        ``(value, new_offset)``.
    """
    data = _as_byte_view(data)
    if offset < 0:
        raise ValueError(f"Offset must be >= 0, got {offset}")
    try:
        (val,) = st.unpack_from(data, offset)
    except struct.error as exc:
        raise ValueError("Truncated or invalid buffer") from exc
    return val, offset + st.size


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

    Raises
    ------
    ValueError
        If *offset* is negative, *length* is negative, or the buffer is truncated.
    """
    data = _as_byte_view(data)
    if offset < 0:
        raise ValueError(f"Offset must be >= 0, got {offset}")
    if length < 0 or offset + length > len(data):
        raise ValueError(
            f"Truncated buffer: need {length} bytes at offset {offset}, "
            f"have {max(0, len(data) - offset)}"
        )
    end = offset + length
    return bytes(data[offset:end]), end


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
    return _STRUCT_B.pack(value)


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
    return _unpack_struct(_STRUCT_B, data, offset)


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
    return _STRUCT_H.pack(value)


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
    return _unpack_struct(_STRUCT_H, data, offset)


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
    return _STRUCT_I.pack(value)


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
    return _unpack_struct(_STRUCT_I, data, offset)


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
    return _STRUCT_Q.pack(value)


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
    return _unpack_struct(_STRUCT_Q, data, offset)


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
    return _STRUCT_b.pack(value)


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
    return _unpack_struct(_STRUCT_b, data, offset)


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
    return _STRUCT_h.pack(value)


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
    return _unpack_struct(_STRUCT_h, data, offset)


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
    return _STRUCT_i.pack(value)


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
    return _unpack_struct(_STRUCT_i, data, offset)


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
    return _STRUCT_q.pack(value)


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
    return _unpack_struct(_STRUCT_q, data, offset)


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
        If *offset* is negative, or the varint is truncated, overlong, or exceeds
        4,294,967,295.
    """
    data = _as_byte_view(data)
    if offset < 0:
        raise ValueError(f"Offset must be >= 0, got {offset}")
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
        if shift > 0 and byte == 0:
            raise ValueError("Overlong VarInt encoding")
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

    Raises
    ------
    TypeError
        If *value* is not a ``bool``.
    """
    if not isinstance(value, bool):
        raise TypeError(f"Expected bool, got {type(value).__name__}")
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

    Raises
    ------
    ValueError
        If *offset* is negative, data is truncated, or the byte is not ``0x00``
        or ``0x01``.
    """
    chunk, end = _slice_exact(data, offset, 1)
    byte = chunk[0]
    if byte not in (0, 1):
        raise ValueError(f"Invalid bool byte: 0x{byte:02x} (expected 0x00 or 0x01)")
    return byte == 1, end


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
    return _STRUCT_e.pack(value)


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
    return _unpack_struct(_STRUCT_e, data, offset)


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
    return _STRUCT_f.pack(value)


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
    return _unpack_struct(_STRUCT_f, data, offset)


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
    if not isinstance(value, str):
        raise TypeError(f"Expected str, got {type(value).__name__}")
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
    TypeError
        If *value* is not a ``str``.
    ValueError
        If the UTF-8 encoding exceeds *size* bytes.
    """
    if not isinstance(value, str):
        raise TypeError(f"Expected str, got {type(value).__name__}")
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

    Raises
    ------
    TypeError
        If *value* is not ``bytes``, ``bytearray``, or ``memoryview``.
    """
    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise TypeError(
            f"Expected bytes, bytearray, or memoryview, got {type(value).__name__}"
        )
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
    TypeError
        If *value* is not ``bytes``, ``bytearray``, or ``memoryview``.
    ValueError
        If *value* exceeds *size* bytes.
    """
    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise TypeError(
            f"Expected bytes, bytearray, or memoryview, got {type(value).__name__}"
        )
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
    names : list[str] | tuple[str, ...]
        Flag names in bit order (LSB first, up to 8 unique names).
    offset : int, optional
        Byte offset (default ``0``).

    Returns
    -------
    tuple[dict[str, bool], int]
        ``(flags_dict, new_offset)``

    Raises
    ------
    TypeError
        If *names* is not a ``list`` or ``tuple`` of non-empty strings.
    ValueError
        If *names* has more than 8 items, contains duplicates, or unused high bits are
        non-zero.
    """
    if not isinstance(names, (list, tuple)) or not all(
        isinstance(n, str) and n for n in names
    ):
        raise TypeError("names must be a list or tuple of non-empty strings")
    if len(names) > 8:
        raise ValueError(f"unpack_bitflags supports up to 8 flags, got {len(names)}")
    if len(set(names)) != len(names):
        raise ValueError("Flag names must be unique")
    chunk, end = _slice_exact(data, offset, 1)
    byte = chunk[0]
    if byte >> len(names):
        raise ValueError(f"BitFlags byte contains non-zero unused bits: 0x{byte:02x}")
    result = {name: bool(byte & (1 << i)) for i, name in enumerate(names)}
    return result, end


def pack_svarint(value: int) -> bytes:
    """
    Pack a 32-bit integer using ZigZag + LEB128 encoding.

    Parameters
    ----------
    value : int
        Signed integer in range -2,147,483,648 to 2,147,483,647.

    Returns
    -------
    bytes
        Encoded bytes (1-5 bytes).

    Raises
    ------
    ValueError
        If *value* is a ``bool``, not an ``int``, or outside 32-bit signed range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Expected int, got {type(value).__name__}")
    if value < -0x80000000 or value > 0x7FFFFFFF:
        raise ValueError("SVarInt value out of range -2,147,483,648 to 2,147,483,647")
    zz = ((value << 1) ^ (value >> 31)) & 0xFFFFFFFF
    return pack_varint(zz)


def unpack_svarint(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[int, int]:
    """
    Unpack a ZigZag + LEB128 signed 32-bit integer from *data* at *offset*.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Starting byte offset (default ``0``).

    Returns
    -------
    tuple[int, int]
        ``(value, new_offset)``.
    """
    zz, end = unpack_varint(data, offset)
    return (zz >> 1) ^ -(zz & 1), end


def pack_bits(value: int, width: int) -> bytes:
    """
    Pack an unsigned N-bit integer into ``ceil(width / 8)`` big-endian bytes.

    Parameters
    ----------
    value : int
        Unsigned integer in range 0 to 2**width - 1.
    width : int
        Bit width between 1 and 64 (inclusive).

    Returns
    -------
    bytes
        Big-endian packed bytes.

    Raises
    ------
    TypeError
        If *width* is not an ``int``.
    ValueError
        If *width* is outside range 1 to 64, or *value* is not an ``int`` or is out of
        range for *width*.
    """
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError(f"width must be int, got {type(width).__name__}")
    if not (1 <= width <= 64):
        raise ValueError(f"width must be in range 1 to 64, got {width}")
    max_val = (1 << width) - 1
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Expected int, got {type(value).__name__}")
    if value < 0 or value > max_val:
        raise ValueError(f"Value {value} out of range 0 to {max_val}")
    return value.to_bytes((width + 7) // 8, "big")


def unpack_bits(
    data: bytes | bytearray | memoryview, width: int, offset: int = 0
) -> tuple[int, int]:
    """
    Unpack an unsigned N-bit integer from *data* at *offset*.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    width : int
        Bit width between 1 and 64 (inclusive).
    offset : int, optional
        Starting byte offset (default ``0``).

    Returns
    -------
    tuple[int, int]
        ``(value, new_offset)``.

    Raises
    ------
    TypeError
        If *width* is not an ``int``.
    ValueError
        If *width* is outside range 1 to 64, data is truncated, or decoded value
        exceeds 2**width - 1.
    """
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError(f"width must be int, got {type(width).__name__}")
    if not (1 <= width <= 64):
        raise ValueError(f"width must be in range 1 to 64, got {width}")
    nbytes = (width + 7) // 8
    chunk, end = _slice_exact(data, offset, nbytes)
    val = int.from_bytes(chunk, "big")
    max_val = (1 << width) - 1
    if val > max_val:
        raise ValueError(f"Value {val} exceeds {width}-bit maximum {max_val}")
    return val, end


def _validate_bitstruct_layout(
    layout: list[tuple[str, int]] | tuple[tuple[str, int], ...]
) -> tuple[tuple[tuple[str, int], ...], int]:
    """
    Validate a ``BitStruct`` layout.

    Parameters
    ----------
    layout : list[tuple[str, int]] | tuple[tuple[str, int], ...]
        Sequence of ``(name, bit_width)`` pairs where *name* is a unique non-empty
        string and *bit_width* is an ``int`` in range 1 to 32.

    Returns
    -------
    tuple[tuple[tuple[str, int], ...], int]
        ``(normalized_layout, total_bits)``.

    Raises
    ------
    TypeError
        If *layout* is empty, not a list/tuple, or any entry is not
        ``(non_empty_str, int_bits)``.
    ValueError
        If *layout* is empty, field names are duplicated, or any bit width is outside
        range 1 to 32.
    """
    if not isinstance(layout, (list, tuple)):
        raise TypeError("layout must be a sequence of (name, width) tuples")
    if len(layout) == 0:
        raise ValueError("layout must not be empty")
    seen: set[str] = set()
    total_bits = 0
    items: list[tuple[str, int]] = []
    for entry in layout:
        if (
            not isinstance(entry, tuple)
            or len(entry) != 2
            or not isinstance(entry[0], str)
            or not entry[0]
            or isinstance(entry[1], bool)
            or not isinstance(entry[1], int)
        ):
            raise TypeError("Each layout entry must be (non_empty_str, int_bits)")
        name, width = entry
        if name in seen:
            raise ValueError(f"Duplicate field name: {name!r}")
        if not (1 <= width <= 32):
            raise ValueError(
                f"Field {name!r} width must be in range 1 to 32, got {width}"
            )
        seen.add(name)
        total_bits += width
        items.append((name, width))
    return tuple(items), total_bits


def pack_bitstruct(
    values: dict[str, int],
    layout: list[tuple[str, int]] | tuple[tuple[str, int], ...]
) -> bytes:
    """
    Pack named unsigned bit-fields LSB-first into ``ceil(total_bits / 8)`` bytes.

    Omitted fields default to 0.

    Parameters
    ----------
    values : dict[str, int]
        Mapping of field name to unsigned integer (``bool`` accepted for 1-bit fields).
    layout : list[tuple[str, int]] | tuple[tuple[str, int], ...]
        Sequence of ``(name, bit_width)`` pairs (widths in range 1 to 32).

    Returns
    -------
    bytes
        Little-endian packed bytes.

    Raises
    ------
    TypeError
        If *layout* or *values* has invalid types.
    ValueError
        If *layout* has duplicates or out-of-range widths, or *values* contains unknown
        keys or out-of-range values.
    """
    items, total_bits = _validate_bitstruct_layout(layout)
    if not isinstance(values, dict):
        raise TypeError(f"values must be dict, got {type(values).__name__}")
    layout_map = dict(items)
    unknown = set(values.keys()) - set(layout_map.keys())
    if unknown:
        raise ValueError(f"Unknown BitStruct fields: {unknown}")
    acc = 0
    offset = 0
    for name, width in items:
        raw = values.get(name, 0)
        if isinstance(raw, bool):
            if width != 1:
                raise ValueError(f"Field {name!r} expects int, got bool")
        elif not isinstance(raw, int):
            raise ValueError(f"Field {name!r} expects int, got {type(raw).__name__}")
        iv = int(raw)
        max_v = (1 << width) - 1
        if iv < 0 or iv > max_v:
            raise ValueError(f"Field {name!r} value {iv} out of range 0 to {max_v}")
        acc |= iv << offset
        offset += width
    return acc.to_bytes((total_bits + 7) // 8, "little")


def unpack_bitstruct(
    data: bytes | bytearray | memoryview,
    layout: list[tuple[str, int]] | tuple[tuple[str, int], ...],
    offset: int = 0
) -> tuple[dict[str, int], int]:
    """
    Unpack named bit-fields from *data* at *offset*.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    layout : list[tuple[str, int]] | tuple[tuple[str, int], ...]
        Sequence of ``(name, bit_width)`` pairs (widths in range 1 to 32).
    offset : int, optional
        Starting byte offset (default ``0``).

    Returns
    -------
    tuple[dict[str, int], int]
        ``(values_dict, new_offset)``.

    Raises
    ------
    TypeError
        If *layout* has invalid types.
    ValueError
        If *layout* is invalid, data is truncated, or unused high padding bits
        are non-zero.
    """
    items, total_bits = _validate_bitstruct_layout(layout)
    nbytes = (total_bits + 7) // 8
    chunk, end = _slice_exact(data, offset, nbytes)
    acc = int.from_bytes(chunk, "little")
    if acc >> total_bits:
        raise ValueError("BitStruct contains non-zero padding bits")
    result: dict[str, int] = {}
    bit_offset = 0
    for name, width in items:
        result[name] = (acc >> bit_offset) & ((1 << width) - 1)
        bit_offset += width
    return result, end


def pack_uuid(value: uuid.UUID) -> bytes:
    """
    Pack a :class:`uuid.UUID` into 16 raw bytes.

    Parameters
    ----------
    value : uuid.UUID
        UUID instance to pack.

    Returns
    -------
    bytes
        16 raw bytes.

    Raises
    ------
    TypeError
        If *value* is not a :class:`uuid.UUID`.
    """
    if not isinstance(value, uuid.UUID):
        raise TypeError(f"Expected UUID, got {type(value).__name__}")
    return value.bytes


def unpack_uuid(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[uuid.UUID, int]:
    """
    Unpack a 16-byte :class:`uuid.UUID` from *data* at *offset*.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Starting byte offset (default ``0``).

    Returns
    -------
    tuple[uuid.UUID, int]
        ``(uuid_obj, new_offset)``.
    """
    chunk, end = _slice_exact(data, offset, 16)
    return uuid.UUID(bytes=chunk), end


def pack_timestamp32(value: datetime) -> bytes:
    """
    Pack a timezone-aware :class:`datetime.datetime` as a 4-byte unsigned UTC epoch.

    Parameters
    ----------
    value : datetime.datetime
        Timezone-aware datetime whose epoch falls in range 0 to 4,294,967,295.

    Returns
    -------
    bytes
        4 big-endian bytes.
    
    Raises
    ------
    TypeError
        If *value* is not a :class:`datetime.datetime`.
    ValueError
        If *value* is naive or its epoch falls outside range 0 to 4,294,967,295.
    """
    if not isinstance(value, datetime):
        raise TypeError(f"Expected datetime, got {type(value).__name__}")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp32 requires a timezone-aware datetime")
    raw_ts = value.timestamp()
    if raw_ts < 0 or raw_ts > 0xFFFFFFFF:
        raise ValueError(
            f"Timestamp32 epoch {raw_ts} out of range 0 to 4,294,967,295"
        )
    return _STRUCT_I.pack(int(raw_ts))


def unpack_timestamp32(
    data: bytes | bytearray | memoryview, offset: int = 0
) -> tuple[datetime, int]:
    """
    Unpack a 4-byte unsigned UTC epoch timestamp into a :class:`datetime.datetime`.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    offset : int, optional
        Starting byte offset (default ``0``).

    Returns
    -------
    tuple[datetime.datetime, int]
        ``(utc_datetime, new_offset)`` with whole-second precision.
    """
    chunk, end = _slice_exact(data, offset, 4)
    (ts,) = _STRUCT_I.unpack(chunk)
    return datetime.fromtimestamp(ts, tz=timezone.utc), end


def pack_array(
    values: list[Any] | tuple[Any, ...],
    pack_item: Callable[[Any], bytes],
    *,
    max_len: int | None = None
) -> bytes:
    """
    Pack a sequence of items with a VarInt length prefix.

    Parameters
    ----------
    values : list[Any] | tuple[Any, ...]
        Sequence of items to pack.
    pack_item : callable
        Item packer function ``(item) -> bytes`` (e.g. :func:`pack_uint8`).
    max_len : int, optional
        Optional maximum allowed item count in range 0 to 4,294,967,295.

    Returns
    -------
    bytes
        VarInt length prefix followed by the packed items.

    Raises
    ------
    TypeError
        If *values* is not a ``list``/``tuple``, *pack_item* is not callable, or
        *max_len* is not an ``int`` (or is a ``bool``).
    ValueError
        If *max_len* is out of range or ``len(values) > max_len``.
    """
    if not isinstance(values, (list, tuple)):
        raise TypeError(f"Expected list or tuple, got {type(values).__name__}")
    if not callable(pack_item):
        raise TypeError(f"pack_item must be callable, got {type(pack_item).__name__}")
    if max_len is not None:
        if isinstance(max_len, bool) or not isinstance(max_len, int):
            raise TypeError(f"max_len must be int, got {type(max_len).__name__}")
        if max_len < 0 or max_len > 0xFFFFFFFF:
            raise ValueError(
                f"max_len must be in range 0 to 4,294,967,295, got {max_len}"
            )
        if len(values) > max_len:
            raise ValueError(
                f"Array length {len(values)} exceeds maximum {max_len}"
            )
    return pack_varint(len(values)) + b"".join(pack_item(item) for item in values)


def unpack_array(
    data: bytes | bytearray | memoryview,
    unpack_item: Callable[[bytes | bytearray | memoryview, int], tuple[Any, int]],
    offset: int = 0,
    *,
    max_len: int | None = None
) -> tuple[list[Any], int]:
    """
    Unpack a VarInt length-prefixed sequence of items from *data* at *offset*.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        Source buffer.
    unpack_item : callable
        Item unpacker function ``(data, offset) -> (item, new_offset)``
        (e.g. :func:`unpack_uint8`).
    offset : int, optional
        Starting byte offset (default ``0``).
    max_len : int, optional
        Optional maximum allowed item count in range 0 to 4,294,967,295.

    Returns
    -------
    tuple[list[Any], int]
        ``(items, new_offset)``.

    Raises
    ------
    TypeError
        If *unpack_item* is not callable or *max_len* is not an ``int``.
    ValueError
        If *max_len* is out of range, the count exceeds *max_len*, *offset* is negative,
        the buffer is truncated/malformed, or *unpack_item* does not advance the buffer
        position.
    """
    if not callable(unpack_item):
        raise TypeError(
            f"unpack_item must be callable, got {type(unpack_item).__name__}"
        )
    if max_len is not None:
        if isinstance(max_len, bool) or not isinstance(max_len, int):
            raise TypeError(f"max_len must be int, got {type(max_len).__name__}")
        if max_len < 0 or max_len > 0xFFFFFFFF:
            raise ValueError(
                f"max_len must be in range 0 to 4,294,967,295, got {max_len}"
            )
    data = _as_byte_view(data)
    count, pos = unpack_varint(data, offset)
    if max_len is not None and count > max_len:
        raise ValueError(f"Array length {count} exceeds maximum {max_len}")
    items: list[Any] = []
    for _ in range(count):
        item, new_pos = unpack_item(data, pos)
        if new_pos <= pos:
            raise ValueError("unpack_item must advance buffer position")
        pos = new_pos
        items.append(item)
    return items, pos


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

    Raises
    ------
    TypeError
        If any item is not a non-empty tuple whose first element is callable.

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
        if not isinstance(item, tuple) or not item:
            raise TypeError(
                "Each item in pack_many must be a non-empty (pack_func, *args) tuple"
            )
        func = item[0]
        if not callable(func):
            raise TypeError(
                "First element of pack_many item must be callable, "
                f"got {type(func).__name__}"
            )
        args = item[1:]
        parts.append(func(*args))
    return b"".join(parts)
