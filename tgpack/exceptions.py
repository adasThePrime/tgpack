"""
Exceptions hierarchy for the tgpack library.

All exceptions inherit from :class:`TgPackError` so callers can catch everything with a
single ``except TgPackError``.
"""


class TgPackError(Exception):
    """
    Base exception for all tgpack errors.

    Parameters
    ----------
    message : str
        Human-readable description of the error.
    """


class PackError(TgPackError):
    """
    Raised when serialization (packing) fails.

    Parameters
    ----------
    message : str
        Description of what went wrong during packing.
    """


class UnpackError(TgPackError):
    """
    Raised when deserialization (unpacking) fails.

    Parameters
    ----------
    message : str
        Description of what went wrong during unpacking.
    """


class SchemaError(TgPackError):
    """
    Raised for invalid schema definitions.

    Parameters
    ----------
    message : str
        Description of the schema configuration problem.
    """


class ValidationError(TgPackError):
    """
    Raised when a field value fails validation.

    Parameters
    ----------
    message : str
        Description of the validation failure.
    """


class SizeLimitError(TgPackError):
    """
    Raised when packed data exceeds the Telegram 64-byte limit.

    Parameters
    ----------
    message : str
        Description including the actual vs allowed size.
    """


class PrefixConflictError(TgPackError):
    """
    Raised when two schemas share the same prefix in a router.

    Parameters
    ----------
    message : str
        Description including the conflicting prefix and schema names.
    """


class HandlerNotFoundError(UnpackError):
    """
    Raised when a decoded schema has no handler registered in a router.

    Paraeters
    ---------
    message : str
        Description including the schema name lacking a handler.
    """
