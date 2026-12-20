"""
Declarative schema system for Telegram callback data.

Provides :class:`CallbackData`, the base class for defining typed callback-data schemas
with compact binary serialization.

Examples
--------
>>> from tgpack import CallbackData, UInt8, UInt16, Bool
>>>
>>> class Vote(CallbackData, prefix=1):
...     poll_id: UInt16
...     option_id: UInt8
...     anon: Bool = False
>>> data = Vote(poll_id=67, option_id=3).pack()
>>> v = Vote.unpack(data)
>>> v.poll_id, v.option_id, v.anon
(67, 3, False)
"""

from __future__ import annotations

import copy
import sys
from enum import IntEnum
from typing import Any, ClassVar, TypeVar, get_origin

from .buffer import Buffer, Reader
from .encoding import (
    CALLBACK_DATA_MAX_BYTES,
    check_size,
    decode_base64,
    decode_base85,
    decode_hex,
    encode_base64,
    encode_base85,
    encode_hex,
    get_default_encoding,
)
from .exceptions import SchemaError, SizeLimitError, UnpackError
from .fields import (
    MISSING,
    Field,
    FieldInfo,
    FieldSpec,
    Maybe,
    _create_field_instance,
)


def _validate_field_value(fi: FieldInfo, value: Any) -> None:
    """
    Validate *value* against the field's type constraints and custom validators.

    Custom ``field()`` validators are skipped when *fi* is a :class:`Maybe` field and
    *value* is ``None``.

    Parameters
    ----------
    fi : FieldInfo
        Field metadata descriptor.
    value : Any
        Value to validate.

    Raises
    ------
    ValidationError
        If *value* fails field-level or custom validation.
    """
    fi.field.validate(value)
    if not (isinstance(fi.field, Maybe) and value is None):
        for v in fi.validators:
            v(value)


def encode_prefix(prefix: int) -> bytes:
    """
    Encode a schema prefix as a 1-3 byte VarInt.

    Parameters
    ----------
    prefix : int
        Non-negative prefix value.

    Returns
    -------
    bytes
        VarInt-encoded prefix.
    """
    buf = bytearray()
    v = prefix
    while v > 0x7F:
        buf.append((v & 0x7F) | 0x80)
        v >>= 7
    buf.append(v & 0x7F)
    return bytes(buf)


