import datetime
import os
import secrets
import sqlite3

from dotenv import load_dotenv
from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from openai import APIError
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import currency, login_required, logout_required, process_image

# Load environment variables
load_dotenv()

# Initialize app
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET")

# Add currency function and memory size (so photos don't crash the app)
app.jinja_env.filters["currency"] = currency
app.config["MAX_FORM_MEMORY_SIZE"] = 10 * 1024 * 1024

# Database setup
# On Fly the database lives on a volume (DATABASE=/data/libreta.db)
DATABASE = os.environ.get("DATABASE", os.path.join(app.root_path, "libreta.db"))

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    
    return db

# Reused function
def get_client(db, client_id):
    client = db.execute("""
        SELECT customers.id AS id, name, phone_number, share_token, COALESCE(SUM(transactions.value_cents), 0) / 100.0 AS balance
        FROM customers
        LEFT JOIN transactions ON transactions.customer_id = customers.id
        WHERE customers.id = ?
        GROUP BY customers.id
        """, (client_id,)).fetchone()

    transactions = db.execute("""
        SELECT id, note, date(occurred_at) AS day, value_cents / 100.0 AS amount
        FROM transactions
        WHERE customer_id = ?
        ORDER BY occurred_at DESC, id DESC
        """, (client_id,)).fetchall()
    return client, transactions

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

# Page: Homepage
@app.route("/")
def index():
    return render_template("index.html")

# Form: Login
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

# Form: Signup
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

# Action: Logout
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# Page: Home Dashboard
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

# Page: Transactions
@app.route("/transactions")
@login_required
def transactions():
    # Get user's transactions
    db = get_db()
    transactions = db.execute("""
        SELECT transactions.id AS id, transactions.customer_id AS customer_id, customers.name AS name, note, date(transactions.occurred_at) AS day, transactions.value_cents / 100.0 AS amount
        FROM transactions JOIN customers ON customers.id = transactions.customer_id
        WHERE customers.owner_id = ?
        ORDER BY transactions.occurred_at DESC, transactions.id DESC
        """, (session["user_id"],)).fetchall()

    # Get user's clients
    clients = db.execute("SELECT id, name FROM customers WHERE owner_id = ? ORDER BY name", (session["user_id"],)).fetchall()

    return render_template("transactions.html", transactions=transactions, clients=clients, today=datetime.date.today().isoformat())

# Page: Clients
@app.route("/clients")
@login_required
def clients():
    # Fetch clients
    db = get_db()
    clients = db.execute("""
        SELECT customers.id AS id, name, phone_number, COALESCE(SUM(transactions.value_cents), 0) / 100.0 AS balance
        FROM customers
        LEFT JOIN transactions ON transactions.customer_id = customers.id
        WHERE customers.owner_id = ?
        GROUP BY customers.id
        ORDER BY customers.name
        """, (session["user_id"],)).fetchall()
    return render_template("clients.html", clients=clients)

# Page: Client detail
@app.route("/clients/<int:client_id>")
@login_required
def client(client_id):
    # Check user owns the client
    db = get_db()
    owned = db.execute("SELECT id FROM customers WHERE id = ? AND owner_id = ?", (client_id, session["user_id"])).fetchone()
    if owned is None:
        return "Client not found", 404

    client, transactions = get_client(db, client_id)

    # Create share link if missing
    share_token = client["share_token"]
    if share_token is None:
        share_token = secrets.token_urlsafe(16)
        db.execute("UPDATE customers SET share_token = ? WHERE id = ?", (share_token, client_id))
        db.commit()

    share_url = url_for("share", token=share_token, _external=True)
    return render_template("client.html", client=client, transactions=transactions, share_url=share_url, public=False)

# Page: Share page
@app.route("/share/<token>")
def share(token):
    db = get_db()
    found = db.execute("""
        SELECT customers.id AS id, users.store_name AS store_name
        FROM customers JOIN users ON users.id = customers.owner_id
        WHERE customers.share_token = ?
        """, (token,)).fetchone()
    if found is None:
        return "Link not found", 404

    client, transactions = get_client(db, found["id"])
    return render_template("client.html", client=client, transactions=transactions, store_name=found["store_name"], public=True)

