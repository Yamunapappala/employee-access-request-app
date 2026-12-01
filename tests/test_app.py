
import sys
from pathlib import Path
import sqlite3
import pytest

# Add project root folder to Python import path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app import app


@pytest.fixture
def client(tmp_path):
    test_db = tmp_path / "test_access_requests.db"

    app.config["TESTING"] = True
    app.config["DATABASE"] = str(test_db)

    # Create a separate test database
    conn = sqlite3.connect(test_db)

    conn.execute("""
        CREATE TABLE access_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_name TEXT NOT NULL,
            email TEXT NOT NULL,
            system_name TEXT NOT NULL,
            reason TEXT NOT NULL,
            status TEXT DEFAULT 'Pending',
            created_at TEXT,
            reviewed_at TEXT,
            reviewed_by TEXT,
            rejection_reason TEXT
        )
    """)

    conn.commit()
    conn.close()

    with app.test_client() as test_client:
        yield test_client


def test_home_page(client):
    response = client.get("/")

    assert response.status_code == 200


def test_dashboard_page(client):
    response = client.get("/requests")

    assert response.status_code == 200


def test_request_submission(client):
    response = client.post("/", data={
        "employee_name": "Test User",
        "email": "testuser@gmail.com",
        "system_name": "AWS",
        "reason": "Testing access request"
    })

    assert response.status_code == 200
    assert b"Access Request Submitted Successfully" in response.data

    # Verify request was saved in test database
    conn = sqlite3.connect(app.config["DATABASE"])
    cursor = conn.cursor()

    cursor.execute("""
        SELECT employee_name, email
        FROM access_requests
    """)

    result = cursor.fetchone()
    conn.close()

    assert result == ("Test User", "testuser@gmail.com")
