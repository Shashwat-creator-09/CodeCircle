"""
CodeCircle Authentication Backend (Flask + MySQL)
-------------------------------------------------
Stores user accounts and hashed passwords in a MySQL database.

Setup:
  1. Install dependencies:
     pip install flask flask-cors mysql-connector-python werkzeug
  2. Update DB_CONFIG below with your MySQL username/password.
  3. Run the server:
     python backend.py
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
from mysql.connector import Error

app = Flask(__name__)
CORS(app)  # Allow requests from index.html

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "shashwat",
    "database": "codecircle_db",
}


def get_db_connection(include_db=True):
    """Create and return a MySQL database connection."""
    cfg = dict(DB_CONFIG)
    if not include_db:
        cfg.pop("database", None)
    return mysql.connector.connect(**cfg)


def init_db():
    """Create the database and users table if they do not exist."""
    conn = get_db_connection(include_db=False)
    cursor = conn.cursor()
    cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_CONFIG['database']}")
    cursor.execute(f"USE {DB_CONFIG['database']}")
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(100) NOT NULL,
            email VARCHAR(255) NOT NULL UNIQUE,
            password_hash VARCHAR(255) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS saved_programs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            filename VARCHAR(120) NOT NULL,
            code LONGTEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            UNIQUE KEY unique_user_file (user_id, filename),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS feed_posts (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            filename VARCHAR(120) NOT NULL,
            title VARCHAR(160) NOT NULL,
            description VARCHAR(280) DEFAULT '',
            code LONGTEXT NOT NULL,
            likes INT DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )
    conn.commit()
    cursor.close()
    conn.close()


MAX_SAVED_PROGRAMS = 5
        cursor.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
            (username, email, password_hash),
        )
        conn.commit()
        user_id = cursor.lastrowid
        cursor.close()
        conn.close()
        return jsonify({"user": {"id": user_id, "username": username, "email": email}}), 201
    except Error as err:
        if err.errno == 1062:  # Duplicate entry
            return jsonify({"error": "An account with this email already exists."}), 409
        return jsonify({"error": f"Database error: {err}"}), 500


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, username, email, password_hash FROM users WHERE email = %s",
            (email,),
        )
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if not user or not check_password_hash(user["password_hash"], password):
            return jsonify({"error": "Invalid email or password."}), 401

        return jsonify({
            "user": {
                "id": user["id"],
                "username": user["username"],
                "email": user["email"],
            }
        }), 200
    except Error as err:
        return jsonify({"error": f"Database error: {err}"}), 500


@app.route("/api/programs/<int:user_id>", methods=["GET"])
def get_programs(user_id):
    """Fetch up to 5 saved programs for a user."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, filename, code, updated_at
            FROM saved_programs
            WHERE user_id = %s
            ORDER BY updated_at DESC
            LIMIT %s
            """,
            (user_id, MAX_SAVED_PROGRAMS),
        )
        rows = cursor.fetchall()
        cursor.close()
        conn.close()
        return jsonify({"programs": rows}), 200
    except Error as err:
        return jsonify({"error": f"Database error: {err}"}), 500


@app.route("/api/programs", methods=["POST"])
def save_program():
    """Save or update a program for a user (max 5 programs per account)."""
    data = request.get_json() or {}
    user_id = data.get("user_id")
    filename = (data.get("filename") or "").strip()
    code = data.get("code") or ""

    if not user_id or not filename:
        return jsonify({"error": "user_id and filename are required."}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Check if this filename is already saved for the user
        cursor.execute(
            "SELECT id FROM saved_programs WHERE user_id = %s AND filename = %s",
            (user_id, filename),
        )
        existing = cursor.fetchone()

        if existing:
            cursor.execute(
                "UPDATE saved_programs SET code = %s WHERE id = %s",
                (code, existing["id"]),
            )
            conn.commit()
            cursor.close()
            conn.close()
            return jsonify({"message": "Program updated.", "limit": MAX_SAVED_PROGRAMS}), 200

        # Enforce the 5-program limit for new filenames
        cursor.execute(
            "SELECT COUNT(*) AS total FROM saved_programs WHERE user_id = %s",
            (user_id,),
        )
        total = cursor.fetchone()["total"]
        if total >= MAX_SAVED_PROGRAMS:
            cursor.close()
            conn.close()
            return jsonify({
                "error": f"Save limit reached! You can save up to {MAX_SAVED_PROGRAMS} programs. Delete one to save a new file."
            }), 403

        cursor.execute(
            "INSERT INTO saved_programs (user_id, filename, code) VALUES (%s, %s, %s)",
            (user_id, filename, code),
        )
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"message": "Program saved.", "limit": MAX_SAVED_PROGRAMS}), 201
    except Error as err:
        return jsonify({"error": f"Database error: {err}"}), 500


@app.route("/api/programs/<int:user_id>/<path:filename>", methods=["DELETE"])
def delete_program(user_id, filename):
    """Delete a saved program for a user."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM saved_programs WHERE user_id = %s AND filename = %s",
            (user_id, filename),
        )
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"message": "Program deleted."}), 200
    except Error as err:
        return jsonify({"error": f"Database error: {err}"}), 500


@app.route("/api/feed", methods=["GET"])
def get_feed():
    """Return latest shared Python projects from all users."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT p.id, p.filename, p.title, p.description, p.code, p.likes, p.created_at,
                   u.username AS author
            FROM feed_posts p
            JOIN users u ON u.id = p.user_id
            ORDER BY p.created_at DESC
            LIMIT 50
            """
        )
        posts = cursor.fetchall()
        cursor.close()
        conn.close()
        return jsonify({"posts": posts}), 200
    except Error as err:
        return jsonify({"error": f"Database error: {err}"}), 500


@app.route("/api/feed", methods=["POST"])
def publish_to_feed():
    """Publish a user's Python project to the public community feed."""
    data = request.get_json() or {}
    user_id = data.get("user_id")
    filename = (data.get("filename") or "").strip()
    title = (data.get("title") or filename).strip()
    description = (data.get("description") or "").strip()
    code = data.get("code") or ""

    if not user_id or not filename or not code:
        return jsonify({"error": "user_id, filename, and code are required."}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO feed_posts (user_id, filename, title, description, code)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (user_id, filename, title, description, code),
        )
        conn.commit()
        post_id = cursor.lastrowid
        cursor.close()
        conn.close()
        return jsonify({"message": "Published to feed!", "id": post_id}), 201
    except Error as err:
        return jsonify({"error": f"Database error: {err}"}), 500


@app.route("/api/feed/<int:post_id>/like", methods=["POST"])
def like_feed_post(post_id):
    """Increment the like count on a feed post."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE feed_posts SET likes = likes + 1 WHERE id = %s", (post_id,))
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"message": "Liked!"}), 200
    except Error as err:
        return jsonify({"error": f"Database error: {err}"}), 500


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
