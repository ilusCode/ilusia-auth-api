from app.core.js import js_length, js_slice, js_string, js_trim


def test_counts_and_cuts_as_javascript():
    assert js_length("😀ab") == 4
    assert js_slice("ab😀cd", 3) == "ab\ud83d"
    assert js_slice("ñandú", 64) == "ñandú"


def test_trims_as_javascript():
    assert js_trim("\ufeff ana \u3000") == "ana"
    # Python's strip() would remove these separators; JavaScript's trim() does not.
    assert js_trim("\x1cana\x1f") == "\x1cana\x1f"


def test_turns_values_into_strings_as_javascript():
    assert js_string(None) == ""
    assert js_string(0) == "0"
    assert js_string(False) == "false"
    assert js_string(1.0) == "1"
    assert js_string(1.5) == "1.5"
    assert js_string(["a", None, 2]) == "a,,2"
    assert js_string({"$ne": None}) == "[object Object]"
