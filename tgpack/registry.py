"""
Callback router for dispatching packed data to the correct schema.

The :class:`CallbackRouter` reads the VarInt prefix from packed data and routes it to
the matching :class:`~tgpack.schema.CallbackData` subclass.

Examples
--------
>>> from tgpack import CallbackData, CallbackRouter, UInt8, UInt16
>>>
>>> class Vote(CallbackData, prefix=1):
...     vote: UInt16
...     option: UInt8
>>>
>>> class Page(CallbackData, prefix=2):
...     page: UInt8
>>>
>>> router = CallbackRouter([Vote, Page])
>>> data = Vote(poll_id=42, option=1).pack()
>>> result = router.unpack(data)
>>> isinstance(result, Vote)
True
"""

from __future__ import annotations

from typing import Any

from .buffer import Reader
from .encoding import (decode_base64, decode_base85, decode_hex,
                       get_default_encoding)
from .exceptions import PrefixConflictError, UnpackError
from .schema import CallbackData


def _decode_prefix(reader: Reader) -> int:
    """
    Decode a VarInt prefix from *reader*

    Parameters
    ----------
    reader : Reader
        Source reader.

    Returns
    -------
    int
        The decoded non-negative prefix integer.

    Raises
    ------
    UnpackError
        If the prefix is truncated or exceeds 3 bytes.
    """
    result = 0
    shift = 0
    for _ in range(3):
        byte = reader.read_byte()
        result |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return result
        shift += 7
    raise UnpackError("Prefix exceeds 3 bytes")


class CallbackRouter:
    """
    Routes packed callback data to the correct schema class.

    Parameters
    ----------
    schemas : list[type[CallbackData]], optional
        Initial schemas to register.

    Examples
    --------
    >>> router = CallbackRouter([Vote, Page])
    >>> result = router.unpack(callback_data_string)
    >>> match result:
    ...     case Vote(poll_id=pid):
    ...         handle_vote(pid)
    ...     case Page(page=p):
    ...         handle_page(p)
    """

    __slots__ = ("_schemas",)

    def __init__(self, schemas: list[type[CallbackData]] | None = None) -> None:
        self._schemas: dict[int, type[CallbackData]] = {}
        if schemas:
            for schema in schemas:
                self.register(schema)


    def __repr__(self) -> str:
        names = [s.__name__ for s in self._schemas.values()]
        return f"CallbackRouter({names})"


    def __contains__(self, item: Any) -> bool:
        """
        Check if a schema class or prefix is registered.

        Parameters
        ----------
        item : type[CallbackData] | int
            Schema class or prefix value.

        Returns
        -------
        bool
            ``True`` if registered, ``False`` otherwise.
        """
        if isinstance(item, int):
            return item in self._schemas
        if isinstance(item, type):
            prefix = getattr(item, "_prefix", None)
            return prefix is not None and self._schemas.get(prefix) is item
        return False


    def __len__(self) -> int:
        """
        Number of registered schemas.

        Returns
        -------
        int
            The number of registered schemas.
        """
        return len(self._schemas)


    @property
    def schemas(self) -> dict[int, type[CallbackData]]:
        """
        Read-only copy of the prefix -> schema mapping.

        Returns
        -------
        dict[int, type[CallbackData]]
            Copy of the ``{prefix: schema}`` mapping.
        """
        return dict(self._schemas)


    def register(self, schema: type[CallbackData]) -> CallbackRouter:
        """
        Register a schema class for routing.

        Parameters
        ----------
        schema : type[CallbackData]
            A schema class with a ``prefix`` set.

        Returns
        -------
        CallbackRouter
            ``self``, for method chaining.

        Raises
        ------
        ValueError
            If the schema has no prefix.
        PrefixConflictError
            If another schema already uses the same prefix.
        """
        prefix = schema._prefix
        if prefix is None:
            raise ValueError(f"Schema {schema.__name__} has no prefix, cannot register")
        if prefix in self._schemas:
            existing = self._schemas[prefix]
            if existing is schema:
                return self
            raise PrefixConflictError(
                f"Prefix {prefix} is already registered to "
                f"{existing.__name__}, cannot register {schema.__name__}"
            )
        self._schemas[prefix] = schema
        return self


    def unregister(self, schema: type[CallbackData]) -> None:
        """
        Remove a schema from the router.

        Parameters
        ----------
        schema : type[CallbackData]
            The schema class to remove.
        """
        prefix = schema._prefix
        if prefix is not None and self._schemas.get(prefix) is schema:
            del self._schemas[prefix]


    def get_schema(self, prefix: int) -> type[CallbackData] | None:
        """
        Look up a schema by its prefix.

        Parameters
        ----------
        prefix : int
            The prefix value.

        Returns
        -------
        type[CallbackData] | None
            The matching schema, or ``None``.
        """
        return self._schemas.get(prefix)


    def unpack(
        self, data: str | bytes | bytearray | memoryview, *, encoding: str | None = None
    ) -> CallbackData:
        """
        Decode and route callback data to the correct schema.

        Accepts both encoded strings and raw ``bytes``. When *data* is ``bytes`` it is
        treated as raw packed data and the **encoding** parameter is ignored.

        Parameters
        ----------
        data : str | bytes | bytearray | memoryview
            Encoded callback data string **or** raw packed bytes.
        encoding : str, optional
            One of :data:`~tgpack.encoding.SUPPORTED_ENCODINGS`. Only used when *data*
            is a ``str``.

        Returns
        -------
        CallbackData
            An instance of the matching schema class.

        Raises
        ------
        ValueError
            If *encoding* is unknown (when *data* is ``str``).
        UnpackError
            If the prefix is unknown or decoding fails.
        """
        if isinstance(data, (bytes, bytearray, memoryview)):
            return self.unpack_bytes(data)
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
        return self.unpack_bytes(raw)


    def unpack_bytes(self, data: bytes | bytearray | memoryview) -> CallbackData:
        """
        Route raw bytes to the correct schema.

        Parameters
        ----------
        data : bytes | bytearray | memoryview
            Raw packed bytes.

        Returns
        -------
        CallbackData
            An instance of the matching schema class.

        Raises
        ------
        UnpackError
            If the prefix is unknown or data is malformed.
        """
        reader = Reader(data)
        prefix = _decode_prefix(reader)

        schema = self._schemas.get(prefix)
        if schema is None:
            raise UnpackError(f"Unknown prefix {prefix}, no schema registered")
        return schema.unpack_bytes(data)


    def try_unpack(
        self, data: str | bytes | bytearray | memoryview, *, encoding: str | None = None
    ) -> CallbackData | None:
        """
        Try to unpack, returning ``None`` on any error.

        Accepts both encoded strings and raw ``bytes``.

        Parameters
        ----------
        data : str | bytes | bytearray | memoryview
            Encoded callback data string **or** raw packed bytes.
        encoding : str, optional
            One of :data:`~tgpack.encoding.SUPPORTED_ENCODINGS`. Only used when
            *data* is a ``str``.

        Returns
        -------
        CallbackData | None
            The unpacked instance, or ``None`` on failure.
        """
        try:
            return self.unpack(data, encoding=encoding)
        except Exception:
            return None


    def try_unpack_bytes(
        self, data: bytes | bytearray | memoryview
    ) -> CallbackData | None:
        """
        Try to unpack raw bytes, returning ``None`` on any error.

        Parameters
        ----------
        data : bytes | bytearray | memoryview
            Raw packed bytes.

        Returns
        -------
        CallbackData | None
            The unpacked instance, or ``None`` on failure.
        """
        try:
            return self.unpack_bytes(data)
        except Exception:
            return None
