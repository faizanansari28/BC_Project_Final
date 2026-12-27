"""SQLite records and the graduation rules. All student details stay off-chain."""

import json
import re
import sqlite3
from datetime import date
from pathlib import Path

from flask import current_app, g
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS admins (login TEXT PRIMARY KEY, password_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS students (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, department TEXT NOT NULL,
    program TEXT NOT NULL, batch INTEGER NOT NULL, enrolled TEXT NOT NULL, expected TEXT NOT NULL,
    graduated TEXT, credits INTEGER NOT NULL, target INTEGER NOT NULL, semesters INTEGER NOT NULL,
    courses TEXT NOT NULL, fyp INTEGER NOT NULL, standing TEXT NOT NULL DEFAULT 'Enrolled',
    disclose INTEGER NOT NULL DEFAULT 0, status_public INTEGER NOT NULL DEFAULT 0,
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS credentials (
    id TEXT PRIMARY KEY, student_id TEXT UNIQUE NOT NULL REFERENCES students(id),
    digest TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    issue_tx TEXT, revoke_tx TEXT
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attempts (bucket TEXT NOT NULL, at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS attempts_key ON attempts(bucket, at);
"""


def db():
    if "db" not in g:
        folder = Path(current_app.config["DATA"])
        folder.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(folder / "registry.sqlite3", timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def rule_set():
    with Path(current_app.config["RULES"]).open(encoding="utf8") as file:
        return json.load(file)


def student(sid):
    return db().execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()


def credential(sid):
    return (
        db().execute("SELECT * FROM credentials WHERE student_id=?", (sid,)).fetchone()
    )


def clean(value, label, maximum=100):
    value = str(value or "").strip()
    if not value or len(value) > maximum or any(ord(ch) < 32 for ch in value):
        raise ValueError(f"Enter a valid {label} (up to {maximum} characters).")
    return value


def student_id(value):
    value = str(value or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{2,23}", value):
        raise ValueError("Use 3–24 letters, digits or hyphens for the student ID.")
    return value


def integer(fields, key, label, low, high):
    try:
        number = int(fields.get(key, ""))
    except (ValueError, TypeError):
        number = low - 1
    if not low <= number <= high:
        raise ValueError(f"{label} must be between {low} and {high}.")
    return number


def academic_fields(form):
    email = clean(form.get("email"), "email address", 160)
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter a valid email address.")
    try:
        start = date.fromisoformat(form.get("enrolled", ""))
        end = date.fromisoformat(form.get("expected", ""))
    except ValueError:
        raise ValueError("Enter both dates in YYYY-MM-DD format.") from None
    if end < start or start > date.today():
        raise ValueError("Check the enrollment and expected graduation dates.")
    raw = str(form.get("courses", "")).strip().upper()
    courses = list(dict.fromkeys(c.strip() for c in raw.split(",") if c.strip()))
    if len(courses) > 120 or any(
        not re.fullmatch(r"[A-Z0-9][A-Z0-9 -]{0,15}", c) for c in courses
    ):
        raise ValueError(
            "Use comma-separated course codes of up to 16 characters each."
        )
    return dict(
        name=clean(form.get("name"), "full name"),
        email=email,
        department=clean(form.get("department"), "department"),
        program=clean(form.get("program"), "degree program"),
        batch=integer(form, "batch", "Admission year", 1950, date.today().year),
        enrolled=start.isoformat(),
        expected=end.isoformat(),
        credits=integer(form, "credits", "Earned credits", 0, 400),
        target=integer(form, "target", "Required credits", 1, 400),
        semesters=integer(form, "semesters", "Completed semesters", 0, 30),
        fyp=int(form.get("fyp") == "on"),
        courses=", ".join(courses),
        disclose=int(form.get("disclose") == "on"),
        status_public=int(form.get("status_public") == "on"),
    )


def register(form):
    sid = student_id(form.get("id"))
    fields = academic_fields(form)
    password = form.get("password", "")
    if not 10 <= len(password) <= 128:
        raise ValueError("Choose a student password with 10–128 characters.")
    fields.update(id=sid, password_hash=generate_password_hash(password))
    keys = ", ".join(fields)
    params = ", ".join(":" + key for key in fields)
    try:
        with db():
            db().execute(f"INSERT INTO students ({keys}) VALUES ({params})", fields)
    except sqlite3.IntegrityError:
        raise ValueError("That student ID already has a record.") from None
    return sid


def checks(s):
    rules = rule_set()
    completed = set(s["courses"].split(", "))
    needed = rules["required_courses"]
    missing = [c for c in needed if c not in completed]
    result = [
        (
            "Credit hours",
            f"{s['credits']} / {s['target']}",
            s["credits"] >= s["target"],
            min(1, s["credits"] / s["target"]),
        ),
        (
            "Semesters",
            f"{s['semesters']} / {rules['required_semesters']}",
            s["semesters"] >= rules["required_semesters"],
            min(1, s["semesters"] / rules["required_semesters"]),
        ),
        (
            "Required courses",
            "Missing " + ", ".join(missing) if missing else "All recorded",
            not missing,
            (len(needed) - len(missing)) / max(1, len(needed)) if needed else 1,
        ),
    ]
    if rules["require_fyp"]:
        result.append(
            (
                "Final year project",
                "Complete" if s["fyp"] else "Incomplete",
                bool(s["fyp"]),
                int(s["fyp"]),
            )
        )
    return result


def academic_status(s):
    if s["standing"] in ("Graduated", "Withdrawn"):
        return s["standing"]
    if all(item[2] for item in checks(s)):
        return "Eligible for Graduation"
    if not (s["credits"] or s["semesters"] or s["courses"] or s["fyp"]):
        return "Enrolled"
    return "Requirements Incomplete"


def update(sid, form):
    fields = academic_fields(form)
    with db():
        db().execute("BEGIN IMMEDIATE")
        old = student(sid)
        if old["standing"] == "Graduated" and any(
            old[k] != v
            for k, v in fields.items()
            if k not in ("email", "disclose", "status_public")
        ):
            raise ValueError(
                "Academic details are sealed after graduation. You can update contact and disclosure settings."
            )
        pairs = ", ".join(f"{key}=:{key}" for key in fields)
        db().execute(f"UPDATE students SET {pairs} WHERE id=:id", dict(fields, id=sid))


def set_standing(sid, action, when):
    with db():
        db().execute("BEGIN IMMEDIATE")
        s = student(sid)
        if s["standing"] == "Graduated":
            raise ValueError("Graduation has already been recorded.")
        if action == "graduate":
            if academic_status(s) != "Eligible for Graduation":
                raise ValueError(
                    "Complete all graduation requirements and restore any withdrawn enrollment first."
                )
            try:
                day = date.fromisoformat(when or "")
            except ValueError:
                raise ValueError("Enter the actual graduation date.") from None
            if not date.fromisoformat(s["enrolled"]) <= day <= date.today():
                raise ValueError("Graduation must be between enrollment and today.")
            db().execute(
                "UPDATE students SET standing='Graduated',graduated=? WHERE id=?",
                (day.isoformat(), sid),
            )
        elif (action, s["standing"]) in (
            ("withdraw", "Enrolled"),
            ("restore", "Withdrawn"),
        ):
            db().execute(
                "UPDATE students SET standing=? WHERE id=?",
                ("Withdrawn" if action == "withdraw" else "Enrolled", sid),
            )
        else:
            raise ValueError("That academic status change is unavailable.")
