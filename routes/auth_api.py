from flask import Blueprint, request, jsonify, session
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
from db import get_db

auth_bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")


# Shared Auth Helper
def get_current_user(cursor):
    """Returns the logged-in user's (user_id, name, email, role) or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    cursor.execute(
        "SELECT user_id, name, email, role FROM users WHERE user_id = %s",
        (user_id,),
    )
    return cursor.fetchone()


# Auth Endpoints
@auth_bp.post("/register")
def register():
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "").strip()
    email = (body.get("email") or "").strip().lower()
    password = body.get("password") or ""
    role = body.get("role", "participant")

    if not name or not email or len(password) < 6:
        return jsonify({"error": "name, email, and a password (min 6 chars) are required"}), 400
    if role not in ("participant", "organizer"):
        return jsonify({"error": "role must be 'participant' or 'organizer'"}), 400

    pw_hash = generate_password_hash(password)
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (%s, %s, %s, %s)",
            (name, email, pw_hash, role),
        )
        conn.commit()
        user_id = cursor.lastrowid

        session.permanent = True
        session["user_id"] = user_id

        return jsonify({
            "user_id": user_id,
            "name": name,
            "email": email,
            "role": role,
            "message": "Account created",
        }), 201

    except mysql.connector.IntegrityError:
        if conn:
            conn.rollback()
        return jsonify({"error": "An account with that email already exists"}), 409
    except mysql.connector.Error:
        if conn:
            conn.rollback()
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@auth_bp.post("/login")
def login():
    body = request.get_json(silent=True) or {}
    email = (body.get("email") or "").strip().lower()
    password = body.get("password") or ""

    if not email or not password:
        return jsonify({"error": "email and password are required"}), 400

    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT user_id, name, email, password_hash, role FROM users WHERE email = %s",
            (email,),
        )
        user = cursor.fetchone()

        if not user or not check_password_hash(user["password_hash"], password):
            return jsonify({"error": "Invalid email or password"}), 401

        session.permanent = True
        session["user_id"] = user["user_id"]

        return jsonify({
            "user_id": user["user_id"],
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
            "message": "Logged in",
        }), 200

    except mysql.connector.Error:
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@auth_bp.post("/logout")
def logout():
    session.clear()
    return jsonify({"message": "Logged out"}), 200


@auth_bp.get("/me")
def me():
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        user = get_current_user(cursor)
        if not user:
            return jsonify({"authenticated": False, "user": None}), 200
        return jsonify({"authenticated": True, "user": user}), 200
    except mysql.connector.Error:
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()