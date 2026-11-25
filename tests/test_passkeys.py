import json

import pytest
from webauthn.helpers import bytes_to_base64url

import db
import passkeys
from passkeys import PasskeyError
from softauth import SoftAuth


def enroll(con, auth, label="laptop"):
    token = passkeys.new_enroll_token(con)
    opts, chal = passkeys.registration_options(con)
    return passkeys.finish_registration(con, auth.create(opts), chal, label, token), token


def test_enroll_then_sign_in(con):
    auth = SoftAuth()
    pk_id, _ = enroll(con, auth)
    assert isinstance(pk_id, int)
    opts, chal = passkeys.authentication_options()
    assert passkeys.finish_authentication(con, auth.get(opts), chal) == pk_id
    row = con.execute("SELECT sign_count, last_used FROM passkeys WHERE id=?", (pk_id,)).fetchone()
    assert row["last_used"] and row["sign_count"] == 1


def test_token_single_use(con):
    token = passkeys.new_enroll_token(con)
    assert passkeys.token_ok(con, token)
    opts, chal = passkeys.registration_options(con)
    passkeys.finish_registration(con, SoftAuth().create(opts), chal, "a", token)
    assert not passkeys.token_ok(con, token)
    opts, chal = passkeys.registration_options(con)
    with pytest.raises(PasskeyError):
        passkeys.finish_registration(con, SoftAuth().create(opts), chal, "b", token)
    assert len(passkeys.list_passkeys(con)) == 1


def test_token_expires(con):
    token = passkeys.new_enroll_token(con)
    con.execute("UPDATE enroll_tokens SET expires='2000-01-01T00:00:00Z'")
    con.commit()
    assert not passkeys.token_ok(con, token)
    opts, chal = passkeys.registration_options(con)
    with pytest.raises(PasskeyError):
        passkeys.finish_registration(con, SoftAuth().create(opts), chal, "a", token)
    assert passkeys.list_passkeys(con) == []


def test_token_unknown(con):
    assert not passkeys.token_ok(con, "nope")


def test_wrong_challenge_rejected(con):
    auth = SoftAuth()
    enroll(con, auth)
    opts, _ = passkeys.authentication_options()
    _, other = passkeys.authentication_options()
    with pytest.raises(PasskeyError):
        passkeys.finish_authentication(con, auth.get(opts), other)


def test_wrong_origin_rejected(con):
    enroll(con, SoftAuth())
    evil = SoftAuth(origin="https://evil.example")
    opts, chal = passkeys.authentication_options()
    with pytest.raises(PasskeyError):
        passkeys.finish_authentication(con, evil.get(opts), chal)


def test_unenrolled_credential_rejected(con):
    enroll(con, SoftAuth())
    stranger = SoftAuth()
    opts, chal = passkeys.authentication_options()
    with pytest.raises(PasskeyError):
        passkeys.finish_authentication(con, stranger.get(opts), chal)


def test_removed_passkey_cannot_sign_in(con):
    auth = SoftAuth()
    pk_id, _ = enroll(con, auth)
    assert passkeys.remove_passkey(con, pk_id) is True
    assert passkeys.remove_passkey(con, pk_id) is False
    opts, chal = passkeys.authentication_options()
    with pytest.raises(PasskeyError):
        passkeys.finish_authentication(con, auth.get(opts), chal)


def test_user_verification_required(con):
    auth = SoftAuth()
    enroll(con, auth)
    auth.uv = False
    opts, chal = passkeys.authentication_options()
    with pytest.raises(PasskeyError):
        passkeys.finish_authentication(con, auth.get(opts), chal)


def test_registration_requires_user_verification(con):
    auth = SoftAuth()
    auth.uv = False
    token = passkeys.new_enroll_token(con)
    opts, chal = passkeys.registration_options(con)
    with pytest.raises(PasskeyError):
        passkeys.finish_registration(con, auth.create(opts), chal, "a", token)
    assert passkeys.token_ok(con, token)  # failed ceremony does not burn the token


