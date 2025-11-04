from flask import Flask, render_template, request, redirect, session
import sqlite3
from datetime import datetime

app = Flask(__name__)
app.secret_key = "debargha_secret_key"


# --------------------------------------------------
# Database Setup
# --------------------------------------------------
def init_db():
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    # Employee Table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS employee (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            department TEXT,
            joining_date TEXT
        )
    ''')

    # Department Table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS department (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        )
    ''')

    # Users Table (Admin + Employee)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            role TEXT DEFAULT 'employee',
            last_login TEXT,
            last_logout TEXT
        )
    ''')

    # Activity Log Table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS activity_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            action TEXT,
            timestamp TEXT
        )
    ''')

    # Default Admin account
    cursor.execute("SELECT * FROM users WHERE username='admin'")
    if not cursor.fetchone():
        cursor.execute("INSERT INTO users (username, password, role) VALUES ('admin', '1234', 'admin')")
# Salary Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS salary (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employee_name TEXT,
        month TEXT,
        basic_pay REAL,
        hra REAL,
        deductions REAL,
        net_pay REAL
    )
''')

# Leave Requests Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS leave_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employee_name TEXT,
        start_date TEXT,
        end_date TEXT,
        reason TEXT,
        status TEXT DEFAULT 'Pending'
    )
''')

# Tasks / Projects Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employee_name TEXT,
        task_title TEXT,
        description TEXT,
        due_date TEXT,
        status TEXT DEFAULT 'Assigned'
    )
