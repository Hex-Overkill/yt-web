import os
import sqlite3
from datetime import datetime
from functools import wraps
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, abort, send_from_directory
)
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.urandom(24).hex()

# ── Configuration ──────────────────────────────────────────────────────────
UPLOAD_FOLDER = os.path.join(app.root_path, 'static', 'uploads')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'svg'}
MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH

# ── Admin credentials ──────────────────────────────────────────────────────
ADMIN_USERNAME = 'admin'
ADMIN_PASSWORD = 'AndroReaper#2026'

# ── Database helpers ───────────────────────────────────────────────────────
DB_PATH = os.path.join(app.root_path, 'database.db')


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    conn = get_db()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS posts (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            title       TEXT    NOT NULL,
            caption     TEXT    DEFAULT '',
            image_path  TEXT    DEFAULT NULL,
            link_url    TEXT    DEFAULT NULL,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()


def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# ── Auth decorator ─────────────────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('logged_in'):
            flash('Please log in first.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


# ── Public routes ──────────────────────────────────────────────────────────

@app.route('/')
def index():
    """Public feed — shows all posts newest-first."""
    conn = get_db()
    posts = conn.execute(
        'SELECT * FROM posts ORDER BY created_at DESC'
    ).fetchall()
    conn.close()
    return render_template('index.html', posts=posts)


@app.route('/post/<int:post_id>')
def view_post(post_id):
    conn = get_db()
    post = conn.execute(
        'SELECT * FROM posts WHERE id = ?', (post_id,)
    ).fetchone()
    conn.close()
    if post is None:
        abort(404)
    return render_template('view_post.html', post=post)


# ── Admin routes ───────────────────────────────────────────────────────────

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session['logged_in'] = True
            session['username'] = username
            flash('Welcome back, Admin.', 'success')
            return redirect(url_for('admin_dashboard'))
        flash('Invalid credentials.', 'danger')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out.', 'info')
    return redirect(url_for('index'))


@app.route('/admin')
@login_required
def admin_dashboard():
    conn = get_db()
    posts = conn.execute(
        'SELECT * FROM posts ORDER BY created_at DESC'
    ).fetchall()
    conn.close()
    return render_template('admin.html', posts=posts)


# ── Post creation (admin only) ─────────────────────────────────────────────

@app.route('/admin/create', methods=['GET', 'POST'])
@login_required
def create_post():
    if request.method == 'POST':
        title   = request.form.get('title', '').strip()
        caption = request.form.get('caption', '').strip()
        link    = request.form.get('link_url', '').strip()
        file    = request.files.get('image')

        # ── Validation ─────────────────────────────────────────────────
        if not title:
            flash('Title is required.', 'danger')
            return render_template('create_post.html')

        image_path = None
        if file and file.filename:
            if allowed_file(file.filename):
                fname = secure_filename(file.filename)
                # Prefix timestamp to avoid collisions
                unique_name = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{fname}"
                file.save(os.path.join(UPLOAD_FOLDER, unique_name))
                image_path = f'uploads/{unique_name}'
            else:
                flash('File type not allowed. Use: png, jpg, jpeg, gif, webp, bmp, svg', 'danger')
                return render_template('create_post.html')

        # ── Insert into DB ─────────────────────────────────────────────
        conn = get_db()
        conn.execute(
            'INSERT INTO posts (title, caption, image_path, link_url) VALUES (?, ?, ?, ?)',
            (title, caption, image_path, link or None)
        )
        conn.commit()
        conn.close()

        flash('Post created!', 'success')
        return redirect(url_for('admin_dashboard'))

    return render_template('create_post.html')


# ── Delete post (admin only) ───────────────────────────────────────────────

@app.route('/admin/delete/<int:post_id>', methods=['POST'])
@login_required
def delete_post(post_id):
    conn = get_db()
    post = conn.execute(
        'SELECT image_path FROM posts WHERE id = ?', (post_id,)
    ).fetchone()
    if post:
        # Remove image file from disk
        if post['image_path']:
            disk_path = os.path.join(app.root_path, 'static', post['image_path'])
            if os.path.exists(disk_path):
                os.remove(disk_path)
        conn.execute('DELETE FROM posts WHERE id = ?', (post_id,))
        conn.commit()
        flash('Post deleted.', 'info')
    conn.close()
    return redirect(url_for('admin_dashboard'))


# ── Serve uploaded files (optional safety net) ─────────────────────────────

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)


# ── Bootstrap ──────────────────────────────────────────────────────────────

if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)
