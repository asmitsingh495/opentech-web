import os
import urllib.parse
from datetime import date, datetime
from functools import wraps
import psycopg2
import psycopg2.extras
from flask import Flask, render_template_string, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "opentech-secret-key-2026")

MASTER_ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@opentech.in").strip().lower()
MASTER_ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "Admin@123")


def get_db():
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise Exception("DATABASE_URL environment variable is not set!")
    return psycopg2.connect(database_url, cursor_factory=psycopg2.extras.DictCursor)


def init_db():
    try:
        conn = get_db()
        c = conn.cursor()

        # Settings table
        c.execute("""CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT DEFAULT ''
        )""")

        # Users table for portal login (Admin, Teacher, Student)
        c.execute("""CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'teacher', 'student')),
            linked_id INTEGER DEFAULT NULL,
            created_at TEXT
        )""")

        # Courses table
        c.execute("""CREATE TABLE IF NOT EXISTS courses (
            id SERIAL PRIMARY KEY,
            name TEXT UNIQUE NOT NULL,
            duration TEXT DEFAULT '',
            fee REAL DEFAULT 0
        )""")

        # Students table
        c.execute("""CREATE TABLE IF NOT EXISTS students (
            id SERIAL PRIMARY KEY,
            admission_no TEXT UNIQUE,
            name TEXT NOT NULL,
            father TEXT DEFAULT '',
            mother TEXT DEFAULT '',
            mobile TEXT DEFAULT '',
            dob TEXT DEFAULT '',
            address TEXT DEFAULT '',
            course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
            course_name TEXT DEFAULT '',
            duration TEXT DEFAULT '',
            course_fee REAL DEFAULT 0,
            admission_fee REAL DEFAULT 0,
            admission_date TEXT DEFAULT '',
            batch TEXT DEFAULT ''
        )""")

        # Payments table
        c.execute("""CREATE TABLE IF NOT EXISTS payments (
            id SERIAL PRIMARY KEY,
            student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            amount REAL NOT NULL,
            paid_date TEXT NOT NULL,
            mode TEXT DEFAULT 'Cash',
            note TEXT DEFAULT ''
        )""")

        # Teachers table
        c.execute("""CREATE TABLE IF NOT EXISTS teachers (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            mobile TEXT DEFAULT '',
            subject TEXT DEFAULT '',
            salary REAL DEFAULT 0
        )""")

        # Teacher payments table
        c.execute("""CREATE TABLE IF NOT EXISTS teacher_payments (
            id SERIAL PRIMARY KEY,
            teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
            amount REAL NOT NULL,
            paid_date TEXT NOT NULL,
            note TEXT DEFAULT ''
        )""")

        # Expenses table
        c.execute("""CREATE TABLE IF NOT EXISTS expenses (
            id SERIAL PRIMARY KEY,
            title TEXT NOT NULL,
            category TEXT DEFAULT '',
            amount REAL NOT NULL,
            paid_date TEXT NOT NULL,
            note TEXT DEFAULT ''
        )""")

        # Attendance table
        c.execute("""CREATE TABLE IF NOT EXISTS attendance (
            id SERIAL PRIMARY KEY,
            person_type TEXT NOT NULL,
            person_id INTEGER NOT NULL,
            attendance_date TEXT NOT NULL,
            status TEXT NOT NULL,
            batch TEXT DEFAULT '',
            UNIQUE(person_type, person_id, attendance_date)
        )""")

        defaults = {
            "center_name": "OpenTech Academy",
            "tagline": "Computer Education & Digital Skills",
            "address": "",
            "phone1": "",
            "phone2": "",
            "email": "",
            "website": "",
            "logo": "",
            "footer": "Thank you for choosing our institute!",
            "signatory": "Director"
        }
        for k, v in defaults.items():
            c.execute("INSERT INTO settings (key, value) VALUES (%s, %s) ON CONFLICT (key) DO NOTHING", (k, v))

        # Sync Master Admin
        c.execute("SELECT * FROM users WHERE email = %s", (MASTER_ADMIN_EMAIL,))
        if not c.fetchone():
            c.execute(
                "INSERT INTO users (name, email, password_hash, role, created_at) VALUES (%s, %s, %s, %s, %s)",
                ("Master Admin", MASTER_ADMIN_EMAIL, generate_password_hash(MASTER_ADMIN_PASSWORD), "admin", datetime.now().strftime("%Y-%m-%d %H:%M"))
            )
        else:
            c.execute(
                "UPDATE users SET password_hash = %s, role = 'admin' WHERE email = %s",
                (generate_password_hash(MASTER_ADMIN_PASSWORD), MASTER_ADMIN_EMAIL)
            )

        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Database Init Error: {e}")


def get_settings():
    res = {}
    try:
        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT key, value FROM settings")
        for r in c.fetchall():
            res[r["key"]] = r["value"]
        conn.close()
    except Exception:
        pass
    return res


def rupees(val):
    return f"₹{float(val or 0):,.2f}"


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get("role") != "admin":
            flash("Access Denied: Only Admin can access this page.", "danger")
            return redirect(url_for("dashboard"))
        return f(*args, **kwargs)
    return decorated