# Page: Account
@app.route("/account", methods=["GET", "POST"])
@login_required
def account():
    db = get_db()

    # Change password
    if request.method == "POST" and request.form.get("action") == "password":
        current_password = request.form.get("current_password")
        password = request.form.get("password")
        password_confirm = request.form.get("password_confirm")

        # Check current password
        user = db.execute("SELECT hash FROM users WHERE id = ?", (session["user_id"],)).fetchone()
        if not current_password or not check_password_hash(user["hash"], current_password):
            flash("Current password is wrong")
            return redirect(url_for("account"))

        if not password:
            flash("New password is required")
            return redirect(url_for("account"))

        # Passwords match?
        if password != password_confirm:
            flash("Passwords don't match")
            return redirect(url_for("account"))

        hash = generate_password_hash(password, method="pbkdf2")
        db.execute("UPDATE users SET hash = ? WHERE id = ?", (hash, session["user_id"]))
        db.commit()
        flash("Password changed")
        return redirect(url_for("account"))

    # Update details
    if request.method == "POST":
        name = request.form.get("name")
        store_name = request.form.get("store_name")
        email = request.form.get("email")
        phone_number = request.form.get("phone_number")

        if not name or not store_name or not email or not phone_number:
            flash("Please fill in all fields")
            return redirect(url_for("account"))

        # Email or phone taken?
        try:
            db.execute(
                "UPDATE users SET name = ?, store_name = ?, email = ?, phone_number = ? WHERE id = ?",
                (name, store_name, email, phone_number, session["user_id"]),
            )
        except sqlite3.IntegrityError:
            flash("That email or phone number is already registered")
            return redirect(url_for("account"))

        db.commit()
        flash("Account updated")
        return redirect(url_for("account"))

    user = db.execute("SELECT name, store_name, email, phone_number FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    return render_template("account.html", user=user)

# Page: Capture picture and process for review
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
            
        # Show results for review
        return render_template("review.html", analysis=analysis, clients=clients)
    else:
        return render_template('capture.html')

# Action: Save data processed by LLM to the database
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
            # Reuse a client with the same name (to prevent case where two
            # custome records in one image create two clients)
            name = name.strip()
            existing = db.execute("SELECT id FROM customers WHERE LOWER(name) = LOWER(?) AND owner_id = ?", (name, session["user_id"])).fetchone()
            if existing:
                client_id = existing["id"]
            else:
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

# API: Add/edit/delete transaction
@app.route("/api/transactions/", methods=["POST"])
@login_required
def transactions_api():
    action = request.form.get("action")
    id = request.form.get("id")

    if action not in ("add", "save", "delete"):
        return "Malformed request", 400

    db = get_db()

    # Check user owns the transaction
    if action in ("save", "delete"):
        owned = db.execute("""
            SELECT transactions.id FROM transactions JOIN customers ON customers.id = transactions.customer_id
            WHERE transactions.id = ? AND customers.owner_id = ?
            """, (id, session["user_id"])).fetchone()
        if not id or owned is None:
            return "Transaction not found", 404

    if action == "delete":
        db.execute("DELETE FROM transactions WHERE id = ?", (id,))
        db.commit()
        flash("Transaction deleted")
        return redirect(url_for("transactions"))

    # Validate input
    kind = request.form.get("kind")
    amount = request.form.get("amount")
    note = (request.form.get("note") or "").strip()
    date = request.form.get("date") or datetime.date.today().isoformat()
    client_id = request.form.get("client_id")

    if kind not in ("credit", "payment"):
        return "Type must be credit or payment", 400

    # Convert to cents and, if payment, change to negative
    try:
        value_cents = round(float(amount) * 100)
    except (TypeError, ValueError):
        return "Amount must be a number", 400
    if value_cents <= 0:
        return "Amount must be more than 0", 400
    if kind == "payment":
        value_cents = -value_cents

    try:
        date = datetime.date.fromisoformat(date).isoformat()
    except ValueError:
        return "Invalid date", 400

    # Check user owns the client
    client = db.execute("SELECT id FROM customers WHERE id = ? AND owner_id = ?", (client_id, session["user_id"])).fetchone()
    if client is None:
        return "Client not found", 400

    if action == "add":
        db.execute(
            "INSERT INTO transactions (customer_id, value_cents, note, occurred_at) VALUES (?, ?, ?, ?)",
            (client_id, value_cents, note or None, date),
        )
        flash("Transaction added")
    else:
        db.execute(
            "UPDATE transactions SET customer_id = ?, value_cents = ?, note = ?, occurred_at = ? WHERE id = ?",
            (client_id, value_cents, note or None, date, id),
        )
        flash("Transaction updated")

    db.commit()
    return redirect(url_for("transactions"))

# API: Add/edit/delete client
@app.route("/api/clients/", methods=["POST"])
@login_required
def clients_api():
    action = request.form.get("action")
    id = request.form.get("id")
    name = (request.form.get("name") or "").strip()
    phone_number = (request.form.get("phone_number") or "").strip()

    if action not in ("add", "save", "delete"):
        return "Malformed request", 400

    db = get_db()

    # Check user owns the client
    if action in ("save", "delete"):
        owned = db.execute("SELECT id FROM customers WHERE id = ? AND owner_id = ?", (id, session["user_id"])).fetchone()
        if owned is None:
            return "Client not found", 404

    if action == "delete":
        # Deletes their transactions too
        db.execute("DELETE FROM customers WHERE id = ?", (id,))
        db.commit()
        flash("Client deleted")
        return redirect(url_for("clients"))

    if not name:
        return "Name is required", 400

    if action == "add":
        id = db.execute("INSERT INTO customers (name, phone_number, owner_id) VALUES (?, ?, ?)", (name, phone_number or None, session["user_id"])).lastrowid
        flash("Client added")
    else:
        db.execute("UPDATE customers SET name = ?, phone_number = ? WHERE id = ?", (name, phone_number or None, id))
        flash("Client updated")

    db.commit()
    return redirect(url_for("client", client_id=id))