
from flask import Flask, render_template, request, redirect, url_for
import sqlite3
from markupsafe import escape

app = Flask(__name__)

# Configurable database path
app.config["DATABASE"] = "access_requests.db"


# Database connection function
def get_db_connection():
    return sqlite3.connect(app.config["DATABASE"])


# Step 1: Create Database Table and Add Missing Columns
def create_table():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS access_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_name TEXT NOT NULL,
            email TEXT NOT NULL,
            system_name TEXT NOT NULL,
            reason TEXT NOT NULL,
            status TEXT DEFAULT 'Pending'
        )
    """)

    cursor.execute("PRAGMA table_info(access_requests)")
    columns = [column[1] for column in cursor.fetchall()]

    if "status" not in columns:
        cursor.execute("""
            ALTER TABLE access_requests
            ADD COLUMN status TEXT DEFAULT 'Pending'
        """)

    if "created_at" not in columns:
        cursor.execute("""
            ALTER TABLE access_requests
            ADD COLUMN created_at TEXT
        """)

    if "reviewed_at" not in columns:
        cursor.execute("""
            ALTER TABLE access_requests
            ADD COLUMN reviewed_at TEXT
        """)

    if "reviewed_by" not in columns:
        cursor.execute("""
            ALTER TABLE access_requests
            ADD COLUMN reviewed_by TEXT
        """)

    if "rejection_reason" not in columns:
        cursor.execute("""
            ALTER TABLE access_requests
            ADD COLUMN rejection_reason TEXT
        """)

    # Add timestamp to older records
    cursor.execute("""
        UPDATE access_requests
        SET created_at = datetime('now', 'localtime')
        WHERE created_at IS NULL
    """)

    # Remove extra Pending copies of the same email + system
    cursor.execute("""
        DELETE FROM access_requests
        WHERE status = 'Pending' AND EXISTS (
            SELECT 1 FROM access_requests AS other
            WHERE LOWER(TRIM(other.email)) = LOWER(TRIM(access_requests.email))
              AND other.system_name = access_requests.system_name
              AND (other.status = 'Approved'
                   OR (other.status = 'Pending'
                       AND other.id < access_requests.id))
        )
    """)

    conn.commit()
    conn.close()


# Step 2: Employee Access Request Form
@app.route("/", methods=["GET", "POST"])
def home():

    if request.method == "POST":

        employee_name = request.form["employee_name"].strip()
        email = request.form["email"].strip().lower()
        system_name = request.form["system_name"].strip()
        reason = request.form["reason"].strip()

        conn = get_db_connection()
        cursor = conn.cursor()

        # Lock the database so two quick clicks cannot both insert
        cursor.execute("BEGIN IMMEDIATE")

        # Check for an existing Pending or Approved request
        cursor.execute("""
            SELECT status FROM access_requests
            WHERE LOWER(TRIM(email)) = ?
              AND system_name = ?
              AND status != 'Rejected'
        """, (email, system_name))
        existing = cursor.fetchone()

        if existing:
            conn.close()
            return f"""
            <h1>Request Already Submitted</h1>
            <p>A request for {escape(system_name)} from {escape(email)}
               already exists. Status: {escape(existing[0])}</p>
            <a href="/">Back to Form</a>
            <br><br>
            <a href="/requests">View All Requests</a>
            """

        cursor.execute("""
            INSERT INTO access_requests
            (employee_name, email, system_name, reason, status, created_at)
            VALUES (?, ?, ?, ?, 'Pending', datetime('now', 'localtime'))
        """, (employee_name, email, system_name, reason))

        conn.commit()
        conn.close()

        return f"""
        <h1>Access Request Submitted Successfully!</h1>
        <p>Employee Name: {escape(employee_name)}</p>
        <p>Email: {escape(email)}</p>
        <p>System Name: {escape(system_name)}</p>
        <p>Reason: {escape(reason)}</p>
        <h2>Your request has been saved!</h2>
        <p>Status: Pending</p>
        <a href="/">Submit Another Request</a>
        <br><br>
        <a href="/requests">View All Requests</a>
        """

    return render_template("index.html")


# Step 3: Manager Dashboard and Request History
@app.route("/requests")
def view_requests():

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, employee_name, email, system_name, reason,
               status, created_at, reviewed_at, reviewed_by,
               rejection_reason
        FROM access_requests
        ORDER BY id DESC
    """)
    requests = cursor.fetchall()

    cursor.execute("SELECT COUNT(*) FROM access_requests")
    total_requests = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM access_requests
        WHERE status = 'Pending'
    """)
    pending_requests = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM access_requests
        WHERE status = 'Approved'
    """)
    approved_requests = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM access_requests
        WHERE status = 'Rejected'
    """)
    rejected_requests = cursor.fetchone()[0]

    conn.close()

    return render_template(
        "requests.html",
        requests=requests,
        total_requests=total_requests,
        pending_requests=pending_requests,
        approved_requests=approved_requests,
        rejected_requests=rejected_requests
    )


# Step 4: Approve or Reject Request
@app.route("/update_status/<int:request_id>", methods=["POST"])
def update_status(request_id):

    new_status = request.form.get("status")
    manager_name = request.form.get("manager_name", "").strip()
    rejection_reason = request.form.get("rejection_reason", "").strip()

    if new_status not in ["Approved", "Rejected"]:
        return "Invalid status", 400

    if not manager_name:
        return "Manager name is required", 400

    if new_status == "Rejected" and not rejection_reason:
        return "Rejection reason is required", 400

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE access_requests
        SET status = ?,
            reviewed_at = datetime('now', 'localtime'),
            reviewed_by = ?,
            rejection_reason = ?
        WHERE id = ? AND status = 'Pending'
    """, (
        new_status,
        manager_name,
        rejection_reason if new_status == "Rejected" else None,
        request_id
    ))

    updated_rows = cursor.rowcount

    conn.commit()
    conn.close()

    if updated_rows == 0:
        return "Request not found or already reviewed", 400

    return redirect(url_for("view_requests"))


# Step 5: Run Application
if __name__ == "__main__":
    create_table()
    app.run(debug=True)