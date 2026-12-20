"""
Field type definitions for Telegram callback data schemas.

Each field type knows how to validate, write (serialize) and read (deserialize) its
values. Field types are used as **annotations** on :class:`~tgpack.schema.CallbackData`
subclasses::

    class Vote(CallbackData, prefix=1):
        poll_id: UInt16
        option: UInt8

Parameterized fields use ``__class_getitem__``::

    name: FixedStr[10]
    color: Enum8[Color]
    flags: BitFlags["read", "write"]
    extra: Maybe[UInt32]

The :func:`field` function provides defaults and validators::

    score: UInt8 = field(ge=0, le=100, default=50)
"""

from __future__ import annotations

import functools
import re
import struct
import uuid
from datetime import datetime, timezone
from enum import IntEnum
from typing import Any, Callable

from .buffer import Buffer, Reader
from .exceptions import PackError, SchemaError, UnpackError, ValidationError


class _MissingSentinel:
    """Sentinel for missing default values."""

    def __repr__(self) -> str:
        return "MISSING"

    def __bool__(self) -> bool:
        return False


MISSING = _MissingSentinel()
"""Sentinel indicating no default value was provided."""


class Field:
    """
    Abstract base for all field types.

    Subclasses must implement :meth:`validate`, :meth:`write` and :meth:`read`. They
    should also set :attr:`min_size` and :attr:`max_size`.

    Attributes
    ----------
    min_size : int | float
        Minimum number of bytes this field occupies.
    max_size : int | float
        Maximum number of bytes this field occupies.
    """

    __slots__ = ()

    min_size: int = 0
    max_size: int | float = 0

    _requires_params: bool = False

    @property
    def fixed_size(self) -> int | None:
        """
        Fixed byte size or ``None`` if variable-length.

        Returns
        -------
        int | None
            The fixed byte width, or ``None`` if variable-length.
        """
        if self.min_size == self.max_size:
            return self.min_size
        return None

    def validate(self, value: Any) -> None:
        """
        Validate that *value* is acceptable for this field.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If the value is invalid.
        """
        raise NotImplementedError

    def write(self, buf: Buffer, value: Any) -> None:
        """
        Serialize *value* into *buf*.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value: Any
            Value to serialize.
        """
        raise NotImplementedError

    def read(self, reader: Reader) -> Any:
        """
        Deserialize a value from *reader*.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        Any
            The deserialized value.
        """
        raise NotImplementedError

    def size_of(self, value: Any) -> int:
        """
        Exact byte size of *value* when serialized.

        Parameters
        ----------
        value : Any
            The value to measure.

        Returns
        -------
        int
            Byte count.
        """
        if self.fixed_size is not None:
            return self.fixed_size

        buf = Buffer()
        self.write(buf, value)
        return len(buf)


class FieldInfo:
    """
    Metadata for a single field within a schema.

    Parameters
    ----------
    name : str
        Field name.
    field : Field
        The field type instance.
    default : Any, optional
        Default value, or :data:`MISSING`.
    validators : list[callable], optional
        Extra validators from :func:`field`.

    Attributes
    ----------
    name : str
        The field name.
    field : Field
        The field type instance.
    default : Any
        Default value or :data:`MISSING`.
    validators : list[callable]
        Extra validators to run after type-level validation.
    has_default : bool
        ``True`` if a default value was provided, ``False`` otherwise.
    is_maybe : bool
        ``True`` if *field* is an instance of :class:`Maybe`.
    has_validators : bool
        ``True`` if *validators* is non-empty.
    """

    __slots__ = (
        "name",
        "field",
        "default",
        "validators",
        "has_default",
        "is_maybe",
        "has_validators",
    )

    def __init__(
        self,
        name: str,
        field: Field,
        default: Any = MISSING,
        validators: list[Callable] | None = None,
    ) -> None:
        self.name = name
        self.field = field
        self.default = default
        self.validators = validators or []
        self.has_default = not isinstance(default, _MissingSentinel)
        self.is_maybe = isinstance(field, Maybe)
        self.has_validators = bool(self.validators)


class FieldSpec:
    """
    Configuration object returned by :func:`field`.

    Holds a default value and a list of validator callables. The metaclass inspects this
    to populate :class:`FieldInfo`.

    Parameters
    ----------
    default : Any
        Default value, or :data:`MISSING`.
    validators : list[callable]
        List of validator functions ``(value) -> None``.

    Attributes
    ----------
    default : Any
        The default value.
    validators : list[callable]
        Validator functions to run after field-level validation.
    """

    __slots__ = ("default", "validators")

    def __init__(
        self, default: Any = MISSING, validators: list[Callable] | None = None
    ) -> None:
        self.default = default
        self.validators = validators or []

    def __repr__(self) -> str:
        return f"FieldSpec(default={self.default!r}, validators={self.validators!r})"


class _IntField(Field):
    """
    Base for fixed-width integer fields.

    Parameters
    ----------
    fmt : str
        ``struct`` format character (e.g. ``"B"``, ``"H"``).
    size : int
        Byte width.
    signed : bool
        Whether the integer is signed.
    """

    __slots__ = (
        "_fmt",
        "_struct",
        "_size",
        "_signed",
        "_lo",
        "_hi",
        "min_size",
        "max_size",
    )

    def __init__(self, fmt: str, size: int, signed: bool) -> None:
        self._fmt = f"!{fmt}"
        self._struct = struct.Struct(self._fmt)
        self._size = size
        self._signed = signed
        if signed:
            self._lo = -(1 << (size * 8 - 1))
            self._hi = (1 << (size * 8 - 1)) - 1
        else:
            self._lo = 0
            self._hi = (1 << (size * 8)) - 1
        self.min_size = size
        self.max_size = size

    def validate(self, value: Any) -> None:
        """
        Validate an integer value.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If the value is not a valid integer or out of range.
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError(f"Expected int, got {type(value).__name__}")
        if value < self._lo or value > self._hi:
            raise ValidationError(f"Value out of range {self._lo} to {self._hi}")

    def write(self, buf: Buffer, value: int) -> None:
        """
        Serialize the integer.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : int
            Integer value.
        """
        buf._buf.extend(self._struct.pack(value))

    def read(self, reader: Reader) -> int:
        """
        Deserialize an integer.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        int
            The deserialized integer value.

        Raises
        ------
        UnpackError
            If fewer than ``_size`` bytes remain in *reader*.
        """
        pos = reader._pos
        end = pos + self._size
        data = reader._data
        if end > len(data):
            raise UnpackError(
                f"Need {self._size} bytes at offset {pos}, "
                f"but only {len(data) - pos} remain"
            )
        reader._pos = end
        return self._struct.unpack_from(data, pos)[0]


class UInt8(_IntField):
    """Unsigned 8-bit integer field (1 byte, range 0 to 255)."""

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__("B", 1, False)

    def write(self, buf: Buffer, value: int) -> None:
        """
        Serialize an unsigned 8-bit integer directly as a single byte.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : int
            Integer value (0-255).
        """
        buf._buf.append(value)

    def read(self, reader: Reader) -> int:
        """
        Deserialize an unsigned 8-bit integer from a single byte.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        int
            The deserialized integer value (0-255).
        """
        return reader.read_byte()


class UInt16(_IntField):
    """Unsigned 16-bit integer field (2 bytes, range 0 to 65,535)."""

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__("H", 2, False)


class UInt32(_IntField):
    """Unsigned 32-bit integer field (4 bytes, range 0 to 4,294,967,295)."""

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__("I", 4, False)


class UInt64(_IntField):
    """Unsigned 64-bit integer field (8 bytes, range 0 to
    18,446,744,073,709,551,615)."""

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__("Q", 8, False)


class Int8(_IntField):
    """Signed 8-bit integer field (1 byte, range -128 to 127)."""

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__("b", 1, True)

    def write(self, buf: Buffer, value: int) -> None:
        """
        Serialize a signed 8-bit integer directly as a single byte.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : int
            Integer value (-128 to 127)
        """
        if value < -128 or value > 127:
            raise ValueError("Int8 value out of range -128 to 127")
        buf._buf.append(value & 0xFF)

    def read(self, reader: Reader) -> int:
        """
        Deserialize a signed 8-bit integer from a single byte.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        int
            The deserialized integer value (-128 to 127).

        Raises
        ------
        UnpackError
            If no bytes remain in *reader*.
        """
        b = reader.read_byte()
        return b - 256 if b > 127 else b


class Int16(_IntField):
    """Signed 16-bit integer field (2 bytes, range -32,768 to 32,767)."""

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__("h", 2, True)


class Int32(_IntField):
    """Signed 32-bit integer field (4 bytes, range -2,147,483,648 to 2,147,483,647)."""

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__("i", 4, True)


class Int64(_IntField):
    """Signed 64-bit integer field (8 bytes, range -9,223,372,036,854,775,808 to
    9,223,372,036,854,775,807)."""

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__("q", 8, True)


def _write_varint(buf: Buffer, value: int) -> None:
    """
    Write a non-negative 32-bit integer as LEB128 into *buf*.

    Parameters
    ----------
    buf : Buffer
        Target buffer.
    value : int
        Non-negative integer.

    Raises
    ------
    ValidationError
        If *value* is negative or exceeds ``0xFFFFFFFF``.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"Expected int, got {type(value).__name__}")
    if value < 0 or value > 0xFFFFFFFF:
        raise ValidationError("VarInt value out of range 0 to 4,294,967,295")
    raw = buf._buf
    if value < 0x80:
        raw.append(value)
        return
    while value > 0x7F:
        raw.append((value & 0x7F) | 0x80)
        value >>= 7
    raw.append(value)


