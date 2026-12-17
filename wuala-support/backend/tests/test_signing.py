"""U1 — firma HMAC y anti-replay (BR-WH-06, INT-WHK-01). PBT de ida y vuelta y de mutación."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from apps.integrations import signing

SECRET = "clave-de-prueba"
NOW = 1_800_000_000

bodies = st.binary(max_size=512)
timestamps = st.integers(min_value=NOW - 300, max_value=NOW + 300)


@given(body=bodies, ts=timestamps)
def test_roundtrip_sign_then_verify(body, ts):
    sig = signing.sign(SECRET, ts, body)
    assert signing.verify(SECRET, str(ts), body, sig, now=NOW, window=300) == ts


@given(body=bodies.filter(bool), ts=timestamps, idx=st.integers(min_value=0), flip=st.integers(1, 255))
def test_any_body_mutation_breaks_the_signature(body, ts, idx, flip):
    sig = signing.sign(SECRET, ts, body)
    pos = idx % len(body)
    mutated = body[:pos] + bytes([body[pos] ^ flip]) + body[pos + 1 :]
    with pytest.raises(signing.SignatureError) as exc:
        signing.verify(SECRET, str(ts), mutated, sig, now=NOW, window=300)
    assert exc.value.code == "bad_signature"


@given(body=bodies, ts=timestamps, delta=st.integers(min_value=1, max_value=10_000))
def test_changing_the_timestamp_breaks_the_signature(body, ts, delta):
    sig = signing.sign(SECRET, ts, body)
    other = ts + delta if ts + delta <= NOW + 300 else ts - delta
    if abs(NOW - other) > 300:
        return
    with pytest.raises(signing.SignatureError):
        signing.verify(SECRET, str(other), body, sig, now=NOW, window=300)


@pytest.mark.parametrize("ts", [str(NOW - 301), str(NOW + 301), "", "abc", None])
def test_stale_or_invalid_timestamp(ts):
    sig = signing.sign(SECRET, NOW, b"{}")
    with pytest.raises(signing.SignatureError) as exc:
        signing.verify(SECRET, ts, b"{}", sig, now=NOW, window=300)
    assert exc.value.code == "stale_timestamp"


@pytest.mark.parametrize("sig", [None, "", "md5=abc", "abc"])
def test_missing_or_foreign_scheme(sig):
    with pytest.raises(signing.SignatureError) as exc:
        signing.verify(SECRET, str(NOW), b"{}", sig, now=NOW, window=300)
    assert exc.value.code == "bad_signature"


def test_wrong_secret_is_rejected():
    sig = signing.sign("otra", NOW, b"{}")
    with pytest.raises(signing.SignatureError):
        signing.verify(SECRET, str(NOW), b"{}", sig, now=NOW, window=300)


def test_nonce_is_claimed_once_per_integration():
    sig = signing.sign(SECRET, NOW, b"{}")
    assert signing.claim_nonce(1, sig, ttl=60) is True
    assert signing.claim_nonce(1, sig, ttl=60) is False
    assert signing.claim_nonce(2, sig, ttl=60) is True
