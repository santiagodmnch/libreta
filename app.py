import os
import sqlite3

from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import login_required, logout_required, usd

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET")
app.jinja_env.filters["usd"] = usd

# Database setup
DATABASE = os.path.join(app.root_path, "libreta.db")

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

# Homepage
@app.route("/")
def index():
    return render_template("index.html")

# Login
@app.route("/login", methods=["GET", "POST"])
@logout_required
def login():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")

        if not email or not password:
            flash("Email and password are required", "error")
            return render_template("login.html")

        db = get_db()
        # Check user + password
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not user or not check_password_hash(user["hash"], password):
            flash("Invalid email or password", "error")
            return render_template("login.html")

        # Clear any previous sessions and log our user in
        session.clear()
        session["user_id"] = user["id"]
        return redirect(url_for("home"))
    else:
        return render_template("login.html")

# Signup
@app.route("/signup", methods=["GET", "POST"])
@logout_required
def signup():
    if request.method == "POST":
        name = request.form.get("name")
        store_name = request.form.get("store_name")
        email = request.form.get("email")
        phone_number = request.form.get("phone_number")
        password = request.form.get("password")
        password_confirm = request.form.get("password_confirm")

        # Required fields
        if not name or not store_name or not email or not password or not phone_number:
            flash("Please fill in all required fields")
            return render_template("signup.html")

        # Passwords match?
        if password != password_confirm:
            flash("Passwords don't match")
            return render_template("signup.html")

        # Email taken?
        db = get_db()
        if db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone():
            flash("That email is already registered")
            return render_template("signup.html")

        # Save user
        hash = generate_password_hash(password, method="pbkdf2")
        cursor = db.execute(
            "INSERT INTO users (name, store_name, email, phone_number, hash) VALUES (?, ?, ?, ?, ?)",
            (name, store_name, email, phone_number, hash),
        )
        db.commit()

        # Log in + redirect
        session["user_id"] = cursor.lastrowid
        return redirect(url_for("home"))
    else:
        return render_template("signup.html")

# Logout
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# Home Dashboard
@app.route("/home")
@login_required
def home():
    # Get user's name
    db = get_db()
    name = db.execute("SELECT name FROM users WHERE id = ?", (session["user_id"],)).fetchone()["name"]

    return render_template("home.html", name=name)

# Transactions
@app.route("/transactions")
@login_required
def transactions():
    ### 
    # transactions = [
    #     {"name": "María Gómez",   "note": "Rice, oil and eggs", "day": "Today",     "amount": 850},
    #     {"name": "José Ramírez",  "note": "Partial payment",    "day": "Yesterday", "amount": -1200},
    #     {"name": "Carmen Torres", "note": "Bread and milk",     "day": "Yesterday", "amount": 320},
    #     {"name": "Luis Herrera",  "note": "Sodas and snacks",   "day": "Nov 29",    "amount": 540},
    #     {"name": "María Gómez",   "note": "Paid in full",       "day": "Nov 28",    "amount": -2000},
    # ]
    ###

    return render_template("transactions.html")

# Clients
@app.route("/clients")
@login_required
def clients():
    return render_template("clients.html")

# Capture
@app.route("/capture")
@login_required
def capture():
    return render_template('capture.html')