def _read_varint(reader: Reader) -> int:
    """
    Read a 32-bit LEB128 integer from *reader*.

    Parameters
    ----------
    reader : Reader
        Source reader.

    Returns
    -------
    int
        The deserialized non-negative integer.

    Raises
    ------
    UnpackError
        If the varint is overlong, truncated, or exceeds 32-bit maximum.
    """
    data = reader._data
    pos = reader._pos
    n = len(data)
    if pos >= n:
        raise UnpackError(f"No bytes left at offset {pos}")
    b = data[pos]
    if b < 0x80:
        reader._pos = pos + 1
        return b
    result = b & 0x7F
    pos += 1
    shift = 7
    while True:
        if shift > 28:
            raise UnpackError("VarInt exceeds 32-bit maximum")
        if pos >= n:
            raise UnpackError(f"No bytes left at offset {pos}")
        byte = data[pos]
        pos += 1
        if byte == 0:
            raise UnpackError("Overlong VarInt encoding")
        result |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            if result > 0xFFFFFFFF:
                raise UnpackError("VarInt exceeds 32-bit maximum")
            reader._pos = pos
            return result
        shift += 7


def _varint_size(value: int) -> int:
    """
    Return the LEB128 byte length of *value*.

    Parameters
    ----------
    value : int
        Non-negative 32-bit integer

    Returns
    -------
    int
        Number of bytes (1-5).

    Raises
    ------
    ValidationError
        If *value* is negative or exceeds ``0xFFFFFFFF``.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"Expected int, got {type(value).__name__}")
    if value < 0 or value > 0xFFFFFFFF:
        raise ValidationError("VarInt value out of range 0 to 4,294,967,295")
    if value == 0:
        return 1
    n = 0
    v = value
    while v:
        v >>= 7
        n += 1
    return n


class VarInt(Field):
    """
    Variable-length unsigned integer (LEB128 encoding).

    Uses 1-5 bytes depending on magnitude.
    """

    __slots__ = ()

    min_size: int = 1
    max_size: int = 5

    def validate(self, value: Any) -> None:
        """
        Validate a non-negative integer.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If the value is not a valid non-negative 32-bit integer.
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError(f"Expected int, got {type(value).__name__}")
        if value < 0:
            raise ValidationError("VarInt cannot be negative")
        if value > 0xFFFFFFFF:
            raise ValidationError("VarInt value exceeds 32-bit maximum")

    def write(self, buf: Buffer, value: int) -> None:
        """
        Serialize using LEB128 encoding.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : int
            Non-negative integer.
        """
        _write_varint(buf, value)

    def read(self, reader: Reader) -> int:
        """
        Deserialize a LEB128-encoded integer.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        int
            The deserialized non-negative integer.
        """
        return _read_varint(reader)

    def size_of(self, value: int) -> int:
        """
        Exact byte size of *value* in LEB128.

        Parameters
        ----------
        value : int
            Non-negative integer.

        Returns
        -------
        int
            Number of bytes (1-5).

        Raises
        ------
        ValidationError
            If *value* is negative or exceeds ``0xFFFFFFFF``.
        """
        return _varint_size(value)