def decode_prefix(reader: Reader) -> int:
    """
    Decode a VarInt prefix from *reader*.

    Parameters
    ----------
    reader : Reader
        Source reader.

    Returns
    -------
    int
        Decoded prefix value.

    Raises
    ------
    UnpackError
        If the prefix is overlong, truncated, or exceeds 3 bytes.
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
    for _ in range(2):
        if pos >= n:
            raise UnpackError(f"No bytes left at offset {pos}")
        byte = data[pos]
        pos += 1
        if byte == 0:
            raise UnpackError("Overlong schema prefix")
        result |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            reader._pos = pos
            return result
        shift += 7
    raise UnpackError("Schema prefix exceeds 3 bytes")


class _CallbackMeta(type):
    """
    Metaclass that processes field annotations on CallbackData subclasses.

    Collects annotated :class:`~tgpack.fields.Field` types, creates
    :class:`~tgpack.fields.FieldInfo` descriptors, and stores them as class attributes
    for pack/unpack operations.
    """

    def __new__(
        mcs,
        name: str,
        bases: tuple[type, ...],
        namespace: dict[str, Any],
        prefix: int | None = None,
        **kwargs: Any,
    ) -> _CallbackMeta:
        cls = super().__new__(mcs, name, bases, namespace, **kwargs)

        if not any(isinstance(b, _CallbackMeta) for b in bases):
            cls._prefix = None
            cls._prefix_bytes = b""
            cls._fields = ()
            cls._field_names = ()
            cls._field_name_set = frozenset()
            cls._field_map = {}
            cls._reserved_names = frozenset(
                k for k in namespace if not k.startswith("_")
            )
            return cls

        if prefix is not None:
            if isinstance(prefix, bool) or not isinstance(prefix, int) or prefix < 0:
                raise SchemaError(f"prefix must be a non-negative int, got {prefix!r}")
            if prefix > 0xFFFF:
                raise SchemaError("prefix must be <= 65,535 (fits in 1-3 VarInt bytes)")
            cls._prefix = prefix
            cls._prefix_bytes = encode_prefix(prefix)
        else:
            cls._prefix = None
            cls._prefix_bytes = b""

        inherited: dict[str, FieldInfo] = {}
        for base in reversed(cls.__mro__[1:]):
            for fi in getattr(base, "_fields", ()):
                inherited[fi.name] = fi

        own_annotations: dict[str, Any] = dict(getattr(cls, "__annotations__", {}))
        module = sys.modules.get(cls.__module__)
        globalns: dict[str, Any] = (
            getattr(module, "__dict__", {}) if module is not None else {}
        )
        localns: dict[str, Any] = {}
        try:
            frame = sys._getframe(1)
            if not globalns or cls.__module__ == "builtins":
                globalns = frame.f_globals
            localns = frame.f_locals
        except (AttributeError, ValueError):
            pass

        all_fields: dict[str, FieldInfo] = dict(inherited)

        for attr_name in namespace:
            if attr_name in inherited and attr_name not in own_annotations:
                raise SchemaError(
                    f"In {name}: inherited field '{attr_name}' cannot be "
                    f"overridden without a type annotation"
                )

        reserved_names: frozenset[str] = getattr(
            CallbackData, "_reserved_names", frozenset()
        )

        for attr_name, attr_type in own_annotations.items():
            if attr_name.startswith("_"):
                continue
            if isinstance(attr_type, str):
                try:
                    attr_type = eval(attr_type, globalns, localns)
                except Exception as exc:
                    raise SchemaError(
                        f"In {name}: could not resolve annotation "
                        f"{attr_type!r} for field '{attr_name}'"
                    ) from exc
            if attr_type is ClassVar or get_origin(attr_type) is ClassVar:
                continue
            if not (isinstance(attr_type, type) and issubclass(attr_type, Field)):
                raise SchemaError(
                    f"In {name}: annotation {attr_type!r} for '{attr_name}' "
                    f"is not a Field type (use ClassVar for class attributes)"
                )
            if attr_name in reserved_names:
                raise SchemaError(
                    f"In {name}: field name '{attr_name}' conflicts with a "
                    f"CallbackData method"
                )

            field_instance = _create_field_instance(attr_type)

            raw_default = namespace.get(attr_name, MISSING)
            validators: list = []

            if isinstance(raw_default, FieldSpec):
                default = raw_default.default
                validators = list(raw_default.validators)
            else:
                default = raw_default

            fi = FieldInfo(attr_name, field_instance, default, validators)
            if fi.has_default:
                _validate_field_value(fi, fi.default)
            all_fields[attr_name] = fi

        fields: list[FieldInfo] = list(all_fields.values())

        seen_default = False
        for fi in fields:
            if fi.has_default:
                seen_default = True
            elif seen_default:
                raise SchemaError(
                    f"In {name}: field '{fi.name}' (no default) follows a "
                    f"field with a default, reorder your fields so defaults "
                    f"come last."
                )

        cls._fields = tuple(fields)
        cls._field_names = tuple(fi.name for fi in fields)
        cls._field_name_set = frozenset(cls._field_names)
        cls._field_map = {fi.name: fi for fi in fields}
        cls.__match_args__ = cls._field_names

        return cls

    def __init__(
        cls,
        name: str,
        bases: tuple[type, ...],
        namespace: dict[str, Any],
        prefix: int | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(name, bases, namespace)

    def __repr__(cls) -> str:
        if cls._fields:
            parts = ", ".join(
                f"{fi.name}: {type(fi.field).__name__}" for fi in cls._fields
            )
            pfx = f", prefix={cls._prefix}" if cls._prefix is not None else ""
            return f"<CallbackData {cls.__name__}({parts}){pfx}>"
        return super().__repr__()


_T = TypeVar("_T", bound="CallbackData")


class CallbackData(metaclass=_CallbackMeta):
    """
    Declarative base class for Telegram callback-data schemas.

    Subclass this and annotate fields with :mod:`tgpack.fields` types. Set ``prefix=N``
    to assign a unique routing prefix.

    Parameters
    ----------
    **kwargs
        Field values matching the class annotations.

    Examples
    --------
    >>> from tgpack import CallbackData, UInt8, UInt16
    >>>
    >>> class Vote(CallbackData, prefix=1):
    ...     poll_id: UInt16
    ...     option_id: UInt8
    >>>
    >>> v = Vote(poll_id=67, option_id=3)
    >>> data = v.pack()
    >>> Vote.unpack(data).poll_id
    67
    """

    _prefix: ClassVar[int | None]
    _prefix_bytes: ClassVar[bytes]
    _fields: ClassVar[tuple[FieldInfo, ...]]
    _field_names: ClassVar[tuple[str, ...]]
    _field_name_set: ClassVar[frozenset[str]]
    _field_map: ClassVar[dict[str, FieldInfo]]

    def __init_subclass__(cls, prefix: int | None = None, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)

    def __init__(self, **kwargs: Any) -> None:
        if not (kwargs.keys() <= self._field_name_set):
            extra = kwargs.keys() - self._field_name_set
            raise TypeError(
                f"{type(self).__name__}() got unexpected fields: "
                f"{', '.join(sorted(extra))}"
            )
        for fi in self._fields:
            if fi.name in kwargs:
                value = kwargs[fi.name]
            elif fi.has_default:
                value = (
                    copy.copy(fi.default)
                    if isinstance(fi.default, (list, dict, set, bytearray))
                    else fi.default
                )
            else:
                raise TypeError(
                    f"{type(self).__name__}() missing required field " f"'{fi.name}'"
                )
            fi.field.validate(value)
            if fi.has_validators and not (fi.is_maybe and value is None):
                for v in fi.validators:
                    v(value)
            object.__setattr__(self, fi.name, value)

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError(
            f"{type(self).__name__} instances are immutable; use .copy() instead"
        )

    def __delattr__(self, name: str) -> None:
        raise AttributeError(f"{type(self).__name__} instances are immutable")

    def __repr__(self) -> str:
        parts = ", ".join(
            f"{fi.name}={getattr(self, fi.name)!r}" for fi in self._fields
        )
        return f"{type(self).__name__}({parts})"

    def __eq__(self, other: object) -> bool:
        if type(self) is not type(other):
            return NotImplemented
        return all(
            getattr(self, fi.name) == getattr(other, fi.name) for fi in self._fields
        )

    def __hash__(self) -> int:
        return hash(
            (type(self),) + tuple(getattr(self, fi.name) for fi in self._fields)
        )

    @classmethod
    def _unpack_from_reader(cls: type[_T], reader: Reader) -> _T:
        """
        Deserialize schema fields from *reader* starting at its current position.

        Assumes any schema prefix has already been consumed by the caller.

        Parameters
        ----------
        reader : Reader
            Source reader.

        Returns
        -------
        CallbackData
            A new instance of this schema class.
        """
        obj = object.__new__(cls)
        data_len = len(reader._data)
        for fi in cls._fields:
            if fi.has_default and reader._pos >= data_len:
                value = (
                    copy.copy(fi.default)
                    if isinstance(fi.default, (list, dict, set, bytearray))
                    else fi.default
                )
            else:
                value = fi.field.read(reader)
            fi.field.validate(value)
            if fi.has_validators and not (fi.is_maybe and value is None):
                for v in fi.validators:
                    v(value)
            object.__setattr__(obj, fi.name, value)
        return obj

    @classmethod
    def unpack(
        cls: type[_T],
        data: str | bytes | bytearray | memoryview,
        *,
        encoding: str | None = None,
    ) -> _T:
        """
        Unpack callback data from a string or bytes.

        Accepts both encoded strings and raw bytes. When *data* is ``bytes`` it is
        treated as raw packed data and the *encoding* parameter is ignored.

        Parameters
        ----------
        data : str | bytes | bytearray | memoryview
            The packed callback data to unpack.
        encoding : str, optional
            Encoding of the packed data if *data* is a string. One of
            :data:`~tgpack.encoding.SUPPORTED_ENCODINGS`.

        Returns
        -------
        CallbackData
            An instance of this schema class.

        Raises
        ------
        ValueError
            If *encoding* is not supported.
        UnpackError
            If the data is malformed or does not match the expected schema.
        """
        if isinstance(data, (bytes, bytearray, memoryview)):
            return cls.unpack_bytes(bytes(data))
        if encoding is None:
            encoding = get_default_encoding()
        if encoding == "base64":
            try:
                raw = decode_base64(data)
            except Exception as exc:
                raise UnpackError("Invalid base64 callback data") from exc
        elif encoding == "base85":
            try:
                raw = decode_base85(data)
            except Exception as exc:
                raise UnpackError("Invalid base85 callback data") from exc
        elif encoding == "hex":
            try:
                raw = decode_hex(data)
            except Exception as exc:
                raise UnpackError("Invalid hex callback data") from exc
        else:
            raise ValueError(f"Unknown encoding: {encoding!r}")
        return cls.unpack_bytes(raw)

    @classmethod
    def unpack_bytes(cls: type[_T], data: bytes | bytearray | memoryview) -> _T:
        """
        Unpack callback data from raw bytes.

        Parameters
        ----------
        data : bytes | bytearray | memoryview
            Raw binary data (as produced by :meth:`pack_bytes`).

        Returns
        -------
        CallbackData
            An instance of this schema class.

        Raises
        ------
        UnpackError
            If the data is malformed or does not match the expected schema.
        """
        reader = Reader(data)

        if cls._prefix is not None:
            prefix = decode_prefix(reader)
            if prefix != cls._prefix:
                raise UnpackError(
                    f"Expected prefix {cls._prefix} for "
                    f"{cls.__name__}, got {prefix}"
                )

        return cls._unpack_from_reader(reader)

    @classmethod
    def min_size(cls) -> int:
        """
        Minimum packed size in bytes.

        Returns
        -------
        int
            Sum of prefix and all fields' minimum sizes.
        """
        return len(cls._prefix_bytes) + sum(fi.field.min_size for fi in cls._fields)

    @classmethod
    def max_size(cls) -> int | float:
        """
        Maximum packed size in bytes.

        Returns
        -------
        int | float
            Sum of prefix size and all fields' maximum sizes (``float("inf")`` if any
            field is unbounded).
        """
        return len(cls._prefix_bytes) + sum(fi.field.max_size for fi in cls._fields)

    @classmethod
    def fits(cls, encoding: str | None = None) -> bool:
        """
        Check if worst-case size fits Telegram's callback-data limit.

        Parameters
        ----------
        encoding : str, optional
            Encoding to check against. One of
            :data:`~tgpack.encoding.SUPPORTED_ENCODINGS`.

        Returns
        -------
        bool
            ``True`` if the schema always fits.
        """
        if encoding is None:
            encoding = get_default_encoding()
        mx = cls.max_size()
        if mx == float("inf"):
            return False
        if encoding == "base64":
            encoded_len = ((mx + 2) // 3) * 4
        elif encoding == "base85":
            q, r = divmod(int(mx), 4)
            encoded_len = q * 5 + (r + 1 if r else 0)
        elif encoding == "hex":
            encoded_len = mx * 2
        else:
            raise ValueError(f"Unknown encoding: {encoding!r}")
        return encoded_len <= CALLBACK_DATA_MAX_BYTES

    @classmethod
    def describe(cls) -> None:
        """Print a human-readable description of the schema and its fields to stdout."""
        lines = [f"Schema: {cls.__name__}"]
        if cls._prefix is not None:
            n = len(cls._prefix_bytes)
            lines.append(
                f"  Prefix: {cls._prefix} " f"({n} byte{'s' if n != 1 else ''})"
            )
        for fi in cls._fields:
            field_type = type(fi.field).__name__
            if fi.field.fixed_size is not None:
                size_str = f"{fi.field.fixed_size}"
            elif fi.field.max_size == float("inf"):
                size_str = f"{fi.field.min_size}+ (unbounded)"
            else:
                size_str = f"{fi.field.min_size}-{fi.field.max_size}"
            default_str = f" = {fi.default!r}" if fi.has_default else ""
            lines.append(f"  {fi.name}: {field_type} ({size_str} bytes){default_str}")
        mx = cls.max_size()
        if mx == float("inf"):
            lines.append(f"  Total: {cls.min_size()}+ bytes (unbounded)")
        else:
            lines.append(f"  Total: {cls.min_size()}-{mx} bytes")
        fits = cls.fits()
        lines.append(f"  Fits in callback_data: {'Yes' if fits else 'NO'}")
        print("\n".join(lines))

    @classmethod
    def from_dict(cls: type[_T], data: dict[str, Any]) -> _T:
        """
        Create an instance from a dictionary.

        Parameters
        ----------
        data : dict[str, Any]
                Field name -> value mapping.

        Returns
        -------
        CallbackData
            A new instance.
        """
        return cls(**data)

    def pack(self, *, encoding: str | None = None, validate_size: bool = True) -> str:
        """
        Pack the callback data into a compact string.

        Parameters
        ----------
        encoding : str, optional
            Encoding to use for the packed data. One of
            :data:`~tgpack.encoding.SUPPORTED_ENCODINGS`.
        validate_size : bool, optional
            Raise :class:`~tgpack.exceptions.SizeLimitError` if the result exceeds
            Telegram's 64-byte limit (default: ``True``).

        Returns
        -------
        str
            Packed callback data as a string.

        Raises
        ------
        SizeLimitError
            If *validate_size* is ``True`` and the packed data exceeds 64 bytes.
        """
        raw = self.pack_bytes()
        if encoding is None:
            encoding = get_default_encoding()
        if encoding == "base64":
            result = encode_base64(raw)
        elif encoding == "base85":
            result = encode_base85(raw)
        elif encoding == "hex":
            result = encode_hex(raw)
        else:
            raise ValueError(f"Unsupported encoding: {encoding!r}")

        if validate_size and not check_size(result):
            raise SizeLimitError(
                f"Encoded data is {len(result)} chars "
                f"({len(raw)} raw bytes), exceeds Telegram's "
                f"{CALLBACK_DATA_MAX_BYTES}-byte limit."
            )
        return result

    def pack_bytes(self) -> bytes:
        """
        Pack the callback data into raw bytes.

        Returns
        -------
        bytes
            Packed callback data as raw bytes.
        """
        buf = Buffer()
        buf._buf.extend(self._prefix_bytes)
        for fi in self._fields:
            fi.field.write(buf, getattr(self, fi.name))
        return bytes(buf._buf)

    def byte_size(self) -> int:
        """
        Packed byte count for this instance.

        Returns
        -------
        int
            Number of raw bytes when packed.
        """
        return len(self.pack_bytes())

    def hexdump(self) -> str:
        """
        Hex dump of the packed binary data.

        Returns
        -------
        str
            Class name followed by space-separated hex bytes.
        """
        raw = self.pack_bytes()
        hex_str = " ".join(f"{b:02x}" for b in raw)
        return f"{type(self).__name__}: {hex_str}"

    def to_dict(self) -> dict[str, Any]:
        """
        Convert to a plain dictionary.

        Enum values are converted to their integer representation.

        Returns
        -------
        dict[str, Any]
            Field name -> value mapping.
        """
        result: dict[str, Any] = {}
        for fi in self._fields:
            value = getattr(self, fi.name)
            if isinstance(value, IntEnum):
                value = int(value)
            result[fi.name] = value
        return result

    def copy(self: _T, **overrides: Any) -> _T:
        """
        Create a copy, optionally overriding field values.

        Parameters
        ----------
        **overrides
            Field values to override in the copy.

        Returns
        -------
        CallbackData
            A new instance with the same (or overridden) values.
        """
        values = {fi.name: getattr(self, fi.name) for fi in self._fields}
        values.update(overrides)
        return type(self)(**values)
