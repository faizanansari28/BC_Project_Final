"""HTTP routes for DACI's three portals."""

import json
import os
import secrets
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from jinja2 import StrictUndefined
from werkzeug.exceptions import HTTPException

from . import ledger
from .records import (
    ROOT,
    SCHEMA,
    academic_status,
    checks,
    close_db,
    credential,
    db,
    register,
    rule_set,
    set_standing,
    student,
    update,
)
from .security import allowed, authenticate, budget, csrf_token, protect


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        DATA=os.environ.get("DACI_DATA", str(ROOT / "instance")),
        RPC=os.environ.get("DACI_RPC", "http://127.0.0.1:8545"),
        RULES=str(ROOT / "config/graduation.json"),
        MAX_CONTENT_LENGTH=6 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("DACI_HTTPS") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=4),
    )
    app.config.update(config or {})
    folder = Path(app.config["DATA"])
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    app.jinja_env.undefined = StrictUndefined
    app.jinja_env.globals.update(
        csrf_token=csrf_token, today=lambda: date.today().isoformat()
    )
    app.teardown_appcontext(close_db)
    app.before_request(protect)
    with app.app_context():
        db().executescript(SCHEMA)
        with db():
            db().execute(
                "INSERT OR IGNORE INTO settings VALUES ('session_secret',?)",
                (secrets.token_hex(48),),
            )
            app.secret_key = (
                db()
                .execute("SELECT value FROM settings WHERE key='session_secret'")
                .fetchone()[0]
            )

    @app.after_request
    def headers(response):
        response.headers.update(
            {
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
                "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
                "Cache-Control": "public, max-age=3600"
                if request.endpoint == "static"
                else "no-store",
            }
        )
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        if request.is_json or request.accept_mimetypes.best == "application/json":
            return jsonify(error=error.description), error.code
        return render_template(
            "error.html", status=error.code, message=error.description
        ), error.code

    @app.errorhandler(ledger.LedgerUnavailable)
    def ledger_error(error):
        if request.is_json or request.accept_mimetypes.best == "application/json":
            return jsonify(error=str(error)), 503
        return render_template("error.html", status=503, message=str(error)), 503

    @app.get("/")
    def home():
        return render_template("home.html")

    @app.route("/<any(admin,student):role>/login", methods=["GET", "POST"])
    def login(role):
        if session.get("role") == role:
            return redirect(url_for(role + "_home"))
        if request.method == "POST":
            user = request.form.get("login", "").strip()[:100]
            user = user.upper() if role == "student" else user.lower()
            if authenticate(role, user, request.form.get("password", "")):
                return redirect(url_for(role + "_home"))
            return render_template(
                "login.html", role=role, error="The ID or password was not accepted."
            ), 401
        return render_template("login.html", role=role, error=None)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("home"))

    def get_student(sid):
        return student(sid) or abort(404, "Student record not found.")

    def status_for(row):
        if not row:
            return {"status": "Not issued"}
        try:
            return ledger.onchain(row["id"], row["digest"])
        except ledger.LedgerUnavailable:
            return {"status": "Registry unavailable"}

    @app.get("/admin")
    @allowed("admin")
    def admin_home():
        q = request.args.get("q", "").strip()[:100]
        # Escape SQL search wildcards so a literal student ID/name works as entered.
        like = "%" + q.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
        rows = (
            db()
            .execute(
                "SELECT * FROM students WHERE id LIKE ? ESCAPE '!' OR name LIKE ? ESCAPE '!' ORDER BY name, id",
                (like, like),
            )
            .fetchall()
        )
        all_rows = db().execute("SELECT * FROM students").fetchall()
        stats = (
            len(all_rows),
            sum(academic_status(s) == "Eligible for Graduation" for s in all_rows),
            sum(s["standing"] == "Graduated" for s in all_rows),
        )
        return render_template(
            "admin.html", q=q, rows=[(s, academic_status(s)) for s in rows], stats=stats
        )

    @app.route("/admin/register", methods=["GET", "POST"])
    @allowed("admin")
    def add_student():
        error = None
        if request.method == "POST":
            try:
                sid = register(request.form)
                flash("Student registered.")
                return redirect(url_for("admin_record", sid=sid))
            except ValueError as exc:
                error = str(exc)
        return render_template(
            "form.html", s=request.form, edit=False, error=error, rules=rule_set()
        ), 422 if error else 200

    @app.route("/admin/records/<sid>/edit", methods=["GET", "POST"])
    @allowed("admin")
    def edit_student(sid):
        s = get_student(sid)
        error = None
        if request.method == "POST":
            try:
                update(sid, request.form)
                flash("Student record updated.")
                return redirect(url_for("admin_record", sid=sid))
            except ValueError as exc:
                error = str(exc)
        return render_template(
            "form.html",
            s=request.form if error else dict(s),
            edit=True,
            rules=rule_set(),
            error=error,
        ), 422 if error else 200

    def view_record(s, admin):
        row = credential(s["id"])
        progress = checks(s)
        return render_template(
            "record.html",
            s=s,
            row=row,
            academic=academic_status(s),
            chain=status_for(row),
            checks=progress,
            complete=sum(x[2] for x in progress),
            admin=admin,
        )

    @app.get("/admin/records/<sid>")
    @allowed("admin")
    def admin_record(sid):
        return view_record(get_student(sid), True)

    @app.post("/admin/records/<sid>/standing")
    @allowed("admin")
    def standing(sid):
        get_student(sid)
        try:
            set_standing(sid, request.form.get("action"), request.form.get("graduated"))
            flash("Academic status updated.")
        except ValueError as exc:
            flash(str(exc), "error")
        return redirect(url_for("admin_record", sid=sid))

    @app.post("/admin/records/<sid>/prepare")
    @allowed("admin")
    def prepare_pdf(sid):
        get_student(sid)
        try:
            ledger.prepare(
                sid,
                ledger.read_pdf(
                    request.files.get("pdf"), request.form.get("browser_digest")
                ),
            )
            flash("Document sealed. Approve issuance with the university wallet.")
        except ValueError as exc:
            flash(str(exc), "error")
        return redirect(url_for("admin_record", sid=sid) + "#credential")

    @app.post(
        "/admin/records/<sid>/wallet/<any(issue,revoke):action>/<any(call,confirm):stage>"
    )
    @allowed("admin")
    def wallet(sid, action, stage):
        row = credential(sid)
        if not row:
            abort(404, "Prepare the credential first.")
        try:
            if stage == "call":
                return jsonify(ledger.wallet_call(row, action))
            payload = request.get_json(silent=True)
            if not isinstance(payload, dict) or not isinstance(payload.get("tx"), str):
                raise ValueError("A transaction hash is required.")
            result = ledger.confirm_receipt(row, action, payload["tx"])
            if result is None:
                return jsonify(pending=True), 202
            return jsonify(status=result["status"])
        except ValueError as exc:
            return jsonify(error=str(exc)), 409

    @app.get("/student")
    @allowed("student")
    def student_home():
        return view_record(get_student(session["login"]), False)

    @app.get("/documents/<sid>")
    def document(sid):
        if not (
            session.get("role") == "admin"
            or session.get("role") == "student"
            and session.get("login") == sid
        ):
            abort(403)
        row = credential(sid)
        if not row:
            abort(404)
        if (
            session.get("role") == "student"
            and ledger.onchain(row["id"], row["digest"])["status"] == "Not issued"
        ):
            abort(404)
        path = ledger.pdf_path(row["digest"])
        if not path.is_file() or ledger.digest(path.read_bytes()) != row["digest"]:
            abort(503, "The archived document could not be validated.")
        return send_file(
            path,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"{sid}-degree.pdf",
        )

    @app.route("/verify", methods=["GET", "POST"])
    def verify():
        demo = db().execute("SELECT value FROM settings WHERE key='example'").fetchone()
        example = demo[0] if demo else None
        if request.method == "GET":
            return render_template(
                "verify.html", result=None, error=None, example=example, data={}
            )
        budget("verify", request.remote_addr or "local", 60, 60)
        data = request.form
        started = time.perf_counter()
        try:
            result = verify_lookup(data, request.files.get("pdf"))
            result["elapsed"] = round((time.perf_counter() - started) * 1000)
            return render_template(
                "verify.html", result=result, error=None, example=example, data=data
            )
        except ValueError as exc:
            return render_template(
                "verify.html", result=None, error=str(exc), example=example, data=data
            ), 422
        except ledger.LedgerUnavailable as exc:
            return render_template(
                "verify.html", result=None, error=str(exc), example=example, data=data
            ), 503

    return app