class SVarInt(Field):
    """
    Signed variable-length integer (ZigZag + LEB128, 32-bit signed).

    Encodes small negative and positive integers compactly: 0, -1, 1 each take 1 byte
    (up to 5 bytes for -2,147,483,648 to 2,147,483,647).
    """

    __slots__ = ()

    min_size: int = 1
    max_size: int = 5

    @staticmethod
    def _zigzag_encode(value: int) -> int:
        """
        ZigZag encode a signed integer to an unsigned integer.

        Parameters
        ----------
        value : int
            Signed integer.
        """
        return ((value << 1) ^ (value >> 31)) & 0xFFFFFFFF

    @staticmethod
    def _zigzag_decode(value: int) -> int:
        """
        ZigZag decode an unsigned integer to a signed integer.

        Parameters
        ----------
        value : int
            Unsigned integer.
        """
        return (value >> 1) ^ -(value & 1)

    def validate(self, value: Any) -> None:
        """
        Validate that the value is a signed 32-bit integer.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If the value is not an integer or falls outside the signed 32-bit range.
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError(f"Expected int, got {type(value).__name__}")
        if value < -0x80000000 or value > 0x7FFFFFFF:
            raise ValidationError(
                "SVarInt value out of range -2,147,483,648 to 2,147,483,647"
            )

    def write(self, buf: Buffer, value: int) -> None:
        """
        Serialize a 32-bit signed integer using ZigZag + LEB128.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : int
            Signed 32-bit integer to serialize.
        """
        _write_varint(buf, self._zigzag_encode(value))

    def read(self, reader: Reader) -> int:
        """
        Deserialize a ZigZag + LEB128 signed integer.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        int
            Decoded signed 32-bit integer.
        """
        return self._zigzag_decode(_read_varint(reader))

    def size_of(self, value: int) -> int:
        """
        Exact byte size of *value* in ZigZag + LEB128 (1-5 bytes).

        Parameters
        ----------
        value : int
            Signed 32-bit integer to calculate the serialized size of.

        Returns
        -------
        int
            Serialized size in bytes (1-5).
        """
        return _varint_size(self._zigzag_encode(value))


class Bool(Field):
    """
    Boolean field stored as a single byte (``0x00`` / ``0x01``).

    Accepts both ``bool`` and ``int`` types on input.
    """

    __slots__ = ()

    min_size: int = 1
    max_size: int = 1

    def validate(self, value: Any) -> None:
        """
        Validate that a value is an integer or boolean.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If the value is neither bool nor int.
        """
        if not isinstance(value, (bool, int)):
            raise ValidationError(f"Expected bool or int, got {type(value).__name__}")

    def write(self, buf: Buffer, value: Any) -> None:
        """
        Serialize the boolean.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : bool | int
            Truthy/falsy value.
        """
        buf.write_byte(0x01 if value else 0x00)

    def read(self, reader: Reader) -> bool:
        """
        Deserialize a boolean.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        bool
            The deserialized boolean value.

        Raises
        ------
        UnpackError
            If the byte is not ``0x00`` or ``0x01``.
        """
        byte = reader.read_byte()
        if byte not in (0, 1):
            raise UnpackError(
                f"Invalid Bool byte: 0x{byte:02x} (expected 0x00 or 0x01)"
            )
        return byte == 1


class _FloatField(Field):
    """
    Base for fixed-width float fields.

    Parameters
    ----------
    fmt : str
        ``struct`` format string (e.g. ``"!e"``, ``"!f"``).
    size : int
        Byte width.
    """

    __slots__ = ("_fmt", "_struct", "_size", "min_size", "max_size")

    def __init__(self, fmt: str, size: int) -> None:
        self._fmt = fmt
        self._struct = struct.Struct(fmt)
        self._size = size
        self.min_size = size
        self.max_size = size

    def validate(self, value: Any) -> None:
        """
        Validate a numeric value.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If the value is not numeric or overflows the float format.
        """
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValidationError(f"Expected int or float, got {type(value).__name__}")
        try:
            self._struct.pack(value)
        except (OverflowError, struct.error) as exc:
            raise ValidationError(
                f"Value out of range for {type(self).__name__}"
            ) from exc

    def write(self, buf: Buffer, value: float) -> None:
        """
        Serialize the float.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : float
            Numeric value.
        """
        buf._buf.extend(self._struct.pack(value))

    def read(self, reader: Reader) -> float:
        """
        Deserialize a float.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        float
            The deserialized floating-point value.
        """
        pos = reader._pos
        end = pos + self._size
        data = reader._data
        if end > len(data):
            raise UnpackError(
                f"Need {self._size} bytes at offset {pos}, "
                f"but only {len(data) - pos} remain"
            )
        reader._pos = end
        return float(self._struct.unpack_from(data, pos)[0])


class Float16(_FloatField):
    """Half-precision (16-bit) float field (2 bytes)."""

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__("!e", 2)


class Float32(_FloatField):
    """Single-precision (32-bit) float field (4 bytes)."""

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__("!f", 4)


class Str(Field):
    """
    Variable-length UTF-8 string with varint length prefix.

    Use ``Str[max_bytes]`` to constrain the maximum encoded size.

    Examples
    --------
    >>> tag: Str             # unlimited
    >>> short: Str[32]       # max 32 UTF-8 bytes
    """

    __slots__ = ()

    min_size: int = 1
    max_size: int | float = float("inf")

    _max_bytes: int | None = None

    @classmethod
    @functools.lru_cache(maxsize=256, typed=True)
    def __class_getitem__(cls, max_bytes: int) -> type[Str]:
        """
        Create a size-constrained ``Str`` variant.

        Parameters
        ----------
        max_bytes : int
            Maximum number of UTF-8 bytes allowed.

        Returns
        -------
        type[Str]
            A new ``Str`` subclass with the constraint applied.

        Raises
        ------
        TypeError
            If *max_bytes* is not an integer.
        ValueError
            If *max_bytes* is negative or exceeds 4,294,967,295.
        """
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
            raise TypeError(
                f"Str[...] size must be int, got {type(max_bytes).__name__}"
            )
        if max_bytes < 0 or max_bytes > 0xFFFFFFFF:
            raise ValueError(
                f"Str[...] size must be in range 0 to 4,294,967,295, got {max_bytes}"
            )
        ns: dict[str, Any] = {
            "__slots__": (),
            "_max_bytes": max_bytes,
            "min_size": 1,
            "max_size": _varint_size(max_bytes) + max_bytes,
        }
        return type(f"Str[{max_bytes}]", (cls,), ns)

    def validate(self, value: Any) -> None:
        """
        Validate a string value.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If the value is not a string, contains invalid UTF-8 characters or exceeds
            the maximum byte limit.
        """
        if not isinstance(value, str):
            raise ValidationError(f"Expected str, got {type(value).__name__}")
        if value.isascii():
            if self._max_bytes is not None and len(value) > self._max_bytes:
                raise ValidationError(
                    f"String encodes to {len(value)} bytes, "
                    f"exceeds limit of {self._max_bytes}"
                )
            return
        try:
            encoded = value.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValidationError("String contains invalid UTF-8 characters") from exc
        if self._max_bytes is not None and len(encoded) > self._max_bytes:
            raise ValidationError(
                f"String encodes to {len(encoded)} bytes, "
                f"exceeds limit of {self._max_bytes}"
            )

    def write(self, buf: Buffer, value: str) -> None:
        """
        Serialize the string with varint length prefix.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : str
            String value.
        """
        encoded = value.encode("utf-8")
        _write_varint(buf, len(encoded))
        buf.write(encoded)

    def read(self, reader: Reader) -> str:
        """
        Deserialize a varint-prefixed string.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        str
            The decoded UTF-8 string.

        Raises
        ------
        UnpackError
            If the data contains invalid UTF-8 bytes.
        """
        length = _read_varint(reader)
        if self._max_bytes is not None and length > self._max_bytes:
            raise UnpackError(
                f"String length {length} exceeds {type(self).__name__} "
                f"limit of {self._max_bytes} bytes"
            )
        data = reader.read(length)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UnpackError(f"Invalid UTF-8 in {type(self).__name__}") from exc

    def size_of(self, value: str) -> int:
        """
        Byte size including varint length prefix.

        Parameters
        ----------
        value : str
            String value.

        Returns
        -------
        int
            Total encoded byte size (length prefix + UTF-8 payload).
        """
        n = len(value.encode("utf-8"))
        return _varint_size(n) + n


class FixedStr(Field):
    """
    Fixed-width UTF-8 string field (zero-padded).

    Trailing NUL bytes (``\\x00``) are stripped on read, so strings ending in NUL bytes
    will not preserve those trailing NULs.

    Must be parameterized: ``FixedStr[size]``.

    Examples
    --------
    >>> code: FixedStr[4]    # exactly 4 bytes
    """

    __slots__ = ()

    _size: int = 0
    _requires_params: bool = True

    @classmethod
    @functools.lru_cache(maxsize=256, typed=True)
    def __class_getitem__(cls, size: int) -> type[FixedStr]:
        """
        Create a fixed-width string field type.

        Parameters
        ----------
        size : int
            Fixed byte width.

        Returns
        -------
        type[FixedStr]
            A new ``FixedStr`` subclass of width *size*.

        Raises
        ------
        TypeError
            If *size* is not an integer.
        ValueError
            If *size* is not positive.
        """
        if isinstance(size, bool) or not isinstance(size, int):
            raise TypeError(
                f"FixedStr[...] size must be int, got {type(size).__name__}"
            )
        if size <= 0:
            raise ValueError(f"FixedStr[...] size must be > 0, got {size}")
        ns: dict[str, Any] = {
            "__slots__": (),
            "_size": size,
            "_requires_params": False,
            "min_size": size,
            "max_size": size,
        }
        return type(f"FixedStr[{size}]", (cls,), ns)

    def validate(self, value: Any) -> None:
        """
        Validate a string fits in the fixed width.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If the value is not a string, contains invalid UTF-8 characters or exceeds
            the maximum byte limit.
        """
        if not isinstance(value, str):
            raise ValidationError(f"Expected str, got {type(value).__name__}")
        if value.isascii():
            if len(value) > self._size:
                raise ValidationError(
                    f"String encodes to {len(value)} bytes, "
                    f"exceeds fixed size {self._size}"
                )
            return
        try:
            encoded = value.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValidationError("String contains invalid UTF-8 characters") from exc
        if len(encoded) > self._size:
            raise ValidationError(
                f"String encodes to {len(encoded)} bytes, "
                f"exceeds fixed size {self._size}"
            )

    def write(self, buf: Buffer, value: str) -> None:
        """
        Serialize zero-padded to exactly ``_size`` bytes.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : str
            String value.
        """
        encoded = value.encode("utf-8")
        buf.write(encoded.ljust(self._size, b"\x00"))

    def read(self, reader: Reader) -> str:
        """
        Deserialize a fixed-width string (strips NUL bytes).

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        str
            The decoded UTF-8 string with trailing NUL bytes removed.

        Raises
        ------
        UnpackError
            If the data contains invalid UTF-8 bytes.
        """
        data = reader.read(self._size)
        try:
            return data.rstrip(b"\x00").decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UnpackError(f"Invalid UTF-8 in {type(self).__name__}") from exc


class RawBytes(Field):
    """Variable-length byte sequence with varint length prefix."""

    __slots__ = ()

    min_size: int = 1
    max_size: int | float = float("inf")

    def validate(self, value: Any) -> None:
        """
        Validate a bytes value.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If the value is not bytes.
        """
        if not isinstance(value, bytes):
            raise ValidationError(f"Expected bytes, got {type(value).__name__}")

    def write(self, buf: Buffer, value: bytes) -> None:
        """
        Serialize with varint length prefix.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : bytes
            Byte data.
        """
        _write_varint(buf, len(value))
        buf.write(value)

    def read(self, reader: Reader) -> bytes:
        """
        Deserialize a varint-prefixed byte sequence.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        bytes
            The deserialized byte sequence.
        """
        length = _read_varint(reader)
        return reader.read(length)


class FixedBytes(Field):
    """
    Fixed-width byte field (zero-padded).

    Trailing NUL bytes are preserved on read.

    Must be parameterized: ``FixedBytes[size]``.
    """

    __slots__ = ()

    _size: int = 0
    _requires_params: bool = True

    @classmethod
    @functools.lru_cache(maxsize=256, typed=True)
    def __class_getitem__(cls, size: int) -> type[FixedBytes]:
        """
        Create a fixed-width bytes field type.

        Parameters
        ----------
        size : int
            Fixed byte width.

        Returns
        -------
        type[FixedBytes]
            A new ``FixedBytes`` subclass of width *size*.

        Raises
        ------
        TypeError
            If *size* is not an integer.
        ValueError
            If *size* is not positive.
        """
        if isinstance(size, bool) or not isinstance(size, int):
            raise TypeError(
                f"FixedBytes[...] size must be int, got {type(size).__name__}"
            )
        if size <= 0:
            raise ValueError(f"FixedBytes[...] size must be > 0, got {size}")
        ns: dict[str, Any] = {
            "__slots__": (),
            "_size": size,
            "_requires_params": False,
            "min_size": size,
            "max_size": size,
        }
        return type(f"FixedBytes[{size}]", (cls,), ns)

    def validate(self, value: Any) -> None:
        """
        Validate that bytes fit in the fixed width.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If the data is too long or not bytes.
        """
        if not isinstance(value, bytes):
            raise ValidationError(f"Expected bytes, got {type(value).__name__}")
        if len(value) > self._size:
            raise ValidationError(
                f"Data is {len(value)} bytes, exceeds fixed size {self._size}"
            )

    def write(self, buf: Buffer, value: bytes) -> None:
        """
        Serialize zero-padded to exactly ``_size`` bytes.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : bytes
            Byte data.
        """
        buf.write(value.ljust(self._size, b"\x00"))

    def read(self, reader: Reader) -> bytes:
        """
        Deserialize exactly ``_size`` bytes.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        bytes
            The raw fixed-width byte slice.
        """
        return reader.read(self._size)


class _EnumField(Field):
    """
    Base for enum fields backed by a fixed-width integer.

    Parameters
    ----------
    enum_cls : type[IntEnum]
        An :class:`~enum.IntEnum` subclass.
    fmt : str
        ``struct`` format character.
    size : int
        Byte width.
    """

    __slots__ = (
        "_enum_cls",
        "_fmt",
        "_struct",
        "_size",
        "_lo",
        "_hi",
        "_value_map",
        "min_size",
        "max_size",
    )

    def __init__(self, enum_cls: type[IntEnum], fmt: str, size: int) -> None:
        self._enum_cls = enum_cls
        self._fmt = f"!{fmt}"
        self._struct = struct.Struct(self._fmt)
        self._size = size
        self._lo = 0
        self._hi = (1 << (size * 8)) - 1
        value_map: dict[int, IntEnum] = {}
        for m in enum_cls:
            value_map.setdefault(int(m.value), m)
        self._value_map = value_map
        self.min_size = size
        self.max_size = size

    def validate(self, value: Any) -> None:
        """
        Validate an enum or integer value.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If the value is not numeric or out of range.
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError(
                f"Expected int or {self._enum_cls.__name__}, got {type(value).__name__}"
            )
        if value < self._lo or value > self._hi:
            raise ValidationError(
                f"Value {value} out of range {self._lo} to {self._hi} "
                f"for {type(self).__name__}"
            )

    def write(self, buf: Buffer, value: int) -> None:
        """
        Serialize the enum/int value.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : int
            Integer value of the enum member.
        """
        if self._size == 1:
            buf._buf.append(int(value))
        else:
            buf._buf.extend(self._struct.pack(int(value)))

    def read(self, reader: Reader) -> int:
        """
        Deserialize an enum value with fallback.

        Returns the enum member if the value is known, otherwise
        returns the raw integer.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        int
            The matching enum member, or the raw integer if unknown.

        Raises
        ------
        UnpackError
            If fewer than ``_size`` bytes remain in *reader*.
        """
        if self._size == 1:
            val = reader.read_byte()
        else:
            pos = reader._pos
            end = pos + self._size
            data = reader._data
            if end > len(data):
                raise UnpackError(
                    f"Need {self._size} bytes at offset {pos}, "
                    f"but only {len(data) - pos} remain"
                )
            reader._pos = end
            val = self._struct.unpack_from(data, pos)[0]
        return self._value_map.get(val, val)


