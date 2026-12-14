"""
Strings as JavaScript handles them, so this API reads user names and passwords exactly as the
Ilusia service (Node) does: its lengths, cuts, trimming and `String()`.
"""

import json

# What JavaScript's `trim()` removes: white space and line terminators.
_JS_SPACE = "".join(
    chr(code)
    for code in (
        *range(0x09, 0x0E),  # tab, line feed, vertical tab, form feed, carriage return
        0x20,
        0xA0,
        0x1680,
        *range(0x2000, 0x200B),
        0x2028,
        0x2029,
        0x202F,
        0x205F,
        0x3000,
        0xFEFF,
    )
)


def js_length(text: str) -> int:
    """The length JavaScript gives a string: UTF-16 code units."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def js_slice(text: str, units: int) -> str:
    """The first `units` UTF-16 code units, as JavaScript's `slice(0, units)`."""
    encoded = text.encode("utf-16-le", "surrogatepass")[: units * 2]
    return encoded.decode("utf-16-le", "surrogatepass")


def js_trim(text: str) -> str:
    """JavaScript's `trim()`, which does not remove quite the same characters as `strip()`."""
    return text.strip(_JS_SPACE)


def js_string(value: object) -> str:
    """JavaScript's `String(value ?? '')`, for what JSON can hold."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return value
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else json.dumps(value)
    if isinstance(value, list):
        return ",".join(js_string(item) for item in value)
    return "[object Object]"
