import sqlite3
import requests
import smtplib
import os
from datetime import datetime, timedelta

from flask import Flask, render_template, request, redirect, url_for, session, flash
from email.mime.text import MIMEText
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "library_ultra_secret_key_2026")
ADMIN_EMAIL = "username@gmail.com"


def init_db():
    conn = sqlite3.connect("library.db")
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS reservations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_email TEXT NOT NULL,
            book_id TEXT NOT NULL,
            book_title TEXT NOT NULL,
            book_author TEXT NOT NULL,
            book_year TEXT,
            source_url TEXT,
            status TEXT DEFAULT 'Reserved',
            due_date TEXT,
            reserved_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()


init_db()


@app.route("/")
def home():
    if "user_email" in session:
        return redirect(url_for("books"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_email" in session:
        return redirect(url_for("books"))

    if request.method == "POST":
        action = request.form.get("action")
        email = request.form.get("user_email", "").strip().lower()
        password = request.form.get("password", "").strip()

        if not email or not password or "@" not in email:
            flash("Please enter a valid email and password.", "error")
            return render_template("login.html")

        conn = sqlite3.connect("library.db")
        cursor = conn.cursor()

        if action == "register":
            hashed = generate_password_hash(password)
            cursor.execute("""
                INSERT INTO users (email, password_hash) 
                VALUES (?, ?)
                ON CONFLICT(email) DO UPDATE SET password_hash=excluded.password_hash
            """, (email, hashed))
            conn.commit()
            conn.close()

            session["user_email"] = email
            flash("Account registered successfully! Welcome to Smart Library.", "success")
            return redirect(url_for("books"))

        elif action == "login":
            cursor.execute("SELECT password_hash FROM users WHERE email = ?", (email,))
            row = cursor.fetchone()
            if not row:
                flash("Email not registered. Please click Register first.", "error")
            elif not check_password_hash(row[0], password):
                flash("Incorrect password! Please try again.", "error")
            else:
                session["user_email"] = email
                conn.close()
                return redirect(url_for("books"))

        conn.close()

    return render_template("login.html")


@app.route("/books")
def books():
    if "user_email" not in session:
        return redirect(url_for("login"))

    search_query = request.args.get("q", "").strip()
    query = search_query if search_query else "computer"

    api_url = "https://openlibrary.org/search.json"
    book_list = []

    try:
        response = requests.get(
            api_url,
            params={
                "q": query,
                "limit": 12,
                "fields": "key,title,author_name,first_publish_year,edition_count,cover_i,first_sentence,subject"
            },
            timeout=10
        )
        response.raise_for_status()
        data = response.json()

        for doc in data.get("docs", []):
            book_key = doc.get("key", "")
            cover_id = doc.get("cover_i")
            cover_url = f"https://covers.openlibrary.org/b/id/{cover_id}-M.jpg" if cover_id else ""

            sentences = doc.get("first_sentence", [])
            subjects = doc.get("subject", [])[:4]
            summary_text = sentences[0] if sentences else ("Topics: " + ", ".join(subjects) if subjects else "A comprehensive reference book available for reservation in Smart Library.")

            book_list.append({
                "id": book_key.replace("/works/", ""),
                "title": doc.get("title", "No Title Available"),
                "author": doc.get("author_name", ["Unknown Author"])[0],
                "first_publish_year": doc.get("first_publish_year", "N/A"),
                "edition_count": doc.get("edition_count", 1),
                "cover": cover_url,
                "summary": summary_text,
                "source_url": f"https://openlibrary.org{book_key}"
            })

    except Exception as e:
        print("API Error:", e)

    return render_template(
        "books.html",
        books=book_list,
        query=search_query,
        user_email=session["user_email"],
        is_admin=(session["user_email"] == ADMIN_EMAIL)
    )


def send_real_email(receiver, subject, body):
    sender = "username@gmail.com"
    app_password = "gmail password"

    if not sender or not app_password:
        return

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = f"Smart Library <{sender}>"
    msg["To"] = receiver

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(sender, app_password)
            server.sendmail(sender, receiver, msg.as_string())
    except Exception as e:
        print("Email Error:", e)


@app.route("/reserve", methods=["POST"])
def reserve():
    if "user_email" not in session:
        return redirect(url_for("login"))

    book_id = request.form.get("book_id", "").strip()
    book_title = request.form.get("book_title", "").strip()
    book_author = request.form.get("book_author", "").strip()
    book_year = request.form.get("book_year", "N/A").strip()
    source_url = request.form.get("source_url", "").strip()
    user_email = session["user_email"]

    if not all([book_id, book_title]):
        flash("Failed to retrieve book details.", "error")
        return redirect(url_for("books"))

    conn = sqlite3.connect("library.db")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT COUNT(*) FROM reservations 
        WHERE user_email = ? AND status IN ('Reserved', 'Picked Up')
    """, (user_email,))
    active_count = cursor.fetchone()[0]
    if active_count >= 3:
        conn.close()
        flash("Borrowing limit reached! You can have at most 3 active books at a time.", "error")
        return redirect(url_for("my_reservations"))

    cursor.execute("""
        SELECT id FROM reservations 
        WHERE user_email = ? AND book_id = ? AND status IN ('Reserved', 'Picked Up')
    """, (user_email, book_id))
    if cursor.fetchone():
        conn.close()
        flash(f"You already have an active reservation for '{book_title}'!", "error")
        return redirect(url_for("my_reservations"))

    due_date = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d")

    cursor.execute("""
        INSERT INTO reservations (user_email, book_id, book_title, book_author, book_year, source_url, status, due_date)
        VALUES (?, ?, ?, ?, ?, ?, 'Reserved', ?)
    """, (user_email, book_id, book_title, book_author, book_year, source_url, due_date))

    conn.commit()
    conn.close()

    user_msg = (
        f"Hello,\n\nYou have successfully reserved: '{book_title}' by {book_author}.\n"
        f"Status: Reserved\n"
        f"Return Due Date: {due_date}\n"
        f"Details Link: {source_url}\n\nThank you for using Smart Library!"
    )
    send_real_email(user_email, f"Reservation Confirmed: {book_title}", user_msg)

    admin_msg = (
        f"Admin Alert: New Book Reservation!\n\n"
        f"Reserved By: {user_email}\n"
        f"Book Title: {book_title}\n"
        f"Due Date: {due_date}\n"
    )
    send_real_email(ADMIN_EMAIL, f"[New Reservation] {book_title} - {user_email}", admin_msg)

    return render_template(
        "reserve.html",
        email=user_email,
        title=book_title,
        author=book_author,
        source_url=source_url,
        due_date=due_date
    )


@app.route("/my-reservations")
def my_reservations():
    if "user_email" not in session:
        return redirect(url_for("login"))

    user_email = session["user_email"]
    conn = sqlite3.connect("library.db")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT COUNT(*) FROM reservations 
        WHERE user_email = ? AND status IN ('Reserved', 'Picked Up')
    """, (user_email,))
    active_count = cursor.fetchone()[0]

    cursor.execute("""
        SELECT id, book_id, book_title, book_author, book_year, source_url, reserved_at, status, due_date 
        FROM reservations 
        WHERE user_email = ? 
        ORDER BY reserved_at DESC
    """, (user_email,))
    reservations = cursor.fetchall()
    conn.close()

    today_str = datetime.now().strftime("%Y-%m-%d")

    return render_template(
        "my_reservations.html",
        active_count=active_count,
        reservations=reservations,
        user_email=user_email,
        today_str=today_str,
        is_admin=(user_email == ADMIN_EMAIL)
    )


@app.route("/renew-reservation/<int:reservation_id>", methods=["POST"])
def renew_reservation(reservation_id):
    if "user_email" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("library.db")
    cursor = conn.cursor()
    cursor.execute("""
        SELECT due_date FROM reservations 
        WHERE id = ? AND user_email = ? AND status IN ('Reserved', 'Picked Up')
    """, (reservation_id, session["user_email"]))
    row = cursor.fetchone()

    if row and row[0]:
        current_due = datetime.strptime(row[0], "%Y-%m-%d")
        new_due = (current_due + timedelta(days=7)).strftime("%Y-%m-%d")
        cursor.execute("UPDATE reservations SET due_date = ? WHERE id = ?", (new_due, reservation_id))
        conn.commit()
        flash(f"Book renewed! New due date is {new_due}.", "success")

    conn.close()
    return redirect(url_for("my_reservations"))


@app.route("/cancel-reservation/<int:reservation_id>", methods=["POST"])
def cancel_reservation(reservation_id):
    if "user_email" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("library.db")
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE reservations SET status = 'Cancelled' 
        WHERE id = ? AND user_email = ?
    """, (reservation_id, session["user_email"]))
    conn.commit()
    conn.close()

    flash("Reservation cancelled successfully.", "info")
    return redirect(url_for("my_reservations"))


@app.route("/admin")
def admin_panel():
    if "user_email" not in session or session["user_email"] != ADMIN_EMAIL:
        flash("Unauthorized access! Admin only.", "error")
        return redirect(url_for("books"))

    conn = sqlite3.connect("library.db")
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM reservations")
    total_res = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM reservations WHERE status IN ('Reserved', 'Picked Up')")
    active_res = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM reservations WHERE status = 'Returned'")
    returned_res = cursor.fetchone()[0]

    cursor.execute("""
        SELECT id, user_email, book_title, book_author, reserved_at, due_date, status 
        FROM reservations 
        ORDER BY reserved_at DESC
    """)
    all_reservations = cursor.fetchall()
    conn.close()

    return render_template(
        "admin.html",
        reservations=all_reservations,
        user_email=session["user_email"],
        total_res=total_res,
        active_res=active_res,
        returned_res=returned_res
    )


@app.route("/admin/update-status/<int:reservation_id>", methods=["POST"])
def update_status(reservation_id):
    if "user_email" not in session or session["user_email"] != ADMIN_EMAIL:
        return redirect(url_for("login"))

    new_status = request.form.get("status")
    conn = sqlite3.connect("library.db")
    cursor = conn.cursor()
    cursor.execute("UPDATE reservations SET status = ? WHERE id = ?", (new_status, reservation_id))
    conn.commit()
    conn.close()

    flash(f"Reservation #{reservation_id} status updated to '{new_status}'.", "success")
    return redirect(url_for("admin_panel"))


@app.route("/logout")
def logout():
    session.pop("user_email", None)
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)