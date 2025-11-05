from flask import Flask, render_template, request, redirect, url_for, session, flash
import psycopg2
from werkzeug.security import generate_password_hash, check_password_hash
from flask import request, jsonify
from flask_socketio import SocketIO, emit


app = Flask(__name__)
app.secret_key = 'your_secret_key_here'
socketio = SocketIO(app, cors_allowed_origins="*")

# ---------------- DATABASE CONFIGURATION -----------------
db_config = {
    'host': 'localhost',
    'database': 'demo2',
    'user': 'postgres',
    'password': 'mhswa14'
}


def get_db_connection():
    """Return a new DB connection."""
    return psycopg2.connect(**db_config)


# ---------------- TABLE CREATION -----------------
def create_users_table():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            email VARCHAR(100) UNIQUE NOT NULL,
            password VARCHAR(255) NOT NULL,
            max_capacity INTEGER DEFAULT 40
        );
    """)
    conn.commit()
    cur.close()
    conn.close()


def create_tasks_table():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id SERIAL PRIMARY KEY,
            title VARCHAR(255) NOT NULL,
            assigned_to VARCHAR(255),
            task_type VARCHAR(50),
            duration VARCHAR(50),
            status VARCHAR(20) DEFAULT 'todo',
            workload_weight INTEGER DEFAULT 1
        );
    """)
    conn.commit()
    cur.close()
    conn.close()


# create tables if not exists
create_users_table()
create_tasks_table()


# ---------------- SCHEMA EXTENSIONS & WORKLOAD HELPERS -----------------
def ensure_schema():
    """Add columns if missing (safe to call)."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""ALTER TABLE tasks ADD COLUMN IF NOT EXISTS workload_weight INTEGER DEFAULT 1;""")
    except Exception:
        pass
    try:
        cur.execute("""ALTER TABLE users ADD COLUMN IF NOT EXISTS max_capacity INTEGER DEFAULT 40;""")
    except Exception:
        pass
    conn.commit()
    cur.close()
    conn.close()


