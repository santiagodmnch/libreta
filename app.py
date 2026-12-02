import datetime
import os
import sqlite3

from dotenv import load_dotenv
from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from openai import APIError
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import login_required, logout_required, process_image, usd

# Load environment variables
load_dotenv()

# Initialize app
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET")

# Add USD function and memory size to our Flask app so photos don't crash the app
app.jinja_env.filters["usd"] = usd
app.config["MAX_FORM_MEMORY_SIZE"] = 10 * 1024 * 1024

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

    # Calculate amount due
    due_cents = db.execute("SELECT SUM(value_cents) FROM transactions WHERE customer_id IN (SELECT id FROM customers WHERE owner_id = ?)", (session["user_id"],)).fetchone()["SUM(value_cents)"]

    # Get recent transactions
    transactions = db.execute("""
        SELECT customers.name AS name, note, date(transactions.occurred_at) AS day, transactions.value_cents / 100.0 AS amount
        FROM transactions JOIN customers ON customers.id = transactions.customer_id
        WHERE customers.owner_id = ?
        ORDER BY transactions.occurred_at DESC
        LIMIT 5
        """, (session["user_id"],)).fetchall()

    return render_template("home.html", name=name, due_cents=due_cents, transactions=transactions)

# Transactions
@app.route("/transactions")
@login_required
def transactions():
    # Get user's transactions
    db = get_db()
    transactions = db.execute("""
        SELECT customers.name AS name, note, date(transactions.occurred_at) AS day, transactions.value_cents / 100.0 AS amount
        FROM transactions JOIN customers ON customers.id = transactions.customer_id
        WHERE customers.owner_id = ?
        ORDER BY transactions.occurred_at DESC
        """, (session["user_id"],)).fetchall()
    
    return render_template("transactions.html", transactions=transactions)

# Clients
@app.route("/clients")
@login_required
def clients():
    # Fetch clients
    db = get_db()
    clients = db.execute("""
        SELECT name, phone_number, COALESCE(SUM(transactions.value_cents), 0) / 100.0 AS balance
        FROM customers
        LEFT JOIN transactions ON transactions.customer_id = customers.id
        WHERE customers.owner_id = ?
        GROUP BY customers.id
        ORDER BY customers.name
        """, (session["user_id"],))
    return render_template("clients.html", clients=clients)

# Account
@app.route("/account")
@login_required
def account():
    return render_template("account.html")

# Capture: take picture & process for review
@app.route("/capture", methods=["GET", "POST"])
@login_required
def capture():
    if request.method == "POST":
        # Validate photo in request
        photo = request.form.get("photo")
        if not photo or not photo.startswith("data:image/"):
            return "No valid photo received", 400

        # Get customers linked to user
        db = get_db()
        clients = db.execute("SELECT id, name FROM customers WHERE owner_id = ?", (session["user_id"],)).fetchall()

        # Process image using LLM
        try:
            analysis = process_image(photo, clients)
        except APIError as e:
            return f"AI API Error: {e}", 502
            
        # Render a results template (or pass the analysis back)
        return render_template("review.html", analysis=analysis)
    else:
        return render_template('capture.html')

# Confirm: save data
@app.route("/confirm", methods=["POST"])
@login_required
def confirm():
    # Get all lists from the form
    client_ids = request.form.getlist("client_id")
    names = request.form.getlist("client_name")
    kinds = request.form.getlist("kind")
    amounts = request.form.getlist("amount")
    dates = request.form.getlist("date")
    notes = request.form.getlist("note")

    # Create a database connection
    db = get_db()
    
    # Zip the data (unify all lists) and iterate over it
    for client_id, name, kind, amount, date, note in zip(client_ids, names, kinds, amounts, dates, notes):
        # If transaction is not linked to a client, create it
        # If it is linked, verify user owns the client. If they don't, skip
        if client_id == "":
            client_id = db.execute("INSERT INTO customers (name, owner_id) VALUES (?, ?)", (name, session["user_id"])).lastrowid
        else:
            client = db.execute("SELECT id FROM customers WHERE id = ? AND owner_id = ?", (client_id, session["user_id"])).fetchone()
            if client == None:
                continue

        # Convert to number and, if payment, change to negative
        amount = float(amount)
        if kind == "payment":
            amount = - amount

        # Store transaction
        db.execute("INSERT INTO transactions (customer_id, value_cents, note, occurred_at) VALUES (?, ?, ?, ?)", (client_id, round(amount * 100), note or None, date or datetime.date.today().isoformat()))

    # Commit all changes and redirect
    db.commit()
    flash("Saved!")
    return redirect(url_for('home'))