"""
Built-in validators for use with :func:`tgpack.fields.field`.

Validators are callables that accept a value and raise
:class:`~tgpack.exceptions.ValidationError` on failure. Three kinds
exist:

* **Direct Validators**: call with a value: ``email(value)``
* **Factory Validators**: call to *create* a validator:
    ``between(1, 10)`` returns a callable that checks ``1 <= value <= 10``
* **RegexValidator**: acts as both a validator and a match utility;
    ``regex(r'...')`` validates, ``.test()`` returns ``re.Match``,
    ``.extract()`` / ``.groups()`` / ``.groupdict()`` pull out captures

Categories of direct validators:

* **Format**: ``email``, ``url``, ``ip_address``, ``ipv4``, ``ipv6``
    (expose ``.parse()`` returning stdlib objects; ``email`` and ``url``
    also expose ``.normalize()`` for Punycode/Unicode)
* **Numeric**: ``positive``, ``non_negative``
* **Path safety**: ``safe_path``, ``no_path_traversal``, ``filename``
    (expose ``.parse()`` returning :class:`pathlib.PurePosixPath`)

Examples
--------
>>> from tgpack import CallbackData, UInt8, Str, field
>>> from tgpack import validators as V
>>>
>>> class Contact(CallbackData, prefix=1):
...     age: UInt8 = field(ge=0, le=150)
...     email: Str = field(check=V.email)
...     code: Str = field(check=V.regex(r'^[A-Z]{2,3}$'))

IDN / Punycode normalization and parsing:

>>> V.url.normalize("https://例え.example.com/パス/ページ")
'https://xn--r8jz45g.example.com/%E3%83%91%E3%82%B9/%E3%83%9A%E3%83%BC%E3%82%B8'
>>> V.ip_address.parse("10.0.0.1")
IPv4Address('10.0.0.1')
>>>
>>> # Path safety:
>>> V.safe_path("images/photo.jpg") # OK
>>> V.safe_path("../etc/passwd")    # raises ValidationError
>>> V.filename("report.pdf")        # OK
>>> V.filename("sub/report.pdf")    # raises ValidationError
"""

from __future__ import annotations

import ipaddress
import pathlib
import re
import urllib.parse
from email.utils import parseaddr
from typing import Any, Callable

from .exceptions import ValidationError


class EmailValidator:
    """
    Validates and parses email addresses.

    Validates domain names with IDNA (supporting both ASCII/Punycode and
    internationalized Unicode domains when *allow_idn* is ``True``).

    Parameters
    ----------
    allow_idn : bool, optional
        Allow non-ASCII internationalized domains (default ``True``).

    Examples
    --------
    As a validator:

    >>> from tgpack import validators as V
    >>> V.email("user@example.com")      # OK
    >>> V.email("user@例え.example.com") # OK
    >>> V.email("bad")                   # raises ValidationError

    Parsing and normalizing:

    >>> V.email.parse("user@example.com")
    {'local': 'user', 'domain': 'example.com', 'display_name': ''}
    >>> V.email.normalize("user@例え.example.com")
    'user@xn--r8jz45g.example.com'
    """

    __slots__ = "_allow_idn"

    def __init__(self, *, allow_idn: bool = True) -> None:
        self._allow_idn = allow_idn


    def __repr__(self) -> str:
        return f"EmailValidator(allow_idn={self._allow_idn})"


    def __call__(self, value: Any) -> None:
        """
        Validate that *value* is a well formed email address.

        Parameters
        ----------
        value : Any
            The value to check (should be a string)

        Raises
        ------
        ValidationError
            If *value* is not a valid email format.
        """
        if not isinstance(value, str):
            raise ValidationError(f"Expected str, got {type(value).__name__}")
        if any(ord(ch) < 32 for ch in value):
            raise ValidationError("Invalid email address")
        if "<" not in value and any(ch.isspace() for ch in value):
            raise ValidationError("Invalid email address")
        _, addr = parseaddr(value)
        if not addr or "@" not in addr:
            raise ValidationError("Invalid email address")
        local, domain = addr.rsplit("@", 1)
        if not local or not domain or "." not in domain:
            raise ValidationError("Invalid email address")
        if any(ch.isspace() or ord(ch) < 32 for ch in local + domain):
            raise ValidationError("Invalid email address")
        if not self._allow_idn and not (local.isascii() and domain.isascii()):
            raise ValidationError("Non-ASCII email address not allowed")
        try:
            domain.encode("idna").decode("idna")
        except UnicodeError as exc:
            raise ValidationError("Invalid email domain") from exc


    def parse(self, value: str) -> dict[str, str]:
        """
        Validate and parse an email address.

        Parameters
        ----------
        value : str
            Email address string.

        Returns
        -------
        dict[str, str]
            Dictionary with ``local``, ``domain``, and ``display_name`` keys.

        Raises
        ------
        ValidationError
            If *value* is not a valid email.
        """
        self(value)
        display_name, addr = parseaddr(value)
        local, domain = addr.rsplit("@", 1)
        return {"local": local, "domain": domain, "display_name": display_name}


    def normalize(self, value: str, *, encoding: str = "punycode") -> str:
        """
        Validate and normalize an email address domain.

        Parameters
        ----------
        value : str
            Email address string.
        encoding : str, optional
            ``"punycode"`` or ``"ascii"`` (default) to encode IDN domains to ASCII
            Punycode, or ``"unicode"`` / ``"non_ascii"`` to decode Punycode domains to
            Unicode.

        Returns
        -------
        str
            Normalized ``local@domain`` string.

        Raises
        ------
        ValidationError
            If *value* is not a valid email.
        ValueError
            If *encoding* is unknown.
        """
        parts = self.parse(value)
        domain = parts["domain"]
        if encoding in ("punycode", "ascii"):
            norm_domain = domain.encode("idna").decode("ascii")
        elif encoding in ("unicode", "non_ascii"):
            try:
                norm_domain = domain.encode("idna").decode("idna")
            except UnicodeError as exc:
                raise ValidationError("Invalid email domain") from exc
        else:
            raise ValueError(f"Unknown encoding: {encoding!r}")
        return f"{parts['local']}@{norm_domain}"


