from functools import wraps

from flask import session, redirect, url_for
from sqlalchemy import select

from app.extensions import db
from app.models import User

def login_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        user_id = session["user_id"]
        if not user_id:
            return redirect(url_for("login"))
        user = db.session.scalar(select(User).where(User.id == user_id))
        if not user:
            session.clear()
            return redirect(url_for("login"))
        return func(*args, **kwargs)
    return wrapper