class Enum8(Field):
    """
    8-bit enum field. Must be parameterized: ``Enum8[MyEnum]``.

    Examples
    --------
    >>> class Color(IntEnum):
    ...     RED = 0
    ...     GREEN = 1
    >>> color: Enum8[Color]
    """

    __slots__ = ()

    _requires_params: bool = True

    @classmethod
    @functools.lru_cache(maxsize=256, typed=True)
    def __class_getitem__(cls, enum_cls: type[IntEnum]) -> type[_EnumField]:
        """
        Create an 8-bit enum field type.

        Parameters
        ----------
        enum_cls : type[IntEnum]
            An :class:`~enum.IntEnum` subclass.

        Returns
        -------
        type[_EnumField]
            A new 8-bit enum field subclass bound to *enum_cls*.

        Raises
        ------
        TypeError
            If *enum_cls* is not an :class:`~enum.IntEnum` subclass.
        ValueError
            If any enum member is out of range 0 to 255.
        """
        if not (isinstance(enum_cls, type) and issubclass(enum_cls, IntEnum)):
            raise TypeError(
                f"Enum8[...] requires an IntEnum subclass, got {enum_cls!r}"
            )
        for member in enum_cls:
            if not (0 <= int(member) <= 0xFF):
                raise ValueError(
                    f"Enum8[...] member {enum_cls.__name__}.{member.name}="
                    f"{int(member)} out of range 0 to 255"
                )
        ns: dict[str, Any] = {"__slots__": (), "_requires_params": False}
        klass = type(f"Enum8[{enum_cls.__name__}]", (_EnumField,), ns)
        _original_init = _EnumField.__init__

        def _init(self) -> None:
            _original_init(self, enum_cls, "B", 1)

        klass.__init__ = _init
        return klass


class Enum16(Field):
    """
    16-bit enum field. Must be parameterized: ``Enum16[MyEnum]``.

    Examples
    --------
    >>> class Status(IntEnum):
    ...     OK = 200
    ...     NOT_FOUND = 404
    >>> status: Enum16[Status]
    """

    __slots__ = ()

    _requires_params: bool = True

    @classmethod
    @functools.lru_cache(maxsize=256, typed=True)
    def __class_getitem__(cls, enum_cls: type[IntEnum]) -> type[_EnumField]:
        """
        Create a 16-bit enum field type.

        Parameters
        ----------
        enum_cls : type[IntEnum]
            An :class:`~enum.IntEnum` subclass.

        Returns
        -------
        type[_EnumField]
            A new 16-bit enum field subclass bound to *enum_cls*.

        Raises
        ------
        TypeError
            If *enum_cls* is not an :class:`~enum.IntEnum` subclass.
        ValueError
            If any enum member is out of range 0 to 65,535.
        """
        if not (isinstance(enum_cls, type) and issubclass(enum_cls, IntEnum)):
            raise TypeError(
                f"Enum16[...] requires an IntEnum subclass, got {enum_cls!r}"
            )
        for member in enum_cls:
            if not (0 <= int(member) <= 0xFFFF):
                raise ValueError(
                    f"Enum16[...] member {enum_cls.__name__}.{member.name}="
                    f"{int(member)} out of range 0 to 65,535"
                )
        ns: dict[str, Any] = {"__slots__": (), "_requires_params": False}
        klass = type(f"Enum16[{enum_cls.__name__}]", (_EnumField,), ns)
        _original_init = _EnumField.__init__

        def _init(self) -> None:
            _original_init(self, enum_cls, "H", 2)

        klass.__init__ = _init
        return klass