LAYOUT = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ title }} - {{ s.get('center_name', 'OpenTech Academy') }}</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body { background-color: #17212b; color: #f4f6f7; font-family: 'Segoe UI', sans-serif; margin: 0; }
        .sidebar { width: 250px; min-height: 100vh; background-color: #102e50; position: fixed; top: 0; left: 0; overflow-y: auto; padding-bottom: 20px; }
        .sidebar a { display: block; color: #e2e8f0; text-decoration: none; padding: 11px 18px; font-size: 14px; font-weight: 600; border-radius: 6px; margin: 3px 10px; }
        .sidebar a:hover, .sidebar a.active { background-color: #1b456b; color: #ffffff; }
        .main-content { margin-left: 250px; padding: 24px; }
        .card { background-color: #223140; border: 1px solid #34495e; color: #f4f6f7; border-radius: 10px; }
        .table { color: #f4f6f7; }
        .table-dark { --bs-table-bg: #223140; --bs-table-border-color: #34495e; }
        .form-control, .form-select { background-color: #2c3e50; border: 1px solid #475569; color: #f4f6f7; }
        .form-control:focus, .form-select:focus { background-color: #2c3e50; color: #fff; border-color: #38bdf8; box-shadow: none; }
        .btn-accent { background-color: #1769aa; color: white; font-weight: 600; border: none; }
        .btn-accent:hover { background-color: #1b456b; color: white; }
        @media (max-width: 768px) {
            .sidebar { position: relative; width: 100%; min-height: auto; }
            .main-content { margin-left: 0; }
        }
    </style>
</head>
<body>
    <div class="sidebar">
        <div class="text-center p-3 border-bottom border-secondary mb-2">
            {% if s.get('logo') %}
                <img src="{{ s.get('logo') }}" alt="Logo" style="max-height: 60px; border-radius: 8px;" class="mb-2"><br>
            {% endif %}
            <h5 class="fw-bold text-white mb-0">{{ s.get('center_name', 'OpenTech Academy') }}</h5>
            <small class="text-info">{{ session.get('user_name') }} ({{ session.get('role')|upper }})</small>
        </div>

        {% if session.get('role') == 'admin' %}
            <a href="{{ url_for('dashboard') }}" class="{{ 'active' if active=='dashboard' else '' }}">📊 Dashboard</a>
            <a href="{{ url_for('students') }}" class="{{ 'active' if active=='students' else '' }}">🎓 Students / Admission</a>
            <a href="{{ url_for('courses') }}" class="{{ 'active' if active=='courses' else '' }}">📚 Courses & Fees</a>
            <a href="{{ url_for('payments') }}" class="{{ 'active' if active=='payments' else '' }}">💳 Fee Payments</a>
            <a href="{{ url_for('teachers') }}" class="{{ 'active' if active=='teachers' else '' }}">👩‍🏫 Teachers</a>
            <a href="{{ url_for('teacher_payments') }}" class="{{ 'active' if active=='teacher_payments' else '' }}">💰 Teacher Payments</a>
            <a href="{{ url_for('expenses') }}" class="{{ 'active' if active=='expenses' else '' }}">🧾 Expenses</a>
            <a href="{{ url_for('attendance') }}" class="{{ 'active' if active=='attendance' else '' }}">📋 Attendance</a>
            <a href="{{ url_for('reminders') }}" class="{{ 'active' if active=='reminders' else '' }}">✉️ WhatsApp Reminders</a>
            <a href="{{ url_for('reports') }}" class="{{ 'active' if active=='reports' else '' }}">📄 Monthly Reports</a>
            <a href="{{ url_for('users_manage') }}" class="{{ 'active' if active=='users' else '' }}">🔐 Portal Access / Users</a>
            <a href="{{ url_for('settings_page') }}" class="{{ 'active' if active=='settings' else '' }}">⚙️ Institute Settings</a>
        {% else %}
            <a href="{{ url_for('dashboard') }}" class="active">📊 My Dashboard</a>
        {% endif %}
        <hr class="border-secondary mx-3">
        <a href="{{ url_for('logout') }}" class="text-danger">🚪 Logout</a>
    </div>

    <div class="main-content">
        {% with messages = get_flashed_messages(with_categories=true) %}
            {% if messages %}
                {% for category, message in messages %}
                    <div class="alert alert-{{ category }} alert-dismissible fade show">
                        {{ message }}
                        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
                    </div>
                {% endfor %}
            {% endif %}
        {% endwith %}

        {{ content | safe }}
    </div>
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>
"""


@app.route("/", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    s = get_settings()
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        try:
            conn = get_db()
            c = conn.cursor()
            c.execute("SELECT * FROM users WHERE email = %s", (email,))
            user = c.fetchone()
            conn.close()
            if user and check_password_hash(user["password_hash"], password):
                session["user_id"] = user["id"]
                session["user_name"] = user["name"]
                session["role"] = user["role"]
                session["linked_id"] = user["linked_id"]
                return redirect(url_for("dashboard"))
            flash("Invalid Email or Password!", "danger")
        except Exception as e:
            flash(f"Database Connection Error: {e}", "danger")

    return render_template_string("""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Login - {{ s.get('center_name', 'OpenTech Academy') }}</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
        <style>
            body { background-color: #edf2f8; font-family: 'Segoe UI', sans-serif; }
            .login-box { max-width: 900px; margin: 60px auto; border-radius: 14px; overflow: hidden; box-shadow: 0 10px 30px rgba(0,0,0,0.1); }
            .left-pane { background-color: #12345a; color: white; padding: 50px 40px; }
            .right-pane { background-color: white; padding: 50px 40px; }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="row login-box">
                <div class="col-md-6 left-pane d-flex flex-column justify-content-center">
                    <span class="text-info fw-bold small">OPENTECH</span>
                    <h1 class="fw-bold display-5">{{ s.get('center_name', 'Academy') }}</h1>
                    <p class="text-light">{{ s.get('tagline', 'Learn • Build • Grow') }}</p>
                    <hr style="width: 60px; border: 2px solid #8ee3cf;">
                    <h4 class="mt-3">Your institute.<br>One simple dashboard.</h4>
                    <p class="small text-light mt-2">Students • Fees • Teachers • Reports</p>
                </div>
                <div class="col-md-6 right-pane">
                    <h3 class="fw-bold text-dark">Welcome back 👋</h3>
                    <p class="text-muted small mb-4">Authorized Access Only — Sign in to open workspace</p>
                    {% with messages = get_flashed_messages(with_categories=true) %}
                        {% if messages %}
                            {% for cat, msg in messages %}
                                <div class="alert alert-{{ cat }} py-2 small">{{ msg }}</div>
                            {% endfor %}
                        {% endif %}
                    {% endwith %}
                    <form method="POST">
                        <div class="mb-3">
                            <label class="form-label small fw-bold text-secondary">EMAIL ADDRESS</label>
                            <input type="email" name="email" class="form-control form-control-lg" required>
                        </div>
                        <div class="mb-4">
                            <label class="form-label small fw-bold text-secondary">PASSWORD</label>
                            <input type="password" name="password" class="form-control form-control-lg" required>
                        </div>
                        <button type="submit" class="btn btn-primary w-100 py-2 fw-bold" style="background:#1769aa;">SIGN IN →</button>
                    </form>
                </div>
            </div>
        </div>
    </body>
    </html>
    """, s=s)
@app.route("/dashboard")
@login_required
def dashboard():
    s = get_settings()
    try:
        conn = get_db()
        c = conn.cursor()

        if session["role"] != "admin":
            c.execute("SELECT * FROM users WHERE id = %s", (session["user_id"],))
            u = c.fetchone()
            student_data = None
            payments = []
            if u and u["role"] == "student" and u.get("linked_id"):
                c.execute("SELECT * FROM students WHERE id = %s", (u["linked_id"],))
                student_data = c.fetchone()
                c.execute("SELECT * FROM payments WHERE student_id = %s ORDER BY id DESC", (u["linked_id"],))
                payments = c.fetchall()
            conn.close()

            pay_rows = "".join([
                f"<tr><td>OTA-R-{p['id']:06d}</td><td>{p['paid_date']}</td><td class='text-success fw-bold'>{rupees(p['amount'])}</td><td>{p['mode']}</td><td><a href='/receipt/{p['id']}' target='_blank' class='btn btn-sm btn-info'>Print Receipt</a></td></tr>"
                for p in payments
            ])
            info_html = ""
            if student_data:
                total_fee = float(student_data["course_fee"] or 0) + float(student_data["admission_fee"] or 0)
                paid = sum(float(p["amount"] or 0) for p in payments)
                due = max(0, total_fee - paid)
                info_html = f\"\"\"
                <div class="row g-3 mb-4">
                    <div class="col-md-4"><div class="card p-3"><small class="text-secondary">Course</small><h5>{student_data['course_name']}</h5></div></div>
                    <div class="col-md-4"><div class="card p-3"><small class="text-secondary">Total Payable</small><h5>{rupees(total_fee)}</h5></div></div>
                    <div class="col-md-4"><div class="card p-3"><small class="text-danger">Balance Due</small><h5 class="text-danger">{rupees(due)}</h5></div></div>
                </div>
                <div class="card p-3">
                    <h5>My Fee Receipts</h5>
                    <table class="table table-dark mt-2">
                        <thead><tr><th>Receipt No</th><th>Date</th><th>Amount</th><th>Mode</th><th>Action</th></tr></thead>
                        <tbody>{pay_rows or '<tr><td colspan="5">No payments found.</td></tr>'}</tbody>
                    </table>
                </div>
                \"\"\"
            content = f\"\"\"
            <h2 class="fw-bold mb-1">Welcome, {session.get('user_name')}</h2>
            <p class="text-secondary mb-4">Portal Role: {session.get('role','').capitalize()}</p>
            {info_html}
            \"\"\"
            return render_template_string(LAYOUT, title="Dashboard", active="dashboard", s=s, content=content)

        # Admin Dashboard
        month = date.today().strftime("%Y-%m")
        c.execute("SELECT COUNT(*) FROM students")
        total_students = c.fetchone()[0]

        c.execute("SELECT COALESCE(SUM(amount), 0) FROM payments WHERE substr(paid_date, 1, 7) = %s", (month,))
        month_fees = c.fetchone()[0]

        c.execute("SELECT COALESCE(SUM(amount), 0) FROM teacher_payments WHERE substr(paid_date, 1, 7) = %s", (month,))
        month_teacher = c.fetchone()[0]

        c.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE substr(paid_date, 1, 7) = %s", (month,))
        month_expense = c.fetchone()[0]

        c.execute(\"\"\"
            SELECT COALESCE(SUM(s.course_fee + s.admission_fee - COALESCE(p.paid, 0)), 0)
            FROM students s
            LEFT JOIN (SELECT student_id, SUM(amount) paid FROM payments GROUP BY student_id) p
            ON p.student_id = s.id
        \"\"\")
        pending_fees = max(0, c.fetchone()[0])
        conn.close()

        net_cash = float(month_fees) - float(month_teacher) - float(month_expense)

        content = f\"\"\"
        <h2 class="fw-bold mb-1">Dashboard</h2>
        <p class="text-secondary mb-4">Center ka current overview ({month})</p>
        <div class="row g-3">
            <div class="col-md-4"><div class="card p-4"><span class="text-secondary">Total Students</span><h3 class="text-info fw-bold mt-2">{total_students}</h3></div></div>
            <div class="col-md-4"><div class="card p-4"><span class="text-secondary">This Month Fee Collection</span><h3 class="text-success fw-bold mt-2">{rupees(month_fees)}</h3></div></div>
            <div class="col-md-4"><div class="card p-4"><span class="text-secondary">Pending Fees</span><h3 class="text-danger fw-bold mt-2">{rupees(pending_fees)}</h3></div></div>
            <div class="col-md-4"><div class="card p-4"><span class="text-secondary">Teacher Payments (This Month)</span><h3 class="text-warning fw-bold mt-2">{rupees(month_teacher)}</h3></div></div>
            <div class="col-md-4"><div class="card p-4"><span class="text-secondary">Other Expenses (This Month)</span><h3 class="text-warning fw-bold mt-2">{rupees(month_expense)}</h3></div></div>
            <div class="col-md-4"><div class="card p-4"><span class="text-secondary">Net Cash This Month</span><h3 class="text-info fw-bold mt-2">{rupees(net_cash)}</h3></div></div>
        </div>
        \"\"\"
        return render_template_string(LAYOUT, title="Dashboard", active="dashboard", s=s, content=content)
    except Exception as e:
        return f"<div style='color:white; padding:20px;'><h3>Dashboard Error:</h3><pre>{e}</pre></div>"

    # Admin Dashboard
    month = date.today().strftime("%Y-%m")
    c.execute("SELECT COUNT(*) FROM students")
    total_students = c.fetchone()[0]

    c.execute("SELECT COALESCE(SUM(amount), 0) FROM payments WHERE substr(paid_date, 1, 7) = %s", (month,))
    month_fees = c.fetchone()[0]

    c.execute("SELECT COALESCE(SUM(amount), 0) FROM teacher_payments WHERE substr(paid_date, 1, 7) = %s", (month,))
    month_teacher = c.fetchone()[0]

    c.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE substr(paid_date, 1, 7) = %s", (month,))
    month_expense = c.fetchone()[0]

    c.execute("""
        SELECT COALESCE(SUM(s.course_fee + s.admission_fee - COALESCE(p.paid, 0)), 0)
        FROM students s
        LEFT JOIN (SELECT student_id, SUM(amount) paid FROM payments GROUP BY student_id) p
        ON p.student_id = s.id
    """)
    pending_fees = max(0, c.fetchone()[0])
    conn.close()

    net_cash = float(month_fees) - float(month_teacher) - float(month_expense)

    content = f"""
    <h2 class="fw-bold mb-1">Dashboard</h2>
    <p class="text-secondary mb-4">Center ka current overview ({month})</p>
    <div class="row g-3">
        <div class="col-md-4"><div class="card p-4"><span class="text-secondary">Total Students</span><h3 class="text-info fw-bold mt-2">{total_students}</h3></div></div>
        <div class="col-md-4"><div class="card p-4"><span class="text-secondary">This Month Fee Collection</span><h3 class="text-success fw-bold mt-2">{rupees(month_fees)}</h3></div></div>
        <div class="col-md-4"><div class="card p-4"><span class="text-secondary">Pending Fees</span><h3 class="text-danger fw-bold mt-2">{rupees(pending_fees)}</h3></div></div>
        <div class="col-md-4"><div class="card p-4"><span class="text-secondary">Teacher Payments (This Month)</span><h3 class="text-warning fw-bold mt-2">{rupees(month_teacher)}</h3></div></div>
        <div class="col-md-4"><div class="card p-4"><span class="text-secondary">Other Expenses (This Month)</span><h3 class="text-warning fw-bold mt-2">{rupees(month_expense)}</h3></div></div>
        <div class="col-md-4"><div class="card p-4"><span class="text-secondary">Net Cash This Month</span><h3 class="text-info fw-bold mt-2">{rupees(net_cash)}</h3></div></div>
    </div>
    """
    return render_template_string(LAYOUT, title="Dashboard", active="dashboard", s=s, content=content)


@app.route("/courses", methods=["GET", "POST"])
@login_required
@admin_required
def courses():
    s = get_settings()
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            name = request.form.get("name", "").strip()
            duration = request.form.get("duration", "").strip()
            fee = float(request.form.get("fee") or 0)
            try:
                c.execute("INSERT INTO courses (name, duration, fee) VALUES (%s, %s, %s)", (name, duration, fee))
                conn.commit()
                flash("Course added successfully!", "success")
            except Exception as e:
                conn.rollback()
                flash(f"Error: {e}", "danger")
        elif action == "delete":
            cid = request.form.get("id")
            c.execute("DELETE FROM courses WHERE id = %s", (cid,))
            conn.commit()
            flash("Course deleted!", "warning")

    c.execute("SELECT * FROM courses ORDER BY name")
    rows = c.fetchall()
    conn.close()

    tr = "".join([
        f"<tr><td>{r['id']}</td><td>{r['name']}</td><td>{r['duration']}</td><td>{rupees(r['fee'])}</td><td><form method='POST' style='display:inline;'><input type='hidden' name='action' value='delete'><input type='hidden' name='id' value='{r['id']}'><button class='btn btn-sm btn-danger'>Delete</button></form></td></tr>"
        for r in rows
    ])
    content = f"""
    <h2 class="fw-bold mb-3">Courses & Fees</h2>
    <div class="card p-4 mb-4">
        <form method="POST" class="row g-3">
            <input type="hidden" name="action" value="add">
            <div class="col-md-4"><label class="form-label">Course Name</label><input type="text" name="name" class="form-control" required></div>
            <div class="col-md-3"><label class="form-label">Duration</label><input type="text" name="duration" placeholder="e.g. 6 Months" class="form-control"></div>
            <div class="col-md-3"><label class="form-label">Course Fee (₹)</label><input type="number" step="0.01" name="fee" class="form-control" required></div>
            <div class="col-md-2 d-flex align-items-end"><button class="btn btn-accent w-100">Add Course</button></div>
        </form>
    </div>
    <div class="card p-3">
        <table class="table table-dark table-hover">
            <thead><tr><th>ID</th><th>Course</th><th>Duration</th><th>Fee</th><th>Action</th></tr></thead>
            <tbody>{tr or '<tr><td colspan="5" class="text-center text-secondary">No courses yet.</td></tr>'}</tbody>
        </table>
    </div>
    """
    return render_template_string(LAYOUT, title="Courses", active="courses", s=s, content=content)


@app.route("/students", methods=["GET", "POST"])
@login_required
@admin_required
def students():
    s = get_settings()
    conn = get_db()
    c = conn.cursor()

    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            course_id = request.form.get("course_id")
            c.execute("SELECT * FROM courses WHERE id = %s", (course_id,))
            course = c.fetchone()
            if not course:
                flash("Please select a valid course!", "danger")
            else:
                adm_no = "OTA-" + datetime.now().strftime("%y%m%d%H%M%S")
                c.execute("""
                    INSERT INTO students (
                        admission_no, name, father, mother, mobile, dob, address,
                        course_id, course_name, duration, course_fee, admission_fee, admission_date, batch
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (
                    adm_no, request.form.get("name").strip(), request.form.get("father", ""),
                    request.form.get("mother", ""), request.form.get("mobile", ""),
                    request.form.get("dob", ""), request.form.get("address", ""),
                    course["id"], course["name"], course["duration"], course["fee"],
                    float(request.form.get("admission_fee") or 0),
                    request.form.get("admission_date") or date.today().isoformat(),
                    request.form.get("batch", "")
                ))
                conn.commit()
                flash(f"Admission saved! Admission No: {adm_no}", "success")
        elif action == "delete":
            c.execute("DELETE FROM students WHERE id = %s", (request.form.get("id"),))
            conn.commit()
            flash("Student deleted!", "warning")

    c.execute("SELECT * FROM courses ORDER BY name")
    course_list = c.fetchall()
    course_opts = "".join([f"<option value='{cr['id']}'>{cr['name']} ({rupees(cr['fee'])})</option>" for cr in course_list])

    q = request.args.get("q", "").strip()
    c.execute("""
        SELECT st.*, COALESCE((SELECT SUM(amount) FROM payments p WHERE p.student_id = st.id), 0) as paid
        FROM students st
        WHERE st.name ILIKE %s OR st.mobile ILIKE %s OR st.admission_no ILIKE %s
        ORDER BY st.id DESC
    """, (f"%{q}%", f"%{q}%", f"%{q}%"))
    student_rows = c.fetchall()
    conn.close()

    tr = ""
    for st in student_rows:
        total = float(st["course_fee"] or 0) + float(st["admission_fee"] or 0)
        due = max(0, total - float(st["paid"] or 0))
        tr += f"""
        <tr>
            <td><span class="badge bg-info text-dark">{st['admission_no']}</span></td>
            <td><strong>{st['name']}</strong><br><small class="text-secondary">F: {st['father']}</small></td>
            <td>{st['mobile']}</td>
            <td>{st['course_name']} ({st['batch']})</td>
            <td>{rupees(total)}</td>
            <td class="text-success">{rupees(st['paid'])}</td>
            <td class="text-danger fw-bold">{rupees(due)}</td>
            <td>
                <a href="/student/{st['id']}" class="btn btn-sm btn-outline-info">Profile</a>
                <form method="POST" style="display:inline;" onsubmit="return confirm('Delete student?')">
                    <input type="hidden" name="action" value="delete">
                    <input type="hidden" name="id" value="{st['id']}">
                    <button class="btn btn-sm btn-outline-danger">Del</button>
                </form>
            </td>
        </tr>
        """

    content = f"""
    <h2 class="fw-bold mb-3">Students / Admission</h2>
    <div class="card p-4 mb-4">
        <form method="POST" class="row g-3">
            <input type="hidden" name="action" value="add">
            <div class="col-md-3"><label class="form-label">Student Name *</label><input type="text" name="name" class="form-control" required></div>
            <div class="col-md-3"><label class="form-label">Father Name</label><input type="text" name="father" class="form-control"></div>
            <div class="col-md-3"><label class="form-label">Mother Name</label><input type="text" name="mother" class="form-control"></div>
            <div class="col-md-3"><label class="form-label">Mobile</label><input type="text" name="mobile" class="form-control"></div>
            <div class="col-md-3"><label class="form-label">DOB</label><input type="date" name="dob" class="form-control"></div>
            <div class="col-md-3"><label class="form-label">Course *</label><select name="course_id" class="form-select" required><option value="">-- Select Course --</option>{course_opts}</select></div>
            <div class="col-md-3"><label class="form-label">Admission Fee (₹)</label><input type="number" step="0.01" name="admission_fee" value="0" class="form-control"></div>
            <div class="col-md-3"><label class="form-label">Admission Date</label><input type="date" name="admission_date" value="{date.today().isoformat()}" class="form-control"></div>
            <div class="col-md-3"><label class="form-label">Batch</label><input type="text" name="batch" placeholder="Morning / 10 AM" class="form-control"></div>
            <div class="col-md-6"><label class="form-label">Address</label><input type="text" name="address" class="form-control"></div>
            <div class="col-md-3 d-flex align-items-end"><button class="btn btn-accent w-100">Save Admission</button></div>
        </form>
    </div>

    <div class="card p-3">
        <form method="GET" class="mb-3 d-flex gap-2" style="max-width:400px;">
            <input type="text" name="q" value="{q}" placeholder="Search name, mobile or admission no..." class="form-control">
            <button class="btn btn-outline-info">Search</button>
        </form>
        <div class="table-responsive">
            <table class="table table-dark table-hover align-middle">
                <thead><tr><th>Adm No</th><th>Student</th><th>Mobile</th><th>Course / Batch</th><th>Total Fee</th><th>Paid</th><th>Balance</th><th>Actions</th></tr></thead>
                <tbody>{tr or '<tr><td colspan="8" class="text-center text-secondary">No students found.</td></tr>'}</tbody>
            </table>
        </div>
    </div>
    """
    return render_template_string(LAYOUT, title="Students", active="students", s=s, content=content)


@app.route("/student/<int:sid>")
@login_required
@admin_required
def student_profile(sid):
    s = get_settings()
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM students WHERE id = %s", (sid,))
    st = c.fetchone()
    if not st:
        conn.close()
        return "Student not found", 404
    c.execute("SELECT * FROM payments WHERE student_id = %s ORDER BY id DESC", (sid,))
    pays = c.fetchall()
    conn.close()

    total = float(st["course_fee"] or 0) + float(st["admission_fee"] or 0)
    paid = sum(float(p["amount"] or 0) for p in pays)
    due = max(0, total - paid)

    pay_rows = "".join([
        f"<tr><td>OTA-R-{p['id']:06d}</td><td>{p['paid_date']}</td><td class='text-success fw-bold'>{rupees(p['amount'])}</td><td>{p['mode']}</td><td>{p['note']}</td><td><a href='/receipt/{p['id']}' target='_blank' class='btn btn-sm btn-info'>Print 2-Copy Receipt</a></td></tr>"
        for p in pays
    ])

    content = f"""
    <div class="d-flex justify-content-between align-items-center mb-3">
        <h2 class="fw-bold">Student Profile: {st['name']}</h2>
        <a href="/students" class="btn btn-outline-light btn-sm">← Back to Students</a>
    </div>
    <div class="card p-4 mb-4">
        <div class="row g-3">
            <div class="col-md-4"><strong>Admission No:</strong> {st['admission_no']}</div>
            <div class="col-md-4"><strong>Father Name:</strong> {st['father']}</div>
            <div class="col-md-4"><strong>Mother Name:</strong> {st['mother']}</div>
            <div class="col-md-4"><strong>Mobile:</strong> {st['mobile']}</div>
            <div class="col-md-4"><strong>DOB:</strong> {st['dob']}</div>
            <div class="col-md-4"><strong>Course:</strong> {st['course_name']} ({st['duration']})</div>
            <div class="col-md-4"><strong>Batch:</strong> {st['batch']}</div>
            <div class="col-md-4"><strong>Admission Date:</strong> {st['admission_date']}</div>
            <div class="col-md-4"><strong>Address:</strong> {st['address']}</div>
        </div>
        <hr class="border-secondary">
        <div class="row text-center">
            <div class="col-md-3"><small class="text-secondary">Course Fee</small><h5>{rupees(st['course_fee'])}</h5></div>
            <div class="col-md-3"><small class="text-secondary">Admission Fee</small><h5>{rupees(st['admission_fee'])}</h5></div>
            <div class="col-md-3"><small class="text-success">Total Paid</small><h5 class="text-success">{rupees(paid)}</h5></div>
            <div class="col-md-3"><small class="text-danger">Balance Due</small><h5 class="text-danger">{rupees(due)}</h5></div>
        </div>
    </div>
    <div class="card p-3">
        <h5>Installment / Payment History</h5>
        <table class="table table-dark mt-2">
            <thead><tr><th>Receipt No</th><th>Date</th><th>Amount</th><th>Mode</th><th>Note</th><th>Receipt</th></tr></thead>
            <tbody>{pay_rows or '<tr><td colspan="6" class="text-center text-secondary">No payments recorded.</td></tr>'}</tbody>
        </table>
    </div>
    """
    return render_template_string(LAYOUT, title="Student Profile", active="students", s=s, content=content)


@app.route("/payments", methods=["GET", "POST"])
@login_required
@admin_required
def payments():
    s = get_settings()
    conn = get_db()
    c = conn.cursor()

    if request.method == "POST":
        sid = request.form.get("student_id")
        amount = float(request.form.get("amount") or 0)
        paid_date = request.form.get("paid_date") or date.today().isoformat()
        mode = request.form.get("mode", "Cash")
        note = request.form.get("note", "")

        c.execute("SELECT * FROM students WHERE id = %s", (sid,))
        st = c.fetchone()
        c.execute("SELECT COALESCE(SUM(amount), 0) FROM payments WHERE student_id = %s", (sid,))
        already_paid = float(c.fetchone()[0])
        payable = float(st["course_fee"] or 0) + float(st["admission_fee"] or 0)
        balance = payable - already_paid

        if amount <= 0:
            flash("Positive amount enter karein.", "danger")
        elif amount > balance:
            flash(f"Payment Limit Exceeded! Remaining balance sirf {rupees(max(0, balance))} hai.", "danger")
        else:
            c.execute(
                "INSERT INTO payments (student_id, amount, paid_date, mode, note) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                (sid, amount, paid_date, mode, note)
            )
            pid = c.fetchone()[0]
            conn.commit()
            flash(f"Payment saved! Receipt No: OTA-R-{pid:06d}", "success")

    c.execute("SELECT id, admission_no, name FROM students ORDER BY name")
    st_list = c.fetchall()
    st_opts = "".join([f"<option value='{x['id']}'>{x['admission_no']} | {x['name']}</option>" for x in st_list])

    c.execute("""
        SELECT p.*, st.name, st.admission_no
        FROM payments p JOIN students st ON st.id = p.student_id
        ORDER BY p.id DESC
    """)
    pay_rows = c.fetchall()
    conn.close()

    tr = "".join([
        f"<tr><td><span class='badge bg-secondary'>OTA-R-{p['id']:06d}</span></td><td>{p['admission_no']} | {p['name']}</td><td class='text-success fw-bold'>{rupees(p['amount'])}</td><td>{p['paid_date']}</td><td>{p['mode']}</td><td><a href='/receipt/{p['id']}' target='_blank' class='btn btn-sm btn-outline-info'>Print Two Receipts</a></td></tr>"
        for p in pay_rows
    ])

    content = f"""
    <h2 class="fw-bold mb-3">Fee Payments</h2>
    <div class="card p-4 mb-4">
        <form method="POST" class="row g-3">
            <div class="col-md-4"><label class="form-label">Select Student *</label><select name="student_id" class="form-select" required><option value="">-- Choose Student --</option>{st_opts}</select></div>
            <div class="col-md-2"><label class="form-label">Amount (₹) *</label><input type="number" step="0.01" name="amount" class="form-control" required></div>
            <div class="col-md-2"><label class="form-label">Paid Date</label><input type="date" name="paid_date" value="{date.today().isoformat()}" class="form-control"></div>
            <div class="col-md-2"><label class="form-label">Mode</label><select name="mode" class="form-select"><option>Cash</option><option>UPI</option><option>Bank Transfer</option><option>Card</option></select></div>
            <div class="col-md-2"><label class="form-label">Note</label><input type="text" name="note" class="form-control"></div>
            <div class="col-12"><button class="btn btn-accent">Save Payment</button></div>
        </form>
    </div>
    <div class="card p-3">
        <table class="table table-dark table-hover align-middle">
            <thead><tr><th>Receipt No</th><th>Student</th><th>Amount</th><th>Date</th><th>Mode</th><th>Action</th></tr></thead>
            <tbody>{tr or '<tr><td colspan="6" class="text-center text-secondary">No payments yet.</td></tr>'}</tbody>
        </table>
    </div>
    """
    return render_template_string(LAYOUT, title="Fee Payments", active="payments", s=s, content=content)


@app.route("/receipt/<int:pid>")
@login_required
def receipt(pid):
    s = get_settings()
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT p.*, st.name, st.father, st.mother, st.mobile, st.admission_no,
               st.course_name, st.duration, st.course_fee, st.admission_fee, st.id as student_id
        FROM payments p JOIN students st ON st.id = p.student_id
        WHERE p.id = %s
    """, (pid,))
    p = c.fetchone()
    if not p:
        conn.close()
        return "Receipt not found", 404

    if session["role"] != "admin" and session.get("linked_id") != p["student_id"]:
        conn.close()
        return "Unauthorized", 403

    c.execute("SELECT COALESCE(SUM(amount), 0) FROM payments WHERE student_id = %s", (p["student_id"],))
    paid_till_date = float(c.fetchone()[0])
    c.execute("SELECT MIN(id) FROM payments WHERE student_id = %s", (p["student_id"],))
    first_pid = c.fetchone()[0]
    conn.close()

    is_first = (p["id"] == first_pid)
    total_fee = float(p["course_fee"] or 0) + float(p["admission_fee"] or 0)
    balance = max(0, total_fee - paid_till_date)
    receipt_no = f"OTA-R-{p['id']:06d}"
    logo_html = f'<img src="{s.get("logo")}" style="max-width:65px;max-height:60px;">' if s.get("logo") else ""

    def copy_block(copy_name):
        adm_row = f"<div class='r'><b>Admission Fee</b><span>{rupees(p['admission_fee'])}</span></div>" if is_first else ""
        return f"""
        <section class="receipt">
            <div class="head">
                {logo_html}
                <div>
                    <h2>{s.get('center_name', 'OpenTech Academy')}</h2>
                    <div>{s.get('tagline', '')}</div>
                    <div>{s.get('address', '')}</div>
                    <div>{s.get('phone1', '')} {s.get('phone2', '')}</div>
                </div>
            </div>
            <h3>{'ADMISSION & FEE RECEIPT' if is_first else 'FEE PAYMENT RECEIPT'} — {copy_name}</h3>
            <div class="r"><b>Receipt No.</b><span>{receipt_no}</span></div>
            <div class="r"><b>Payment Date</b><span>{p['paid_date']}</span></div>
            <div class="r"><b>Admission No.</b><span>{p['admission_no']}</span></div>
            <div class="r"><b>Student Name</b><span>{p['name']}</span></div>
            <div class="r"><b>Father Name</b><span>{p['father']}</span></div>
            <div class="r"><b>Course</b><span>{p['course_name']} ({p['duration']})</span></div>
            <div class="r"><b>Payment Mode</b><span>{p['mode']}</span></div>
            <div class="r"><b>Course Fee</b><span>{rupees(p['course_fee'])}</span></div>
            {adm_row}
            <div class="r"><b>Amount Received</b><span class="amt">{rupees(p['amount'])}</span></div>
            <div class="r"><b>Total Paid Till Date</b><span>{rupees(paid_till_date)}</span></div>
            <div class="r"><b>Balance Due</b><span class="amt">{rupees(balance)}</span></div>
            <p class="footer">{s.get('footer', '')}</p>
            <div class="sig">Authorized Signatory: {s.get('signatory', '')}<br><br>Signature: __________________</div>
        </section>
        """

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>{receipt_no}</title>
        <style>
            @page {{ size: A4 landscape; margin: 8mm; }}
            body {{ font-family: Arial, sans-serif; color: #172033; margin: 0; padding: 10px; }}
            .copies {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8mm; }}
            .receipt {{ border: 1.5px solid #1e3a8a; border-radius: 7px; padding: 12px; }}
            .head {{ display: flex; gap: 10px; align-items: center; justify-content: center; text-align: center; border-bottom: 2px solid #1e3a8a; padding-bottom: 8px; }}
            h2 {{ margin: 2px; font-size: 18px; color: #1e3a8a; }}
            h3 {{ text-align: center; margin: 8px 0; border-bottom: 1px solid #cbd5e1; padding-bottom: 6px; font-size: 13px; color: #1e3a8a; }}
            .r {{ display: flex; justify-content: space-between; border-bottom: 1px solid #e2e8f0; padding: 5px 2px; font-size: 11px; }}
            .amt {{ font-weight: bold; }}
            .footer {{ text-align: center; font-size: 10px; margin: 10px 0; }}
            .sig {{ font-size: 10px; margin-top: 14px; }}
            @media print {{ .no-print {{ display: none; }} }}
        </style>
    </head>
    <body>
        <div class="no-print" style="margin-bottom:10px; text-align:right;">
            <button onclick="window.print()" style="padding:8px 16px; background:#1769aa; color:white; border:none; border-radius:5px; cursor:pointer;">🖨️ Print A4 Two-Copy Receipt</button>
        </div>
        <main class="copies">
            {copy_block("STUDENT COPY")}
            {copy_block("INSTITUTE COPY")}
        </main>
    </body>
    </html>
    """


@app.route("/teachers", methods=["GET", "POST"])
@login_required
@admin_required
def teachers():
    s = get_settings()
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            c.execute(
                "INSERT INTO teachers (name, mobile, subject, salary) VALUES (%s,%s,%s,%s)",
                (request.form.get("name").strip(), request.form.get("mobile", ""), request.form.get("subject", ""), float(request.form.get("salary") or 0))
            )
            conn.commit()
            flash("Teacher added!", "success")
        elif action == "delete":
            c.execute("DELETE FROM teachers WHERE id = %s", (request.form.get("id"),))
            conn.commit()
            flash("Teacher deleted!", "warning")

    c.execute("SELECT * FROM teachers ORDER BY name")
    rows = c.fetchall()
    conn.close()

    tr = "".join([
        f"<tr><td>{r['id']}</td><td>{r['name']}</td><td>{r['mobile']}</td><td>{r['subject']}</td><td>{rupees(r['salary'])}</td><td><form method='POST'><input type='hidden' name='action' value='delete'><input type='hidden' name='id' value='{r['id']}'><button class='btn btn-sm btn-danger'>Delete</button></form></td></tr>"
        for r in rows
    ])
    content = f"""
    <h2 class="fw-bold mb-3">Teachers</h2>
    <div class="card p-4 mb-4">
        <form method="POST" class="row g-3">
            <input type="hidden" name="action" value="add">
            <div class="col-md-3"><label class="form-label">Teacher Name *</label><input type="text" name="name" class="form-control" required></div>
            <div class="col-md-3"><label class="form-label">Mobile</label><input type="text" name="mobile" class="form-control"></div>
            <div class="col-md-3"><label class="form-label">Subject</label><input type="text" name="subject" class="form-control"></div>
            <div class="col-md-3"><label class="form-label">Monthly Salary (₹)</label><input type="number" step="0.01" name="salary" value="0" class="form-control"></div>
            <div class="col-12"><button class="btn btn-accent">Add Teacher</button></div>
        </form>
    </div>
    <div class="card p-3">
        <table class="table table-dark table-hover">
            <thead><tr><th>ID</th><th>Name</th><th>Mobile</th><th>Subject</th><th>Monthly Salary</th><th>Action</th></tr></thead>
            <tbody>{tr or '<tr><td colspan="6" class="text-center text-secondary">No teachers added yet.</td></tr>'}</tbody>
        </table>
    </div>
    """
    return render_template_string(LAYOUT, title="Teachers", active="teachers", s=s, content=content)


@app.route("/teacher_payments", methods=["GET", "POST"])
@login_required
@admin_required
def teacher_payments():
    s = get_settings()
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            c.execute(
                "INSERT INTO teacher_payments (teacher_id, amount, paid_date, note) VALUES (%s,%s,%s,%s)",
                (request.form.get("teacher_id"), float(request.form.get("amount") or 0), request.form.get("paid_date") or date.today().isoformat(), request.form.get("note", ""))
            )
            conn.commit()
            flash("Teacher salary payment saved!", "success")
        elif action == "delete":
            c.execute("DELETE FROM teacher_payments WHERE id = %s", (request.form.get("id"),))
            conn.commit()
            flash("Record deleted!", "warning")

    c.execute("SELECT id, name FROM teachers ORDER BY name")
    t_list = c.fetchall()
    t_opts = "".join([f"<option value='{t['id']}'>{t['name']}</option>" for t in t_list])

    c.execute("SELECT tp.*, t.name as teacher FROM teacher_payments tp JOIN teachers t ON t.id = tp.teacher_id ORDER BY tp.id DESC")
    rows = c.fetchall()
    conn.close()

    tr = "".join([
        f"<tr><td>{r['id']}</td><td>{r['teacher']}</td><td class='text-warning fw-bold'>{rupees(r['amount'])}</td><td>{r['paid_date']}</td><td>{r['note']}</td><td><form method='POST'><input type='hidden' name='action' value='delete'><input type='hidden' name='id' value='{r['id']}'><button class='btn btn-sm btn-danger'>Del</button></form></td></tr>"
        for r in rows
    ])
    content = f"""
    <h2 class="fw-bold mb-3">Teacher Payments</h2>
    <div class="card p-4 mb-4">
        <form method="POST" class="row g-3">
            <input type="hidden" name="action" value="add">
            <div class="col-md-3"><label class="form-label">Teacher *</label><select name="teacher_id" class="form-select" required><option value="">-- Select Teacher --</option>{t_opts}</select></div>
            <div class="col-md-3"><label class="form-label">Amount (₹) *</label><input type="number" step="0.01" name="amount" class="form-control" required></div>
            <div class="col-md-3"><label class="form-label">Paid Date</label><input type="date" name="paid_date" value="{date.today().isoformat()}" class="form-control"></div>
            <div class="col-md-3"><label class="form-label">Note</label><input type="text" name="note" class="form-control"></div>
            <div class="col-12"><button class="btn btn-accent">Save Teacher Payment</button></div>
        </form>
    </div>
    <div class="card p-3">
        <table class="table table-dark table-hover">
            <thead><tr><th>ID</th><th>Teacher</th><th>Amount</th><th>Date</th><th>Note</th><th>Action</th></tr></thead>
            <tbody>{tr or '<tr><td colspan="6" class="text-center text-secondary">No salary payments recorded.</td></tr>'}</tbody>
        </table>
    </div>
    """
    return render_template_string(LAYOUT, title="Teacher Payments", active="teacher_payments", s=s, content=content)


@app.route("/expenses", methods=["GET", "POST"])
@login_required
@admin_required
def expenses():
    s = get_settings()
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            c.execute(
                "INSERT INTO expenses (title, category, amount, paid_date, note) VALUES (%s,%s,%s,%s,%s)",
                (request.form.get("title").strip(), request.form.get("category", ""), float(request.form.get("amount") or 0), request.form.get("paid_date") or date.today().isoformat(), request.form.get("note", ""))
            )
            conn.commit()
            flash("Expense added!", "success")
        elif action == "delete":
            c.execute("DELETE FROM expenses WHERE id = %s", (request.form.get("id"),))
            conn.commit()
            flash("Expense deleted!", "warning")

    c.execute("SELECT * FROM expenses ORDER BY id DESC")
    rows = c.fetchall()
    conn.close()

    tr = "".join([
        f"<tr><td>{r['id']}</td><td>{r['title']}</td><td>{r['category']}</td><td class='text-danger fw-bold'>{rupees(r['amount'])}</td><td>{r['paid_date']}</td><td>{r['note']}</td><td><form method='POST'><input type='hidden' name='action' value='delete'><input type='hidden' name='id' value='{r['id']}'><button class='btn btn-sm btn-danger'>Del</button></form></td></tr>"
        for r in rows
    ])
    content = f"""
    <h2 class="fw-bold mb-3">Expenses</h2>
    <div class="card p-4 mb-4">
        <form method="POST" class="row g-3">
            <input type="hidden" name="action" value="add">
            <div class="col-md-3"><label class="form-label">Expense Title *</label><input type="text" name="title" class="form-control" required></div>
            <div class="col-md-2"><label class="form-label">Category</label><input type="text" name="category" placeholder="Rent / Bill" class="form-control"></div>
            <div class="col-md-2"><label class="form-label">Amount (₹) *</label><input type="number" step="0.01" name="amount" class="form-control" required></div>
            <div class="col-md-2"><label class="form-label">Date</label><input type="date" name="paid_date" value="{date.today().isoformat()}" class="form-control"></div>
            <div class="col-md-3"><label class="form-label">Note</label><input type="text" name="note" class="form-control"></div>
            <div class="col-12"><button class="btn btn-accent">Add Expense</button></div>
        </form>
    </div>
    <div class="card p-3">
        <table class="table table-dark table-hover">
            <thead><tr><th>ID</th><th>Expense</th><th>Category</th><th>Amount</th><th>Date</th><th>Note</th><th>Action</th></tr></thead>
            <tbody>{tr or '<tr><td colspan="7" class="text-center text-secondary">No expenses recorded.</td></tr>'}</tbody>
        </table>
    </div>
    """
    return render_template_string(LAYOUT, title="Expenses", active="expenses", s=s, content=content)


@app.route("/attendance", methods=["GET", "POST"])
@login_required
@admin_required
def attendance():
    s = get_settings()
    conn = get_db()
    c = conn.cursor()

    kind = request.values.get("kind", "Student")
    day = request.values.get("day", date.today().isoformat())

    if request.method == "POST" and request.form.get("mark_status"):
        pid = request.form.get("person_id")
        status = request.form.get("mark_status")
        c.execute("""
            INSERT INTO attendance (person_type, person_id, attendance_date, status)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (person_type, person_id, attendance_date)
            DO UPDATE SET status = EXCLUDED.status
        """, (kind, pid, day, status))
        conn.commit()
        flash(f"Marked {status}!", "success")

    if kind == "Student":
        c.execute("SELECT id, name, batch FROM students ORDER BY name")
    else:
        c.execute("SELECT id, name, '' as batch FROM teachers ORDER BY name")
    people = c.fetchall()

    tr = ""
    for p in people:
        c.execute("SELECT status FROM attendance WHERE person_type=%s AND person_id=%s AND attendance_date=%s", (kind, p["id"], day))
        att = c.fetchone()
        st_badge = f"<span class='badge bg-{'success' if att['status']=='Present' else 'danger'}'>{att['status']}</span>" if att else "<span class='badge bg-secondary'>Not Marked</span>"
        tr += f"""
        <tr>
            <td>{p['id']}</td>
            <td>{p['name']}</td>
            <td>{p['batch']}</td>
            <td>{st_badge}</td>
            <td>
                <form method="POST" style="display:inline;">
                    <input type="hidden" name="kind" value="{kind}">
                    <input type="hidden" name="day" value="{day}">
                    <input type="hidden" name="person_id" value="{p['id']}">
                    <button name="mark_status" value="Present" class="btn btn-sm btn-success">Present</button>
                    <button name="mark_status" value="Absent" class="btn btn-sm btn-danger">Absent</button>
                </form>
            </td>
        </tr>
        """
    conn.close()

    content = f"""
    <h2 class="fw-bold mb-3">Attendance</h2>
    <div class="card p-3 mb-4">
        <form method="GET" class="row g-3 align-items-end">
            <div class="col-md-3">
                <label class="form-label">Type</label>
                <select name="kind" class="form-select">
                    <option value="Student" {'selected' if kind=='Student' else ''}>Student</option>
                    <option value="Teacher" {'selected' if kind=='Teacher' else ''}>Teacher</option>
                </select>
            </div>
            <div class="col-md-3"><label class="form-label">Date</label><input type="date" name="day" value="{day}" class="form-control"></div>
            <div class="col-md-2"><button class="btn btn-accent w-100">Load</button></div>
        </form>
    </div>
    <div class="card p-3">
        <table class="table table-dark table-hover align-middle">
            <thead><tr><th>ID</th><th>Name</th><th>Batch</th><th>Status ({day})</th><th>Mark</th></tr></thead>
            <tbody>{tr or '<tr><td colspan="5" class="text-center text-secondary">No records found.</td></tr>'}</tbody>
        </table>
    </div>
    """
    return render_template_string(LAYOUT, title="Attendance", active="attendance", s=s, content=content)


@app.route("/reminders")
@login_required
@admin_required
def reminders():
    s = get_settings()
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT st.id, st.name, st.mobile, st.course_fee, st.admission_fee,
               COALESCE((SELECT SUM(amount) FROM payments p WHERE p.student_id = st.id), 0) as paid
        FROM students st ORDER BY st.name
    """)
    rows = c.fetchall()
    conn.close()

    tr = ""
    center = s.get("center_name", "OpenTech Academy")
    for r in rows:
        due = max(0, float(r["course_fee"] or 0) + float(r["admission_fee"] or 0) - float(r["paid"] or 0))
        if due > 0:
            phone = "".join(ch for ch in str(r["mobile"] or "") if ch.isdigit())
            msg = urllib.parse.quote(f"Namaste {r['name']}, {center} ki taraf se fee reminder: aapka pending balance {rupees(due)} hai. Kripya institute se sampark karein.")
            wa_btn = f"<a href='https://wa.me/{phone}?text={msg}' target='_blank' class='btn btn-sm btn-success'>Open WhatsApp</a>" if phone else "<span class='text-secondary small'>No Mobile</span>"
            tr += f"<tr><td>{r['id']}</td><td>{r['name']}</td><td>{r['mobile']}</td><td class='text-danger fw-bold'>{rupees(due)}</td><td>{wa_btn}</td></tr>"

    content = f"""
    <h2 class="fw-bold mb-3">WhatsApp Fee Reminders</h2>
    <div class="card p-3">
        <table class="table table-dark table-hover align-middle">
            <thead><tr><th>ID</th><th>Student</th><th>Mobile</th><th>Balance Due</th><th>Action</th></tr></thead>
            <tbody>{tr or '<tr><td colspan="5" class="text-center text-secondary">No pending fees!</td></tr>'}</tbody>
        </table>
    </div>
    """
    return render_template_string(LAYOUT, title="Fee Reminders", active="reminders", s=s, content=content)


@app.route("/reports")
@login_required
@admin_required
def reports():
    s = get_settings()
    m = request.args.get("month", date.today().strftime("%Y-%m"))
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE substr(paid_date,1,7)=%s", (m,))
    fees = float(c.fetchone()[0])
    c.execute("SELECT COALESCE(SUM(amount),0) FROM teacher_payments WHERE substr(paid_date,1,7)=%s", (m,))
    teacher = float(c.fetchone()[0])
    c.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE substr(paid_date,1,7)=%s", (m,))
    expense = float(c.fetchone()[0])
    c.execute("SELECT COUNT(*) FROM students WHERE substr(admission_date,1,7)=%s", (m,))
    admissions = c.fetchone()[0]
    conn.close()

    net = fees - teacher - expense
    content = f"""
    <h2 class="fw-bold mb-3">Monthly Reports</h2>
    <div class="card p-3 mb-4">
        <form method="GET" class="row g-3 align-items-end">
            <div class="col-md-3"><label class="form-label">Select Month</label><input type="month" name="month" value="{m}" class="form-control"></div>
            <div class="col-md-2"><button class="btn btn-accent w-100">Generate</button></div>
            <div class="col-md-3"><button type="button" onclick="window.print()" class="btn btn-outline-info w-100">🖨️ Print / Save PDF</button></div>
        </form>
    </div>
    <div class="card p-4" style="max-width: 650px;">
        <h4 class="text-info mb-3">{s.get('center_name', 'OpenTech Academy')} — Report ({m})</h4>
        <table class="table table-dark">
            <tr><th>New Admissions</th><td class="text-end">{admissions}</td></tr>
            <tr><th>Fee Collections</th><td class="text-end text-success fw-bold">{rupees(fees)}</td></tr>
            <tr><th>Teacher Salary Payments</th><td class="text-end text-warning">{rupees(teacher)}</td></tr>
            <tr><th>Other Expenses</th><td class="text-end text-warning">{rupees(expense)}</td></tr>
            <tr class="table-active"><th>Net Cash</th><td class="text-end text-info fw-bold fs-5">{rupees(net)}</td></tr>
        </table>
    </div>
    """
    return render_template_string(LAYOUT, title="Monthly Reports", active="reports", s=s, content=content)


@app.route("/users", methods=["GET", "POST"])
@login_required
@admin_required
def users_manage():
    s = get_settings()
    conn = get_db()
    c = conn.cursor()

    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            name = request.form.get("name").strip()
            email = request.form.get("email").strip().lower()
            password = request.form.get("password")
            role = request.form.get("role")
            linked_id = request.form.get("linked_id") or None
            try:
                c.execute(
                    "INSERT INTO users (name, email, password_hash, role, linked_id, created_at) VALUES (%s,%s,%s,%s,%s,%s)",
                    (name, email, generate_password_hash(password), role, linked_id, datetime.now().strftime("%Y-%m-%d %H:%M"))
                )
                conn.commit()
                flash(f"Portal access created for {name} ({role})!", "success")
            except Exception as e:
                conn.rollback()
                flash(f"Error: {e}", "danger")
        elif action == "delete":
            uid = int(request.form.get("id"))
            if uid != session["user_id"]:
                c.execute("DELETE FROM users WHERE id = %s", (uid,))
                conn.commit()
                flash("User access removed!", "warning")

    c.execute("SELECT id, admission_no, name FROM students ORDER BY name")
    st_opts = "".join([f"<option value='{x['id']}'>Student: {x['admission_no']} - {x['name']}</option>" for x in c.fetchall()])
    c.execute("SELECT * FROM users ORDER BY id DESC")
    u_rows = c.fetchall()
    conn.close()

    tr = "".join([
        f"<tr><td>{u['name']}</td><td>{u['email']}</td><td><span class='badge bg-info text-dark text-uppercase'>{u['role']}</span></td><td>{u['created_at']}</td><td>{'(Current)' if u['id']==session['user_id'] else f'<form method=POST><input type=hidden name=action value=delete><input type=hidden name=id value={u["id"]}><button class="btn btn-sm btn-danger">Revoke</button></form>'}</td></tr>"
        for u in u_rows
    ])

    content = f"""
    <h2 class="fw-bold mb-3">Portal Access / Authorized Users</h2>
    <div class="card p-4 mb-4">
        <form method="POST" class="row g-3">
            <input type="hidden" name="action" value="add">
            <div class="col-md-3"><label class="form-label">Role</label><select name="role" class="form-select"><option value="student">Student</option><option value="teacher">Teacher</option><option value="admin">Co-Admin</option></select></div>
            <div class="col-md-3"><label class="form-label">Full Name *</label><input type="text" name="name" class="form-control" required></div>
            <div class="col-md-3"><label class="form-label">Email (Login ID) *</label><input type="email" name="email" class="form-control" required></div>
            <div class="col-md-3"><label class="form-label">Password *</label><input type="text" name="password" class="form-control" required></div>
            <div class="col-md-6"><label class="form-label">Link Student Record (Optional, for Student Login)</label><select name="linked_id" class="form-select"><option value="">-- None --</option>{st_opts}</select></div>
            <div class="col-md-3 d-flex align-items-end"><button class="btn btn-accent w-100">Grant Access</button></div>
        </form>
    </div>
    <div class="card p-3">
        <table class="table table-dark table-hover">
            <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Created</th><th>Action</th></tr></thead>
            <tbody>{tr}</tbody>
        </table>
    </div>
    """
    return render_template_string(LAYOUT, title="Portal Access", active="users", s=s, content=content)


@app.route("/settings", methods=["GET", "POST"])
@login_required
@admin_required
def settings_page():
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        for key in ["center_name", "tagline", "address", "phone1", "phone2", "email", "website", "logo", "footer", "signatory"]:
            val = request.form.get(key, "").strip()
            c.execute("""
                INSERT INTO settings (key, value) VALUES (%s, %s)
                ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value
            """, (key, val))
        conn.commit()
        flash("Institute settings saved!", "success")
    conn.close()
    s = get_settings()

    content = f"""
    <h2 class="fw-bold mb-3">Institute Settings & Branding</h2>
    <div class="card p-4" style="max-width: 750px;">
        <form method="POST" class="row g-3">
            <div class="col-md-6"><label class="form-label">Center Name</label><input type="text" name="center_name" value="{s.get('center_name','')}" class="form-control" required></div>
            <div class="col-md-6"><label class="form-label">Tagline</label><input type="text" name="tagline" value="{s.get('tagline','')}" class="form-control"></div>
            <div class="col-12"><label class="form-label">Full Address</label><input type="text" name="address" value="{s.get('address','')}" class="form-control"></div>
            <div class="col-md-6"><label class="form-label">Contact Number 1</label><input type="text" name="phone1" value="{s.get('phone1','')}" class="form-control"></div>
            <div class="col-md-6"><label class="form-label">Contact Number 2</label><input type="text" name="phone2" value="{s.get('phone2','')}" class="form-control"></div>
            <div class="col-md-6"><label class="form-label">Email</label><input type="email" name="email" value="{s.get('email','')}" class="form-control"></div>
            <div class="col-md-6"><label class="form-label">Website</label><input type="text" name="website" value="{s.get('website','')}" class="form-control"></div>
            <div class="col-12"><label class="form-label">Institute Logo Image URL</label><input type="url" name="logo" value="{s.get('logo','')}" placeholder="https://example.com/logo.png" class="form-control"></div>
            <div class="col-md-6"><label class="form-label">Receipt Footer</label><input type="text" name="footer" value="{s.get('footer','')}" class="form-control"></div>
            <div class="col-md-6"><label class="form-label">Authorized Signatory</label><input type="text" name="signatory" value="{s.get('signatory','')}" class="form-control"></div>
            <div class="col-12 mt-3"><button class="btn btn-accent">Save Institute Settings</button></div>
        </form>
    </div>
    """
    return render_template_string(LAYOUT, title="Institute Settings", active="settings", s=s, content=content)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
else:
    init_db()
