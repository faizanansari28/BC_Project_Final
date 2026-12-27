"""Session roles, per-session CSRF tokens, and small persistent request budgets."""

import functools
import hashlib
import hmac
import secrets
import time

from flask import abort, g, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .records import db

DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(24))


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def protect():
    if request.method == "POST":
        supplied = request.headers.get("X-CSRF-Token") or request.form.get("_csrf", "")
        if not session.get("csrf") or not hmac.compare_digest(
            session["csrf"], supplied
        ):
            abort(400, "This form expired. Refresh the page and try again.")
    g.role = session.get("role")


def allowed(role):
    def decorate(view):
        @functools.wraps(view)
        def guarded(*args, **kwargs):
            if not session.get("role"):
                if request.method == "GET":
                    return redirect(url_for("login", role=role))
                abort(403)
            if session.get("role") != role:
                abort(403)
            return view(*args, **kwargs)

        return guarded

    return decorate


def budget(group, identity, maximum, seconds):
    bucket = hashlib.sha256((group + "|" + identity).encode()).hexdigest()
    now = int(time.time())
    with db():
        db().execute("BEGIN IMMEDIATE")
        db().execute("DELETE FROM attempts WHERE at < ?", (now - 3600,))
        used = (
            db()
            .execute(
                "SELECT count(*) FROM attempts WHERE bucket=? AND at>?",
                (bucket, now - seconds),
            )
            .fetchone()[0]
        )
        if used >= maximum:
            abort(429, "Too many attempts. Please try again later.")
        db().execute("INSERT INTO attempts VALUES (?,?)", (bucket, now))


def authenticate(role, login, password):
    ip = request.remote_addr or "local"
    budget("signin", ip, 35, 600)
    budget("account", role + login + ip, 10, 300)
    query = (
        "SELECT password_hash FROM admins WHERE login=?"
        if role == "admin"
        else "SELECT password_hash FROM students WHERE id=?"
    )
    row = db().execute(query, (login,)).fetchone()
    ok = check_password_hash(
        row["password_hash"] if row else DUMMY_HASH, password[:128]
    )
    if row and ok and len(password) <= 128:
        session.clear()
        session.update(role=role, login=login)
        session.permanent = True
        return True
    return False