class Maybe(Field):
    """
    Optional field: 1 byte presence flag + inner field if present.

    ``None`` encodes as ``0x00`` (1 byte), a present value encodes as ``0x01`` + the
    inner field's bytes.

    Must be parameterized: ``Maybe[UInt32]``.
    """

    __slots__ = ()

    _inner_cls: type[Field] | None = None
    _requires_params: bool = True

    @classmethod
    @functools.lru_cache(maxsize=256, typed=True)
    def __class_getitem__(cls, inner: type[Field]) -> type[Maybe]:
        """
        Create an optional wrapper for *inner*.

        Parameters
        ----------
        inner : type[Field]
            The inner field type.

        Returns
        -------
        type[Maybe]
            A new ``Maybe`` subclass wrapping *inner*.

        Raises
        ------
        TypeError
            If *inner* is not a ``Field`` subclass or requires parameters.
        """
        if not (isinstance(inner, type) and issubclass(inner, Field)):
            raise TypeError(f"Maybe[...] requires a Field subclass, got {inner!r}")
        if getattr(inner, "_requires_params", False):
            raise TypeError(
                f"Maybe[...] inner field {inner.__name__} must be parameterized"
            )
        if issubclass(inner, Maybe):
            raise TypeError(
                "Maybe[Maybe[...]] is not supported; nested None is ambiguous"
            )
        inner_inst = inner()
        ns: dict[str, Any] = {
            "__slots__": (),
            "_inner_cls": inner,
            "_inner": inner_inst,
            "_requires_params": False,
            "min_size": 1,
            "max_size": 1 + inner_inst.max_size,
        }
        return type(f"Maybe[{inner.__name__}]", (cls,), ns)

    def validate(self, value: Any) -> None:
        """
        Validate ``None`` or a valid inner value.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If the value is not None and fails inner validation
        """
        if value is not None:
            self._inner.validate(value)

    def write(self, buf: Buffer, value: Any) -> None:
        """
        Serialize with presence byte.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : Any
            ``None`` or inner value.
        """
        if value is None:
            buf.write_byte(0x00)
        else:
            buf.write_byte(0x01)
            self._inner.write(buf, value)

    def read(self, reader: Reader) -> Any:
        """
        Deserialize with presence byte.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        Any
            ``None`` if absent, otherwise the inner value.
        """
        flag = reader.read_byte()
        if flag == 0x00:
            return None
        if flag == 0x01:
            return self._inner.read(reader)
        raise UnpackError(
            f"Invalid Maybe presence byte: {flag:#04x} (expected 0x00 or 0x01)"
        )


class BitFlags(Field):
    """
    Named boolean flags packed into a single byte (up to 8 flags).

    Must be parameterized: ``BitFlags["flag1", "flag2", ...]``.

    Accepts either a ``dict[str, bool]`` or an ``int`` bitmask.

    Examples
    --------
    >>> perms: BitFlags["read", "write", "exec"]
    """

    __slots__ = ()

    _flag_names: tuple[str, ...] = ()
    _requires_params: bool = True

    @classmethod
    @functools.lru_cache(maxsize=256, typed=True)
    def __class_getitem__(cls, names: str | tuple[str, ...]) -> type[BitFlags]:
        """
        Create a BitFlags type with named flags.

        Parameters
        ----------
        names : str | tuple[str, ...]
            Flag names (1 to 8 non-empty strings). A single string becomes a 1-flag
            type.

        Returns
        -------
        type[BitFlags]
            A new ``BitFlags`` subclass configured with *names*.

        Raises
        ------
        TypeError
            If *names* is not a string or tuple of strings.
        ValueError
            If the number of flags is not between 1 and 8.
        """
        if isinstance(names, str):
            names = (names,)
        if not isinstance(names, tuple) or not all(
            isinstance(n, str) and n for n in names
        ):
            raise TypeError("BitFlags[...] requires 1 to 8 non-empty flag name strings")
        if not (1 <= len(names) <= 8):
            raise ValueError(f"BitFlags[...] supports 1 to 8 flags, got {len(names)}")
        if len(set(names)) != len(names):
            raise ValueError("BitFlags[...] flag names must be unique")
        ns: dict[str, Any] = {
            "__slots__": (),
            "_flag_names": names,
            "_requires_params": False,
            "min_size": 1,
            "max_size": 1,
        }
        label = ", ".join(f'"{n}"' for n in names)
        return type(f"BitFlags[{label}]", (cls,), ns)

    def validate(self, value: Any) -> None:
        """
        Validate flags dict or int bitmask.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If the value is not a dict or int, contains unknown flags, or has invalid
            types. Also raises if the int is out of range for the number of flags.
        """
        if isinstance(value, dict):
            allowed = set(self._flag_names)
            unknown = set(value.keys()) - allowed
            if unknown:
                raise ValidationError(f"Unknown flags: {unknown}")
            for k, v in value.items():
                if not isinstance(v, (bool, int)):
                    raise ValidationError(
                        f"Flag {k!r} must be bool or int, got {type(v).__name__}"
                    )
        elif isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError(f"Expected dict or int, got {type(value).__name__}")
        else:
            max_mask = (1 << len(self._flag_names)) - 1 if self._flag_names else 0xFF
            if value < 0 or value > max_mask:
                raise ValidationError(f"Bitmask {value} out of range 0 to {max_mask}")

    def write(self, buf: Buffer, value: dict[str, bool] | int) -> None:
        """
        Serialize flags to a single bitmask byte.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : dict[str, bool] | int
            Flag values.
        """
        if isinstance(value, int):
            buf.write_byte(value)
        else:
            result = 0
            for i, name in enumerate(self._flag_names):
                if value.get(name, False):
                    result |= 1 << i
            buf.write_byte(result)

    def read(self, reader: Reader) -> dict[str, bool]:
        """
        Deserialize a bitmask byte to named flags.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        dict[str, bool]
            Flag name -> boolean mapping.

        Raises
        ------
        UnpackError
            If unused high bits are non-zero
        """
        byte = reader.read_byte()
        if self._flag_names and (byte >> len(self._flag_names)):
            raise UnpackError(
                f"{type(self).__name__} contains non-zero unused bits: 0x{byte:02x}"
            )
        return {name: bool(byte & (1 << i)) for i, name in enumerate(self._flag_names)}


