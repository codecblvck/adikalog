from datetime import UTC, datetime, timedelta
from pydantic import ValidationError

from flask import (
    current_app,
    render_template,
    request,
    redirect,
    url_for,
    session,
    make_response,
    get_flashed_messages,
)

from app.auth import auth_bp
from app.schemas import LoginIn
from app.auth.services import (
    burn_hash_time,
    get_user_by_name,
    is_locked,
    record_wrong_pin,
    reset_attempts,
)

REMEMBERED_NAME_COOKIE = "adika_name"  # remembered name, set after a correct PIN
NAME_MAX = 50  # same limit as LoginIn.name
GENERIC_ERROR = "Wrong name or PIN"


def _remember_name(response, username: str) -> None:
    """Keep the name on this phone so the next visit opens straight on the keypad."""
    response.set_cookie(
        REMEMBERED_NAME_COOKIE,
        username,
        expires=datetime.now(UTC)
        + current_app.config.get("PERMANENT_SESSION_LIFETIME", timedelta(hours=12)),
        httponly=True,
        samesite="Lax",
        # Same switch as the session cookie: set SESSION_COOKIE_SECURE = True in production config.
        secure=current_app.config.get("SESSION_COOKIE_SECURE", False),
    )


def render_login(stage, name="", errors=None, notice=None):
    response = make_response(
        render_template(
            "auth/login.html",
            stage=stage,
            name=name,
            display_name=name.title(),
            errors=errors or {},
            notice=notice,
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        name = request.cookies.get(REMEMBERED_NAME_COOKIE, "")
        notices = get_flashed_messages(category_filter=["notice"])
        return render_login(
            stage="pin" if name else "name",
            name=name,
            notice=notices[0] if notices else None,
        )

    # POST: any failure lands on the PIN stage
    typed_name = request.form.get("name", "")
    failure = {"_": GENERIC_ERROR}

    try:
        data = LoginIn(name=typed_name, pin=request.form.get("pin", ""))
    except ValidationError:
        return render_login(stage="pin", errors=failure)

    user = get_user_by_name(data.name)
    if user is None:
        burn_hash_time(data.pin)  # burn time to avoid timing attacks
        return render_login(stage="pin", errors=failure)

    if is_locked(user):
        return render_login(
            stage="pin",
            errors={"_": "Account locked. Try again later."},
        )

    if not user.check_pin(data.pin):
        record_wrong_pin(user)
        return render_login(stage="pin", errors=failure)

    reset_attempts(user)
    session.clear()
    session["user_id"] = user.id
    session.permanent = True  # use the session lifetime from config

    response = make_response(redirect(url_for("sales.home")))
    _remember_name(response, user.name)
    return response


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect("login")
