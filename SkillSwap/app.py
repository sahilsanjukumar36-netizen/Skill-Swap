from flask import Flask, render_template, request, redirect, session, url_for
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
import os

app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key")

# Create database
def create_database():
    conn = sqlite3.connect("skillswap.db", timeout=10)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS exchange_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER NOT NULL,
            receiver_id INTEGER NOT NULL,
            status TEXT DEFAULT 'Pending'
        )
    """)


    cursor.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            email TEXT UNIQUE,
            college TEXT,
            teach TEXT,
            learn TEXT
        )
    """)

        # Add password column if it does not exist
    cursor.execute("PRAGMA table_info(students)")
    columns = [column[1] for column in cursor.fetchall()]

    if "password_hash" not in columns:
        cursor.execute("ALTER TABLE students ADD COLUMN password_hash TEXT")
    conn.commit()
    conn.close()
    # IMPORTANT: Initialize database when Gunicorn imports app.py
create_database()


# Home page
@app.route('/')
def home():
    return render_template('index.html')


# Registration page
@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':

        name = request.form['name'].strip()
        email = request.form['email'].strip().lower()
        password = request.form['password']
        if len(password) < 8:
            return "Password must be at least 8 characters long."

        password_hash = generate_password_hash(password)
        college = request.form['college'].strip()
        teach = request.form['teach'].strip().lower()
        learn = request.form['learn'].strip().lower()

        try:
            conn = sqlite3.connect("skillswap.db")
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO students (name, email, college, teach, learn, password_hash)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (name, email, college, teach, learn, password_hash))

            conn.commit()
            conn.close()

            return redirect('/students')

        except sqlite3.IntegrityError:
            return "This email is already registered. Use another email."

    return render_template('register.html')




@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        password = request.form['password']

        conn = sqlite3.connect("skillswap.db")
        cursor = conn.cursor()

        cursor.execute(
            "SELECT id, password_hash FROM students WHERE email = ?",
            (email,)
        )

        student = cursor.fetchone()
        conn.close()

        if student and student[1] and check_password_hash(student[1], password):
            session['student_id'] = student[0]
            return redirect('/dashboard')

        return "Invalid email or password. Please try again."

    return render_template('login.html')

# Skill matching page
@app.route('/check')
def check():

    conn = sqlite3.connect("skillswap.db")
    cursor = conn.cursor()

    cursor.execute(
        "SELECT name, teach, learn FROM students"
    )

    data = cursor.fetchall()
    conn.close()

    return str(data)
@app.route('/students')
def find_students():

    conn = sqlite3.connect("skillswap.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM students")
    all_students = cursor.fetchall()

    conn.close()

    matches = []

    for student in all_students:
        for other in all_students:

            if student['id'] != other['id']:

                if (
                    student['teach'].strip().lower()
                    == other['learn'].strip().lower()
                    and
                    student['learn'].strip().lower()
                    == other['teach'].strip().lower()
                ):

                    if other['id'] not in [
                        m['id'] for m in matches
                    ]:
                        matches.append(other)

    return render_template(
    'students.html',
    students=matches,
    all_students=all_students
)


@app.route('/fix-kiran')
def fix_kiran():

    conn = sqlite3.connect("skillswap.db")
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE students
        SET teach = 'video editing',
            learn = 'python'
        WHERE name = 'Kiran'
    """)

    conn.commit()
    conn.close()

    return "Kiran's skills updated successfully!"



@app.route('/dashboard')
def dashboard():
    if 'student_id' not in session:
        return redirect('/login')

    conn = sqlite3.connect("skillswap.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM students")
    students = cursor.fetchall()
    conn.close()

    matched_ids = set()
    skills = set()

    for student in students:
        skills.add(student['teach'])

        for other in students:
            if student['id'] != other['id']:
                if (
                    student['teach'].lower() == other['learn'].lower()
                    and
                    student['learn'].lower() == other['teach'].lower()
                ):
                    matched_ids.add(student['id'])

    return render_template(
        'dashboard.html',
        students=students,
        total=len(students),
        skill_count=len(skills),
        matched_ids=matched_ids
    )


@app.route('/send-request', methods=['POST'])
def send_request():

    sender_id = request.form['sender_id']
    receiver_id = request.form['receiver_id']

    if sender_id == receiver_id:
        return "You cannot send a request to yourself."

    conn = sqlite3.connect("skillswap.db")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id FROM exchange_requests
        WHERE sender_id = ? AND receiver_id = ?
        AND status = 'Pending'
    """, (sender_id, receiver_id))

    existing = cursor.fetchone()

    if existing:
        conn.close()
        return "You have already sent a pending request."

    cursor.execute("""
        INSERT INTO exchange_requests
        (sender_id, receiver_id)
        VALUES (?, ?)
    """, (sender_id, receiver_id))

    conn.commit()
    conn.close()

    return redirect('/requests')


@app.route('/requests')
def view_requests():

    conn = sqlite3.connect("skillswap.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            exchange_requests.id,
            exchange_requests.status,
            sender.name AS sender_name,
            sender.teach AS sender_skill,
            receiver.name AS receiver_name,
            receiver.teach AS receiver_skill
        FROM exchange_requests
        JOIN students AS sender
        ON exchange_requests.sender_id = sender.id
        JOIN students AS receiver
        ON exchange_requests.receiver_id = receiver.id
        ORDER BY exchange_requests.id DESC
    """)

    requests_list = cursor.fetchall()
    conn.close()

    return render_template(
        'requests.html',
        requests=requests_list
    )


@app.route('/update-request/<int:request_id>',
           methods=['POST'])
def update_request(request_id):

    status = request.form['status']

    if status not in ['Accepted', 'Rejected']:
        return "Invalid request status."

    conn = sqlite3.connect("skillswap.db")
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE exchange_requests
        SET status = ?
        WHERE id = ?
    """, (status, request_id))

    conn.commit()
    conn.close()

    return redirect('/requests')

if __name__ == '__main__':
    app.run(debug=False, host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))