"""
Callback router for dispatching packed data to the correct schema.

The :class:`CallbackRouter` reads the VarInt prefix from packed data and routes it to
the matching :class:`~tgpack.schema.CallbackData` subclass.

Examples
--------
>>> from tgpack import CallbackData, CallbackRouter, UInt8, UInt16
>>>
>>> class Vote(CallbackData, prefix=1):
...     poll_id: UInt16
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

import inspect
from typing import Any, Callable, TypeVar

from .buffer import Reader
from .encoding import (decode_base64, decode_base85, decode_hex,
                       get_default_encoding)
from .exceptions import (HandlerNotFoundError, PrefixConflictError,
                         TgPackError, UnpackError)
from .schema import CallbackData, decode_prefix

_H = TypeVar("_H", bound=Callable[..., Any])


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

    __slots__ = ("_schemas", "_handlers")

    def __init__(self, schemas: list[type[CallbackData]] | None = None) -> None:
        self._schemas: dict[int, type[CallbackData]] = {}
        self._handlers: dict[int, Callable[..., Any]] = {}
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
        if isinstance(item, int) and not isinstance(item, bool):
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


    def _resolve_handler(
        self,
        data: str | bytes | bytearray | memoryview,
        encoding: str | None
    ) -> tuple[CallbackData, Callable[..., Any]]:
        """
        Unpack *data* and look up the registered handler for its schema.

        Parameters
        ----------
        data : str | bytes | bytearray | memoryview
            Encoded callback data string **or** raw packed bytes.
        encoding : str, optional
            One of :data:`~tgpack.encoding.SUPPORTED_ENCODINGS`. Defaults to
            :func:`~tgpack.encoding.get_default_encoding`.

        Returns
        -------
        tuple[CallbackData, callable]
            ``(instance, handler)`` pair.

        Raises
        ------
        HandlerNotFoundError
            If no handler is registered for the unpacked schema.
        """
        obj = self.unpack(data, encoding=encoding)
        prefix = type(obj)._prefix
        handler = self._handlers.get(prefix) if prefix is not None else None
        if handler is None:
            raise HandlerNotFoundError(f"No handler registered for schema {type(obj).__name__}")
        return obj, handler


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
            self._handlers.pop(prefix, None)


    def on(self, schema: type[CallbackData]) -> Callable[[_H], _H]:
        """
        Decorator to register a handler function for *schema*.

        Automatically registers *schema* with the router if not already registered. Both
        sync and async handlers are supported.

        Parameters
        ----------
        schema : type[CallbackData]
            A :class:`~tgpack.schema.CallbackData` subclass with a ``prefix``.

        Returns
        -------
        callable
            Decorator that binds the function to *schema* and returns it unchanged.

        Raises
        ------
        ValueError
            If *schema* has no prefix or already has a registered handler.
        """
        self.register(schema)
        prefix = schema._prefix
        if prefix in self._handlers:
            raise ValueError(f"Handler already registered for schema {schema.__name__}")

        def _decorator(func: _H) -> _H:
            if prefix in self._handlers:
                raise ValueError(
                    f"Handler already registered for schema {schema.__name__}"
                )
            self._handlers[prefix] = func
            return func

        return _decorator


    async def dispatch(
        self,
        data: str | bytes | bytearray | memoryview,
        /,
        *args: Any,
        encoding: str | None = None,
        **kwargs: Any
    ) -> Any:
        """
        Unpack *data* and invoke the registered handler (sync or async).

        Parameters
        ----------
        data : str | bytes | bytearray | memoryview
            Encoded callback data string **or** raw packed bytes.
        *args : Any
            Extra positional arguments forwarded to the handler after the unpacked
            schema instance.
        encoding : str, optional
            One of :data:`~tgpack.encoding.SUPPORTED_ENCODINGS`. Defaults to
            :func:`~tgpack.encoding.get_default_encoding`.
        **kwargs : Any
            Extra keyword arguments forwarded to the handler.

        Returns
        -------
        Any
            The handler's return value.
        """
        obj, handler = self._resolve_handler(data, encoding)
        result = handler(obj, *args, **kwargs)
        if inspect.isawaitable(result):
            return await result
        return result


    def dispatch_sync(
        self,
        data: str | bytes | bytearray | memoryview,
        /,
        *args: Any,
        encoding: str | None = None,
        **kwargs: Any
    ) -> Any:
        """
        Synchronously unpack *data* and invoke the registered sync handler.

        Parameters
        ----------
        data : str | bytes | bytearray | memoryview
            Encoded callback data string **or** raw packed bytes.
        *args : Any
            Extra positional arguments forwarded to the handler after the unpacked
            schema instance.
        encoding : str, optional
            One of :data:`~tgpack.encoding.SUPPORTED_ENCODINGS`. Defaults to
            :func:`~tgpack.encoding.get_default_encoding`.
        **kwargs : Any
            Extra keyword arguments forwarded to the handler.

        Returns
        -------
        Any
            The handler's return value.

        Raises
        ------
        TypeError
            If the matched handler is asynchronous.
        """
        obj, handler = self._resolve_handler(data, encoding)
        result = handler(obj, *args, **kwargs)
        if inspect.isawaitable(result):
            if inspect.iscoroutine(result):
                result.close()
            handler_name = getattr(handler, "__name__", repr(handler))
            raise TypeError(
                f"Handler {handler_name!r} is async; use 'await router.dispatch(...)'"
            )
        return result
    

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
        self,
        data: str | bytes | bytearray | memoryview,
        *,
        encoding: str | None = None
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
        prefix = decode_prefix(reader)

        schema = self._schemas.get(prefix)
        if schema is None:
            raise UnpackError(f"Unknown prefix {prefix}, no schema registered")
        return schema._unpack_from_reader(reader)


    def try_unpack(
        self,
        data: str | bytes | bytearray | memoryview,
        *,
        encoding: str | None = None
    ) -> CallbackData | None:
        """
        Try to unpack, returning ``None`` on :class:`~tgpack.exceptions.TgPackError`.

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
            The unpacked instance, or ``None`` on unpacking or validation error.
        """
        try:
            return self.unpack(data, encoding=encoding)
        except TgPackError:
            return None


    def try_unpack_bytes(
        self, data: bytes | bytearray | memoryview
    ) -> CallbackData | None:
        """
        Try to unpack raw bytes, returning ``None`` on
        :class:`~tgpack.exceptions.TgPackError`.

        Parameters
        ----------
        data : bytes | bytearray | memoryview
            Raw packed bytes.

        Returns
        -------
        CallbackData | None
            The unpacked instance, or ``None`` on unpacking or validation error.
        """
        try:
            return self.unpack_bytes(data)
        except TgPackError:
            return None
