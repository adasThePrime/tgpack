"""
Low-level byte buffer utilities for binary serialization.

Provides :class:`Buffer` for writing and :class:`Reader` for reading binary data with
bounds-checking.
"""

from __future__ import annotations

from .exceptions import UnpackError


class Buffer:
    """
    Growable byte buffer for building packed binary data.

    Wraps :class:`bytearray` and adds convenience helpers for writing individual bytes
    and querying the current size.

    Examples
    --------
    >>> buf = Buffer()
    >>> buf.write(b"\\x01\\x02")
    >>> buf.write_byte(0xFF)
    >>> buf.getvalue()
    b'\\x01\\x02\\xff'
    """

    __slots__ = ("_buf",)

    def __init__(self) -> None:
        self._buf = bytearray()

    def __len__(self) -> int:
        """
        Return the number of bytes written.

        Returns
        -------
        int
            Current buffer length in bytes.
        """
        return len(self._buf)

    def write(self, data: bytes | bytearray | memoryview) -> None:
        """
        Append raw bytes-like data to the buffer.

        Parameters
        ----------
        data : bytes | bytearray | memoryview
            Bytes-like object to append.
        """
        self._buf += data

    def write_byte(self, value: int) -> None:
        """
        Append a single byte (masked to 0-255).

        Parameters
        ----------
        value : int
            Integer whose lowest 8 bits are written.
        """
        self._buf.append(value & 0xFF)

    def getvalue(self) -> bytes:
        """
        Return all bytes written so far.

        Returns
        -------
        bytes
            Complete buffer contents.
        """
        return bytes(self._buf)

    def clear(self) -> None:
        """
        Discard all written data and reset the buffer.
        """
        self._buf.clear()


class Reader:
    """
    Sequential reader over an immutable byte sequence.

    Provides bounds-checked reads, peek and position control.

    Parameters
    ----------
    data : bytes | bytearray | memoryview
        The raw bytes-like sequence to read from.

    Examples
    --------
    >>> r = Reader(b"\\x01\\x02\\x03")
    >>> r.read(2)
    b'\\x01\\x02'
    >>> r.remaining
    1
    """

    __slots__ = ("_data", "_pos")

    def __init__(self, data: bytes | bytearray | memoryview) -> None:
        self._data = data if isinstance(data, bytes) else bytes(memoryview(data))
        self._pos = 0


    @property
    def position(self) -> int:
        """
        Current read position (byte offset).

        Returns
        -------
        int
            Current offset into the data.
        """
        return self._pos


    @position.setter
    def position(self, value: int) -> None:
        """
        Set the read position.

        Parameters
        ----------
        value : int
            New byte offset.

        Raises
        ------
        ValueError
            If *value* is out of the valid range ``[0, len(data)]``.
        """
        if value < 0 or value > len(self._data):
            raise ValueError(f"Position {value} out of range 0 to {len(self._data)}")
        self._pos = value


    @property
    def remaining(self) -> int:
        """
        Number of unread bytes.

        Returns
        -------
        int
            Bytes left to read.
        """
        return len(self._data) - self._pos


    @property
    def exhausted(self) -> bool:
        """
        Whether all bytes have been consumed.

        Returns
        -------
        bool
            ``True`` if no bytes remain.
        """
        return self._pos >= len(self._data)


    def read(self, n: int) -> bytes:
        """
        Read exactly *n* bytes, advancing the position.

        Parameters
        ----------
        n : int
            Number of bytes to read.

        Returns
        -------
        bytes
            The next *n* bytes.

        Raises
        ------
        UnpackError
            If *n* is negative or fewer than *n* bytes remain.
        """
        if n < 0:
            raise UnpackError(f"Cannot read negative byte count: {n}")
        end = self._pos + n
        if end > len(self._data):
            raise UnpackError(
                f"Need {n} bytes at offset {self._pos}, "
                f"but only {len(self._data) - self._pos} remain"
            )
        chunk = self._data[self._pos : end]
        self._pos = end
        return chunk


    def read_byte(self) -> int:
        """
        Read a single byte and return it as an integer.

        Returns
        -------
        int
            The byte value (0-255).

        Raises
        ------
        UnpackError
            If no bytes remain.
        """
        if self._pos >= len(self._data):
            raise UnpackError(f"No bytes left at offset {self._pos}")
        val = self._data[self._pos]
        self._pos += 1
        return val


    def peek(self, n: int) -> bytes:
        """
        Look at the next *n* bytes without consuming them.

        Parameters
        ----------
        n : int
            Number of bytes to peek.

        Returns
        -------
        bytes
            The next *n* bytes (or fewer if near the end).

        Raises
        ------
        UnpackError
            If *n* is negative.
        """
        if n < 0:
            raise UnpackError(f"Cannot peek negative byte count: {n}")
        return self._data[self._pos : self._pos + n]
