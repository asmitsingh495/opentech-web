import os
import psycopg2
import psycopg2.extras
from datetime import datetime
from functools import wraps
from flask import Flask, render_template_string, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "opentech-secret-key-2026")

def get_db():
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise Exception("DATABASE_URL environment variable is not set!")
    conn = psycopg2.connect(database_url, cursor_factory=psycopg2.extras.DictCursor)
    return conn

def init_db():
    try:
        conn = get_db()
        c = conn.cursor()
        # Institutes table for custom branding per institute
        c.execute('''CREATE TABLE IF NOT EXISTS institutes (
            id SERIAL PRIMARY KEY,
            institute_name TEXT NOT NULL,
            logo_url TEXT DEFAULT '',
            address TEXT DEFAULT ''
        )''')
        # Users table (Admin, Teacher, Student)
        c.execute('''CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            institute_id INTEGER DEFAULT 1,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'teacher', 'student')),
            course_or_subject TEXT DEFAULT '',
            total_fee REAL DEFAULT 0,
            fixed_discount REAL DEFAULT 0,
            created_at TEXT
        )''')
        # Payments table
        c.execute('''CREATE TABLE IF NOT EXISTS payments (
            id SERIAL PRIMARY KEY,
            receipt_no TEXT UNIQUE NOT NULL,
            user_id INTEGER NOT NULL,
            amount_paid REAL NOT NULL,
            payment_mode TEXT NOT NULL,
            remarks TEXT DEFAULT '',
            paid_at TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )''')
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Database Init Error: {e}")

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
            flash("Access Denied: Admin only.", "danger")
            return redirect(url_for("dashboard"))
        return f(*args, **kwargs)
    return decorated

def get_institute(institute_id=1):
    try:
        conn = get_db()
        inst = conn.execute("SELECT * FROM institutes WHERE id = %s", (institute_id,)).fetchone()
        conn.close()
        if inst:
            return inst
    except Exception:
        pass
    return {"id": 1, "institute_name": "My Academy", "logo_url": "", "address": "India"}

