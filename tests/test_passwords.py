import asyncio

from app.core.js import js_length
from app.core.passwords import (
    NO_PASSWORD,
    hash_password,
    new_token,
    token_hash,
    valid_password,
    verify_password,
)

# Made by the Ilusia service (server/auth.mjs), so both read each other's hashes and tokens.
NODE = {
    "clave de ana": (
        "scrypt$32768$8$1$oHF0bP0pt-nacqdGMXqnXA$zbjLoRSQSkeJ2EMEFvF8GYNTjolgy6uNh4VGIA65diM"
    ),
    "contraseña ñandú 😀": (
        "scrypt$32768$8$1$19MjsiDY9otxPmp-kQdn4Q$KdcXhiVayGgX1MPGGCEY1ojRs-QajRTuPySPB4_Elws"
    ),
    # A lone surrogate, which JSON allows: Node turns it into U+FFFD.
    "clave\ud800de ana": (
        "scrypt$32768$8$1$xPoPHngPpXmMZM4ktrs6XA$kMcL9CJ3-hozypEV_6O-6H2PJYNcDSisLayyNxDoI2g"
    ),
}
NODE_TOKEN = "Hk3l0Qe2m_x9bVvXwq-1lJ0rYcT7aZ8sP4dN6uE5fGo"
NODE_TOKEN_HASH = "vJGAk-dgwIZOmV4IFYrf6P_g0dXVXdWCz_qya2Muy7w"
NODE_LONE_TOKEN_HASH = "BQh4Ezku_Bb-j_RIkgxjKOU6-GXfOUGUNmWdn_2pD3s"


def run(coroutine):
    return asyncio.run(coroutine)


def test_checks_a_password_against_its_hash_which_never_contains_it():
    stored = run(hash_password("clave de ana"))
    assert stored.startswith("scrypt$32768$8$1$")
    assert "clave de ana" not in stored
    assert run(verify_password("clave de ana", stored))
    assert not run(verify_password("clave de luis", stored))
    assert not run(verify_password(None, stored))
    assert not run(verify_password("clave de ana", "otra cosa"))
    assert not run(verify_password("clave de ana", "scrypt$x$8$1$AA$AA"))


def test_two_hashes_of_the_same_password_are_different():
    first = run(hash_password("clave de ana"))
    second = run(hash_password("clave de ana"))
    assert first != second


def test_no_password_matches_the_hash_for_missing_users():
    assert not run(verify_password("", NO_PASSWORD))
    assert not run(verify_password("clave de ana", NO_PASSWORD))


def test_counts_lengths_as_javascript_does():
    assert js_length("ñandú") == 5
    assert js_length("😀") == 2
    assert valid_password("😀😀😀😀")
    assert not valid_password("1234567")
    assert not valid_password("x" * 201)
    assert not valid_password(12345678)


def test_session_tokens_are_random_and_only_their_hash_is_stored():
    token, other = new_token(), new_token()
    assert len(token) == 43
    assert token != other
    assert token_hash(token) != token_hash(other)
    assert token not in token_hash(token)


def test_reads_the_hashes_and_tokens_of_the_node_service():
    for password, stored in NODE.items():
        assert run(verify_password(password, stored)), password
        assert not run(verify_password(password + "x", stored))
    assert token_hash(NODE_TOKEN) == NODE_TOKEN_HASH
    assert token_hash("a\udc00b") == NODE_LONE_TOKEN_HASH
