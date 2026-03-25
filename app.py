from flask import Flask, render_template, request, redirect, session, flash, url_for
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
import os
import sqlite3

from flask_mail import Mail, Message
from itsdangerous import URLSafeTimedSerializer
from dotenv import load_dotenv

# --------------------
# Load ENV
# --------------------
load_dotenv()

# --------------------
# App Initialization
# --------------------
app = Flask(__name__)
app.secret_key = "raju_notes_app_secret"

from datetime import datetime

def format_datetime(value, format='%b %d, %Y'):
    if value is None:
        return ""
    try:
        dt = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
        return dt.strftime(format)
    except:
        return value

app.jinja_env.filters['datetime'] = format_datetime

# --------------------
# Mail Config
# --------------------
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.environ.get('EMAIL_USER')
app.config['MAIL_PASSWORD'] = os.environ.get('EMAIL_PASS')

mail = Mail(app)

# --------------------
# Token Serializer
# --------------------
s = URLSafeTimedSerializer("raju_secret_key_123")

#
# Database Connection Helper (SQLite)
#
def get_db_connection():
    conn = sqlite3.connect("notes.db")
    conn.row_factory = sqlite3.Row
    return conn

# --------------------
# Home
# --------------------
@app.route('/')
def home():
    if 'user_id' in session:
        return redirect('/viewall')
    return redirect('/login')

# --------------------
# Register
# --------------------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        email    = request.form['email'].strip()
        password = request.form['password']

        if not username or not email or not password:
            flash("Please fill all fields.", "danger")
            return redirect('/register')

        hashed_pw = generate_password_hash(password)

        conn = get_db_connection()
        conn.autocommit = True   # ✅ IMPORTANT
        cur = conn.cursor()

        try:
            # check username
            cur.execute("SELECT id FROM users WHERE username = ?", (username,))
            if cur.fetchone():
                flash("Username already taken. Choose another.", "danger")
                return redirect('/register')

            # insert user
            cur.execute(
                "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                (username, email, hashed_pw)
            )

            flash("Registration successful! You can now log in.", "success")
            return redirect('/login')

        finally:
            cur.close()
            conn.close()

    return render_template('register.html')
# --------------------
# Login
# --------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']

        if not username or not password:
            flash("Please enter username and password.", "danger")
            return redirect('/login')

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE username = ?", (username,))
        user = cur.fetchone()
        cur.close(); conn.close()

        if user and check_password_hash(user['password'], password):
            session['user_id']  = user['id']
            session['username'] = user['username']
            flash(f"Welcome back, {user['username']}!", "success")
            return redirect('/viewall')
        else:
            flash("Invalid username or password.", "danger")
            return redirect('/login')

    return render_template('login.html')

# --------------------
# Logout
# --------------------
@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect('/login')

# --------------------
# Add Note
# --------------------
@app.route('/addnote', methods=['GET', 'POST'])
def addnote():
    if 'user_id' not in session:
        flash("Please login first.", "warning")
        return redirect('/login')

    if request.method == 'POST':
        title   = request.form['title'].strip()
        content = request.form['content'].strip()
        user_id = session['user_id']

        if not title or not content:
            flash("Title and content cannot be empty.", "danger")
            return redirect('/addnote')

        conn = get_db_connection()
        conn.autocommit = True
        cur = conn.cursor()

        try:
            cur.execute(
                "INSERT INTO notes (title, content, user_id) VALUES (?, ?, ?)",
                (title, content, user_id)
            )

            flash("Note added successfully.", "success")
            return redirect('/viewall')

        finally:
            cur.close()
            conn.close()

    return render_template('addnote.html')





# --------------------
# Forgot Password
# --------------------
@app.route('/forgot', methods=['GET', 'POST'])
def forgot():
    if request.method == 'POST':
        email = request.form['email']

        token = s.dumps(email, salt='reset-password')
        reset_link = url_for('reset_password', token=token, _external=True)

        msg = Message(
            'Password Reset Request',
     sender=app.config.get('MAIL_USERNAME'),
            recipients=[email]
        )

        msg.body = f"""Click the link to reset your password:
{reset_link}

This link expires in 5 minutes.
"""

        mail.send(msg)

        flash("Reset link sent to your email", "success")
        return redirect('/login')

    return render_template('forgot.html')


# --------------------
# Reset Password
# --------------------
@app.route('/reset/<token>', methods=['GET', 'POST'])
def reset_password(token):
    try:
        email = s.loads(token, salt='reset-password', max_age=300)
    except:
        return "Token expired or invalid"

    if request.method == 'POST':
        password = request.form['password']
        hashed_pw = generate_password_hash(password)

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            "UPDATE users SET password=? WHERE email=?",
            (hashed_pw, email)
        )
        conn.commit()
        cur.close()
        conn.close()

        flash("Password updated. Please login.", "success")
        return redirect('/login')

    return render_template('reset.html')

# --------------------
# View All Notes
# --------------------
@app.route('/viewall')
def viewall():
    if 'user_id' not in session:
        return redirect('/login')

    user_id = session['user_id']
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, title, content, created_at FROM notes WHERE user_id = ? ORDER BY created_at DESC",
        (user_id,)
    )
    notes = cur.fetchall()
    cur.close(); conn.close()

    return render_template('viewnotes.html', notes=notes)