BASE_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Institute Portal</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body { background-color: #0f172a; color: #f8fafc; font-family: 'Segoe UI', sans-serif; }
        .card { background-color: #1e293b; border: 1px solid #334155; color: #f8fafc; border-radius: 12px; }
        .table { color: #f8fafc; }
        .table-dark { --bs-table-bg: #1e293b; }
        .modal-content { background-color: #1e293b; color: #f8fafc; border: 1px solid #475569; }
        .form-control, .form-select { background-color: #0f172a; border: 1px solid #475569; color: #f8fafc; }
        .form-control:focus, .form-select:focus { background-color: #0f172a; color: #fff; border-color: #38bdf8; box-shadow: none; }
        .navbar { background-color: #1e293b !important; border-bottom: 1px solid #334155; }
        .badge-admin { background-color: #ef4444; }
        .badge-teacher { background-color: #8b5cf6; }
        .badge-student { background-color: #10b981; }
    </style>
</head>
<body>
<nav class="navbar navbar-expand-lg navbar-dark px-4 py-3">
    <a class="navbar-brand fw-bold text-info" href="/">
        ⚡ Portal Dashboard
    </a>
    <div class="ms-auto d-flex align-items-center gap-3">
        {% if session.get('user_id') %}
            <span class="badge badge-{{ session.get('role') }} text-uppercase px-3 py-2">{{ session.get('role') }}</span>
            <span class="text-light small">{{ session.get('user_name') }}</span>
            <a href="{{ url_for('logout') }}" class="btn btn-outline-danger btn-sm">Logout</a>
        {% endif %}
    </div>
</nav>

<div class="container my-4">
    {% with messages = get_flashed_messages(with_categories=true) %}
        {% if messages %}
            {% for category, message in messages %}
                <div class="alert alert-{{ category }} alert-dismissible fade show" role="alert">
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
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        try:
            conn = get_db()
            user = conn.execute("SELECT * FROM users WHERE email = %s", (email,)).fetchone()
            conn.close()
            if user and check_password_hash(user["password_hash"], password):
                session["user_id"] = user["id"]
                session["user_name"] = user["name"]
                session["role"] = user["role"]
                session["institute_id"] = user["institute_id"]
                return redirect(url_for("dashboard"))
            flash("Invalid Email or Password!", "danger")
        except Exception as e:
            flash(f"Login error: {e}", "danger")

    login_html = """
    <div class="row justify-content-center mt-5">
        <div class="col-md-5">
            <div class="card p-4 shadow">
                <h3 class="text-center text-info mb-3">Sign In</h3>
                <p class="text-center text-secondary small">Access your institute dashboard</p>
                <form method="POST">
                    <div class="mb-3"><label class="form-label">Email Address</label><input type="email" name="email" class="form-control" required></div>
                    <div class="mb-3"><label class="form-label">Password</label><input type="password" name="password" class="form-control" required></div>
                    <button type="submit" class="btn btn-info w-100 fw-bold mb-3">Sign In</button>
                </form>
                <div class="text-center">
                    <small class="text-secondary">Want to register your own institute?</small><br>
                    <a href="/register" class="text-info text-decoration-none fw-bold">Register Institute / Admin</a>
                </div>
            </div>
        </div>
    </div>
    """
    return render_template_string(BASE_HTML, content=login_html)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        institute_name = request.form.get("institute_name").strip()
        logo_url = request.form.get("logo_url", "").strip()
        address = request.form.get("address", "").strip()
        admin_name = request.form.get("admin_name").strip()
        email = request.form.get("email").strip().lower()
        password = request.form.get("password")

        try:
            conn = get_db()
            # 1. Create Institute
            c = conn.cursor()
            c.execute("INSERT INTO institutes (institute_name, logo_url, address) VALUES (%s, %s, %s) RETURNING id", 
                      (institute_name, logo_url, address))
            institute_id = c.fetchone()[0]

            # 2. Create Admin User for this Institute
            c.execute(
                "INSERT INTO users (institute_id, name, email, password_hash, role, created_at) VALUES (%s, %s, %s, %s, %s, %s)",
                (institute_id, admin_name, email, generate_password_hash(password), "admin", datetime.now().strftime("%Y-%m-%d %H:%M"))
            )
            conn.commit()
            conn.close()
            flash("Institute registered successfully! Please login with your admin credentials.", "success")
            return redirect(url_for("login"))
        except Exception as e:
            flash(f"Registration error (Email might already exist): {e}", "danger")

    register_html = """
    <div class="row justify-content-center mt-4">
        <div class="col-md-6">
            <div class="card p-4 shadow">
                <h3 class="text-center text-info mb-3">Register Your Institute</h3>
                <form method="POST">
                    <h5 class="text-warning mb-2">Institute Details</h5>
                    <div class="mb-2"><label>Institute Name</label><input type="text" name="institute_name" class="form-control" required></div>
                    <div class="mb-2"><label>Logo Image URL</label><input type="url" name="logo_url" placeholder="https://example.com/logo.png" class="form-control"></div>
                    <div class="mb-3"><label>Address / Location</label><input type="text" name="address" class="form-control"></div>
                    
                    <h5 class="text-warning mb-2">Admin Account Details</h5>
                    <div class="mb-2"><label>Admin Full Name</label><input type="text" name="admin_name" class="form-control" required></div>
                    <div class="mb-2"><label>Admin Email (Login ID)</label><input type="email" name="email" class="form-control" required></div>
                    <div class="mb-3"><label>Password</label><input type="password" name="password" class="form-control" required></div>
                    
                    <button type="submit" class="btn btn-info w-100 fw-bold">Register Institute</button>
                </form>
                <div class="text-center mt-3">
                    <a href="/" class="text-secondary text-decoration-none">Already have an account? Sign In</a>
                </div>
            </div>
        </div>
    </div>
    """
    return render_template_string(BASE_HTML, content=register_html)

@app.route("/dashboard")
@login_required
def dashboard():
    institute_id = session.get("institute_id", 1)
    inst = get_institute(institute_id)
    try:
        conn = get_db()
        role = session["role"]
        user_id = session["user_id"]

        if role == "admin":
            users = conn.execute("SELECT * FROM users WHERE institute_id = %s AND role != 'admin' ORDER BY id DESC", (institute_id,)).fetchall()
            payments = conn.execute("""
                SELECT p.*, u.name as user_name, u.email as user_email, u.role as user_role 
                FROM payments p JOIN users u ON p.user_id = u.id 
                WHERE u.institute_id = %s ORDER BY p.id DESC
            """, (institute_id,)).fetchall()
            
            user_rows = ""
            for u in users:
                paid = conn.execute("SELECT COALESCE(SUM(amount_paid), 0) FROM payments WHERE user_id = %s", (u["id"],)).fetchone()[0]
                net_fee = max(0, u["total_fee"] - u["fixed_discount"])
                remaining = max(0, net_fee - paid)
                user_rows += f"""
                <tr>
                    <td><strong>{u['name']}</strong><br><small class="text-secondary">{u['email']}</small></td>
                    <td><span class="badge badge-{u['role']} text-uppercase">{u['role']}</span></td>
                    <td>{u['course_or_subject']}</td>
                    <td>₹{u['total_fee']:.0f}</td>
                    <td class="text-warning">- ₹{u['fixed_discount']:.0f}</td>
                    <td class="text-info fw-bold">₹{net_fee:.0f}</td>
                    <td class="text-success">₹{paid:.0f}</td>
                    <td class="text-danger fw-bold">₹{remaining:.0f}</td>
                    <td>
                        <button class="btn btn-sm btn-outline-warning" data-bs-toggle="modal" data-bs-target="#editFeeModal{u['id']}">Edit Fee</button>
                        <button class="btn btn-sm btn-success" data-bs-toggle="modal" data-bs-target="#payModal{u['id']}">+ Pay</button>
                    </td>
                </tr>

                <!-- Edit Fee Modal -->
                <div class="modal fade" id="editFeeModal{u['id']}" tabindex="-1">
                  <div class="modal-dialog">
                    <form method="POST" action="/admin/update_fee/{u['id']}" class="modal-content">
                      <div class="modal-header"><h5 class="modal-title">Edit Fee & Discount - {u['name']}</h5></div>
                      <div class="modal-body">
                        <div class="mb-3"><label>Total Fee (₹)</label><input type="number" step="0.01" name="total_fee" value="{u['total_fee']}" class="form-control" required></div>
                        <div class="mb-3"><label>Fixed Discount (₹)</label><input type="number" step="0.01" name="fixed_discount" value="{u['fixed_discount']}" class="form-control" required></div>
                      </div>
                      <div class="modal-footer">
                        <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Close</button>
                        <button type="submit" class="btn btn-warning">Save</button>
                      </div>
                    </form>
                  </div>
                </div>

                <!-- Add Payment Modal -->
                <div class="modal fade" id="payModal{u['id']}" tabindex="-1">
                  <div class="modal-dialog">
                    <form method="POST" action="/admin/add_payment/{u['id']}" class="modal-content">
                      <div class="modal-header"><h5 class="modal-title">Record Payment - {u['name']}</h5></div>
                      <div class="modal-body">
                        <p class="small text-info">Remaining Balance: ₹{remaining:.0f}</p>
                        <div class="mb-3"><label>Amount Paid (₹)</label><input type="number" step="0.01" name="amount_paid" max="{remaining}" class="form-control" required></div>
                        <div class="mb-3"><label>Payment Mode</label>
                            <select name="payment_mode" class="form-select">
                                <option>UPI / Online</option><option>Cash</option><option>Bank Transfer</option>
                            </select>
                        </div>
                        <div class="mb-3"><label>Remarks</label><input type="text" name="remarks" placeholder="Installment 1" class="form-control"></div>
                      </div>
                      <div class="modal-footer">
                        <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Close</button>
                        <button type="submit" class="btn btn-success">Generate Receipt</button>
                      </div>
                    </form>
                  </div>
                </div>
                """

            pay_rows = ""
            for p in payments:
                pay_rows += f"""
                <tr>
                    <td><span class="badge bg-secondary">{p['receipt_no']}</span></td>
                    <td>{p['user_name']} ({p['user_role']})</td>
                    <td class="text-success fw-bold">₹{p['amount_paid']:.0f}</td>
                    <td>{p['payment_mode']}</td>
                    <td>{p['paid_at']}</td>
                    <td><a href="/receipt/{p['receipt_no']}" target="_blank" class="btn btn-sm btn-outline-info">View Receipt</a></td>
                </tr>
                """

            logo_display = f'<img src="{inst["logo_url"]}" height="35" class="me-2 rounded-circle">' if inst.get('logo_url') else ''

            admin_html = f"""
            <div class="card p-4 mb-4">
                <div class="d-flex justify-content-between align-items-center">
                    <div class="d-flex align-items-center">
                        {logo_display}
                        <div>
                            <h3 class="text-info mb-0">{inst['institute_name']}</h3>
                            <small class="text-secondary">{inst['address']}</small>
                        </div>
                    </div>
                    <div class="d-flex gap-2">
                        <button class="btn btn-outline-info" data-bs-toggle="modal" data-bs-target="#settingsModal">⚙️ Update Institute</button>
                        <button class="btn btn-info fw-bold" data-bs-toggle="modal" data-bs-target="#createAccountModal">+ Add User</button>
                    </div>
                </div>
            </div>

            <!-- Institute Settings Modal -->
            <div class="modal fade" id="settingsModal" tabindex="-1">
              <div class="modal-dialog">
                <form method="POST" action="/admin/update_settings" class="modal-content">
                  <div class="modal-header"><h5 class="modal-title text-info">Update Institute Branding</h5></div>
                  <div class="modal-body">
                    <div class="mb-3"><label>Institute Name</label><input type="text" name="institute_name" value="{inst['institute_name']}" class="form-control" required></div>
                    <div class="mb-3"><label>Logo Image URL</label><input type="url" name="logo_url" value="{inst['logo_url']}" placeholder="https://example.com/logo.png" class="form-control"></div>
                    <div class="mb-3"><label>Address / Contact Info</label><input type="text" name="address" value="{inst['address']}" class="form-control"></div>
                  </div>
                  <div class="modal-footer">
                    <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cancel</button>
                    <button type="submit" class="btn btn-info">Save</button>
                  </div>
                </form>
              </div>
            </div>

            <!-- Create Account Modal -->
            <div class="modal fade" id="createAccountModal" tabindex="-1">
              <div class="modal-dialog">
                <form method="POST" action="/admin/create_account" class="modal-content">
                  <div class="modal-header"><h5 class="modal-title text-info">Create Student / Teacher Account</h5></div>
                  <div class="modal-body">
                    <div class="mb-2"><label>Role</label><select name="role" class="form-select"><option value="student">Student</option><option value="teacher">Teacher</option></select></div>
                    <div class="mb-2"><label>Full Name</label><input type="text" name="name" class="form-control" required></div>
                    <div class="mb-2"><label>Email Address</label><input type="email" name="email" class="form-control" required></div>
                    <div class="mb-2"><label>Password</label><input type="text" name="password" class="form-control" required></div>
                    <div class="mb-2"><label>Course / Subject</label><input type="text" name="course_or_subject" class="form-control"></div>
                    <div class="row">
                        <div class="col-6 mb-2"><label>Total Fee (₹)</label><input type="number" step="0.01" name="total_fee" value="0" class="form-control" required></div>
                        <div class="col-6 mb-2"><label>Fixed Discount (₹)</label><input type="number" step="0.01" name="fixed_discount" value="0" class="form-control" required></div>
                    </div>
                  </div>
                  <div class="modal-footer">
                    <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cancel</button>
                    <button type="submit" class="btn btn-info">Create</button>
                  </div>
                </form>
              </div>
            </div>

            <div class="card p-3 mb-4">
                <h5 class="mb-3">Manage Institute Users</h5>
                <div class="table-responsive">
                    <table class="table table-dark table-hover align-middle">
                        <thead><tr><th>User</th><th>Role</th><th>Course</th><th>Total Fee</th><th>Disc.</th><th>Net</th><th>Paid</th><th>Remain</th><th>Actions</th></tr></thead>
                        <tbody>{user_rows or '<tr><td colspan="9" class="text-center text-secondary">No users found.</td></tr>'}</tbody>
                    </table>
                </div>
            </div>

            <div class="card p-3">
                <h5 class="mb-3">Payment History & Receipts</h5>
                <div class="table-responsive">
                    <table class="table table-dark table-hover align-middle">
                        <thead><tr><th>Receipt #</th><th>Name</th><th>Amount</th><th>Mode</th><th>Date</th><th>Action</th></tr></thead>
                        <tbody>{pay_rows or '<tr><td colspan="6" class="text-center text-secondary">No payments yet.</td></tr>'}</tbody>
                    </table>
                </div>
            </div>
            """
            conn.close()
            return render_template_string(BASE_HTML, content=admin_html)

        # Student/Teacher view
        u = conn.execute("SELECT * FROM users WHERE id = %s", (user_id,)).fetchone()
        payments = conn.execute("SELECT * FROM payments WHERE user_id = %s ORDER BY id DESC", (user_id,)).fetchall()
        paid = sum(p["amount_paid"] for p in payments)
        net_fee = max(0, u["total_fee"] - u["fixed_discount"])
        remaining = max(0, net_fee - paid)
        conn.close()

        pay_rows = ""
        for p in payments:
            pay_rows += f"""
            <tr>
                <td><span class="badge bg-info text-dark">{p['receipt_no']}</span></td>
                <td class="text-success fw-bold">₹{p['amount_paid']:.0f}</td>
                <td>{p['payment_mode']}</td>
                <td>{p['remarks']}</td>
                <td>{p['paid_at']}</td>
                <td><a href="/receipt/{p['receipt_no']}" target="_blank" class="btn btn-sm btn-outline-light">Download Receipt</a></td>
            </tr>
            """

        logo_display = f'<img src="{inst["logo_url"]}" height="40" class="me-2 rounded-circle">' if inst.get('logo_url') else ''

        user_html = f"""
        <div class="card p-4 mb-4">
            <div class="d-flex justify-content-between align-items-center">
                <div class="d-flex align-items-center">
                    {logo_display}
                    <div>
                        <h4 class="text-info mb-0">{inst['institute_name']}</h4>
                        <small class="text-secondary">{inst['address']}</small>
                    </div>
                </div>
                <span class="badge badge-{u['role']} fs-6 text-uppercase">{u['role']}</span>
            </div>
            <hr class="border-secondary">
            <h5 class="mb-1">Welcome, {u['name']}</h5>
            <p class="text-secondary mb-0">Email: {u['email']} | Course: <strong>{u['course_or_subject']}</strong></p>
        </div>
        <div class="row g-3 mb-4 text-center">
            <div class="col-md-3"><div class="card p-3"><small class="text-secondary">Total Fee</small><h4>₹{u['total_fee']:.0f}</h4></div></div>
            <div class="col-md-3"><div class="card p-3"><small class="text-warning">Fixed Discount</small><h4 class="text-warning">- ₹{u['fixed_discount']:.0f}</h4></div></div>
            <div class="col-md-3"><div class="card p-3"><small class="text-success">Paid</small><h4 class="text-success">₹{paid:.0f}</h4></div></div>
            <div class="col-md-3"><div class="card p-3"><small class="text-danger">Remaining</small><h4 class="text-danger">₹{remaining:.0f}</h4></div></div>
        </div>
        <div class="card p-4">
            <h5 class="mb-3">Your Payment Receipts</h5>
            <div class="table-responsive">
                <table class="table table-dark table-hover align-middle">
                    <thead><tr><th>Receipt No</th><th>Amount Paid</th><th>Mode</th><th>Remarks</th><th>Date</th><th>Action</th></tr></thead>
                    <tbody>{pay_rows or '<tr><td colspan="6" class="text-center text-secondary">No records found.</td></tr>'}</tbody>
                </table>
            </div>
        </div>
        """
        return render_template_string(BASE_HTML, content=user_html)
    except Exception as e:
        return f"<h3 style='color:red; padding:20px;'>Dashboard Error: {e}</h3>"

@app.route("/admin/update_settings", methods=["POST"])
@login_required
@admin_required
def update_settings():
    institute_id = session.get("institute_id", 1)
    name = request.form.get("institute_name", "My Academy").strip()
    logo = request.form.get("logo_url", "").strip()
    address = request.form.get("address", "").strip()
    conn = get_db()
    conn.execute("UPDATE institutes SET institute_name = %s, logo_url = %s, address = %s WHERE id = %s", (name, logo, address, institute_id))
    conn.commit()
    conn.close()
    flash("Institute branding updated successfully!", "success")
    return redirect(url_for("dashboard"))

@app.route("/admin/create_account", methods=["POST"])
@login_required
@admin_required
def create_account():
    institute_id = session.get("institute_id", 1)
    name = request.form.get("name").strip()
    email = request.form.get("email").strip().lower()
    password = request.form.get("password")
    role = request.form.get("role")
    course = request.form.get("course_or_subject", "").strip()
    total_fee = float(request.form.get("total_fee", 0))
    fixed_discount = float(request.form.get("fixed_discount", 0))

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (institute_id, name, email, password_hash, role, course_or_subject, total_fee, fixed_discount, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (institute_id, name, email, generate_password_hash(password), role, course, total_fee, fixed_discount, datetime.now().strftime("%Y-%m-%d %H:%M"))
        )
        conn.commit()
        flash(f"{role.capitalize()} account created successfully!", "success")
    except Exception as e:
        flash(f"Error creating account (Email may already exist): {e}", "danger")
    finally:
        conn.close()
    return redirect(url_for("dashboard"))

@app.route("/admin/update_fee/<int:user_id>", methods=["POST"])
@login_required
@admin_required
def update_fee(user_id):
    total_fee = float(request.form.get("total_fee", 0))
    fixed_discount = float(request.form.get("fixed_discount", 0))
    conn = get_db()
    conn.execute("UPDATE users SET total_fee = %s, fixed_discount = %s WHERE id = %s", (total_fee, fixed_discount, user_id))
    conn.commit()
    conn.close()
    flash("Fee & discount updated successfully!", "success")
    return redirect(url_for("dashboard"))

@app.route("/admin/add_payment/<int:user_id>", methods=["POST"])
@login_required
@admin_required
def add_payment(user_id):
    amount_paid = float(request.form.get("amount_paid", 0))
    payment_mode = request.form.get("payment_mode")
    remarks = request.form.get("remarks", "")
    receipt_no = f"REC-{datetime.now().strftime('%Y%m%d%H%M%S')}"

    conn = get_db()
    conn.execute(
        "INSERT INTO payments (receipt_no, user_id, amount_paid, payment_mode, remarks, paid_at) VALUES (%s, %s, %s, %s, %s, %s)",
        (receipt_no, user_id, amount_paid, payment_mode, remarks, datetime.now().strftime("%Y-%m-%d %H:%M"))
    )
    conn.commit()
    conn.close()
    flash(f"Payment recorded! Receipt {receipt_no} generated.", "success")
    return redirect(url_for("dashboard"))

@app.route("/receipt/<receipt_no>")
@login_required
def view_receipt(receipt_no):
    conn = get_db()
    payment = conn.execute("""
        SELECT p.*, u.name, u.email, u.role, u.course_or_subject, u.total_fee, u.fixed_discount, u.institute_id
        FROM payments p JOIN users u ON p.user_id = u.id WHERE p.receipt_no = %s
    """, (receipt_no,)).fetchone()
    
    if not payment:
        conn.close()
        return "Receipt Not Found", 404
        
    if session["role"] != "admin" and payment["user_id"] != session["user_id"]:
        conn.close()
        return "Unauthorized", 403

    inst = get_institute(payment["institute_id"])
    conn.close()

    logo_tag = f'<img src="{inst["logo_url"]}" height="45" class="me-2">' if inst.get('logo_url') else ''

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Receipt - {payment['receipt_no']}</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
    </head>
    <body class="bg-light p-5">
        <div class="card mx-auto p-4 shadow" style="max-width: 600px;">
            <div class="d-flex justify-content-between align-items-center border-bottom pb-3 mb-3">
                <div class="d-flex align-items-center">
                    {logo_tag}
                    <div>
                        <h4 class="fw-bold text-primary mb-0">{inst['institute_name']}</h4>
                        <small class="text-muted">{inst['address']}</small>
                    </div>
                </div>
                <div class="text-end"><strong>Receipt #:</strong> {payment['receipt_no']}<br><small>{payment['paid_at']}</small></div>
            </div>
            <p><strong>Name:</strong> {payment['name']} ({payment['role'].capitalize()})</p>
            <p><strong>Email:</strong> {payment['email']}</p>
            <p><strong>Course/Subject:</strong> {payment['course_or_subject']}</p>
            <hr>
            <div class="d-flex justify-content-between"><span>Total Fee:</span><span>₹{payment['total_fee']:.2f}</span></div>
            <div class="d-flex justify-content-between text-success"><span>Fixed Discount:</span><span>- ₹{payment['fixed_discount']:.2f}</span></div>
            <div class="d-flex justify-content-between fw-bold fs-5 mt-2 border-top pt-2"><span>Amount Paid:</span><span>₹{payment['amount_paid']:.2f}</span></div>
            <p class="mt-3 small text-muted">Mode: {payment['payment_mode']} | Remarks: {payment['remarks']}</p>
            <button onclick="window.print()" class="btn btn-primary mt-3 d-print-none">Print / Save PDF</button>
        </div>
    </body>
    </html>
    """

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
else:
    init_db()
