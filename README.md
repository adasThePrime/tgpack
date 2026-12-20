# tgpack

**Lightweight, zero-dependency binary packing and validation for Telegram Bot callback_data and deep links**

>[!TIP]
> The full API reference and module documentation are available in the [GitHub Wiki](https://github.com/adasThePrime/tgpack/wiki).

```python
from enum import IntEnum

from tgpack import CallbackData, UInt32, Enum8


class Action(IntEnum):
    LIKE = 1
    DISLIKE = 2
    REPORT = 3

class LikePost(CallbackData, prefix=1):
    post_id: UInt32
    action: Enum8[Action]

# Pack to 8 chars (vs "action:like|post:42" at 19 chars)
data = LikePost(post_id=123456, action=Action.LIKE).pack()

# Unpack in your callback handler
post = LikePost.unpack(data)
print(post.post_id)       # 123456
print(type(post.post_id)) # <class 'int'>
print(post.action)        # 1
print(type(post.action))  # <enum 'Action'>
```

## Why tgpack?

Telegram limits `callback_data` to **64 bytes**. Most bots waste that budget with plan strings like `"action:like|post:42"`. tgpack packs the same data into **compact binary**, fitting 3 to 10x more information into the same space.

| Approach | Callback Data | Bytes |
|---|---|---|
| Query string | `"action=like&post_id=123456"` | 26 |
| Base64 (JSON) | `"eyJwIjoxMjM0NTYsImEiOjB9"` | 24 |
| JSON | `'{"p":123456,"a":0}'` | 18 |
| Plan string | `"like\|123456"` | 11 |
| **tgpack** | `"AQAB4kAB"` | 8 |

With tgpack you get **typed fields**, **validation**, **auto routing**, and **pattern matching**, all in fewer bytes than a plain string.

## Installation

**Install from PyPI:**

```bash
pip install tgpack
```

**Install from source:**

To test the latest development changes, clone the dev branch and install it in editable mode:

```bash
git clone -b dev https://github.com/adasThePrime/tgpack.git
cd tgpack
pip install -e .
```

Requires **Python 3.10** or later. No runtime dependencies.

## Table of Contents

- [Quick Start](#quick-start)
- [Bot Example](#bot-example)
- [Field Types](#field-types)
- [Schemas](#schemas)
  - [Schema Inheritance](#schema-inheritance)
  - [Schema Versioning](#schema-versioning)
  - [Schema Compatibility](#schema-compatibility)
    - [Trailing fields](#trailing-fields)
    - [Unknown enum values](#unknown-enum-values)
    - [Changed fields](#changed-fields)
- [Validation](#validation)
  - [Constraint shortcuts](#constraint-shortcuts)
  - [Built in validators](#built-in-validators)
      - [IDN and Punycode](#idn-and-punycode)
      - [Path Safety](#path-safety)
      - [Regex Validators](#regex-validators)
- [Custom Field Types](#custom-field-types)
  - [Using `custom_type()`](#using-custom_type)
  - [Subclassing `Field`](#subclassing-field)
- [Callback Routing](#callback-routing)
- [Dispatching Callbacks](#dispatching-callbacks)
  - [Pattern Matching Dispatch](#pattern-matching-dispatch)
  - [Decorator-Based Dispatch](#decorator-based-dispatch)
- [Inspection and Debugging](#inspection-and-debugging)
- [Encodings](#encodings)
- [Low Level API](#low-level-api)
- [Security](#security)
- [License](#license)


## Quick Start

Get started with tgpack by defining a callback schema, packing values into compact callback data, and unpacking them when a callback is received.

This example demonstrates how to define field types, create a callback instance, serialize it into a string and restore the original values.

```python
from tgpack import CallbackData, UInt8, Bool


class SettingsToggle(CallbackData, prefix=1):
    setting_id: UInt8
    enabled: Bool

# Create and pack
data = SettingsToggle(setting_id=3, enabled=True).pack()
# "AQMB"  (4 characters)

# Unpack from string (Telegram Bot API)
s = SettingsToggle.unpack(data)
print(s.setting_id) # 3
print(s.enabled)    # True

# Unpack from raw bytes
raw = SettingsToggle(setting_id=5, enabled=False).pack_bytes()
s2 = SettingsToggle.unpack(raw) # also works
```

## Bot Example

A complete example showing how tgpack fits into a real Telegram bot (works with python-telegram-bot, aiogram, pyrogram, telethon, etc.):

```python
from enum import IntEnum

from tgpack import (BitFlags, Bool, CallbackData, CallbackRouter, Enum8,
                    FixedStr, Maybe, UInt8, UInt16, UInt32)

# Define your callback schemas

class BotAction(IntEnum):
    LIKE = 0
    DISLIKE = 1
    SAVE = 2
    SHARE = 3
    REPORT = 4

class LikePost(CallbackData, prefix=0x01):
    """User taps a reaction button."""
    post_id: UInt32
    action: Enum8[BotAction]

class PaginateFeed(CallbackData, prefix=0x02):
    """Navigate through a paginated feed."""
    page: UInt16
    per_page: UInt8 = 10 # default value

class ToggleSetting(CallbackData, prefix=0x03):
    """Toggle a user setting."""
    setting_id: UInt8
    enabled: Bool

class InlineMenu(CallbackData, prefix=0x04):
    """Navigate nested inline menus."""
    menu_id: UInt8
    item_id: UInt8
    sub_item: Maybe[UInt8] = None # optional sub menu

class ProductFilter(CallbackData, prefix=0x05):
    """Filter products with bitflags."""
    category: UInt8
    min_price: UInt16
    max_price: UInt16
    flags: BitFlags["new", "used", "refurbished"]

class QuickReply(CallbackData, prefix=0x06):
    """Quick support ticket reply."""
    ticket_id: UInt16
    reply_code: FixedStr[4]

# Build inline keyboards

# In your bot handler that sends a message with buttons:
like_data = LikePost(post_id=42, action=BotAction.LIKE).pack()
dislike_data = LikePost(post_id=42, action=BotAction.DISLIKE).pack()

# Pass to your bot framework:
# InlineKeyboardButton("Like", callback_data=like_data)
# InlineKeyboardButton("Dislike", callback_data=dislike_data)

# Handle callbacks with router

router = CallbackRouter([
    LikePost, PaginateFeed, ToggleSetting,
    InlineMenu, ProductFilter, QuickReply
])

# In your callback_query handler:
def handle_callback(callback_data: str):
    result = router.unpack(callback_data)

    match result:
        case LikePost(post_id=pid, action=act):
            print(f"User reacted to post {pid} with {act.name}")

        case PaginateFeed(page=page, per_page=pp):
            print(f"Show page {page} ({pp} items/page)")

        case ToggleSetting(setting_id=sid, enabled=on):
            state = "ON" if on else "OFF"
            print(f"Setting {sid} set to {state}")

        case InlineMenu(menu_id=mid, item_id=iid, sub_item=sub):
            if sub is not None:
                print(f"Menu {mid}, Item {iid}, Sub {sub}")
            else:
                print(f"Menu {mid}, Item {iid}")

        case ProductFilter() as f:
            active = [k for k, v in f.flags.items() if v]
            print(f"Category {f.category}, {f.min_price}-{f.max_price}, {active}")

        case QuickReply(ticket_id=tid, reply_code=code):
            print(f"Ticket {tid}: {code}")

# Test it:
handle_callback(like_data)
# "User reacted to post 42 with LIKE"
```

## Field Types

Field types define how values are represented, encoded, and decoded in the binary payload. Each field type has a specific data format, size, and range of supported values.

Choosing the appropriate field type helps minimize payload size while ensuring values can be represented accurately. Some types use a fixed number of bytes, while others use variable-length encoding to reduce storage overhead for smaller values.

| Type | Size | Description |
|---|---|---|
| `UInt8` | 1 B | Unsigned 8 bit integer (0 to 255) |
| `UInt16` | 2 B | Unsigned 16 bit integer (0 to 65,535) |
| `UInt32` | 4 B | Unsigned 32 bit integer (0 to 4,294,967,295) |
| `UInt64` | 8 B | Unsigned 64 bit integer (0 to 18,446,744,073,709,551,615) |
| `Int8` | 1 B | Signed 8 bit integer (-128 to 127) |
| `Int16` | 2 B | Signed 16 bit integer (-32,768 to 32,767) |
| `Int32` | 4 B | Signed 32 bit integer (-2,147,483,648 to 2,147,483,647) |
| `Int64` | 8 B | Signed 64 bit integer (-9,223,372,036,854,775,808 to 9,223,372,036,854,775,807) |
| `VarInt` | 1 to 5 B | Variable length unsigned integer (LEB128) (0 to 4,294,967,295) |
| `SVarInt` | 1 to 5 B | Variable length signed integer (ZigZag + LEB128) (-2,147,483,648 to 2,147,483,647) |
| `Bool` | 1 B | Boolean flag |
| `Float16` | 2 B | Half precision float |
| `Float32` | 4 B | Single precision float |
| `Str` / `Str[n]` | 1+ B | Variable length UTF8 string (optional byte limit) |
| `FixedStr[n]` | n B | Fixed width UTF8 string (zero padded) |
| `RawBytes` | 1+ B | Variable length raw bytes |
| `FixedBytes[n]` | n B | Fixed width raw bytes (zero padded) |
| `Enum8[E]` | 1 B | IntEnum stored as 8 bit integer |
| `Enum16[E]` | 2 B | IntEnum stored as 16 bit integer |
| `Maybe[T]` | 1 to (1+T) B | Optional field, None or a value |
| `BitFlags["a","b"]` | 1 B | Up to 8 named boolean flags in one byte |
| `Bits[n]` | ceil(n/8) B | Unsigned N-bit integer (1 to 64 bits) |
| `BitStruct[...]` | ceil(bits/8) B | Multiple named bit-fields packed into minimal bytes |
| `UUID` | 16 B | 128-bit `uuid.UUID` stored as 16 raw bytes |
| `Timestamp32` | 4 B | Unsigned 32-bit UTC epoch `datetime` (1970–2106) |
| `Array[T]` / `Array[T, n]` | 1+ B | Variable-length list of `T` (optional max item count `n`) |

**Choosing the right integer / compact type:**

```python
class Compact(CallbackData, prefix=1):
    # Use the smallest type that fits your range
    page: UInt8        # 0 to 255 (most pagination)
    item_count: UInt16 # 0 to 65,535
    post_id: UInt32    # 0 to 4,294,967,295
    user_id: UInt64    # 0 to 18,446,744,073,709,551,615
    score: Int8        # -128 to 127 (signed)
    counter: VarInt    # 1 byte if under 128, grows as needed
    delta: SVarInt     # 1 byte for -64 to 63, grows as needed
    tags: Array[UInt8, 8] # up to 8 tag IDs (bounded so fits() stays True)
    cfg: BitStruct[("mode", 3), ("active", 1), ("level", 4)] # 1 byte total
```

## Schemas

**Schema** in tgpack is a `CallbackData` subclass that defines the binary layout of a callback payload using Python type annotations. When a class is defined, tgpack's metaclass inspects its field annotations, defaults, and `field()` validators once and maps them to a fixed positional binary format:

- **Zero wire overhead for names:** Only the optional VarInt `prefix` and the packed field values are written (no field names, type tags, or headers).
- **Routing via `prefix`:** Each concrete schema declares a unique `prefix` (0 to 65,535) so `CallbackRouter` can identify which schema to unpack from incoming bytes.
- **Immutable & validated:** Instances are immutable after creation, and both construction and `unpack()` enforce the same type and `field()` constraints.

### Schema Inheritance

Define an abstract base schema (without a `prefix`) to share common fields, defaults, and validators across multiple callback types. Concrete subclasses inherit the base fields in order before their own fields and each declare a unique `prefix`:

```python
class BaseAction(CallbackData):
    """No prefix, abstract base."""
    user_id: UInt32

class LikeAction(BaseAction, prefix=30):
    post_id: UInt32

class CommentAction(BaseAction, prefix=31):
    comment_id: UInt32
    emoji: UInt8

# LikeAction has fields: user_id, post_id
# CommentAction has fields: user_id, comment_id, emoji
like = LikeAction(user_id=12345, post_id=67890)
comment = CommentAction(user_id=12345, comment_id=98765, emoji=1)
```

### Schema Versioning

tgpack intentionally avoids embedding schema version headers or field tags in the binary payload. Every byte of Telegram's 64-byte `callback_data` limit matters, and adding a dedicated version field would introduce unnecessary overhead to every button, particularly for smaller bots that don't require schema versioning at all.

Instead, schema evolution is handled cleanly through **prefixes**:

1. Keep the legacy schema class and its `prefix` unchanged so inline buttons already sent in user chats continue to work.
2. Define the updated schema with a new `prefix`.
3. Register both in `CallbackRouter` and handle them side by side.

```python
class VoteV1(CallbackData, prefix=1):
    poll_id: UInt16
    option: UInt8

class VoteV2(CallbackData, prefix=2):
    poll_id: UInt32
    option: UInt8
    anonymous: Bool = False

router = CallbackRouter([VoteV1, VoteV2])

match router.unpack(callback_query.data):
    case VoteV1(poll_id=pid, option=opt):
        record_vote(pid, opt, anonymous=False)
    case VoteV2(poll_id=pid, option=opt, anonymous=anon):
        record_vote(pid, opt, anonymous=anon)
```

*(For purely additive changes, such as appending new fields with default values to an existing schema, older payloads can still be unpacked successfully, with the new fields populated using their default values.)*

### Schema Compatibility

Callback data can remain in users' chat histories long after a bot has been updated. Schema compatibility helps newer and older versions of your bot handle these callbacks safely when a schema evolves.

#### Trailing fields

By design, `unpack()` and `unpack_bytes()` ignore trailing bytes beyond the last field declared by the schema. Extra bytes are not read, decoded, or stored.

This allows an older schema to read the fields it knows when a newer schema appends data. A newer schema can also read an older payload when the added trailing field has a default value.

```python
# Original schema
class Poll(CallbackData, prefix=1):
    poll_id: UInt16
    option: UInt8

# New schema: an optional field is appended
class PollNew(CallbackData, prefix=1):
    poll_id: UInt16
    option: UInt8
    anonymous: Bool = False

new_payload = PollNew(
    poll_id=42,
    option=1,
    anonymous=True,
).pack()

# The old schema reads its known fields and ignores the trailing byte.
old_result = Poll.unpack(new_payload)
print(old_result)
# Poll(poll_id=42, option=1)

# The new schema reads an old payload and supplies the field default.
old_payload = Poll(poll_id=42, option=1).pack()
new_result = PollNew.unpack(old_payload)
print(new_result)
# PollNew(poll_id=42, option=1, anonymous=False)
```

This behavior is intended for **trailing, additive changes**. It does not make arbitrary changes to a schema compatible.

#### Unknown enum values

`Enum8` and `Enum16` return an unknown value as a plain `int` rather than raising an exception. This lets an older bot unpack callback data containing an enum member introduced by a newer version.

For example, an older release may know only `DOWNLOAD` and `DELETE`:

```python
from enum import IntEnum

from tgpack import CallbackData, Enum8, UInt32

class FileAction(IntEnum):
    DOWNLOAD = 1
    DELETE = 2

class FileCallback(CallbackData, prefix=10):
    file_id: UInt32
    action: Enum8[FileAction]
```

A newer release might add `ARCHIVE = 3`. If the older release receives that value, `unpack()` returns `3` as a regular `int`, because `ARCHIVE` is not present in its version of `FileAction`.

Handle known actions explicitly and provide a fallback for unknown values:

```python
class FileAction(IntEnum):
    DOWNLOAD = 1
    DELETE = 2
 
# inside your handler
action = callback.action
if action == FileAction.DOWNLOAD:
    download_file(callback.file_id)
elif action == FileAction.DELETE:
    delete_file(callback.file_id)
elif isinstance(action, FileAction):
    show_unsupported_action()
else:
    show_outdated_button_message()
```

The fallback is important. Avoid treating every value that is not `DELETE` as `DOWNLOAD`, for example. An unknown value must not accidentally trigger a different operation.

If you want strict enum validation instead of accepting unknown values, attach a validator:

```python
from tgpack import field
from tgpack import validators as V
 

class StrictFileCallback(CallbackData, prefix=11):
    file_id: UInt32
    action: Enum8[FileAction] = field(check=V.one_of(*FileAction))
```

With this validator, values that are not members of `FileAction` are rejected during validation.

#### Changed fields

A schema change can be **incompatible** even when old payloads still unpack without errors.

**Changed meaning**

Suppose an older release defines:

```python
class ItemCallback(CallbackData, prefix=20):
    item_id: UInt64
```

A later release changes the meaning of that field but keeps the same binary type:

```python
class ItemCallback(CallbackData, prefix=20):
    user_id: UInt64
```

Both fields are encoded as an eight-byte unsigned integer. The old payload will therefore still unpack successfully, but the new code will interpret the old `item_id` as a `user_id`.

**Changed type**

The payload stores no type information, so old bytes are decoded using whatever type the current schema declares.


Suppose an older release defines:

```python
class PostCallback(CallbackData, prefix=21):
    post_id: UInt32
```

A later release narrows the field:

```python
class PostCallback(CallbackData, prefix=21):
    post_id: UInt16
```

An old button with `post_id=123456` is stored as the four bytes `00 01 e2 40`. The new schema reads only the first two, ignores the rest as trailing bytes, and returns `post_id=1`. No error is raised, and the bot may act on the wrong post.

## Validation

While every field type already enforces its own binary bounds, `field()` lets you attach domain-specific constraints, default values, and custom validators directly to schema fields without adding any bytes to the wire payload. All constraints run automatically on both schema construction and deserialization, raising `ValidationError` if any check fails.

>[!NOTE]
> **v1.1.0:** `field()` constraints are now enforced by default during both construction and unpacking.

Add constraints and validators to any field:

```python
from tgpack import CallbackData, Str, UInt8, field
from tgpack import validators as V


class UserProfile(CallbackData, prefix=10):
    age: UInt8 = field(ge=13, le=150)                       # 13 <= age <= 150
    country: Str = field(pattern=r'^[A-Z]{2}$')             # ISO 3166 code
    email: Str = field(check=V.email)                       # built in validator
    priority: UInt8 = field(validator=lambda v: v % 5 == 0) # custom check
    score: UInt8 = field(default=50, ge=0, le=100)          # default must come last

# Validation happens automatically on construction:
p = UserProfile(age=25, country="US", email="a@b.com", priority=10)
p.score # 50 (default)

# Invalid values raise ValidationError:
UserProfile(age=5, country="US", email="a@b.com", priority=10)   # ValidationError: Value 5 is less than minimum 13
UserProfile(age=25, country="usa", email="a@b.com", priority=10) # ValidationError: does not match pattern

# Crafted/arbitrary payloads are also rejected on unpack:
UserProfile.unpack("CgUCVVMHYUBiLmNvbQoy") # ValidationError: Value 5 is less than minimum 13
```

### Constraint shortcuts

The `field()` function provides shortcuts for defining common field constraints directly in your schema. These parameters let you enforce value boundaries, pattern matching, custom checks, and default values without writing separate validation logic.

| Parameters | Meaning | Example |
|---|---|---|
| `ge=N` | Value >= N | `field(ge=0)` |
| `le=N` | Value <= N | `field(le=255)` |
| `gt=N` | Value > N | `field(gt=0)` |
| `lt=N` | Value < N | `field(lt=100)` |
| `pattern=r'...'` | Regex pattern match | `field(pattern=r'^[A-Z]{2}$')` |
| `check=fn` | Validator callable (or list) | `field(check=V.email)` |
| `validator=fn` | Lambda returning True/False | `field(validator=lambda v: v > 0)` |
| `default=val` | Default value if omitted | `field(default=1, ge=1)` |

### Built in validators

tgpack provides a collection of reusable validators through `tgpack.validators`. They cover common validation tasks such as email and URL formats, IP addresses, numeric values, string patterns, and path safety.

Validators can be used directly to check values, or used as factories to create customized validation rules. Some validators also provide a `.parse()` method to validate and return parsed values or objects.

```python
from tgpack import validators as V


# Format validators (call with a value)
V.email("user@example.com")  # valid email
V.url("https://example.com") # valid URL
V.ip_address("192.168.1.1")  # valid IPv4 or IPv6
V.ipv4("10.0.0.1")           # valid IPv4 only
V.ipv6("::1")                # valid IPv6 only

# .parse() validates and returns parsed components or objects
V.email.parse("user@example.com")
# {"local": "user", "domain": "example.com", "display_name": ""}

V.url.parse("https://example.com/path?q=1")
# ParseResult(scheme='https', netloc='example.com', path='/path', ...)

V.ip_address.parse("192.168.1.1")
# IPv4Address('192.168.1.1')

V.ip_address.parse("::1")
# IPv6Address('::1')

V.ipv4.parse("10.0.0.1")
# IPv4Address('10.0.0.1')

V.ipv6.parse("2001:db8::1")
# IPv6Address('2001:db8::1')

# Numeric validators
V.positive(42)    # value > 0
V.non_negative(0) # value >= 0

# Path safety validators (see dedicated section below)
V.safe_path("images/photo.jpg")         # safe relative path
V.no_path_traversal("/var/log/app.log") # no .. traversal
V.filename("report.pdf")                # safe bare filename

# .parse() on path validators returns PurePosixPath
V.safe_path.parse("a/b/c.txt")
# PurePosixPath('a/b/c.txt')

V.filename.parse("photo.jpg")
# PurePosixPath('photo.jpg') (.stem == 'photo', .suffix == '.jpg')

# Factory validators (call to create a checker)
V.between(1, 100)(50)                  # 1 <= value <= 100
V.one_of("a", "b", "c")("a")           # value in allowed set
V.matches(r'^#\w+$')("#hello")         # regex match
V.length(min_len=2, max_len=10)("hi")  # length check

# Wrap any function as a validator
is_even = V.custom(lambda v: v % 2 == 0, "Must be even")
is_even(4) # OK
is_even(3) # ValidationError: Must be even

# Compose multiple validators on one field
class Strict(CallbackData, prefix=11):
    code: Str = field(check=[V.length(min_len=2, max_len=5), V.matches(r'^[A-Z]+$')])
```

#### IDN and Punycode

`V.url` and `V.email` validate hostnames and domains, supporting both Unicode internationalized domains and ASCII Punycode (`xn--...`). Both also provide `.normalize()` to convert between Punycode and Unicode.

```python
from tgpack import validators as V


# Both Unicode and Punycode URLs are validated
V.url("https://例え.example.com/パス/ページ")  # OK
V.url("https://xn--r8jz45g.example.com/path") # OK
V.url("http://[::1]:8080/api")                # OK (IPv6)
V.url("https://xn--!/")                       # ValidationError (bad Punycode)

# Normalize to Punycode + percent encoded ASCII (default)
V.url.normalize("https://例え.example.com/パス/ページ")
# 'https://xn--r8jz45g.example.com/%E3%83%91%E3%82%B9/%E3%83%9A%E3%83%BC%E3%82%B8'

# Normalize back to readable Unicode
V.url.normalize(
    "https://xn--r8jz45g.example.com/%E3%83%91%E3%82%B9/%E3%83%9A%E3%83%BC%E3%82%B8",
    encoding="unicode"
)
# 'https://例え.example.com/パス/ページ'

# Email IDNA validation and normalization
V.email("user@例え.example.com")                                      # OK
V.email.normalize("user@例え.example.com")                            # 'user@xn--r8jz45g.example.com'
V.email.normalize("user@xn--r8jz45g.example.com", encoding="unicode") # 'user@例え.example.com'

# Block non ASCII hostnames or domains if you want ASCII only
ascii_url = V.UrlValidator(allow_idn=False)
ascii_email = V.EmailValidator(allow_idn=False)
ascii_url("https://münchen.de") # ValidationError
ascii_email("user@münchen.de")  # ValidationError
```

#### Path Safety

Three validators prevent path traversal attacks, null byte injection and unsafe directory references. These are especially useful when callback data contains file paths or identifiers that might be used in filesystem operations.

`V.safe_path()`

The strictest option. Rejects path traversal (`..`), null bytes, and absolute paths (both Unix and Windows). Use this when callback data should only reference files inside a known directory.

```python
from tgpack import CallbackData, Str, field
from tgpack import validators as V


class FileDownload(CallbackData, prefix=40):
    path: Str = field(check=V.safe_path)

FileDownload(path="photos/vacation.jpg")     # OK
FileDownload(path="docs/report.pdf")         # OK
FileDownload(path=".gitignore")              # OK
FileDownload(path="../etc/passwd")           # ValidationError: traversal
FileDownload(path="/etc/shadow")             # ValidationError: absolute
FileDownload(path="C:\\Windows\\system.ini") # ValidationError: absolute
FileDownload(path="file\x00.txt")            # ValidationError: null byte
```

`V.no_path_traversal()`

Allows absolute paths but still rejects `..` traversal sequences and null bytes. Use this when absolute paths are acceptable but escaping a directory tree is not.

```python
class LogView(CallbackData, prefix=41):
    path: Str = field(check=V.no_path_traversal)

LogView(path="/var/log/app.log")  # OK (absolute allowed)
LogView(path="relative/path.txt") # OK
LogView(path="../../etc/passwd")  # ValidationError: traversal
LogView(path="dir\\..\\secret")   # ValidationError: traversal
```

`V.filename()`

Validates a bare filename with no directory separators. Also rejects null bytes and directory references (`.`, `..`).

```python
class Attachment(CallbackData, prefix=42):
    name: Str = field(check=V.filename)

Attachment(name="photo.jpg")      # OK
Attachment(name="archive.tar.gz") # OK
Attachment(name=".env")           # OK
Attachment(name="sub/file.txt")   # ValidationError: separator
Attachment(name="sub/photo.jpg")  # ValidationError: path separator
Attachment(name="..")             # ValidationError: directory reference
Attachment(name="..")             # ValidationError: directory reference
```

> [!NOTE]
> `V.safe_path` and `V.filename` perform pure syntax checks with zero filesystem I/O. They do not resolve symlinks on disk or reject Windows reserved device names (`CON`, `NUL`, `PRN`, `AUX`, `COM1`-`COM9`, `LPT1`-`LPT9`). If your bot runs on Windows or serves user-writable directories, validate those in your file-handling layer before opening files.

#### Regex Validators

`V.regex()` returns a `RegexValidator` that works as a **validator** in `field(check=...)` AND provides **match extraction** methods. This is useful when you need to both validate callback data AND parse structured strings.

```python
from tgpack import CallbackData, Str, field
from tgpack import validators as V

# As a field validator

class Tag(CallbackData, prefix=12):
    value: Str = field(check=V.regex(r'^#[a-z][a-z0-9_]{1,20}$'))

Tag(value="#hello_world") # OK
Tag(value="no_hash")      # ValidationError

# As a match extraction utility

rv = V.regex(r'(?P<prefix>[A-Z]+)(?P<num>\d+)')

# Validate (raises ValidationError if no match)
rv("ABC123")

# Test without raising (returns re.Match or None)
m = rv.test("ABC123")
m.group("prefix") # "ABC"
m.group("num")    # "123"

# Extract a single group
rv.extract("AB42", group="prefix") # "AB"
rv.extract("AB42", group="num")    # "42"
rv.extract("AB42", group=0)        # "AB42" (whole match)

# Get all groups at once
rv.groups("AB42")    # ("AB", "42")
rv.groupdict("XY99") # {"prefix": "XY", "num": "99"}

# Find all matches in a string
rv.findall("A1_B22_C333") # [("A", "1"), ("B", "22"), ("C", "333")]

# Replace matches
rv.sub("[\\1]", "A1 and B2") # "[A] and [B]"

# Modes

# fullmatch mode: entire string must match
rv_full = V.regex(r'[A-Z]+', fullmatch=True)
rv_full("ABC")    # OK
rv_full("ABC123") # ValidationError (trailing digits)

# Case insensitive
import re

rv_ci = V.regex(r'^hello$', flags=re.IGNORECASE)
rv_ci("HELLO") # OK
```

## Custom Field Types

When the built-in field types do not match your domain object (such as RGB colors, coordinates, or custom compact encodings), you can define your own reusable field types that plug directly into `CallbackData` schemas, `fits()`, and `field()` validators. Use `custom_type()` for simple fixed-size types, or subclass `Field` directly when you need variable-length encoding or parameterized types.

### Using `custom_type()`

Create a fixed size field type from just encode/decode functions:

```python
import struct
from datetime import datetime, timezone

from tgpack import (CallbackData, Timestamp32, UInt8, ValidationError,
                    custom_type)

# 3 byte RGB color

def check_rgb(value):
    if not (isinstance(value, (tuple, list)) and len(value) == 3):
        raise ValidationError("RGB must be a 3 element sequence")
    if not all(isinstance(c, int) and 0 <= c <= 255 for c in value):
        raise ValidationError("Each RGB component must be 0 to 255")

RGB = custom_type(
    "RGB",
    encode=lambda v: bytes(v),
    decode=lambda b: (b[0], b[1], b[2]),
    size=3,
    check=check_rgb
)

# 2 byte latitude/longitude (low precision)

GeoCoord = custom_type(
    "GeoCoord",
    encode=lambda v: struct.pack("!h", int(v * 100)), # plus/minus 327.67
    decode=lambda b: struct.unpack("!h", b)[0] / 100,
    size=2
)

# Use them in schemas

class Event(CallbackData, prefix=20):
    color: RGB # pyright: ignore[reportInvalidTypeForm]
    when: Timestamp32
    kind: UInt8

class Location(CallbackData, prefix=21):
    lat: GeoCoord # pyright: ignore[reportInvalidTypeForm]
    lon: GeoCoord # pyright: ignore[reportInvalidTypeForm]

e = Event(color=(255, 128, 0), when=datetime(2026, 12, 12, tzinfo=timezone.utc), kind=1)
data = e.pack()
e2 = Event.unpack(data)
print(e2.color) # (255, 128, 0)
print(e2.when)  # 1700000000

loc = Location(lat=40.71, lon=-74.01)
data2 = loc.pack()
loc2 = Location.unpack(data2)
print(f"{loc2.lat}, {loc2.lon}") # 40.71, -74.01
```

### Subclassing `Field`

For variable size types or complex logic, subclass `Field` directly:

```python
from tgpack.buffer import Buffer, Reader
from tgpack.exceptions import ValidationError
from tgpack.fields import Field, UInt16
from tgpack.schema import CallbackData


class IPv4Field(Field):
    """IPv4 address stored as 4 raw bytes (e.g. '192.168.1.1' becomes 4 bytes)."""
    min_size = 4
    max_size = 4

    def validate(self, value):
        if not isinstance(value, str):
            raise ValidationError(f"Expected str, got {type(value).__name__}")
        parts = value.split(".")
        if len(parts) != 4:
            raise ValidationError(f"Invalid IPv4: {value}")
        for p in parts:
            if not p.isdigit() or not (0 <= int(p) <= 255):
                raise ValidationError(f"Invalid IPv4 octet: {p}")

    def write(self, buf: Buffer, value):
        parts = [int(p) for p in value.split(".")]
        buf.write(bytes(parts))

    def read(self, reader: Reader):
        data = reader.read(4)
        return ".".join(str(b) for b in data)

# Use it:
class ServerPing(CallbackData, prefix=22):
    ip: IPv4Field
    port: UInt16

ping = ServerPing(ip="192.168.1.1", port=8080)
data = ping.pack()
ping2 = ServerPing.unpack(data)
print(f"{ping2.ip}:{ping2.port}") # 192.168.1.1:8080
```

## Callback Routing

Register multiple schemas in a `CallbackRouter` to automatically dispatch incoming callback data:

```python
from tgpack import CallbackData, CallbackRouter, UInt8, UInt16, UInt32


class Vote(CallbackData, prefix=1):
    poll_id: UInt16
    option: UInt8

class Navigate(CallbackData, prefix=2):
    page: UInt16

class Delete(CallbackData, prefix=3):
    item_id: UInt32

# Register all schemas
router = CallbackRouter([Vote, Navigate, Delete])

# In your callback handler, auto detects the schema:
result = router.unpack(callback_query.data)
print(type(result).__name__) # "Vote", "Navigate", or "Delete"

# Also accepts raw bytes from some bot libraries:
result = router.unpack(raw_bytes)

# Safe unpacking (returns None instead of raising):
result = router.try_unpack(callback_query.data)
if result is None:
    print("Unknown or corrupted callback data")
```

## Dispatching Callbacks

Once `CallbackRouter` decodes an incoming callback payload, you can dispatch it using either Python structural pattern matching or decorators.

### Pattern Matching Dispatch

Combine routing with **Python 3.10+** `match/case` for clean handler dispatch:

```python
action = router.unpack(data)

match action:
    case Vote(poll_id=pid, option=opt):
        record_vote(pid, opt)
        return f"Voted option {opt} on poll {pid}"

    case Navigate(page=p):
        return render_page(p)

    case Delete(item_id=iid):
        delete_item(iid)
        return f"Deleted item {iid}"
```

### Decorator-Based Dispatch

For larger bots with many callback schemas, bind handlers directly to schemas instead of maintaining a single large `match` block. Both async and sync handlers are supported:

```python
router = CallbackRouter()

@router.on(Vote)
async def handle_vote(vote: Vote, query):
    await query.answer(f"Voted option {vote.option} on poll {vote.poll_id}")

@router.on(Navigate)
def handle_page(navigate: Navigate, query): # sync handlers work too
    return f"Page {navigate.page}"

# In your bot's callback handler (forwards extra *args / **kwargs to the handler):
await router.dispatch(callback_query.data, callback_query)

# Or for strictly synchronous bots:
router.dispatch_sync(callback_query.data, callback_query)
```

## Inspection and Debugging

tgpack provides methods to inspect schemas and serialized callback data, making it easier to understand, test, and debug your callback payloads.

```python
from tgpack import CallbackData, UInt8, UInt16


class Vote(CallbackData, prefix=1):
    poll_id: UInt16
    option: UInt8

vote = Vote(poll_id=42, option=1)

# Check if schema fits in Telegram's 64 byte limit
Vote.fits()     # True
Vote.min_size() # 4 bytes
Vote.max_size() # 4 bytes


# Hex dump for debugging
print(vote.hexdump())
# Vote: 01 00 2a 01

# Instance size
vote.byte_size() # 4

# Dict conversion
vote.to_dict()
# {"poll_id": 42, "option": 1}

# Create from dict
Vote.from_dict({"poll_id": 42, "option": 1})

# Copy with modifications
vote2 = vote.copy(option=3)
print(vote.option)     # 1 (original unchanged)
print(vote2.option)    # 3

# Print schema info to stdout
Vote.describe()
```

## Encodings

tgpack supports multiple encodings for converting binary payloads into strings that can be used as Telegram `callback_data`. Choose between URL-safe Base64, Base85 and hexadecimal encoding based on payload capacity and readability. You can specify an encoding when packing or unpacking data, or set a global default that applies across packing, unpacking, size checks, and callback routing.

>[!NOTE]
> **v1.1.0**: `BINARY_CAPACITY` is deprecated. Use `binary_capacity()` instead, which reflects the active or specified encoding.

```python
from tgpack import (binary_capacity, decode_base64, decode_base85, decode_hex,
                    encode_base64, encode_base85, encode_hex,
                    get_default_encoding, set_default_encoding)

# Default: URL safe Base64 without padding (48 raw bytes max)
b64_data = vote.pack()                  # "AQAqAQ"
# Base85: highest density (up to 51 raw bytes in 64 chars)
b85_data = vote.pack(encoding="base85") # "0RSoi"
# Hex: human-readable debugging (32 raw bytes max)
hex_data = vote.pack(encoding="hex")    # "01002a01"

# Check raw binary byte capacity for any encoding
binary_capacity()         # 48 (default: base64)
binary_capacity("base85") # 51
binary_capacity("hex")    # 32

# Or change the global default encoding once at startup:
set_default_encoding("base85") # applies to pack(), unpack(), fits(), CallbackRouter
get_default_encoding()         # "base85"
binary_capacity()              # 51
set_default_encoding("base64") # restore default

# Unpack with matching encoding
vote = Vote.unpack(b64_data)                    # auto base64
vote = Vote.unpack(b85_data, encoding="base85") # base85
vote = Vote.unpack(hex_data, encoding="hex")    # hex

# Also accepts raw bytes directly
vote = Vote.unpack(vote.pack_bytes()) # bytes, bytearray, memoryview

# Manual encode/decode
raw = vote.pack_bytes()          # b'\x01\x00*\x01'
encoded = encode_base64(raw)     # "AQAqAQ"
decoded = decode_base64(encoded) # b'\x01\x00*\x01'
b85_str = encode_base85(raw)     # "0RSoi"
raw_b85 = decode_base85(b85_str) # b'\x01\x00*\x01'
hex_str = encode_hex(raw)        # "01002a01"
raw_hex = decode_hex(hex_str)    # b'\x01\x00*\x01'
```

## Low Level API

Direct binary packing and unpacking functions in `tgpack.primitives` when you want manual byte control without defining a schema class:

```python
from tgpack.primitives import (pack_bitflags, pack_bool, pack_fixed_string,
                               pack_float32, pack_int8, pack_many, pack_string,
                               pack_uint8, pack_uint16, pack_uint32,
                               pack_varint, unpack_bitflags, unpack_bool,
                               unpack_fixed_string, unpack_float32,
                               unpack_int8, unpack_string, unpack_uint8,
                               unpack_uint16, unpack_uint32, unpack_varint)

# Pack multiple values into one buffer
data = pack_many(
    (pack_uint8, 0x01),    # 1 byte
    (pack_uint16, 1000),   # 2 bytes
    (pack_bool, True),     # 1 byte
    (pack_string, "hello") # 1 + 5 bytes
)
# Total: 10 bytes

# Unpack sequentially with offset tracking
val, offset = unpack_uint8(data, 0)        # val=1, offset=1
val2, offset = unpack_uint16(data, offset) # val2=1000, offset=3
flag, offset = unpack_bool(data, offset)   # flag=True, offset=4
text, offset = unpack_string(data, offset) # text="hello", offset=10

# Bitflags
flags = pack_bitflags(read=True, write=False, execute=True)
result, _ = unpack_bitflags(flags, ["read", "write", "execute"])
# {"read": True, "write": False, "execute": True}
```

## Security

tgpack is designed to safely handle untrusted `callback_data` from Telegram users. Here is why it is safe and how it resists common attacks.

- **Zero dependencies**: No supply chain risk and no transitive vulnerabilities.
- **No IO**: No file, network, or subprocess operations, just pure computation on in memory bytes.
- **No `eval`, `exec`, or `pickle`**: Deserialization cannot execute code and only produces primitive Python values (`int`, `str`, `bytes`, `float`, `bool`, `dict`, `None`).
- **Schema is code, not data**: Schemas are Python classes defined by the developer, so an attacker cannot create or modify schemas via `callback_data`.

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.