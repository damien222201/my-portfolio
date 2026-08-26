import os
import sqlite3
import secrets
import string
from datetime import datetime

from flask import Flask, request, jsonify, session, render_template, redirect, url_for
from flask_socketio import SocketIO, join_room, emit
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "chatweb.db")

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", secrets.token_hex(32))
socketio = SocketIO(app, cors_allowed_origins="*")


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            invite_token TEXT UNIQUE NOT NULL,
            owner_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (owner_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS group_members (
            group_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            joined_at TEXT NOT NULL,
            PRIMARY KEY (group_id, user_id),
            FOREIGN KEY (group_id) REFERENCES groups(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER NOT NULL,
            recipient_type TEXT NOT NULL,      -- 'dm' or 'group'
            recipient_id INTEGER NOT NULL,     -- user id (lower id of pair) or group id
            body TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (sender_id) REFERENCES users(id)
        );
        """
    )
    conn.commit()
    conn.close()


def dm_channel_name(user_id_a, user_id_b):
    lo, hi = sorted([int(user_id_a), int(user_id_b)])
    return f"dm-{lo}-{hi}"


def group_channel_name(group_id):
    return f"group-{group_id}"


def gen_invite_token(n=10):
    alphabet = string.ascii_lowercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(n))


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    row = conn.execute("SELECT id, username, email FROM users WHERE id = ?", (uid,)).fetchone()
    conn.close()
    return dict(row) if row else None


def login_required_json():
    if not session.get("user_id"):
        return jsonify({"error": "not authenticated"}), 401
    return None


# ---------------------------------------------------------------------------
# Page routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    if session.get("user_id"):
        return redirect(url_for("chat_page"))
    return render_template("index.html")


@app.route("/chat")
def chat_page():
    if not session.get("user_id"):
        return redirect(url_for("index"))
    return render_template("chat.html", user=current_user())


@app.route("/join/<token>")
def join_via_link(token):
    if not session.get("user_id"):
        session["pending_invite"] = token
        return redirect(url_for("index"))

    conn = get_db()
    group = conn.execute("SELECT * FROM groups WHERE invite_token = ?", (token,)).fetchone()
    if not group:
        conn.close()
        return render_template("index.html", error="Invalid invite link."), 404

    uid = session["user_id"]
    existing = conn.execute(
        "SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?", (group["id"], uid)
    ).fetchone()
    if not existing:
        conn.execute(
            "INSERT INTO group_members (group_id, user_id, joined_at) VALUES (?, ?, ?)",
            (group["id"], uid, datetime.utcnow().isoformat()),
        )
        conn.commit()
    conn.close()
    return redirect(url_for("chat_page"))


# ---------------------------------------------------------------------------
# Auth API
# ---------------------------------------------------------------------------

@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(force=True, silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    if not email or not username or not password:
        return jsonify({"error": "email, username, and password are required"}), 400
    if len(username) < 3 or len(username) > 20:
        return jsonify({"error": "username must be 3-20 characters"}), 400
    if len(password) < 6:
        return jsonify({"error": "password must be at least 6 characters"}), 400

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (username, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (username, email, generate_password_hash(password), datetime.utcnow().isoformat()),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"error": "username or email already taken"}), 409

    user = conn.execute("SELECT id, username, email FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()

    session["user_id"] = user["id"]
    session["username"] = user["username"]

    pending = session.pop("pending_invite", None)
    redirect_to = url_for("join_via_link", token=pending) if pending else url_for("chat_page")
    return jsonify({"ok": True, "username": user["username"], "redirect": redirect_to})


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(force=True, silent=True) or {}
    identifier = (data.get("username") or "").strip()
    password = data.get("password") or ""

    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE username = ? OR email = ?", (identifier, identifier.lower())
    ).fetchone()
    conn.close()

    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "invalid username or password"}), 401

    session["user_id"] = user["id"]
    session["username"] = user["username"]

    pending = session.pop("pending_invite", None)
    redirect_to = url_for("join_via_link", token=pending) if pending else url_for("chat_page")
    return jsonify({"ok": True, "username": user["username"], "redirect": redirect_to})


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/me")
def api_me():
    user = current_user()
    if not user:
        return jsonify({"error": "not authenticated"}), 401
    return jsonify(user)


# ---------------------------------------------------------------------------
# Contacts / DM API
# ---------------------------------------------------------------------------

@app.route("/api/users/search")
def api_user_search():
    err = login_required_json()
    if err:
        return err
    q = (request.args.get("q") or "").strip()
    if not q:
        return jsonify([])
    conn = get_db()
    rows = conn.execute(
        "SELECT id, username FROM users WHERE username LIKE ? AND id != ? LIMIT 10",
        (f"%{q}%", session["user_id"]),
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/dm/<username>/history")
def api_dm_history(username):
    err = login_required_json()
    if err:
        return err
    conn = get_db()
    other = conn.execute("SELECT id, username FROM users WHERE username = ?", (username,)).fetchone()
    if not other:
        conn.close()
        return jsonify({"error": "user not found"}), 404

    uid = session["user_id"]
    lo, hi = sorted([uid, other["id"]])
    rows = conn.execute(
        """
        SELECT m.id, m.body, m.created_at, u.username AS sender
        FROM messages m JOIN users u ON u.id = m.sender_id
        WHERE m.recipient_type = 'dm' AND m.recipient_id = ?
          AND (m.sender_id = ? OR m.sender_id = ?)
        ORDER BY m.id ASC LIMIT 200
        """,
        (hi, uid, other["id"]),
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


# ---------------------------------------------------------------------------
# Groups API
# ---------------------------------------------------------------------------

@app.route("/api/groups", methods=["GET"])
def api_list_groups():
    err = login_required_json()
    if err:
        return err
    conn = get_db()
    rows = conn.execute(
        """
        SELECT g.id, g.name, g.invite_token
        FROM groups g JOIN group_members gm ON gm.group_id = g.id
        WHERE gm.user_id = ?
        ORDER BY g.id DESC
        """,
        (session["user_id"],),
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/groups", methods=["POST"])
def api_create_group():
    err = login_required_json()
    if err:
        return err
    data = request.get_json(force=True, silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "group name is required"}), 400

    token = gen_invite_token()
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO groups (name, invite_token, owner_id, created_at) VALUES (?, ?, ?, ?)",
        (name, token, session["user_id"], datetime.utcnow().isoformat()),
    )
    group_id = cur.lastrowid
    conn.execute(
        "INSERT INTO group_members (group_id, user_id, joined_at) VALUES (?, ?, ?)",
        (group_id, session["user_id"], datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()
    return jsonify({"id": group_id, "name": name, "invite_token": token})


@app.route("/api/groups/<int:group_id>/history")
def api_group_history(group_id):
    err = login_required_json()
    if err:
        return err
    conn = get_db()
    member = conn.execute(
        "SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?", (group_id, session["user_id"])
    ).fetchone()
    if not member:
        conn.close()
        return jsonify({"error": "not a member of this group"}), 403

    rows = conn.execute(
        """
        SELECT m.id, m.body, m.created_at, u.username AS sender
        FROM messages m JOIN users u ON u.id = m.sender_id
        WHERE m.recipient_type = 'group' AND m.recipient_id = ?
        ORDER BY m.id ASC LIMIT 200
        """,
        (group_id,),
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/groups/<int:group_id>/members")
def api_group_members(group_id):
    err = login_required_json()
    if err:
        return err
    conn = get_db()
    member = conn.execute(
        "SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?", (group_id, session["user_id"])
    ).fetchone()
    if not member:
        conn.close()
        return jsonify({"error": "not a member of this group"}), 403
    rows = conn.execute(
        """
        SELECT u.username FROM group_members gm JOIN users u ON u.id = gm.user_id
        WHERE gm.group_id = ? ORDER BY u.username ASC
        """,
        (group_id,),
    ).fetchall()
    conn.close()
    return jsonify([r["username"] for r in rows])


# ---------------------------------------------------------------------------
# Socket.IO events
# ---------------------------------------------------------------------------

@socketio.on("connect")
def on_connect():
    if not session.get("user_id"):
        return False
    join_room(f"user-{session['user_id']}")


@socketio.on("join_dm")
def on_join_dm(data):
    if not session.get("user_id"):
        return
    other_username = data.get("username")
    conn = get_db()
    other = conn.execute("SELECT id FROM users WHERE username = ?", (other_username,)).fetchone()
    conn.close()
    if not other:
        return
    room = dm_channel_name(session["user_id"], other["id"])
    join_room(room)


@socketio.on("join_group")
def on_join_group(data):
    if not session.get("user_id"):
        return
    group_id = data.get("group_id")
    conn = get_db()
    member = conn.execute(
        "SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?", (group_id, session["user_id"])
    ).fetchone()
    conn.close()
    if member:
        join_room(group_channel_name(group_id))


@socketio.on("dm_message")
def on_dm_message(data):
    if not session.get("user_id"):
        return
    to_username = data.get("username")
    body = (data.get("body") or "").strip()
    if not body or not to_username:
        return

    conn = get_db()
    other = conn.execute("SELECT id, username FROM users WHERE username = ?", (to_username,)).fetchone()
    if not other:
        conn.close()
        return

    uid = session["user_id"]
    lo, hi = sorted([uid, other["id"]])
    now = datetime.utcnow().isoformat()
    # store using the "other party's perspective id" convention: recipient_id = the id that is NOT the row's own filter key.
    # We store recipient_id as hi so lookups filter on hi consistently, alongside sender_id.
    conn.execute(
        "INSERT INTO messages (sender_id, recipient_type, recipient_id, body, created_at) VALUES (?, 'dm', ?, ?, ?)",
        (uid, hi, body, now),
    )
    conn.commit()
    conn.close()

    payload = {"sender": session["username"], "body": body, "created_at": now}
    room = dm_channel_name(uid, other["id"])
    emit("dm_message", payload, room=room)


@socketio.on("group_message")
def on_group_message(data):
    if not session.get("user_id"):
        return
    group_id = data.get("group_id")
    body = (data.get("body") or "").strip()
    if not body or not group_id:
        return

    conn = get_db()
    member = conn.execute(
        "SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?", (group_id, session["user_id"])
    ).fetchone()
    if not member:
        conn.close()
        return

    now = datetime.utcnow().isoformat()
    conn.execute(
        "INSERT INTO messages (sender_id, recipient_type, recipient_id, body, created_at) VALUES (?, 'group', ?, ?, ?)",
        (session["user_id"], group_id, body, now),
    )
    conn.commit()
    conn.close()

    payload = {"sender": session["username"], "body": body, "created_at": now, "group_id": group_id}
    emit("group_message", payload, room=group_channel_name(group_id))


if __name__ == "__main__":
    init_db()
    socketio.run(app, debug=True, host="0.0.0.0", port=5000, allow_unsafe_werkzeug=True)
