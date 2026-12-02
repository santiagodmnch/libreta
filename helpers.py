from functools import wraps

from flask import redirect, session, url_for


# Only logged-in users
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get("user_id") is None:
            return redirect(url_for("login"))
        return f(*args, **kwargs)

    return decorated_function


# Formats numbers as USD values: 1200 -> $1,200
def usd(value):
    return f"${value:,}"


# Only logged-out users
def logout_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get("user_id") is not None:
            return redirect(url_for("home"))
        return f(*args, **kwargs)

    return decorated_function
