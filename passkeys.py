"""Passkey (WebAuthn) storage, one-time enroll tokens and ceremonies for Lookout. One user: simon."""
import datetime as dt
import hashlib
import hmac
import os
import secrets
import sqlite3

from webauthn import (generate_authentication_options, generate_registration_options, options_to_json,
                      verify_authentication_response, verify_registration_response)
from webauthn.helpers import base64url_to_bytes
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                      ResidentKeyRequirement, UserVerificationRequirement)

import db

RP_ID = os.environ.get("LOOKOUT_RP_ID", "instockornot.club")
RP_NAME = "Lookout"
ORIGIN = os.environ.get("LOOKOUT_ORIGIN", "https://instockornot.club")
USER = "simon"
USER_ID = b"lookout:simon"  # shared RP ID: keep our handle distinct from other apps on the domain
MAX_OPEN_CHALLENGES = 5000  # open sign-in (auth) challenges; registration ones are never capped
TOKEN_TTL = 600
CHALLENGE_TTL = 300


class PasskeyError(Exception):
    """Any enroll or sign-in failure. The message is safe to show."""


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_enroll_token(con):
    token = secrets.token_urlsafe(32)
    expires = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=TOKEN_TTL)).strftime("%Y-%m-%dT%H:%M:%SZ")
    con.execute("INSERT INTO enroll_tokens(token_hash, expires) VALUES(?,?)", (_hash(token), expires))
    con.commit()
    return token


def token_ok(con, token):
    if not token:
        return False
    h = _hash(token)
    row = con.execute("SELECT token_hash, expires, used FROM enroll_tokens WHERE token_hash=?", (h,)).fetchone()
    if row is None or not hmac.compare_digest(row["token_hash"], h):
        return False
    return not row["used"] and row["expires"] > db.now()


def registration_options(con):
    exclude = [PublicKeyCredentialDescriptor(id=bytes(r["credential_id"]))
               for r in con.execute("SELECT credential_id FROM passkeys")]
    opts = generate_registration_options(
        rp_id=RP_ID, rp_name=RP_NAME, user_name=USER, user_id=USER_ID,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED),
        exclude_credentials=exclude)
    return options_to_json(opts), opts.challenge


def finish_registration(con, credential, challenge, label, token):
    if token is not None and not token_ok(con, token):
        raise PasskeyError("This enroll link is invalid, expired or already used.")
    try:
        v = verify_registration_response(
            credential=credential, expected_challenge=challenge, expected_rp_id=RP_ID,
            expected_origin=ORIGIN, require_user_verification=True)
    except (WebAuthnException, KeyError, TypeError, ValueError) as e:
        raise PasskeyError(f"Passkey registration failed: {e}") from e
    try:
        if token is not None:
            used = con.execute("UPDATE enroll_tokens SET used=1 WHERE token_hash=? AND used=0 AND expires>?",
                               (_hash(token), db.now())).rowcount
            if used != 1:
                raise PasskeyError("This enroll link is invalid, expired or already used.")
        cur = con.execute(
            "INSERT INTO passkeys(credential_id, public_key, sign_count, label, created) VALUES(?,?,?,?,?)",
            (v.credential_id, v.credential_public_key, v.sign_count, (label or "").strip()[:80], db.now()))
        con.commit()
    except Exception as e:
        con.rollback()
        if isinstance(e, PasskeyError):
            raise
        if isinstance(e, sqlite3.IntegrityError):
            raise PasskeyError("This passkey is already enrolled.") from e
        raise PasskeyError(f"Could not save the passkey: {e}") from e
    return cur.lastrowid


def authentication_options():
    opts = generate_authentication_options(rp_id=RP_ID, user_verification=UserVerificationRequirement.REQUIRED)
    return options_to_json(opts), opts.challenge


def finish_authentication(con, credential, challenge):
    try:
        cred_id = base64url_to_bytes(credential["rawId"])
    except (KeyError, TypeError, ValueError) as e:
        raise PasskeyError("Sign-in response was malformed.") from e
    row = con.execute("SELECT id, public_key, sign_count FROM passkeys WHERE credential_id=?",
                      (cred_id,)).fetchone()
    if row is None:
        raise PasskeyError("This passkey is not enrolled.")
    try:
        v = verify_authentication_response(
            credential=credential, expected_challenge=challenge, expected_rp_id=RP_ID,
            expected_origin=ORIGIN, credential_public_key=bytes(row["public_key"]),
            credential_current_sign_count=row["sign_count"], require_user_verification=True)
    except (WebAuthnException, KeyError, TypeError, ValueError) as e:
        raise PasskeyError(f"Passkey sign-in failed: {e}") from e
    con.execute("UPDATE passkeys SET sign_count=?, last_used=? WHERE id=?", (v.new_sign_count, db.now(), row["id"]))
    con.commit()
    return row["id"]


def save_challenge(con, challenge, purpose):
    """Keep a challenge on the server until it is taken once. Returns its id."""
    cid = secrets.token_urlsafe(16)
    expires = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=CHALLENGE_TTL)).strftime("%Y-%m-%dT%H:%M:%SZ")
    con.execute("DELETE FROM challenges WHERE expires<=?", (db.now(),))
    if purpose == "auth" and con.execute(
            "SELECT COUNT(*) FROM challenges WHERE purpose='auth'").fetchone()[0] >= MAX_OPEN_CHALLENGES:
        con.commit()
        raise PasskeyError("Too many sign-in attempts in progress. Try again in a few minutes.")
    con.execute("INSERT INTO challenges(id, challenge, purpose, expires) VALUES(?,?,?,?)",
                (cid, challenge, purpose, expires))
    con.commit()
    return cid


def drop_challenge(con, cid):
    """Forget a challenge a browser no longer needs, so one browser never holds more than one."""
    if isinstance(cid, str):
        con.execute("DELETE FROM challenges WHERE id=?", (cid,))
        con.commit()


def take_challenge(con, cid, purpose):
    """Return the challenge and delete it, so it can never be taken again. Wrong purpose does not consume it."""
    gone = PasskeyError("This sign-in attempt has expired. Try again.")
    if not isinstance(cid, str):
        raise gone
    row = con.execute("SELECT challenge FROM challenges WHERE id=? AND purpose=? AND expires>?",
                      (cid, purpose, db.now())).fetchone()
    if row is None:
        raise gone
    n = con.execute("DELETE FROM challenges WHERE id=? AND purpose=? AND expires>?",
                    (cid, purpose, db.now())).rowcount
    con.commit()
    if n != 1:
        raise gone
    return bytes(row["challenge"])


def list_passkeys(con):
    return con.execute("SELECT id, label, created, last_used FROM passkeys ORDER BY id").fetchall()


def remove_passkey(con, pk_id):
    n = con.execute("DELETE FROM passkeys WHERE id=?", (pk_id,)).rowcount
    con.commit()
    return n == 1


def get_epoch(con):
    """The session epoch. Sessions made under an older epoch are dead. Missing means 0."""
    row = con.execute("SELECT v FROM kv WHERE k='session_epoch'").fetchone()
    try:
        return int(row["v"]) if row else 0
    except ValueError:
        return 0


def bump_epoch(con):
    """End every outstanding session. Returns the new epoch. One atomic statement."""
    con.execute("INSERT INTO kv (k, v) VALUES ('session_epoch','1') "
                "ON CONFLICT(k) DO UPDATE SET v = CAST(v AS INTEGER) + 1")
    con.commit()
    return get_epoch(con)