def test_exclude_enrolled(con):
    auth = SoftAuth()
    enroll(con, auth)
    opts, _ = passkeys.registration_options(con)
    ex = json.loads(opts)["excludeCredentials"]
    assert [e["id"] for e in ex] == [bytes_to_base64url(auth.cred_id)]


def test_options_demand_uv_and_resident_key(con):
    o = json.loads(passkeys.registration_options(con)[0])
    assert o["authenticatorSelection"]["userVerification"] == "required"
    assert o["authenticatorSelection"]["residentKey"] == "required"
    assert json.loads(passkeys.authentication_options()[0])["userVerification"] == "required"


def test_enrolling_same_authenticator_twice_is_a_plain_error(con):
    auth = SoftAuth()
    enroll(con, auth)
    token = passkeys.new_enroll_token(con)
    opts, chal = passkeys.registration_options(con)
    with pytest.raises(PasskeyError, match="This passkey is already enrolled."):
        passkeys.finish_registration(con, auth.create(opts), chal, "again", token)
    assert len(passkeys.list_passkeys(con)) == 1
    assert passkeys.token_ok(con, token)  # the failed save rolled the token back


def test_challenge_single_use(con):
    cid = passkeys.save_challenge(con, b"abc", "auth")
    assert passkeys.take_challenge(con, cid, "auth") == b"abc"
    with pytest.raises(PasskeyError, match="expired"):
        passkeys.take_challenge(con, cid, "auth")


def test_challenge_wrong_purpose(con):
    cid = passkeys.save_challenge(con, b"abc", "reg")
    with pytest.raises(PasskeyError):
        passkeys.take_challenge(con, cid, "auth")
    # a wrong-purpose attempt must not consume it
    assert passkeys.take_challenge(con, cid, "reg") == b"abc"


def test_challenge_expires(con):
    cid = passkeys.save_challenge(con, b"abc", "auth")
    con.execute("UPDATE challenges SET expires='2000-01-01T00:00:00Z'")
    con.commit()
    with pytest.raises(PasskeyError):
        passkeys.take_challenge(con, cid, "auth")
    passkeys.save_challenge(con, b"x", "auth")  # also sweeps expired rows
    assert con.execute("SELECT COUNT(*) FROM challenges").fetchone()[0] == 1


def test_unknown_challenge(con):
    with pytest.raises(PasskeyError):
        passkeys.take_challenge(con, "nope", "auth")
    with pytest.raises(PasskeyError):
        passkeys.take_challenge(con, None, "auth")


def test_user_handle_is_namespaced(con):
    opts, _ = passkeys.registration_options(con)
    assert json.loads(opts)["user"]["id"] == bytes_to_base64url(b"lookout:simon")


def test_save_challenge_cap(con, monkeypatch):
    monkeypatch.setattr(passkeys, "MAX_OPEN_CHALLENGES", 5)
    for _ in range(5):
        passkeys.save_challenge(con, b"c", "auth")
    with pytest.raises(PasskeyError, match="Too many sign-in attempts in progress. Try again in a few minutes."):
        passkeys.save_challenge(con, b"c", "auth")
    # registration challenges are never capped and do not count
    for _ in range(7):
        passkeys.save_challenge(con, b"c", "reg")
    assert con.execute("SELECT COUNT(*) FROM challenges WHERE purpose='auth'").fetchone()[0] == 5
    # expired rows are pruned first, so they never count against the cap
    con.execute("UPDATE challenges SET expires='2000-01-01T00:00:00Z'")
    con.commit()
    passkeys.save_challenge(con, b"c", "auth")


def test_max_open_challenges_value():
    assert passkeys.MAX_OPEN_CHALLENGES == 5000


def test_epoch(con):
    assert passkeys.get_epoch(con) == 0
    assert passkeys.bump_epoch(con) == 1
    assert passkeys.bump_epoch(con) == 2
    assert passkeys.get_epoch(con) == 2


def test_bump_epoch_from_two_connections(con):
    import sqlite3
    other = db.connect()
    try:
        assert passkeys.bump_epoch(con) == 1
        assert passkeys.bump_epoch(other) == 2
        assert passkeys.get_epoch(con) == 2
    finally:
        other.close()