def calculate_workload_for_user(user_name):
    """Return total workload_weight for non-completed tasks assigned to user_name"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT COALESCE(SUM(workload_weight),0) 
        FROM tasks 
        WHERE assigned_to = %s AND status != 'Completed'
    """, (user_name,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return int(row[0]) if row and row[0] is not None else 0


def get_least_busy_user():
    """Return the user name (users.name) who has the lowest current workload."""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT u.name, COALESCE(t.load,0) as load
        FROM users u
        LEFT JOIN (
            SELECT assigned_to, SUM(workload_weight) AS load
            FROM tasks WHERE status != 'Completed'
            GROUP BY assigned_to
        ) t ON u.name = t.assigned_to
        ORDER BY load ASC NULLS FIRST
        LIMIT 1;
    """)
    row = cur.fetchone()
    cur.close()
    conn.close()
    if row:
        return row[0], int(row[1] or 0)
    return None, None


# ensure schema after tables exist
ensure_schema()


# ---------------- AUTH ROUTES -----------------
@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('home_page'))
    return redirect(url_for('login'))


@app.route('/index')
def index_page():
    return render_template('index.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        hashed_pw = generate_password_hash(password)

        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
                        (name, email, hashed_pw))
            conn.commit()
            flash("✅ Registration successful! Please log in.", "success")
            return redirect(url_for('login'))
        except psycopg2.IntegrityError:
            conn.rollback()
            flash("⚠️ Email already exists.", "danger")
        finally:
            cur.close()
            conn.close()
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT id, name, email, password FROM users WHERE email = %s", (email,))
        user = cur.fetchone()
        cur.close()
        conn.close()

        if user and check_password_hash(user[3], password):
            session['user_id'] = user[0]
            session['user_name'] = user[1]
            flash("🎉 Login successful!", "success")
            return redirect(url_for('home_page'))
        else:
            flash("❌ Invalid email or password.", "danger")
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash("👋 You have been logged out.", "info")
    return redirect(url_for('login'))


# ---------------- MAIN PAGES -----------------
@app.route('/home')
def home_page():
    if 'user_id' not in session:
        flash("Please log in first.", "warning")
        return redirect(url_for('login'))
    return render_template('home.html', name=session['user_name'])


@app.route('/profile')
def profile():
    if 'user_id' not in session:
        flash("Please log in first.", "warning")
        return redirect(url_for('login'))
    user = {
        'name': 'Ram',
        'bio': 'MCA Student',
        'email': 'ram@example.com',
        'phone': '+91 9876543210',
        'branch': 'Computer Applications',
        'project_name': 'NotifyNet Dashboard System',
        'project_status': 'In Progress',
        'project_goal': 'Create a smart college communication platform',
        'next_project': 'AI-powered Attendance Tracker'
    }
    return render_template('profile.html', user=user)


@app.route('/update_profile')
def update_profile():
    return "<h3>Update Profile Page (Coming Soon)</h3>"


# ---------------- PROJECT HEAD -----------------
@app.route('/project_head', methods=['GET', 'POST'])
def project_head():
    # --- Require login ---
    if 'user_id' not in session:
        flash("Please log in first.", "warning")
        return redirect(url_for('login'))

    # --- Project Head access gate ---
    if 'project_head_authenticated' not in session:
        session['project_head_authenticated'] = False

    error = None
    if not session['project_head_authenticated']:
        if request.method == 'POST' and 'password' in request.form:
            password = request.form['password']
            if password == '123':  # Project Head password
                session['project_head_authenticated'] = True
                flash("✅ Access granted! Welcome Project Head.", "success")
                return redirect(url_for('project_head'))
            else:
                error = "❌ Incorrect password"
        return render_template('password.html', error=error)

    # --- Database connection ---
    conn = get_db_connection()
    cur = conn.cursor()

    # --- Handle Task Form Submission ---
    if request.method == 'POST' and 'title' in request.form:
        task_id = request.form.get('task_id')
        title = request.form['title']
        assigned_to = request.form.get('assigned_to', '').strip()
        task_type = request.form['task_type']
        duration = request.form['duration']
        status = request.form.get('status', 'todo')  # <-- new field
        try:
            workload_weight = int(request.form.get('workload_weight', 1))
        except Exception:
            workload_weight = 1

        # If assigned_to is empty or 'auto', pick the least busy user
        if not assigned_to or assigned_to.lower() in ['auto', '']:
            least_user, least_load = get_least_busy_user()
            if least_user:
                assigned_to = least_user
            else:
                assigned_to = None

        if task_id:  # Update existing task
            cur.execute("""
                UPDATE tasks
                SET title=%s, assigned_to=%s, task_type=%s, duration=%s, status=%s, workload_weight=%s
                WHERE id=%s
            """, (title, assigned_to, task_type, duration, status, workload_weight, task_id))
            flash("✏️ Task updated successfully!", "success")
        else:  # Add new task
            # if assigned_to is None at this point, still allow NULL
            cur.execute("""
                INSERT INTO tasks (title, assigned_to, task_type, duration, status, workload_weight)
                VALUES (%s,%s,%s,%s,%s,%s)
            """, (title, assigned_to, task_type, duration, status, workload_weight))
            flash("✅ Task created successfully! Assigned to: {}".format(assigned_to if assigned_to else 'Unassigned'), "success")
        conn.commit()

    # --- Fetch tasks for display ---
    cur.execute("SELECT * FROM tasks ORDER BY id DESC")
    tasks = cur.fetchall()
    cur.close()
    conn.close()

    return render_template('project_head.html', tasks=tasks)


@app.route('/delete_task/<int:task_id>')
def delete_task(task_id):
    if 'user_id' not in session:
        flash("Please log in first.", "warning")
        return redirect(url_for('login'))

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM tasks WHERE id=%s", (task_id,))
    conn.commit()
    cur.close()
    conn.close()
    flash("🗑 Task deleted successfully!", "success")
    return redirect(url_for('project_head'))


# ---------------- FRONTEND / BACKEND / DATABASE -----------------
@app.route('/frontend')
def frontend():
    if 'user_id' not in session:
        flash("Please log in first.", "warning")
        return redirect(url_for('login'))
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, title, assigned_to, duration FROM tasks WHERE task_type='frontend'")
    tasks = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('frontend.html', tasks=tasks)


@app.route('/backend')
def backend():
    if 'user_id' not in session:
        flash("Please log in first.", "warning")
        return redirect(url_for('login'))
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, title, assigned_to, duration FROM tasks WHERE task_type='backend'")
    tasks = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('backend.html', tasks=tasks)


@app.route('/database')
def database():
    if 'user_id' not in session:
        flash("Please log in first.", "warning")
        return redirect(url_for('login'))
    conn = get_db_connection()
    cur = conn.cursor()
    # Fetch only database tasks
    cur.execute("SELECT id, title, assigned_to, duration FROM tasks WHERE task_type='database'")
    tasks = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('database.html', tasks=tasks)


# ---------------- KANBAN BOARD -----------------
@app.route('/kanban_board')
def kanban_board():
    if 'user_id' not in session:
        flash("Please log in first.", "warning")
        return redirect(url_for('login'))

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM tasks ORDER BY id DESC")
    tasks = cur.fetchall()
    cur.close()
    conn.close()

    return render_template('kanban_board.html', tasks=tasks)


@app.route('/update_task_status', methods=['POST'])
def update_task_status():
    data = request.get_json()
    task_id = data.get('id')
    new_status = data.get('status')

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("UPDATE tasks SET status = %s WHERE id = %s", (new_status, task_id))
    conn.commit()
    cur.close()
    conn.close()

    # Notify all connected clients about the update
    socketio.emit('task_updated', {'id': task_id, 'status': new_status})

    return jsonify({'success': True})


@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        flash("Please log in first.", "warning")
        return redirect(url_for('login'))

    conn = get_db_connection()
    cur = conn.cursor()

    # --- Task Counts ---
    cur.execute("SELECT COUNT(*) FROM tasks;")
    total_tasks = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM tasks WHERE status = 'inprogress';")
    in_progress = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM tasks WHERE status = 'Completed';")
    completed = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM users;")
    team_members = cur.fetchone()[0]

    # --- Build team workload summary ---
    cur.execute("SELECT name, COALESCE(max_capacity,40) FROM users;")
    users_rows = cur.fetchall()
    team_workloads = []
    for u in users_rows:
        name = u[0]
        max_cap = u[1] or 40
        load = calculate_workload_for_user(name)
        team_workloads.append({'name': name, 'load': load, 'max_capacity': max_cap})

    cur.close()
    conn.close()

    # Debug print (optional)
    print("DEBUG:", total_tasks, in_progress, completed)

    return render_template(
        'dashboard.html',
        name=session.get('user_name', 'User'),
        total_tasks=total_tasks,
        in_progress=in_progress,
        completed=completed,
        team_members=team_members,
        team_workloads=team_workloads
    )


# ---------------- RUN APP -----------------
if __name__ == '__main__':
    socketio.run(app, debug=True)
