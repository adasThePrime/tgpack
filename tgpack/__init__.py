"""
tgpack - Lightweight, zero-dependency binary packing and validation for Telegram Bot
callback_data.

Serialize typed callback data into compact binary strings.

Quick start
-----------
>>> from tgpack import CallbackData, UInt8, UInt16, CallbackRouter
>>>
>>> class Vote(CallbackData, prefix=1):
...     poll_id: UInt16
...     option: UInt8
>>>
>>> data = Vote(poll_id=42, option=3).pack()
>>> Vote.unpack(data).poll_id
42

With validation:

>>> from tgpack import field, validators as V
>>>
>>> class Contact(CallbackData, prefix=2):
...     age: UInt8 = field(ge=0, le=150)
...     code: Str = field(pattern=r'^[A-Z]{2,3}$')
"""

import warnings
from typing import Any

from . import validators
from .buffer import Buffer, Reader
from .encoding import (
    CALLBACK_DATA_MAX_BYTES,
    binary_capacity,
    check_size,
    decode,
    decode_base64,
    decode_base85,
    decode_hex,
    encode,
    encode_base64,
    encode_base85,
    encode_hex,
    get_default_encoding,
    set_default_encoding,
)
from .exceptions import (
    HandlerNotFoundError,
    PackError,
    PrefixConflictError,
    SchemaError,
    SizeLimitError,
    TgPackError,
    UnpackError,
    ValidationError,
)
from .fields import (
    MISSING,
    UUID,
    Array,
    BitFlags,
    Bits,
    BitStruct,
    Bool,
    Enum8,
    Enum16,
    Field,
    FieldInfo,
    FieldSpec,
    FixedBytes,
    FixedStr,
    Float16,
    Float32,
    Int8,
    Int16,
    Int32,
    Int64,
    Maybe,
    RawBytes,
    Str,
    SVarInt,
    Timestamp32,
    UInt8,
    UInt16,
    UInt32,
    UInt64,
    VarInt,
    custom_type,
    field,
)
from .registry import CallbackRouter
from .schema import CallbackData

__all__ = [
    # Exceptions
    "TgPackError",
    "PackError",
    "UnpackError",
    "SchemaError",
    "ValidationError",
    "SizeLimitError",
    "PrefixConflictError",
    "HandlerNotFoundError",
    # Encoding
    "CALLBACK_DATA_MAX_BYTES",
    "binary_capacity",
    "encode_base64",
    "decode_base64",
    "encode_base85",
    "decode_base85",
    "encode_hex",
    "decode_hex",
    "encode",
    "decode",
    "check_size",
    "get_default_encoding",
    "set_default_encoding",
    # Buffer
    "Buffer",
    "Reader",
    # Fields
    "MISSING",
    "Field",
    "FieldInfo",
    "FieldSpec",
    "field",
    "UInt8",
    "UInt16",
    "UInt32",
    "UInt64",
    "Int8",
    "Int16",
    "Int32",
    "Int64",
    "VarInt",
    "SVarInt",
    "Bool",
    "Float16",
    "Float32",
    "Str",
    "FixedStr",
    "RawBytes",
    "FixedBytes",
    "Enum8",
    "Enum16",
    "Maybe",
    "BitFlags",
    "Bits",
    "BitStruct",
    "UUID",
    "Timestamp32",
    "Array",
    "custom_type",
    # Schema
    "CallbackData",
    # Router
    "CallbackRouter",
    # Validators
    "validators",
]


def __getattr__(name: str) -> Any:
    if name == "BINARY_CAPACITY":
        warnings.warn(
            "BINARY_CAPACITY is deprecated and will be removed in a future release "
            "use binary_capacity() instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return 48
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