''')
    

    conn.commit()
    conn.close()


# --------------------------------------------------
# Utility: Log actions
# --------------------------------------------------
def log_action(username, action):
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('INSERT INTO activity_log (username, action, timestamp) VALUES (?, ?, ?)',
                   (username, action, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    conn.commit()
    conn.close()


# --------------------------------------------------
# LOGIN + SIGNUP PAGE (Unified)
# --------------------------------------------------
@app.route('/', methods=['GET', 'POST'])
def login_signup():
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    if request.method == 'POST':
        action = request.form['action']

        username = request.form['username']
        password = request.form['password']

        # --- SIGNUP ---
        if action == 'signup':
            try:
                cursor.execute("INSERT INTO users (username, password, role) VALUES (?, ?, 'employee')",
                               (username, password))
                conn.commit()
                conn.close()
                return render_template('login.html', message="Account created! Please login.")
            except sqlite3.IntegrityError:
                conn.close()
                return render_template('login.html', error="Username already exists!")

        # --- LOGIN ---
        elif action == 'login':
            cursor.execute("SELECT * FROM users WHERE username=? AND password=?", (username, password))
            user = cursor.fetchone()

            if user:
                session['user_id'] = user[0]
                session['username'] = user[1]
                session['role'] = user[3]

                cursor.execute("UPDATE users SET last_login=? WHERE id=?", (datetime.now(), user[0]))
                conn.commit()
                log_action(username, "Logged In")
                conn.close()

                if user[3] == 'admin':
                    return redirect('/admin/dashboard')
                else:
                    return redirect('/employee/dashboard')
            else:
                conn.close()
                return render_template('login.html', error="Invalid username or password.")

    conn.close()
    return render_template('login.html')


# --------------------------------------------------
# LOGOUT
# --------------------------------------------------
@app.route('/logout')
def logout():
    if 'user_id' in session:
        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET last_logout=? WHERE id=?", (datetime.now(), session['user_id']))
        conn.commit()
        log_action(session['username'], "Logged Out")
        conn.close()
        session.clear()
    return redirect('/')


# --------------------------------------------------
# ADMIN DASHBOARD
# --------------------------------------------------
@app.route('/admin/dashboard')
def admin_dashboard():
    if 'user_id' not in session:
        return redirect('/')
    if session.get('role') != 'admin':
        return redirect('/employee/dashboard')

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM employee")
    emp_count = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM department")
    dep_count = cursor.fetchone()[0]
    cursor.execute("SELECT * FROM activity_log ORDER BY id DESC LIMIT 5")
    recent_logs = cursor.fetchall()
    conn.close()

    return render_template('admin_dashboard.html',
                           emp_count=emp_count,
                           dep_count=dep_count,
                           recent_logs=recent_logs,
                           username=session['username'])
# --------------------------------------------------
# MANAGE SALARIES (Admin)
# --------------------------------------------------
@app.route('/admin/salary', methods=['GET', 'POST'])
def manage_salary():
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect('/')

    conn = sqlite3.connect('database.db')
    cur = conn.cursor()

    if request.method == 'POST':
        employee = request.form['employee_name']
        month = request.form['month']
        basic = float(request.form['basic_pay'])
        hra = float(request.form['hra'])
        deductions = float(request.form['deductions'])
        net = basic + hra - deductions
        cur.execute('INSERT INTO salary (employee_name, month, basic_pay, hra, deductions, net_pay) VALUES (?, ?, ?, ?, ?, ?)',
                    (employee, month, basic, hra, deductions, net))
        conn.commit()

    cur.execute('SELECT * FROM salary ORDER BY id DESC')
    salaries = cur.fetchall()
    cur.execute('SELECT name FROM employee')
    employees = [row[0] for row in cur.fetchall()]
    conn.close()
    return render_template('manage_salary.html', salaries=salaries, employees=employees, username=session['username'])


# --------------------------------------------------
# MANAGE LEAVES (Admin)
# --------------------------------------------------
@app.route('/admin/leaves', methods=['GET', 'POST'])
def manage_leaves():
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect('/')

    conn = sqlite3.connect('database.db')
    cur = conn.cursor()

    # Approve or reject leave
    if request.method == 'POST':
        leave_id = request.form['leave_id']
        status = request.form['status']
        cur.execute('UPDATE leave_requests SET status=? WHERE id=?', (status, leave_id))
        conn.commit()

    cur.execute('SELECT id, employee_name, start_date, end_date, reason, status FROM leave_requests ORDER BY id DESC')
    leaves = cur.fetchall()
    conn.close()
    return render_template('manage_leaves.html', leaves=leaves, username=session['username'])


# --------------------------------------------------
# MANAGE TASKS / PROJECTS (Admin)
# --------------------------------------------------
@app.route('/admin/tasks', methods=['GET', 'POST'])
def manage_tasks():
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect('/')

    conn = sqlite3.connect('database.db')
    cur = conn.cursor()

    if request.method == 'POST':
        emp = request.form['employee_name']
        title = request.form['task_title']
        desc = request.form['description']
        due = request.form['due_date']
        cur.execute('INSERT INTO tasks (employee_name, task_title, description, due_date) VALUES (?, ?, ?, ?)',
                    (emp, title, desc, due))
        conn.commit()

    cur.execute('SELECT * FROM tasks ORDER BY id DESC')
    tasks = cur.fetchall()
    cur.execute('SELECT name FROM employee')
    employees = [row[0] for row in cur.fetchall()]
    conn.close()
    return render_template('manage_tasks.html', tasks=tasks, employees=employees, username=session['username'])

# --------------------------------------------------
# MANAGE EMPLOYEES (Admin Only)
# --------------------------------------------------
@app.route('/employees')
def employees():
    if 'user_id' not in session:
        return redirect('/')
    if session.get('role') != 'admin':
        return redirect('/employee/dashboard')

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM employee")
    employees = cursor.fetchall()
    conn.close()

    return render_template('employees.html', employees=employees, username=session['username'])



# --------------------------------------------------
# EMPLOYEE DASHBOARD
# --------------------------------------------------
@app.route('/employee/dashboard')
def employee_dashboard():
    if 'user_id' not in session:
        return redirect('/')
    if session.get('role') != 'employee':
        return redirect('/admin/dashboard')

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM employee WHERE name=?", (session['username'],))
    emp_info = cursor.fetchone()
    conn.close()

    return render_template('employee_dashboard.html', username=session['username'], emp_info=emp_info)
# --------------------------------------------------
# SALARY SHEET (Employee)
# --------------------------------------------------
@app.route('/salary')
def salary():
    if 'user_id' not in session or session.get('role') != 'employee':
        return redirect('/')
    conn = sqlite3.connect('database.db')
    cur = conn.cursor()
    cur.execute("SELECT month, basic_pay, hra, deductions, net_pay FROM salary WHERE employee_name=?",
                (session['username'],))
    salary_data = cur.fetchall()
    conn.close()
    return render_template('salary.html', data=salary_data, username=session['username'])


# --------------------------------------------------
# LEAVE REQUESTS (Employee)
# --------------------------------------------------
@app.route('/leave', methods=['GET', 'POST'])
def leave():
    if 'user_id' not in session or session.get('role') != 'employee':
        return redirect('/')

    conn = sqlite3.connect('database.db')
    cur = conn.cursor()

    if request.method == 'POST':
        start = request.form['start_date']
        end = request.form['end_date']
        reason = request.form['reason']
        cur.execute('INSERT INTO leave_requests (employee_name, start_date, end_date, reason) VALUES (?, ?, ?, ?)',
                    (session['username'], start, end, reason))
        conn.commit()

    cur.execute('SELECT start_date, end_date, reason, status FROM leave_requests WHERE employee_name=?',
                (session['username'],))
    leaves = cur.fetchall()
    conn.close()
    return render_template('leave.html', leaves=leaves, username=session['username'])


# --------------------------------------------------
# TASKS / PROJECTS (Employee)
# --------------------------------------------------
@app.route('/tasks')
def tasks():
    if 'user_id' not in session or session.get('role') != 'employee':
        return redirect('/')

    conn = sqlite3.connect('database.db')
    cur = conn.cursor()
    cur.execute('SELECT task_title, description, due_date, status FROM tasks WHERE employee_name=?',
                (session['username'],))
    tasks = cur.fetchall()
    conn.close()
    return render_template('tasks.html', tasks=tasks, username=session['username'])



# --------------------------------------------------
# ADMIN MANAGEMENT ROUTES
# --------------------------------------------------
@app.route('/add', methods=['GET', 'POST'])
def add_employee():
    if session.get('role') != 'admin':
        return redirect('/employee/dashboard')

    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        phone = request.form['phone']
        department = request.form['department']
        joining_date = request.form['joining_date']

        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        cursor.execute(
            'INSERT INTO employee (name, email, phone, department, joining_date) VALUES (?, ?, ?, ?, ?)',
            (name, email, phone, department, joining_date))
        conn.commit()
        conn.close()
        log_action(session['username'], f"Added Employee: {name}")
        return redirect('/admin/dashboard')
    return render_template('add_employee.html')


@app.route('/departments', methods=['GET', 'POST'])
def departments():
    if session.get('role') != 'admin':
        return redirect('/employee/dashboard')

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    if request.method == 'POST':
        name = request.form['name']
        cursor.execute("INSERT OR IGNORE INTO department (name) VALUES (?)", (name,))
        conn.commit()
        log_action(session['username'], f"Added Department: {name}")

    cursor.execute("SELECT * FROM department")
    departments = cursor.fetchall()
    conn.close()
    return render_template('departments.html', departments=departments, username=session['username'])


@app.route('/admin/activity')
def activity_log():
    if session.get('role') != 'admin':
        return redirect('/employee/dashboard')

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM activity_log ORDER BY id DESC")
    logs = cursor.fetchall()
    conn.close()
    return render_template('activity_log.html', logs=logs, username=session['username'])


# --------------------------------------------------
# RUN APP
# --------------------------------------------------
if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5000)