class Bits(Field):
    """
    Unsigned N-bit integer field packed into ``ceil(N / 8)`` big-endian bytes.

    Must be parameterized with a bit width 1 to 64: ``Bits[4]``
    """

    __slots__ = ()

    _bit_width: int = 0
    _max_val: int = 0
    _requires_params: bool = True

    @classmethod
    @functools.lru_cache(maxsize=64, typed=True)
    def __class_getitem__(cls, width: int) -> type[Bits]:
        """
        Create a ``Bits`` type with the given bit width.

        Parameters
        ----------
        width : int
            Bit width between 1 and 64 (inclusive).

        Returns
        -------
        type[Bits]
            A new ``Bits`` subclass configured for *width* bits.

        Raises
        ------
        TypeError
            If *width* is not an ``int``.
        ValueError
            If *width* is not between 1 and 64.
        """
        if isinstance(width, bool) or not isinstance(width, int):
            raise TypeError(f"Bits[...] width must be int, got {type(width).__name__}")
        if not (1 <= width <= 64):
            raise ValueError(f"Bits[...] width must be 1 to 64, got {width}")
        nbytes = (width + 7) // 8
        ns: dict[str, Any] = {
            "__slots__": (),
            "_bit_width": width,
            "_max_val": (1 << width) - 1,
            "_requires_params": False,
            "min_size": nbytes,
            "max_size": nbytes,
        }
        return type(f"Bits[{width}]", (cls,), ns)

    def validate(self, value: Any) -> None:
        """
        Validate an unsigned integer fits in the configured bit width.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If *value* is not an ``int`` or is outside range 0 to 2**width - 1.
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError(f"Expected int, got {type(value).__name__}")
        if value < 0 or value > self._max_val:
            raise ValidationError(
                f"{type(self).__name__} value {value} out of range 0 to {self._max_val}"
            )

    def write(self, buf: Buffer, value: int) -> None:
        """
        Serialize the unsigned N-bit integer in big-endian byte order.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : int
            Unsigned integer to write.
        """
        buf.write(value.to_bytes(self.min_size, "big"))

    def read(self, reader: Reader) -> int:
        """
        Deserialize an unsigned N-bit integer.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        int
            The deserialized unsigned integer.

        Raises
        ------
        UnpackError
            If bytes are truncated or the value exceeds the configured bit width.
        """
        val = int.from_bytes(reader.read(self.min_size), "big")
        if val > self._max_val:
            raise UnpackError(
                f"{type(self).__name__} value exceeds "
                f"{self._bit_width}-bit maximum {self._max_val}"
            )
        return val


class BitStruct(Field):
    """
    Pack multiple named unsigned bit-fields into the minimum number of bytes.

    Must be parameterized with ``(name, bits)`` pairs::

        settings: BitStruct[("mode", 3), ("active", 1), ("level", 4)] # 1 byte
    """

    __slots__ = ()

    _layout: tuple[tuple[str, int], ...] = ()
    _total_bits: int = 0
    _requires_params: bool = True

    @classmethod
    @functools.lru_cache(maxsize=256)
    def _build_type(cls, items: tuple[tuple[str, int], ...]) -> type[BitStruct]:
        """
        Construct and cache a configured ``BitStruct`` subclass.

        Parameters
        ----------
        items : tuple[tuple[str, int], ...]
            Validated ``(name, bit_width)`` layout pairs.

        Returns
        -------
        type[BitStruct]
            A new ``BitStruct`` subclass configured with *items*.
        """
        total_bits = sum(w for _, w in items)
        nbytes = (total_bits + 7) // 8
        label = ", ".join(f'("{n}", {w})' for n, w in items)
        layout_map = dict(items)
        bit_specs = []
        offset = 0
        for name, width in items:
            bit_specs.append((name, offset, (1 << width) - 1, width))
            offset += width
        ns: dict[str, Any] = {
            "__slots__": (),
            "_layout": items,
            "_layout_map": layout_map,
            "_layout_keys": frozenset(layout_map),
            "_bit_specs": tuple(bit_specs),
            "_total_bits": total_bits,
            "_requires_params": False,
            "min_size": nbytes,
            "max_size": nbytes,
        }
        return type(f"BitStruct[{label}]", (cls,), ns)

    @classmethod
    def __class_getitem__(
        cls, spec: tuple[str, int] | tuple[tuple[str, int], ...]
    ) -> type[BitStruct]:
        """
        Create a ``BitStruct`` type from ``(name, bit_width)`` pairs.

        Parameters
        ----------
        spec : tuple[str, int] | tuple[tuple[str, int], ...]
            One or more ``(name, bits)`` tuples where *name* is a unique non-empty
            string and *bits* is an ``int`` between ``1`` and ``32``.

        Returns
        -------
        type[BitStruct]
            A new ``BitStruct`` subclass configured with the given layout.

        Raises
        ------
        TypeError
            If *spec* or any entry does not match ``(str, int)``.
        ValueError
            If field names are duplicated or any bit width is outside range 1 to 32.
        """
        if (
            isinstance(spec, tuple)
            and len(spec) == 2
            and isinstance(spec[0], str)
            and isinstance(spec[1], int)
            and not isinstance(spec[1], bool)
        ):
            items: tuple[tuple[str, int], ...] = (spec,)
        elif isinstance(spec, tuple) and len(spec) >= 1:
            items = spec
        else:
            raise TypeError(
                "BitStruct[...] requires one or more (name, bit_width) tuples"
            )

        seen: set[str] = set()
        for item in items:
            if (
                not isinstance(item, tuple)
                or len(item) != 2
                or not isinstance(item[0], str)
                or not item[0]
                or isinstance(item[1], bool)
                or not isinstance(item[1], int)
            ):
                raise TypeError(
                    "Each BitStruct[...] entry must be (non_empty_str, int_bits)"
                )
            name, width = item
            if name in seen:
                raise ValueError(f"Duplicate BitStruct field name: {name!r}")
            if not (1 <= width <= 32):
                raise ValueError(
                    f"BitStruct field {name!r} width must be in range 1 to 32, "
                    f"got {width}"
                )
            seen.add(name)

        return cls._build_type(items)

    def validate(self, value: Any) -> None:
        """
        Validate a dictionary of named bit-field values.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If *value* is not a ``dict``, contains unknown keys, has invalid types, or
            any field value exceeds its configured bit width.
        """
        if not isinstance(value, dict):
            raise ValidationError(f"Expected dict, got {type(value).__name__}")
        if not (value.keys() <= self._layout_keys):
            unknown = value.keys() - self._layout_keys
            raise ValidationError(f"Unknown BitStruct fields: {unknown}")
        layout_map = self._layout_map
        for k, v in value.items():
            width = layout_map[k]
            if isinstance(v, bool):
                if width != 1:
                    raise ValidationError(
                        f"BitStruct field {k!r} expects int, got bool"
                    )
            elif not isinstance(v, int):
                raise ValidationError(
                    f"BitStruct field {k!r} expects int, got {type(v).__name__}"
                )
            iv = int(v)
            max_v = (1 << width) - 1
            if iv < 0 or iv > max_v:
                raise ValidationError(
                    f"BitStruct field {k!r} value {iv} out of range 0 to {max_v}"
                )

    def write(self, buf: Buffer, value: dict[str, int]) -> None:
        """
        Pack named bit-fields LSB-first into ``ceil(total_bits / 8)`` little-endian
        bytes.

        Omitted fields default to 0.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : dict[str, int]
            Field name -> value mapping.
        """
        acc = 0
        for name, offset, mask, _ in self._bit_specs:
            v = value.get(name, 0)
            if v:
                acc |= (int(v) & mask) << offset
        buf._buf.extend(acc.to_bytes(self.min_size, "little"))

    def read(self, reader: Reader) -> dict[str, int]:
        """
        Deserialize packed bit-fields.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        dict[str, int]
            Field name -> unsigned integer mapping.

        Raises
        ------
        UnpackError
            If bytes are truncated or unused high padding bits are non-zero.
        """
        acc = int.from_bytes(reader.read(self.min_size), "little")
        if acc >> self._total_bits:
            raise UnpackError("BitStruct contains non-zero padding bits")
        return {
            name: (acc >> offset) & mask for name, offset, mask, _ in self._bit_specs
        }


class UUID(Field):
    """128-bit UUID stored as 16 raw bytes (:class:`uuid.UUID`)."""

    __slots__ = ()

    min_size: int = 16
    max_size: int = 16

    def validate(self, value: Any) -> None:
        """
        Validate that *value* is a :class:`uuid.UUID`.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If *value* is not a :class:`uuid.UUID`.
        """
        if not isinstance(value, uuid.UUID):
            raise ValidationError(f"Expected UUID, got {type(value).__name__}")

    def write(self, buf: Buffer, value: uuid.UUID) -> None:
        """
        Serialize a UUID as 16 raw bytes.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : uuid.UUID
            UUID instance to write.
        """
        buf.write(value.bytes)

    def read(self, reader: Reader) -> uuid.UUID:
        """
        Deserialize 16 raw bytes into a :class:`uuid.UUID`.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        uuid.UUID
            The deserialized UUID.
        """
        return uuid.UUID(bytes=reader.read(16))


class Timestamp32(Field):
    """
    4-byte unsigned UTC Unix epoch timestamp (1970-01-01 to 2106-02-07).

    Requires a timezone-aware :class:`datetime.datetime` on input and returns a UTC
    :class:`datetime.datetime` (whole-second precision) on unpack.
    """

    __slots__ = ()

    min_size: int = 4
    max_size: int = 4

    _struct: struct.Struct = struct.Struct("!I")

    def validate(self, value: Any) -> None:
        """
        Validate a timezone-aware :class:`datetime.datetime` within 32-bit epoch range.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If *value* is not a timezone-aware ``datetime`` or its epoch is out of
            range.
        """
        if not isinstance(value, datetime):
            raise ValidationError(f"Expected datetime, got {type(value).__name__}")
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValidationError("Timestamp32 requires a timezone-aware datetime")
        raw_ts = value.timestamp()
        if raw_ts < 0 or raw_ts > 0xFFFFFFFF:
            raise ValidationError(
                f"Timestamp32 epoch {raw_ts} out of range 0 to 4,294,967,295"
            )

    def write(self, buf: Buffer, value: datetime) -> None:
        """
        Serialize a timezone-aware datetime as a big-endian 4-byte unsigned epoch.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : datetime.datetime
            Timezone-aware datetime to write.
        """
        buf._buf.extend(self._struct.pack(int(value.timestamp())))

    def read(self, reader: Reader) -> datetime:
        """
        Deserialize a big-endian 4-byte unsigned epoch into a UTC datetime.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        datetime.datetime
            UTC timezone-aware datetime (whole-second precision).
        """
        pos = reader._pos
        end = pos + 4
        data = reader._data
        if end > len(data):
            raise UnpackError(
                f"Need 4 bytes at offset {pos}, " f"but only {len(data) - pos} remain"
            )
        reader._pos = end
        ts = self._struct.unpack_from(data, pos)[0]
        return datetime.fromtimestamp(ts, tz=timezone.utc)


class Array(Field):
    """
    Variable-length list of homogeneous items with a VarInt length prefix.

    Supports both unbounded ``Array[T]`` and bounded ``Array[T, max_len]`` forms:

    - ``Array[UInt8]`` - any number of ``UInt8`` items
    - ``Array[UInt8, 8]`` - up to 8 ``UInt8`` items (enables ``fits()``)

    Accepts ``list`` or ``tuple`` on input and returns a ``list`` on unpack.
    """

    __slots__ = ()

    _inner_cls: type[Field] | None = None
    _inner: Field
    _max_len: int | None = None
    _requires_params: bool = True

    @classmethod
    @functools.lru_cache(maxsize=256)
    def _build_type(cls, inner: type[Field], max_len: int | None) -> type[Array]:
        """
        Construct and cache a configured ``Array`` subclass.

        Parameters
        ----------
        inner : type[Field]
            Validated inner :class:`Field` subclass.
        max_len : int | None
            Validated maximum item count, or ``None`` if unbounded.

        Returns
        -------
        type[Array]
            A new ``Array`` subclass configured for *inner* and *max_len*.
        """
        inner_inst = inner()
        if max_len is None:
            mx: int | float = float("inf")
            label = inner.__name__
        elif max_len == 0:
            mx = 1
            label = f"{inner.__name__}, 0"
        elif inner_inst.max_size == float("inf"):
            mx = float("inf")
            label = f"{inner.__name__}, {max_len}"
        else:
            mx = _varint_size(max_len) + max_len * inner_inst.max_size
            label = f"{inner.__name__}, {max_len}"

        ns: dict[str, Any] = {
            "__slots__": (),
            "_inner_cls": inner,
            "_inner": inner_inst,
            "_max_len": max_len,
            "_requires_params": False,
            "min_size": 1,
            "max_size": mx,
        }
        return type(f"Array[{label}]", (cls,), ns)

    @classmethod
    def __class_getitem__(
        cls, spec: type[Field] | tuple[type[Field], int]
    ) -> type[Array]:
        """
        Create an ``Array`` type for *spec*.

        Parameters
        ----------
        spec : type[Field] | tuple[type[Field], int]
            Either ``FieldType`` or ``(FieldType, max_len)``.

        Returns
        -------
        type[Array]
            A configured ``Array`` subclass.

        Raises
        ------
        TypeError
            If the inner type is not a parameterized ``Field`` subclass, or *max_len* is
            not an ``int``.
        ValueError
            If *max_len* is outside range 0 to 4,294,967,295.
        """
        max_len: int | None = None
        if isinstance(spec, tuple):
            if len(spec) != 2:
                raise TypeError("Array[...] expects Array[T] or Array[T, max_len]")
            inner, max_len = spec
            if isinstance(max_len, bool) or not isinstance(max_len, int):
                raise TypeError(
                    f"Array[...] max_len must be int, got {type(max_len).__name__}"
                )
            if max_len < 0 or max_len > 0xFFFFFFFF:
                raise ValueError(
                    f"Array[...] max_len must be in range 0 to 4,294,967,295, got {max_len}"
                )
        else:
            inner = spec

        if not (isinstance(inner, type) and issubclass(inner, Field)):
            raise TypeError(f"Array[...] requires a Field subclass, got {inner!r}")
        if getattr(inner, "_requires_params", False):
            raise TypeError(
                f"Array[...] inner field {inner.__name__} must be parameterized"
            )
        return cls._build_type(inner, max_len)

    def validate(self, value: Any) -> None:
        """
        Validate a sequence of items against length and inner-field constraints.

        Parameters
        ----------
        value : Any
            Value to validate.

        Raises
        ------
        ValidationError
            If *value* is not a ``list``/``tuple``, exceeds ``max_len``, or any element
            fails inner validation.
        """
        if not isinstance(value, (list, tuple)):
            raise ValidationError(f"Expected list or tuple, got {type(value).__name__}")
        if self._max_len is not None and len(value) > self._max_len:
            raise ValidationError(
                f"Array length {len(value)} exceeds maximum {self._max_len}"
            )
        validate_item = self._inner.validate
        for item in value:
            validate_item(item)

    def write(self, buf: Buffer, value: list[Any] | tuple[Any, ...]) -> None:
        """
        Serialize the length prefix and each item into *buf*.

        Parameters
        ----------
        buf : Buffer
            Target buffer.
        value : list[Any] | tuple[Any, ...]
            Sequence of items to serialize.
        """
        _write_varint(buf, len(value))
        write_item = self._inner.write
        for item in value:
            write_item(buf, item)

    def read(self, reader: Reader) -> list[Any]:
        """
        Deserialize a length-prefixed list of items from *reader*.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        list[Any]
            Deserialized list of items.

        Raises
        ------
        UnpackError
            If the length exceeds ``max_len``, bytes are truncated/malformed,
            or an item reader does not advance the buffer position.
        """
        count = _read_varint(reader)
        if self._max_len is not None and count > self._max_len:
            raise UnpackError(f"Array length {count} exceeds maximum {self._max_len}")
        read_item = self._inner.read
        items: list[Any] = []
        for _ in range(count):
            pos = reader._pos
            items.append(read_item(reader))
            if reader._pos <= pos:
                raise UnpackError("Array item reader must advance buffer position")
        return items

    def size_of(self, value: list[Any] | tuple[Any, ...]) -> int:
        """
        Exact packed byte size of *value*.

        Parameters
        ----------
        value : list[Any] | tuple[Any, ...]
            Sequence of items to measure.

        Returns
        -------
        int
            Total byte size including the VarInt length prefix.
        """
        n = len(value)
        fixed = self._inner.fixed_size
        if fixed is not None:
            return _varint_size(n) + n * fixed
        size_of_item = self._inner.size_of
        return _varint_size(n) + sum(size_of_item(item) for item in value)


def _create_field_instance(field_type: type[Field] | Field) -> Field:
    """
    Instantiate a Field from a class, or return an existing instance.

    Parameters
    ----------
    field_type : type[Field] | Field
        A :class:`Field` subclass or an already-instantiated field.

    Returns
    -------
    Field
        A usable field instance.

    Raises
    ------
    SchemaError
        If the field class requires parameters but was not parameterized.
    ValueError
        If the input is not a valid field class or instance.
    """
    if isinstance(field_type, Field):
        if getattr(type(field_type), "_requires_params", False):
            cls_name = type(field_type).__name__
            raise SchemaError(f"{cls_name} must be parameterized, e.g. {cls_name}[...]")
        return field_type
    if isinstance(field_type, type) and issubclass(field_type, Field):
        if getattr(field_type, "_requires_params", False):
            raise SchemaError(
                f"{field_type.__name__} must be parameterized, "
                f"e.g. {field_type.__name__}[...]"
            )
        return field_type()
    raise ValueError(f"Cannot create field from {field_type!r}")


def _ge_validator(limit: int | float) -> Callable[[Any], None]:
    """
    Create a ``>=`` validator.

    Parameters
    ----------
    limit : int | float
        Lower bound (inclusive).

    Returns
    -------
    callable
        A validator function that raises :class:`ValidationError` if
        ``value < limit``.
    """

    def _check(value: Any) -> None:
        try:
            ok = value >= limit
        except Exception as exc:
            raise ValidationError(
                f"Value {value!r} cannot be compared to minimum {limit!r}"
            ) from exc
        if not ok:
            raise ValidationError(f"Value {value} is less than minimum {limit}")

    _check.__qualname__ = f"ge({limit})"
    return _check


def _le_validator(limit: int | float) -> Callable[[Any], None]:
    """
    Create a ``<=`` validator.

    Parameters
    ----------
    limit : int | float
        Upper bound (inclusive).

    Returns
    -------
    callable
        A validator function that raises :class:`ValidationError` if ``value > limit``.
    """

    def _check(value: Any) -> None:
        try:
            ok = value <= limit
        except Exception as exc:
            raise ValidationError(
                f"Value {value!r} cannot be compared to maximum {limit!r}"
            ) from exc
        if not ok:
            raise ValidationError(f"Value {value} exceeds maximum {limit}")

    _check.__qualname__ = f"le({limit})"
    return _check


def _gt_validator(limit: int | float) -> Callable[[Any], None]:
    """
    Create a ``>`` validator.

    Parameters
    ----------
    limit : int | float
        Strict lower bound.

    Returns
    -------
    callable
        A validator function that raises :class:`ValidationError` if ``value <= limit``.
    """

    def _check(value: Any) -> None:
        try:
            ok = value > limit
        except Exception as exc:
            raise ValidationError(
                f"Value {value!r} cannot be compared to {limit!r}"
            ) from exc
        if not ok:
            raise ValidationError(f"Value {value} must be greater than {limit}")

    _check.__qualname__ = f"gt({limit})"
    return _check


def _lt_validator(limit: int | float) -> Callable[[Any], None]:
    """
    Create a ``<`` validator.

    Parameters
    ----------
    limit : int | float
        Strict upper bound.

    Returns
    -------
    callable
        A validator function that raises :class:`ValidationError` if ``value >= limit``.
    """

    def _check(value: Any) -> None:
        try:
            ok = value < limit
        except Exception as exc:
            raise ValidationError(
                f"Value {value!r} cannot be compared to {limit!r}"
            ) from exc
        if not ok:
            raise ValidationError(f"Value {value} must be less than {limit}")

    _check.__qualname__ = f"lt({limit})"
    return _check


def field(
    default: Any = MISSING,
    *,
    ge: int | float | None = None,
    le: int | float | None = None,
    gt: int | float | None = None,
    lt: int | float | None = None,
    check: Callable | list[Callable] | None = None,
    pattern: str | None = None,
    validator: Callable | None = None,
) -> FieldSpec:
    """
    Configure a schema field with defaults and validators.

    Parameters
    ----------
    default : Any, optional
        Default value for the field.
    ge : int | float | None, optional
        Minimum value (inclusive): ``value >= ge``.
    le : int | float | None, optional
        Maximum value (inclusive): ``value <= le``.
    gt : int | float | None, optional
        Strict lower bound: ``value > gt``.
    lt : int | float | None, optional
        Strict upper bound: ``value < lt``.
    check : callable | list[callable] | None, optional
        One or more validator functions ``(value) -> None``.
    pattern : str, optional
        Regex pattern the value must match (for string fields).
        Uses ``re.match`` (prefix match); anchor with ``^...$`` for
        a full-string match.
    validator : callable | None, optional
        A callable ``(value) -> bool``. Returns ``False`` to reject.

    Returns
    -------
    FieldSpec
        Configuration object for the metaclass.

    Examples
    --------
    >>> class Profile(CallbackData, prefix=1):
    ...     age: UInt8 = field(ge=0, le=150)
    ...     code: Str = field(pattern=r'^[A-Z]{2}$')
    ...     score: UInt8 = field(default=50, ge=0, le=100)
    """
    validators: list[Callable] = []

    if ge is not None:
        validators.append(_ge_validator(ge))
    if le is not None:
        validators.append(_le_validator(le))
    if gt is not None:
        validators.append(_gt_validator(gt))
    if lt is not None:
        validators.append(_lt_validator(lt))
    if pattern is not None:
        compiled = re.compile(pattern)

        def _pat_check(value: Any) -> None:
            if not isinstance(value, str) or not compiled.match(value):
                raise ValidationError(
                    f"Value {value!r} does not match pattern {pattern!r}"
                )

        validators.append(_pat_check)
    if check is not None:
        if callable(check):
            validators.append(check)
        else:
            validators.extend(check)
    if validator is not None:

        def _custom_check(value: Any, _fn: Callable = validator) -> None:
            result = _fn(value)
            if result is False:
                raise ValidationError(f"Validator {_fn!r} rejected value {value!r}")

        validators.append(_custom_check)

    return FieldSpec(default=default, validators=validators)


def custom_type(
    name: str,
    *,
    encode: Callable[[Any], bytes],
    decode: Callable[[bytes], Any],
    size: int,
    check: Callable[[Any], None] | None = None,
) -> type[Field]:
    """
    Create a fixed-size custom field type from encode/decode functions.

    This is the simplest way to add a new field type without manually subclassing
    :class:`Field`. For variable-size types, subclass :class:`Field` directly.

    Parameters
    ----------
    name : str
        Name for the generated field class.
    encode : callable
        ``(value) -> bytes``. Must return ``bytes`` (or ``bytearray``)
        of length *size*.  Any exception raised or invalid return
        value is wrapped in :class:`~tgpack.exceptions.PackError`.
    decode : callable
        ``(bytes) -> value``. Receives exactly *size* bytes. Any
        exception raised is wrapped in
        :class:`~tgpack.exceptions.UnpackError`.
    size : int
        Fixed byte width of the serialized form.
    check : callable, optional
        Validation function ``(value) -> None``. Any exception raised
        is wrapped in :class:`~tgpack.exceptions.ValidationError`.

    Returns
    -------
    type[Field]
        A new :class:`Field` subclass ready for use in schemas.

    Raises
    ------
    TypeError
        If *size* is not an integer.
    ValueError
        If *size* is not positive.

    Examples
    --------
    A 3-byte RGB color field:

    >>> from tgpack import custom_type, CallbackData, ValidationError
    >>>
    >>> def encode_rgb(value):
    ...     r, g, b = value
    ...     return bytes([r, g, b])
    >>>
    >>> def decode_rgb(data):
    ...     return (data[0], data[1], data[2])
    >>>
    >>> def check_rgb(value):
    ...     if not (isinstance(value, (tuple, list)) and len(value) == 3):
    ...         raise ValidationError("RGB must be a 3-tuple")
    ...     if not all(0 <= c <= 255 for c in value):
    ...         raise ValidationError("RGB components must be 0-255")
    >>>
    >>> RGB = custom_type("RGB", encode=encode_rgb, decode=decode_rgb,
    ...                   size=3, check=check_rgb)
    >>>
    >>> class Theme(CallbackData, prefix=1):
    ...     color: RGB

    A 4-byte Unix timestamp:

    >>> import struct
    >>> Timestamp = custom_type(
    ...     "Timestamp",
    ...     encode=lambda v: struct.pack("!I", int(v)),
    ...     decode=lambda b: struct.unpack("!I", b)[0],
    ...     size=4
    ... )
    """
    if isinstance(size, bool) or not isinstance(size, int):
        raise TypeError(f"custom_type size must be int, got {type(size).__name__}")
    if size <= 0:
        raise ValueError(f"custom_type size must be > 0, got {size}")

    _encode = encode
    _decode = decode
    _check = check
    _size = size

    class _CustomField(Field):
        min_size = _size
        max_size = _size

        def validate(self, value: Any) -> None:
            if _check is not None:
                try:
                    _check(value)
                except ValidationError:
                    raise
                except Exception as exc:
                    raise ValidationError(
                        f"{name}: validation failed for {value!r}"
                    ) from exc

        def write(self, buf: Buffer, value: Any) -> None:
            try:
                data = _encode(value)
            except PackError:
                raise
            except Exception as exc:
                raise PackError(f"{name}: encoding failed for {value!r}") from exc
            if not isinstance(data, (bytes, bytearray)):
                raise PackError(
                    f"{name}: encode() must return bytes, got {type(data).__name__}"
                )
            if len(data) != _size:
                raise PackError(
                    f"{name}: encode() returned {len(data)} bytes, expected {_size}"
                )
            buf.write(bytes(data))

        def read(self, reader: Reader) -> Any:
            data = reader.read(_size)
            try:
                return _decode(data)
            except UnpackError:
                raise
            except Exception as exc:
                raise UnpackError(f"{name}: decoding failed for {data!r}") from exc

    _CustomField.__name__ = name
    _CustomField.__qualname__ = name
    return _CustomField