email = EmailValidator()
"""
Default :class:`EmailValidator` singleton.

Email address and IDNA domain validation. Supports both ASCII/Punycode and
Unicode domains while rejecting whitespace and control characters.

* ``V.email(value)`` — validate (raises :class:`~tgpack.exceptions.ValidationError`)
* ``V.email.parse(value)`` — return ``{'local', 'domain', 'display_name'}``
* ``V.email.normalize(value, encoding='punycode')`` — convert domain between Punycode
    (``'punycode'`` / ``'ascii'``) and Unicode (``'unicode'`` / ``'non_ascii'``)

To disallow non-ASCII local parts or domains, instantiate
``EmailValidator(allow_idn=False)``.

Examples
--------
>>> from tgpack import Str, field, validators as V
>>> email_field : Str = field(check=V.email)
>>> V.email("user@例え.example.com")
>>> V.email.normalize("user@例え.example.com")
'user@xn--r8jz45g.example.com'
"""


class UrlValidator:
    """
    Validates and parses URLs.

    Validates scheme, host (including IPv4, IPv6, ASCII domains, Punycode, and
    internationalized Unicode domains when *allow_idn* is ``True``), and port numbers.

    Parameters
    ----------
    allowed_schemes : tuple[str, ...], optional
        URL schemes to accept. Defaults to ``("http", "https")``.
    allow_idn : bool, optional
        Allow non-ASCII internationalized hostnames (default ``True``).

    Examples
    --------
    >>> V.url("http://example.com/path?q=1") # OK
    >>> V.url("https://例え.example.com")    # OK
    >>> V.url("ftp://example.com")           # raises ValidationError
    >>> V.url("https://例え.example.com/パス/ページ")
    'https://xn--r8jz45g.example.com/%E3%83%91%E3%82%B9/%E3%83%9A%E3%83%BC%E3%82%B8'
    """

    __slots__ = ("_schemes", "_allow_idn")
    
    _PCT_NON_ASCII_RE = re.compile(r"(?:%[89A-Fa-f][0-9A-Fa-f])+")

    def __init__(
        self,
        allowed_schemes: tuple[str, ...] = ("http", "https"),
        *,
        allow_idn: bool = True
    ) -> None:
        self._schemes = allowed_schemes
        self._allow_idn = allow_idn


    def __repr__(self) -> str:
        return (
            f"UrlValidator(schemes={self._schemes}, allow_idn={self._allow_idn})"
        )


    def __call__(self, value: Any) -> None:
        """
        Validate that *value* is a URL.

        Parameters
        ----------
        value : Any
            The value to check (should be a string).
        
        Raises
        ------
        ValidationError
            If *value* is not a valid URL.
        """
        if not isinstance(value, str):
            raise ValidationError(f"Expected str, got {type(value).__name__}")
        if any(ch.isspace() or ord(ch) < 32 for ch in value):
            raise ValidationError("Invalid whitespace/control chars in URL")
        if "\\" in value:
            raise ValidationError("Backslashes are not allowed in URLs")
        
        try:
            result = urllib.parse.urlparse(value)
            if result.scheme not in self._schemes:
                raise ValidationError(f"URL scheme must be one of {self._schemes}")
            _ = result.port
            host = result.hostname
        except ValueError as exc:
            raise ValidationError(f"Invalid URL") from exc
        
        if not host:
            raise ValidationError("URL has no host")
        if not self._allow_idn and not host.isascii():
            raise ValidationError("Non-ASCII host not allowed")

        try:
            ipaddress.ip_address(host)
        except ValueError:
            try:
                host.encode("idna").decode("idna")
            except UnicodeError as exc:
                raise ValidationError("Invalid URL host") from exc


    @classmethod
    def _unquote_non_ascii(cls, text: str) -> str:
        """
        Decode percent-encoded UTF-8 sequences (>= 0x80), preserving ASCII escapes.

        Parameters
        ----------
        text : str
            URL string.

        Returns
        -------
        str
            URL string with percent-encoded UTF-8 sequences decoded to Unicode.
        """

        def _repl(match: re.Match[str]) -> str:
            raw = bytes.fromhex(match.group(0).replace("%", ""))
            try:
                return raw.decode("utf-8")
            except UnicodeDecodeError:
                return match.group(0)

        return cls._PCT_NON_ASCII_RE.sub(_repl, text)


    def parse(self, value: str) -> urllib.parse.ParseResult:
        """
        Validate and parse a URL.

        Parameters
        ----------
        value : str
            URL string.

        Returns
        -------
        urllib.parse.ParseResult
            Parsed URL with ``scheme``, ``netloc``, ``path``, ``params``, ``query``, and
            ``fragment`` attributes.
        """
        self(value)
        return urllib.parse.urlparse(value)


    def normalize(
        self,
        value: str,
        *,
        encoding: str = "punycode"
    ) -> str:
        """
        Validate and normalize a URL to Punycode/ASCII or Unicode.

        Parameters
        ----------
        value : str
            URL string.
        encoding : str, optional
            ``"punycode"`` / ``"ascii"`` (default) to encode the host to Punycode and
            percent-encode non-ASCII path/query/fragment, or ``"unicode"`` /
            ``"non_ascii"`` to decode Punycode host and percent-encoded UTF-8 sequences
            to readable Unicode.

        Returns
        -------
        str
            Normalized URL string.

        Raises
        ------
        ValidationError
            If *value* is not a valid URL.
        ValueError
            If *encoding* is unknown.
        """
        if encoding not in ("punycode", "ascii", "unicode", "non_ascii"):
            raise ValueError(f"Unknown encoding: {encoding!r}")
        result = self.parse(value)
        host = result.hostname or ""

        try:
            ipaddress.ip_address(host)
            norm_host = f"[{host}]" if ":" in host else host
        except ValueError:
            if encoding in ("punycode", "ascii"):
                norm_host = host.encode("idna").decode("ascii")
            else:
                norm_host = host.encode("idna").decode("idna")

        userinfo = ""
        if result.username is not None:
            user = result.username
            pwd = result.password
            if encoding in ("punycode", "ascii"):
                user = urllib.parse.quote(user, safe="-._~!$&'()*+,;=%")
                if pwd is not None:
                    pwd = urllib.parse.quote(pwd, safe="-._~!$&'()*+,;=%")
            userinfo = f"{user}:{pwd}@" if pwd is not None else f"{user}@"
        port_part = f":{result.port}" if result.port is not None else ""
        netloc = f"{userinfo}{norm_host}{port_part}"

        if encoding in ("punycode", "ascii"):
            path = urllib.parse.quote(result.path, safe="/:@-._~!$&'()*+,;=%")
            params = urllib.parse.quote(result.params, safe="/:@-._~!$&'()*+,;=%")
            query = urllib.parse.quote(result.query, safe="=&:@/?+-._~!$'()*,;%")
            fragment = urllib.parse.quote(result.fragment, safe="=&:@/?+-._~!$'()*,;%")
        else:
            path = self._unquote_non_ascii(result.path)
            params = self._unquote_non_ascii(result.params)
            query = self._unquote_non_ascii(result.query)
            fragment = self._unquote_non_ascii(result.fragment)

        return urllib.parse.urlunparse(
            (result.scheme, netloc, path, params, query, fragment)
        )