def verify_lookup(data, uploaded):
    mode = data.get("mode", "credential")
    query = data.get("query", "").strip()
    if not query or len(query) > 64 or mode not in ("credential", "student"):
        raise ValueError("Choose a lookup method and enter the corresponding ID.")
    name = data.get("name", "").strip()
    if len(name) > 100 or len(data.get("organization", "")) > 120:
        raise ValueError("Shorten the optional name or organization.")
    local = None
    unknown = dict(status="Not found", document="Not checked", cid=None, academic=None)
    if mode == "student":
        from .records import student_id

        s = student(student_id(query))
        if not s or not s["disclose"]:
            return unknown
        local = credential(s["id"])
        if not local:
            return unknown
        cid = local["id"]
    else:
        try:
            cid = str(uuid.UUID(query))
        except ValueError:
            raise ValueError(
                "Enter the full credential ID, including all 32 hexadecimal digits."
            ) from None
        local = db().execute("SELECT * FROM credentials WHERE id=?", (cid,)).fetchone()
        s = student(local["student_id"]) if local else None
    if name and (not s or s["name"].casefold() != name.casefold()):
        return unknown
    state = ledger.onchain(cid, local["digest"] if local else None)
    if state["status"] == "Not issued":
        return unknown
    document = "Not checked"
    if uploaded and uploaded.filename:
        document = (
            "Matches"
            if ledger.digest(ledger.read_pdf(uploaded, data.get("browser_digest")))
            == state["digest"]
            else "Does not match"
        )
    return dict(
        state,
        document=document,
        cid=cid,
        academic=academic_status(s) if s and s["status_public"] else None,
    )
