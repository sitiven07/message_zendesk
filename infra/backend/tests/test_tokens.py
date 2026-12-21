"""U1 — tokens Bearer de integración (BR-TK-01..08)."""

import logging
from datetime import timedelta

import pytest
from django.utils import timezone
from hypothesis import given
from hypothesis import strategies as st

from apps.integrations import tokens
from apps.integrations.models import Integration, IntegrationToken
from config.logging import redact

pytestmark = pytest.mark.django_db


@pytest.fixture
def integ():
    return Integration.objects.create(name="slack-ops", kind="slack", signing_secret="s3cr3t")


def test_issue_returns_plain_token_once_and_stores_only_hash(integ):
    issued = tokens.issue_token(integ, scopes=["hooks:write"])
    prefix, secret = tokens.parse(issued.token)
    rec = IntegrationToken.objects.get()
    assert rec.prefix == prefix and len(prefix) == 8
    assert rec.secret_hash == tokens.hash_secret(secret)
    assert secret not in rec.secret_hash
    assert len(secret) >= 43


def test_default_expiry_is_90_days_and_max_is_365(integ):
    now = timezone.now()
    rec = tokens.issue_token(integ, scopes=["hooks:write"], now=now).record
    assert rec.expires_at == now + timedelta(days=90)
    with pytest.raises(tokens.TokenError) as exc:
        tokens.issue_token(integ, scopes=["hooks:write"], expires_at=now + timedelta(days=366), now=now)
    assert exc.value.code == "invalid_expiry"
    with pytest.raises(tokens.TokenError):
        tokens.issue_token(integ, scopes=["hooks:write"], expires_at=now - timedelta(seconds=1), now=now)


@pytest.mark.parametrize("scopes", [[], ["admin"], ["hooks:write", "nope"]])
def test_scopes_must_be_from_closed_catalog(integ, scopes):
    with pytest.raises(tokens.TokenError) as exc:
        tokens.issue_token(integ, scopes=scopes)
    assert exc.value.code == "invalid_scopes"


def test_verify_accepts_valid_and_updates_last_used_at_most_once_per_minute(integ):
    issued = tokens.issue_token(integ, scopes=["hooks:write"])
    now = timezone.now()
    rec = tokens.verify_token(issued.token, now=now)
    assert rec.last_used_at == now
    tokens.verify_token(issued.token, now=now + timedelta(seconds=30))
    rec.refresh_from_db()
    assert rec.last_used_at == now
    tokens.verify_token(issued.token, now=now + timedelta(seconds=61))
    rec.refresh_from_db()
    assert rec.last_used_at == now + timedelta(seconds=61)


def _reason(raw, **kw):
    with pytest.raises(tokens.InvalidToken) as exc:
        tokens.verify_token(raw, **kw)
    return exc.value.reason


def test_verify_rejects_each_invalid_case_with_its_reason(integ):
    good = tokens.issue_token(integ, scopes=["hooks:write"])
    prefix, _ = tokens.parse(good.token)
    assert _reason("Bearer xyz") == "malformed"
    assert _reason("wst_ABCDEFGH_x") == "malformed"  # prefijo fuera del alfabeto
    assert _reason("wst_aaaaaaaa_secret") == "unknown_prefix"
    assert _reason(f"wst_{prefix}_otro-secreto") == "bad_secret"
    assert _reason(good.token, now=good.record.expires_at) == "expired"
    integ.is_active = False
    integ.save()
    assert _reason(good.token) == "integration_inactive"
    integ.is_active = True
    integ.save()
    tokens.revoke_token(good.record)
    assert _reason(good.token) == "revoked"


def test_rotation_keeps_old_token_for_24h_grace_with_same_scopes_and_lifetime(integ):
    now = timezone.now()
    old = tokens.issue_token(integ, scopes=["hooks:write", "requests:read"], now=now)
    new = tokens.rotate_token(old.record, now=now)
    assert new.record.scopes == ["hooks:write", "requests:read"]
    lifetime = old.record.expires_at - old.record.created_at
    assert abs((new.record.expires_at - now) - lifetime) < timedelta(seconds=2)
    assert tokens.verify_token(old.token, now=now + timedelta(hours=23)).pk == old.record.pk
    assert _reason(old.token, now=now + timedelta(hours=24, seconds=1)) == "grace_over"
    assert tokens.verify_token(new.token, now=now + timedelta(hours=25)).pk == new.record.pk


def test_rotating_a_revoked_token_is_refused(integ):
    issued = tokens.issue_token(integ, scopes=["hooks:write"])
    tokens.revoke_token(issued.record)
    with pytest.raises(tokens.TokenError) as exc:
        tokens.rotate_token(issued.record)
    assert exc.value.code == "token_inactive"


def test_revoke_is_idempotent(integ):
    rec = tokens.issue_token(integ, scopes=["hooks:write"]).record
    first = tokens.revoke_token(rec).revoked_at
    assert tokens.revoke_token(rec).revoked_at == first


def test_mask_and_logs_never_contain_the_secret(integ, caplog):
    caplog.set_level(logging.INFO, logger="audit")
    issued = tokens.issue_token(integ, scopes=["hooks:write"])
    _, secret = tokens.parse(issued.token)
    assert tokens.mask(issued.token).endswith("***") and secret not in tokens.mask(issued.token)
    assert tokens.mask("basura") == "***"
    assert secret not in caplog.text
    assert secret not in redact(f"Authorization: Bearer {issued.token}")


@given(st.text(max_size=80))
def test_parse_never_raises_on_arbitrary_text(raw):
    result = tokens.parse(raw)
    assert result is None or (len(result[0]) == 8 and result[1])