url = UrlValidator()
"""
Default :class:`UrlValidator` singleton.

Validates URL scheme, port, non-empty host (IPv4, IPv6, ASCII, Punycode,
or Unicode IDN), and rejects whitespace or control characters.

* ``V.url(value)`` — validate (raises :class:`~tgpack.exceptions.ValidationError`)
* ``V.url.parse(value)`` — return :class:`urllib.parse.ParseResult`
* ``V.url.normalize(value, encoding='punycode')`` — normalize host/path/query
    to ASCII Punycode (``'punycode'`` / ``'ascii'``) or readable Unicode
    (``'unicode'`` / ``'non_ascii'``)

To customize schemes or disallow non-ASCII hosts, instantiate
``UrlValidator(allowed_schemes=('ftp',), allow_idn=False)``.

Examples
--------
>>> V.url("https://例え.example.com")
>>> V.url.normalize("https://例え.example.com/パス/ページ")
'https://xn--r8jz45g.example.com/%E3%83%91%E3%82%B9/%E3%83%9A%E3%83%BC%E3%82%B8'
>>> V.url.parse("https://example.com/path?q=1").netloc
'example.com'
"""


class IpAddressValidator:
    """
    Validates and parses IP addresses.

    Accepts both IPv4 and IPv6 addresses. The :meth:`parse` method returns an
    :class:`~ipaddress.IPv4Address` or :class:`~ipaddress.IPv6Address` object.

    Examples
    --------
    >>> V.ip_address("192.168.1.1")    # OK (IPv4)
    >>> V.ip_address("::1")            # OK (IPv6)
    >>> V.ip_address.parse("10.0.0.1")
    IPv4Address('10.0.0.1')
    >>> V.ip_address("::1")
    IPv6Address('::1')
    """

    __slots__ = ()

    def __repr__(self) -> str:
        return "IpAddressValidator()"
    

    def __call__(self, value: Any) -> None:
        """
        Validate that *value* is a valid IPv4 or IPv6 address.

        Parameters
        ----------
        value : Any
            The value to check (should be a string).

        Raises
        ------
        ValidationError
            If *value* is not valid IP address.
        """
        if not isinstance(value, str):
            raise ValidationError(f"Expected str, got {type(value).__name__}")
        if "%" in value:
            raise ValidationError("IPv6 address must not contain a zone ID")
        try:
            ipaddress.ip_address(value)
        except ValueError:
            raise ValidationError("Invalid IP address")


    def parse(self, value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
        """
        Validate and parse an IP address.

        Parameters
        ----------
        value : str
            IP address string (v4 or v6).

        Returns
        -------
        ipaddress.IPv4Address | ipaddress.IPv6Address
            Parsed IP address object.

        Raises
        ------
        ValidationError
            If *value* is not a valid IP address.
        """
        self(value)
        return ipaddress.ip_address(value)


ip_address = IpAddressValidator()
"""
Default :class:`IpAddressValidator` singleton.

Accepts both IPv4 and IPv6 addresses.

* ``V.ip_address(value)`` — validate (raises
    :class:`~tgpack.exceptions.ValidationError`)
* ``V.ip_address.parse(value)`` — return :class:`~ipaddress.IPv4Address` or
    :class:`~ipaddress.IPv6Address`

Examples
--------
>>> V.ip_address("192.168.1.1")
>>> V.ip_address("::1")
>>> V.ip_address.parse("10.0.0.1")
IPv4Address('10.0.0.1')
"""


class IPv4Validator:
    """
    Validates and parses IPv4 addresses.

    Accepts only IPv4 addresses (dotted quad notation).

    Examples
    --------
    >>> V.ipv4("192.168.1.1")    # OK
    >>> V.ipv4("::1")            # raises ValidationError
    >>> V.ipv4.parse("10.0.0.1")
    IPv4Address('10.0.0.1')
    """

    __slots__ = ()

    def __repr__(self) -> str:
        return "IPv4Validator()"


    def __call__(self, value: Any) -> None:
        """
        Validate that *value* is a valid IPv4 address.

        Parameters
        ----------
        value : Any
            The value to check (should be a string).
        
        Raises
        ------
        ValidationError
            If *value* is not a valid IPv4 address.
        """
        if not isinstance(value, str):
            raise ValidationError(f"Expected str, got {type(value).__name__}")
        try:
            addr = ipaddress.ip_address(value)
        except ValueError:
            raise ValidationError("Invalid IPv4 address")
        if not isinstance(addr, ipaddress.IPv4Address):
            raise ValidationError("Expected IPv4 address, got IPv6")


    def parse(self, value: str) -> ipaddress.IPv4Address:
        """
        Validate and parse an IPv4 address.

        Parameters
        ----------
        value : str
            IPv4 address string.

        Returns
        -------
        ipaddress.IPv4Address
            Parsed IPv4 address object.

        Raises
        ------
        ValidationError
            If *value* is not a valid IPv4 address.
        """
        self(value)
        return ipaddress.IPv4Address(value)


ipv4 = IPv4Validator()
"""
Default :class:`IPv4Validator` singleton.

Accepts only IPv4 addresses (dotted quad notation).

* ``V.ipv4(value)`` — validate (raises :class:`~tgpack.exceptions.ValidationError`)
* ``V.ipv4.parse(value)`` — return :class:`~ipaddress.IPv4Address`

Examples
--------
>>> V.ipv4("192.168.1.1")
>>> V.ipv4.parse("10.0.0.1")
IPv4Address('10.0.0.1')
"""


class IPv6Validator:
    """
    Validates and parses IPv6 addresses.

    Accepts only IPv6 addresses.

    Examples
    --------
    >>> V.ipv6("::1")         # OK
    >>> V.ipv6("2001:db8::1") # OK
    >>> V.ipv6("192.168.1.1") # raises ValidationError
    >>> V.ipv6.parse("::1")
    """

    __slots__ = ()

    def __repr__(self) -> str:
        return "IPv6Validator()"


    def __call__(self, value: Any) -> None:
        """
        Validate that *value* is a valid IPv6 address.

        Parameters
        ----------
        value : Any
            The value to check (should be a string).

        Raises
        ------
        ValidationError
            If *value* is not a valid IPv6 address.
        """
        if not isinstance(value, str):
            raise ValidationError(f"Expected str, got {type(value).__name__}")
        if "%" in value:
            raise ValidationError("IPv6 address must not contain a zone ID")
        try:
            addr = ipaddress.ip_address(value)
        except ValueError:
            raise ValidationError("Invalid IPv6 address")
        if not isinstance(addr, ipaddress.IPv6Address):
            raise ValidationError("Expected IPv6 address, got IPv4")


    def parse(self, value: str) -> ipaddress.IPv6Address:
        """
        Validate and parse an IPv6 address.

        Parameters
        ----------
        value : str
            IPv6 address string.

        Returns
        -------
        ipaddress.IPv6Address
            Parsed IPv6 address object.

        Raises
        ------
        ValidationError
            If *value* is not a valid IPv6 address.
        """
        self(value)
        return ipaddress.IPv6Address(value)


ipv6 = IPv6Validator()
"""
Default :class:`IPv6Validator` singleton.

Accepts only IPv6 addresses.

* ``V.ipv6(value)`` — validate (raises :class:`~tgpack.exceptions.ValidationError`)
* ``V.ipv6.parse(value)`` — return :class:`~ipaddress.IPv6Address`

Examples
--------
>>> V.ipv6("::1")
>>> V.ipv6.parse("2001:db8::1")
IPv6Address('2001:db8::1')
"""


class SafePathValidator:
    """
    Validates that path is safe (no traversal, no absolute, no null bytes).

    Examples
    --------
    >>> V.safe_path("images/photo.jpg") # OK
    >>> V.safe_path("../etc/passwd")    # raises ValidationError
    >>> V.safe_path.parse("a/b/c.txt")
    PurePosixPath('a/b/c.txt')
    """

    __slots__ = ()

    def __repr__(self) -> str:
        return "SafePathValidator()"


    def __call__(self, value: Any) -> None:
        """
        Validate that *value* is a safe, non traversal relative path.

        Rejects path traversal (``..``), null bytes and absolute paths (Unix and
        Windows).

        Parameters
        ----------
        value : Any
            The value to check (should be a string).

        Raises
        ------
        ValidationError
            If *value* contains traversal sequences, null bytes or is an absolute path.
        """
        if not isinstance(value, str):
            raise ValidationError(f"Expected str, got {type(value).__name__}")
        if not value:
            raise ValidationError("Path must not be empty")
        if "\x00" in value:
            raise ValidationError("Path contains null byte")
        if any(ord(ch) < 32 for ch in value):
            raise ValidationError("Path contains control characters")
        posix = pathlib.PurePosixPath(value)
        win = pathlib.PureWindowsPath(value)
        if (
            posix.is_absolute()
            or win.is_absolute()
            or bool(win.drive)
            or value[0] in ("/", "\\")
        ):
            raise ValidationError("Absolute paths are not allowed")
        if ":" in value:
            raise ValidationError("Path must not contain ':'")
        if ".." in posix.parts or ".." in win.parts:
            raise ValidationError("Path contains traversal sequence")
        for seg in value.replace("\\", "/").split("/"):
            if seg and seg != "." and (seg.endswith(".") or seg.endswith(" ")):
                raise ValidationError("Path component must not end with '.' or space")


    def parse(self, value: str) -> pathlib.PurePosixPath:
        """
        Validate and parse a safe path.

        Parameters
        ----------
        value : str
            Relative path string.

        Returns
        -------
        pathlib.PurePosixPath
            Parsed path object.

        Raises
        ------
        ValidationError
            If *value* is not a safe path.
        """
        self(value)
        return pathlib.PurePosixPath(value)


safe_path = SafePathValidator()
"""
Default :class:`SafePathValidator` singleton.

Accepts non-empty relative paths only; rejects ``..`` traversal (both
``/`` and ``\\``), null bytes (``\\x00``), and Unix/Windows/UNC absolute paths.

* ``V.safe_path(value)`` — validate (raises :class:`~tgpack.exceptions.ValidationError`)
* ``V.safe_path.parse(value)`` — return :class:`pathlib.PurePosixPath`

Examples
--------
>>> V.safe_path("images/photo.jpg")
>>> V.safe_path.parse("a/b/c.txt")
PurePosixPath('a/b/c.txt')
"""


class NoPathTraversalValidator:
    """
    Validates that a path has no ``..`` traversal or null bytes.

    Unlike :class:`SafePathValidator`, allows absolute paths.

    Examples
    --------
    >>> V.no_path_traversal("/var/log/app.log") # OK
    >>> V.no_path_traversal("../../etc/passwd") # raises ValidationError
    >>> V.no_path_traversal.parse("a/b.txt")
    PurePosixPath('a/b.txt')
    """

    __slots__ = ()

    def __repr__(self) -> str:
        return "NoPathTraversalValidator()"
    

    def __call__(self, value: Any) -> None:
        """
        Validate that *value* does not contain path traversal.

        Parameters
        ----------
        value : Any
            The value to check (should be a string).

        Raises
        ------
        ValidationError
            If *value* contains ``..`` path segments or null bytes.
        """
        if not isinstance(value, str):
            raise ValidationError(f"Expected str, got {type(value).__name__}")
        if "\x00" in value:
            raise ValidationError("Path contains null byte")
        posix = pathlib.PurePosixPath(value)
        win = pathlib.PureWindowsPath(value)
        if ".." in posix.parts or ".." in win.parts:
            raise ValidationError("Path contains traversal sequence")


    def parse(self, value: str) -> pathlib.PurePosixPath:
        """
        Validate and parse a path.

        Parameters
        ----------
        value : str
            Path string.

        Returns
        -------
        pathlib.PurePosixPath
            Parsed path object.

        Raises
        ------
        ValidationError
            If *value* contains traversal sequences.
        """
        self(value)
        return pathlib.PurePosixPath(value)


no_path_traversal = NoPathTraversalValidator()
"""
Default :class:`NoPathTraversalValidator` singleton.

Rejects ``..`` traversal segments (``/`` and ``\\``) and null bytes (``\\x00``), while
allowing absolute paths (such as ``/var/log/app.log`` or ``C:\\\\data\\\\file.txt``).

* ``V.no_path_traversal(value)`` — validate (raises
    :class:`~tgpack.exceptions.ValidationError`)
* ``V.no_path_traversal.parse(value)`` — return :class:`pathlib.PurePosixPath`

Examples
--------
>>> V.no_path_traversal("/var/log/app.log") # OK
>>> V.no_path_traversal.parse("a/b.txt")
PurePosixPath('a/b.txt')
"""


class FilenameValidator:
    """
    Validates a bare filename (no directory separators or traversal).

    Examples
    --------
    >>> V.filename("photo.jpg")     # OK
    >>> V.filename("sub/photo.jpg") # raises ValidationError
    >>> V.filename("..")            # raises ValidationError
    >>> V.filename.parse("report.pdf")
    PurePosixPath('report.pdf')
    """

    __slots__ = ()

    def __repr__(self) -> str:
        return "FilenameValidator()"


    def __call__(self, value: Any) -> None:
        """
        Validate that *value* is a safe bare filename.

        Rejects slashes, backslashes, null bytes and directory reference
        (``.``, ``..``).

        Parameters
        ----------
        value : Any
            The value to check (should be a string).

        Raises
        ------
        ValidationError
            If *value* contains directory separators, null bytes or directory
            references.
        """
        if not isinstance(value, str):
            raise ValidationError(f"Expected str, got {type(value).__name__}")
        if not value:
            raise ValidationError("Filename must not be empty")
        if "\x00" in value:
            raise ValidationError("Filename contains null byte")
        if "/" in value or "\\" in value:
            raise ValidationError("Filename must not contain path separators")
        if value in (".", ".."):
            raise ValidationError("Filename must not be a directory reference")
        if pathlib.PureWindowsPath(value).drive:
            raise ValidationError("Filename must not contain a drive prefix")


    def parse(self, value: str) -> pathlib.PurePosixPath:
        """
        Validate and parse a filename.

        Parameters
        ----------
        value : str
            Bare filename string.

        Returns
        -------
        pathlib.PurePosixPath
            Parsed path object.

        Raises
        ------
        ValidationError
            If *value* is not a valid filename.
        """
        self(value)
        return pathlib.PurePosixPath(value)


filename = FilenameValidator()
"""
Default :class:`FilenameValidator` singleton.

Rejects empty strings, null bytes (``\\x00``), directory separators
(``/`` and ``\\``), and directory references (``.`` and ``..``).

* ``V.filename(value)`` — validate (raises :class:`~tgpack.exceptions.ValidationError`)
* ``V.filename.parse(value)`` — return :class:`pathlib.PurePosixPath`

Examples
--------
>>> V.filename("report.pdf")
>>> V.filename.parse("report.pdf").suffix
'.pdf'
"""


class RegexValidator:
    """
    Regex validator that doubles as a match extraction utility.

    When called, it acts as a standard validator, raises
    :class:`~tgpack.exceptions.ValidationError` if the value doesn't match. It also
    exposes methods to retrieve match results without raising.

    Parameters
    ----------
    pattern : str
        Regular expression pattern.
    fullmatch : bool, optional
        If ``True``, the **entire** string must match (like ``re.fullmatch``).  Default
        ``False`` (prefix match).
    flags : int, optional
        Regex flags (e.g. ``re.IGNORECASE``).

    Examples
    --------
    As a validator in ``field()``:

    >>> class Code(CallbackData, prefix=1):
    ...     value: Str = field(check=V.regex(r'^[A-Z]{2,3}$'))

    As a standalone match utility:

    >>> rv = V.regex(r'(?P<prefix>[A-Z]+)(?P<num>\\d+)')
    >>> rv.test("ABC123").group("prefix")
    'ABC'
    >>> rv.groupdict("XY99")
    {'prefix': 'XY', 'num': '99'}
    >>> rv.extract("AB42", group="num")
    '42'
    """

    __slots__ = ("pattern", "_compiled", "_fullmatch")

    def __init__(
        self,
        pattern: str,
        *,
        fullmatch: bool = False,
        flags: int = 0
    ) -> None:
        self.pattern = pattern
        self._compiled = re.compile(pattern, flags)
        self._fullmatch = fullmatch


    def __repr__(self) -> str:
        mode = "fullmatch" if self._fullmatch else "match"
        return f"RegexValidator({self.pattern!r}, {mode})"


    def __call__(self, value: Any) -> None:
        """
        Validate *value* against the pattern.

        Parameters
        ----------
        value : Any
            Must be a ``str`` that matches the pattern.

        Raises
        ------
        ValidationError
            If *value* is not a string or doesn't match.
        """
        if not isinstance(value, str):
            raise ValidationError(f"Expected str, got {type(value).__name__}")
        if not self._match_fn(value):
            mode = "fullmatch" if self._fullmatch else "match"
            raise ValidationError(f"Value does not {mode} pattern")


    def _match_fn(self, value: str) -> re.Match[str] | None:
        """
        Dispatch to ``match`` or ``fullmatch``.

        Parameters
        ----------
        value : str
            String to match.

        Returns
        -------
        re.Match | None
            The match object, or ``None`` if no match.
        """
        if self._fullmatch:
            return self._compiled.fullmatch(value)
        return self._compiled.match(value)


    def test(self, value: str) -> re.Match[str] | None:
        """
        Test *value* against the pattern without raising.

        Parameters
        ----------
        value : str
            String to test.

        Returns
        -------
        re.Match | None
            The match object, or ``None`` if no match.
        """
        return self._match_fn(value)


    def extract(
        self, value: str, group: int | str = 0
    ) -> str | None:
        """
        Extract a single capture group from the match.

        Parameters
        ----------
        value : str
            String to match.
        group : int | str, optional
            Group index (``0`` = whole match) or named group.

        Returns
        -------
        str | None
            The captured text, or ``None`` if no match.

        Examples
        --------
        >>> rv = V.regex(r'(?P<code>[A-Z]+)(?P<num>\\d+)')
        >>> rv.extract("AB42", group="num")
        '42'
        """
        m = self._match_fn(value)
        if m is None:
            return None
        try:
            return m.group(group)
        except (IndexError, re.error):
            return None


    def groups(self, value: str) -> tuple[str | Any, ...] | None:
        """
        Return all positional capture groups.

        Parameters
        ----------
        value : str
            String to match.

        Returns
        -------
        tuple[str | Any, ...] | None
            Captured groups, or ``None`` if no match.

        Examples
        --------
        >>> rv = V.regex(r'([A-Z]+)(\\d+)')
        >>> rv.groups("AB42")
        ('AB', '42')
        """
        m = self._match_fn(value)
        return m.groups() if m else None


    def groupdict(self, value: str) -> dict[str, str | Any] | None:
        """
        Return named capture groups as a dictionary.

        Parameters
        ----------
        value : str
            String to match.
        
        Returns
        -------
        dict[str, str | Any] | None
            ``{name: value}`` mapping, or ``None`` if no match.

        Examples
        --------
        >>> rv = V.regex(r'(?P<code>[A-Z]+)(?P<num>\\d+)')
        >>> rv.groupdict("AB42")
        {'code': 'AB', 'num': '42'}
        """
        m = self._match_fn(value)
        return m.groupdict() if m else None


    def findall(self, value: str) -> list[Any]:
        """
        Find all non-overlapping matches.

        Parameters
        ----------
        value : str
            String to search.

        Returns
        -------
        list[Any]
            List of matches (strings or tuples of groups).
        """
        return self._compiled.findall(value)


    def sub(self, repl: str, value: str, count: int = 0) -> str:
        """
        Replace matches with *repl*.

        Parameters
        ----------
        repl : str
            Replacement string (may contain backreferences).
        value : str
            Input string.
        count : int, optional
            Max replacements (``0`` = unlimited).

        Returns
        -------
        str
            String with replacements applied.
        """
        return self._compiled.sub(repl, value, count=count)


def regex(
    pattern: str,
    *,
    fullmatch: bool = False,
    flags: int = 0
) -> RegexValidator:
    """
    Create a :class:`RegexValidator` instance.

    Use as a validator in :func:`~tgpack.fields.field()`::

        code: Str = field(check=V.regex(r'^[A-Z]{2,3}$'))

    Or use standalone for match extraction::

        rv = V.regex(r'(?P<prefix>[A-Z]+)(?P<num>\\d+)')
        rv.test("ABC123")         # re.Match object
        rv.extract("AB42", "num") # '42'
        rv.groupdict("XY99")      # {'prefix': 'XY', 'num': '99'}

    Parameters
    ----------
    pattern : str
        Regular expression pattern.
    fullmatch : bool, optional
        Require the entire string to match (default ``False``).
    flags : int, optional
        Regex flags (e.g. ``re.IGNORECASE``).

    Returns
    -------

    RegexValidator
        A callable validator with match extraction methods.
    """
    return RegexValidator(pattern, fullmatch=fullmatch, flags=flags)


def positive(value: Any) -> None:
    """
    Validate that *value* is a positive number (> 0).

    Parameters
    ----------
    value : Any
        The value to check (should be numeric).

    Raises
    ------
    ValidationError
        If *value* is not positive.
    """
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValidationError(f"Expected a number, got {type(value).__name__}")
    if not (value > 0):
        raise ValidationError("Expected positive value")


def non_negative(value: Any) -> None:
    """
    Validate that *value* is non negative (>= 0).

    Parameters
    ----------
    value : Any
        The value to check (should be numeric).

    Raises
    ------
    ValidationError
        If *value* is negative.
    """
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValidationError(f"Expected a number, got {type(value).__name__}")
    if not (value >= 0):
        raise ValidationError("Expected non-negative value")


def between(
    low: int | float, high: int | float
) -> Callable[[Any], None]:
    """
    Create a validator that checks ``low <= value <= high``.

    Parameters
    ----------
    low : int or float
        Lower bound (inclusive).
    high : int or float
        Upper bound (inclusive).

    Returns
    -------
    callable
        A validator function.

    Examples
    --------
    >>> check = between(1, 100)
    >>> check(50)  # OK
    >>> check(200) # raises ValidationError
    """
    def _check(value: Any) -> None:
        try:
            in_range = low <= value <= high
        except Exception as exc:
            raise ValidationError("Values cannot be compared") from exc
        if not in_range:
            raise ValidationError(f"Value not in range {low} to {high}")

    _check.__qualname__ = f"between({low}, {high})"
    return _check


def one_of(*choices: Any) -> Callable[[Any], None]:
    """
    Create a validator that checks membership in *choices*.

    Parameters
    ----------
    *choices : Any
        Allowed value.

    Returns
    -------
    callable
        A validator function.

    Examples
    --------
    >>> check = one_of("a", "b", "c")
    >>> check("a")  # OK
    >>> check("z")  # raises ValidationError
    """
    allowed = set(choices)

    def _check(value: Any) -> None:
        try:
            in_set = value in allowed
        except Exception as exc:
            raise ValidationError("Value is not checkable for membership") from exc
        if not in_set:
            raise ValidationError("Value is not one of the allowed choices")

    _check.__qualname__ = f"one_of({', '.join(repr(c) for c in choices)})"
    return _check


def matches(pattern: str) -> Callable[[Any], None]:
    """
    Create a validator that checks a regex pattern.

    Parameters
    ----------
    pattern : str
        Regular expression pattern.

    Returns
    -------
    callable
        A validator function.

    Examples
    --------
    >>> check = matches(r'^[A-Z]{2,3}$')
    >>> check("US")  # OK
    >>> check("usa") # raises ValidationError
    """
    compiled = re.compile(pattern)

    def _check(value: Any) -> None:
        if not isinstance(value, str) or not compiled.match(value):
            raise ValidationError("Value does not match pattern")

    _check.__qualname__ = f"matches({pattern!r})"
    return _check


def length(
    min_len: int | None = None, max_len: int | None = None
) -> Callable[[Any], None]:
    """
    Create a validator that checks the length of a value.

    Parameters
    ----------
    min_len : int or None, optional
        Minimum length (inclusive).
    max_len : int or None, optional
        Maximum length (inclusive).

    Returns
    -------
    callable
        A validator function.

    Examples
    --------
    >>> check = length(min_len=2, max_len=10)
    >>> check("hi") # OK
    >>> check("x")  # raises ValidationError
    """
    def _check(value: Any) -> None:
        try:
            n = len(value)
        except TypeError as exc:
            raise ValidationError(
                f"Expected sized value, got {type(value).__name__}"
            ) from exc
        except Exception as exc:
            raise ValidationError("Length check failed") from exc
        if min_len is not None and n < min_len:
            raise ValidationError(f"Length {n} is below minimum {min_len}")
        if max_len is not None and n > max_len:
            raise ValidationError(f"Length {n} exceeds maximum {max_len}")

    _check.__qualname__ = f"length(min={min_len}, max={max_len})"
    return _check


def custom(
    fn: Callable[[Any], bool | None], msg: str | None = None
) -> Callable[[Any], None]:
    """
    Wrap an arbitrary function as a validator.

    Parameters
    ----------
    fn : callable
        A function that takes a value and returns ``True``/``None`` on success, or
        ``False``/raises on failure.
    msg : str, optional
        Custom error message.  If omitted, a generic message is used.

    Returns
    -------
    callable
        A validator function that raises :class:`ValidationError`.

    Examples
    --------
    >>> is_even = custom(lambda v: v % 2 == 0, "Must be even")
    >>> is_even(4) # OK
    >>> is_even(3) # raises ValidationError
    """
    def _check(value: Any) -> None:
        try:
            result = fn(value)
        except ValidationError:
            raise
        except Exception as exc:
            raise ValidationError(
                msg or "Custom validation failed") from exc
        if result is False:
            raise ValidationError(msg or "Custom validation failed")

    _check.__qualname__ = f"custom({fn!r})"
    return _check