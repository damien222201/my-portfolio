# chatweb

**A terminal-styled real-time chat app.** Register with an email, get a
username, then message anyone by handle or spin up a group and invite
people with a single link — all wrapped in a green-on-black CRT
terminal look, built with Flask + Socket.IO.

- Register with an email → get a username + password
- Chat with anyone by username (real-time direct messages)
- Create groups and share an invite link — anyone with the link can join instantly
- Terminal/CRT aesthetic throughout (green phosphor text, scanlines, boot sequence)

## Setup

```bash
cd chatweb
python3 -m venv venv
source venv/bin/activate        # on Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

The app will run at **http://localhost:5000** and creates `chatweb.db`
(a SQLite file) automatically on first run.

## How it works

- **Auth**: `/api/register` and `/api/login` — passwords are hashed with
  Werkzeug's `generate_password_hash`, sessions are cookie-based.
- **Direct messages**: click a username from search, chat is delivered
  live over a private Socket.IO room shared by exactly those two users.
- **Groups**: click "+ new" in the sidebar to create one. Each group gets
  a unique invite token. Share the link (`/join/<token>`) with anyone —
  opening it while logged in adds them to the group instantly; if they're
  not logged in yet, they're sent to register/login first and then
  dropped straight into the group.
- **History**: the last 200 messages per DM/group are loaded from SQLite
  when you open a channel.

## Project structure

```
chatweb/
  app.py                  # Flask app, routes, Socket.IO events, SQLite schema
  requirements.txt
  templates/
    index.html            # login/register (boot-screen terminal)
    chat.html             # main chat UI (sidebar + channel + composer)
  static/
    css/terminal.css       # CRT/terminal theme
    js/terminal.js         # socket wiring, DM/group logic, invite links
```

## Notes / things to harden before deploying for real

- Set a real `SECRET_KEY` env var in production (a random one is
  generated per run otherwise, which invalidates sessions on restart).
- Add rate limiting on `/api/register` and `/api/login`.
- Swap `debug=True` / `allow_unsafe_werkzeug=True` for a production
  server (e.g. gunicorn + eventlet worker) before deploying publicly.
- Add email verification if you want to confirm addresses are real.