# --------------------
# View Single Note
# --------------------
@app.route('/viewnotes/<int:note_id>')
def viewnotes(note_id):
    if 'user_id' not in session:
        return redirect('/login')

    user_id = session['user_id']
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, title, content, created_at FROM notes WHERE id = ? AND user_id = ?",
        (note_id, user_id)
    )
    note = cur.fetchone()
    cur.close(); conn.close()

    if not note:
        flash("You don't have access to this note.", "danger")
        return redirect('/viewall')

    return render_template('singlenote.html', note=note)

# --------------------
# Update Note
# --------------------
@app.route('/updatenote/<int:note_id>', methods=['GET', 'POST'])
def updatenote(note_id):
    if 'user_id' not in session:
        return redirect('/login')

    user_id = session['user_id']
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, title, content FROM notes WHERE id = ? AND user_id = ?",
        (note_id, user_id)
    )
    note = cur.fetchone()

    if not note:
        cur.close(); conn.close()
        flash("You are not authorized to edit this note.", "danger")
        return redirect('/viewall')

    if request.method == 'POST':
        title   = request.form['title'].strip()
        content = request.form['content'].strip()

        if not title or not content:
            flash("Title and content cannot be empty.", "danger")
            return redirect(url_for('updatenote', note_id=note_id))

        cur.execute(
            "UPDATE notes SET title = ?, content = ? WHERE id = ? AND user_id = ?",
            (title, content, note_id, user_id)
        )
        conn.commit()
        cur.close(); conn.close()
        flash("Note updated successfully.", "success")
        return redirect('/viewall')

    cur.close(); conn.close()
    return render_template('updatenote.html', note=note)

# --------------------
# Delete Note
# --------------------
@app.route('/deletenote/<int:note_id>', methods=['POST'])
def deletenote(note_id):
    if 'user_id' not in session:
        return redirect('/login')

    user_id = session['user_id']
    conn = get_db_connection()
    cur  = conn.cursor()
    cur.execute(
        "DELETE FROM notes WHERE id = ? AND user_id = ?",
        (note_id, user_id)
    )
    conn.commit()
    cur.close(); conn.close()
    flash("Note deleted.", "info")
    return redirect('/viewall')

# --------------------
# Search Notes
# --------------------
@app.route('/search_notes')
def search_notes():
    if 'user_id' not in session:
        return redirect('/login')

    query   = request.args.get('query', '').strip()
    user_id = session['user_id']

    conn = get_db_connection()
    cur = conn.cursor()

    like_q = f"%{query}%"
    cur.execute(
        """SELECT id, title, content, created_at
           FROM notes
           WHERE user_id = ? AND (title LIKE ? OR content LIKE ?)
           ORDER BY created_at DESC""",
        (user_id, like_q, like_q)
    )
    notes = cur.fetchall()
    cur.close(); conn.close()

    return render_template('viewnotes.html', notes=notes)

# --------------------
# Profile — View & Update Info
# --------------------
@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_id' not in session:
        return redirect('/login')

    user_id = session['user_id']
    conn = get_db_connection()
    cur = conn.cursor()

    if request.method == 'GET':
        cur.execute("SELECT username, email FROM users WHERE id = ?", (user_id,))
        user = cur.fetchone()
        cur.close(); conn.close()
        return render_template('profile.html', user=user)

    # POST — update username & email
    username = request.form['username'].strip()
    email    = request.form['email'].strip()

    if not username or not email:
        flash("All fields are required.", "danger")
        return redirect('/profile')

    # Check if new username is already taken by someone else
    cur.execute("SELECT id FROM users WHERE username = ? AND id != ?", (username, user_id))
    if cur.fetchone():
        cur.close(); conn.close()
        flash("Username already taken. Choose another.", "danger")
        return redirect('/profile')

    cur.execute(
        "UPDATE users SET username = ?, email = ? WHERE id = ?",
        (username, email, user_id)
    )
    conn.commit()
    cur.close(); conn.close()

    session['username'] = username
    flash("Profile updated successfully!", "success")
    return redirect('/profile')

# --------------------
# Change Password
# --------------------
@app.route('/change_password', methods=['POST'])
def change_password():
    if 'user_id' not in session:
        return redirect('/login')

    user_id          = session['user_id']
    current_password = request.form['current_password']
    new_password     = request.form['new_password']
    confirm_password = request.form['confirm_password']

    if not current_password or not new_password or not confirm_password:
        flash("All password fields are required.", "danger")
        return redirect('/profile')

    if new_password != confirm_password:
        flash("New passwords do not match.", "danger")
        return redirect('/profile')

    if len(new_password) < 6:
        flash("New password must be at least 6 characters.", "warning")
        return redirect('/profile')

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT password FROM users WHERE id = ?", (user_id,))
    user = cur.fetchone()

    if not user or not check_password_hash(user['password'], current_password):
        cur.close(); conn.close()
        flash("Current password is incorrect.", "danger")
        return redirect('/profile')

    new_hashed = generate_password_hash(new_password)
    cur.execute("UPDATE users SET password = ? WHERE id = ?", (new_hashed, user_id))
    conn.commit()
    cur.close(); conn.close()

    flash("Password updated successfully!", "success")
    return redirect('/profile')

# --------------------
# Run App
# --------------------
if __name__ == '__main__':
    app.run(debug=True)