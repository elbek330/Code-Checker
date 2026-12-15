import os, sqlite3, secrets
from datetime import datetime
from functools import wraps
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE = Path(__file__).resolve().parent
UPLOAD_DIR = BASE / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
DB_PATH = BASE / "site.db"
ALLOWED_EXTENSIONS = {"py", "js", "html", "css", "java", "cpp", "c", "txt", "sql", "php"}
MAX_BYTES = 2 * 1024 * 1024

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))
app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id TEXT UNIQUE NOT NULL,
            display_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('student','teacher')),
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id TEXT UNIQUE NOT NULL,
            display_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS teacher_invites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key_hash TEXT UNIQUE NOT NULL,
            created_by INTEGER NOT NULL REFERENCES admins(id),
            created_at TEXT NOT NULL,
            used_by INTEGER REFERENCES users(id),
            used_at TEXT,
            revoked INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL REFERENCES users(id),
            filename TEXT NOT NULL,
            stored_name TEXT NOT NULL,
            note TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending',
            stars INTEGER,
            feedback TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            reviewed_at TEXT
        );
        """)
init_db()

def bootstrap_admin():
    # Birinchi bosh admin faqat server muhit o‘zgaruvchilari berilganda yaratiladi.
    telegram_id = os.environ.get("ADMIN_TELEGRAM_ID", "").strip()
    password = os.environ.get("ADMIN_PASSWORD", "")
    if not telegram_id or not password:
        return
    if len(password) < 12:
        raise RuntimeError("ADMIN_PASSWORD kamida 12 belgidan iborat bo‘lsin.")
    with db() as con:
        exists = con.execute("SELECT id FROM admins WHERE telegram_id=?", (telegram_id,)).fetchone()
        if not exists:
            con.execute(
                "INSERT INTO admins(telegram_id,display_name,password_hash,created_at) VALUES(?,?,?,?)",
                (telegram_id, os.environ.get("ADMIN_NAME", "Bosh administrator"),
                 generate_password_hash(password), datetime.now().isoformat(timespec="seconds"))
            )

bootstrap_admin()

def current_user():
    with db() as con:
        if "admin_id" in session:
            return con.execute(
                "SELECT id, telegram_id, display_name, 'admin' AS role, created_at FROM admins WHERE id=?",
                (session["admin_id"],)
            ).fetchone()
        if "user_id" in session:
            return con.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    return None

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return redirect(url_for("login"))
        if user["role"] != "admin":
            abort(403)
        return fn(*args, **kwargs)
    return wrapper

def teacher_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return redirect(url_for("login"))
        if user["role"] != "teacher":
            abort(403)
        return fn(*args, **kwargs)
    return wrapper

def allowed_file(name):
    return "." in name and name.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

@app.context_processor
def inject_user():
    return {"me": current_user()}

@app.route("/")
def home():
    with db() as con:
        leaders = con.execute("""
            SELECT u.display_name, COALESCE(SUM(s.stars),0) AS points,
                   COUNT(s.id) AS accepted
            FROM users u LEFT JOIN submissions s
              ON s.student_id=u.id AND s.status='accepted'
              AND s.reviewed_at >= ?
            WHERE u.role='student'
            GROUP BY u.id ORDER BY points DESC, accepted DESC, u.display_name LIMIT 10
        """, (datetime.now().strftime("%Y-%m-01"),)).fetchall()
        totals = con.execute("""
            SELECT COUNT(*) AS submissions,
              SUM(CASE WHEN status='accepted' THEN 1 ELSE 0 END) AS accepted
            FROM submissions
        """).fetchone()
    return render_template("home.html", leaders=leaders, totals=totals)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        telegram_id = request.form.get("telegram_id", "").strip()
        name = request.form.get("display_name", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "student")
        setup_key = request.form.get("teacher_key", "")
        if not telegram_id.isdigit() or len(telegram_id) < 5 or len(telegram_id) > 20:
            flash("Telegram ID faqat raqamlardan iborat bo‘lishi kerak.", "error")
        elif not name or len(name) > 60 or len(password) < 8:
            flash("Ism kiriting va kamida 8 belgili parol tanlang.", "error")
        elif role not in ("student", "teacher"):
            flash("Noto‘g‘ri rol.", "error")
        elif role == "teacher" and not setup_key:
            flash("O‘qituvchi uchun bosh admin bergan maxsus kalit kerak.", "error")
        else:
            try:
                with db() as con:
                    if role == "teacher":
                        invite = con.execute(
                            "SELECT * FROM teacher_invites WHERE revoked=0 AND used_by IS NULL"
                        ).fetchall()
                        matched = next((item for item in invite if check_password_hash(item["key_hash"], setup_key)), None)
                        if not matched:
                            flash("Maxsus kalit noto‘g‘ri, ishlatilgan yoki bekor qilingan.", "error")
                            return render_template("register.html")
                    cur = con.execute(
                        "INSERT INTO users(telegram_id,display_name,password_hash,role,created_at) VALUES(?,?,?,?,?)",
                        (telegram_id, name, generate_password_hash(password), role, datetime.now().isoformat(timespec="seconds"))
                    )
                    if role == "teacher":
                        con.execute(
                            "UPDATE teacher_invites SET used_by=?, used_at=? WHERE id=? AND used_by IS NULL AND revoked=0",
                            (cur.lastrowid, datetime.now().isoformat(timespec="seconds"), matched["id"])
                        )
                    session.clear()
                    session["user_id"] = cur.lastrowid
                return redirect(url_for("dashboard"))
            except sqlite3.IntegrityError:
                flash("Bu Telegram ID avval ro‘yxatdan o‘tgan.", "error")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        telegram_id = request.form.get("telegram_id", "").strip()
        password = request.form.get("password", "")
        with db() as con:
            admin = con.execute("SELECT * FROM admins WHERE telegram_id=?", (telegram_id,)).fetchone()
            user = con.execute("SELECT * FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
        if admin and check_password_hash(admin["password_hash"], password):
            session.clear()
            session["admin_id"] = admin["id"]
            return redirect(url_for("admin_panel"))
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("dashboard"))
        flash("Telegram ID yoki parol xato.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    if user["role"] == "admin":
        return redirect(url_for("admin_panel"))
    with db() as con:
        if user["role"] == "teacher":
            submissions = con.execute("""
                SELECT s.*, u.display_name, u.telegram_id FROM submissions s
                JOIN users u ON u.id=s.student_id ORDER BY
                CASE s.status WHEN 'pending' THEN 0 ELSE 1 END, s.created_at DESC
            """).fetchall()
            return render_template("teacher.html", submissions=submissions)
        submissions = con.execute(
            "SELECT * FROM submissions WHERE student_id=? ORDER BY created_at DESC",
            (user["id"],)
        ).fetchall()
        score = con.execute(
            "SELECT COALESCE(SUM(stars),0) FROM submissions WHERE student_id=? AND status='accepted'",
            (user["id"],)
        ).fetchone()[0]
    return render_template("student.html", submissions=submissions, score=score)

@app.route("/admin")
@admin_required
def admin_panel():
    with db() as con:
        invites = con.execute("""
            SELECT i.*, u.display_name AS used_name, u.telegram_id AS used_telegram
            FROM teacher_invites i
            LEFT JOIN users u ON u.id=i.used_by
            ORDER BY i.created_at DESC
        """).fetchall()
        teachers = con.execute(
            "SELECT id,display_name,telegram_id,created_at FROM users WHERE role='teacher' ORDER BY created_at DESC"
        ).fetchall()
    new_key = session.pop("new_teacher_key", None)
    return render_template("admin.html", invites=invites, teachers=teachers, new_key=new_key)

@app.route("/admin/create-key", methods=["POST"])
@admin_required
def create_teacher_key():
    key = "USTOZ-" + secrets.token_urlsafe(12)
    user = current_user()
    with db() as con:
        con.execute(
            "INSERT INTO teacher_invites(key_hash,created_by,created_at) VALUES(?,?,?)",
            (generate_password_hash(key), user["id"], datetime.now().isoformat(timespec="seconds"))
        )
    session["new_teacher_key"] = key
    flash("Yangi o‘qituvchi kaliti yaratildi. Uni hozir nusxalab oling.", "success")
    return redirect(url_for("admin_panel"))

@app.route("/admin/revoke/<int:invite_id>", methods=["POST"])
@admin_required
def revoke_teacher_key(invite_id):
    with db() as con:
        con.execute(
            "UPDATE teacher_invites SET revoked=1 WHERE id=? AND used_by IS NULL",
            (invite_id,)
        )
    flash("Ishlatilmagan kalit bekor qilindi.", "success")
    return redirect(url_for("admin_panel"))

@app.route("/submit", methods=["POST"])
@login_required
def submit():
    user = current_user()
    if user["role"] != "student":
        abort(403)
    file = request.files.get("codefile")
    note = request.form.get("note", "").strip()[:500]
    if not file or not file.filename:
        flash("Yuklash uchun kod faylini tanlang.", "error")
        return redirect(url_for("dashboard"))
    filename = secure_filename(file.filename)
    if not allowed_file(filename):
        flash("Bu fayl turi qo‘llab-quvvatlanmaydi.", "error")
        return redirect(url_for("dashboard"))
    stored = secrets.token_hex(16) + "_" + filename
    file.save(UPLOAD_DIR / stored)
    with db() as con:
        con.execute("""INSERT INTO submissions(student_id,filename,stored_name,note,created_at)
                       VALUES(?,?,?,?,?)""",
                    (user["id"], filename, stored, note, datetime.now().isoformat(timespec="seconds")))
    flash("Kodingiz o‘qituvchiga yuborildi.", "success")
    return redirect(url_for("dashboard"))

@app.route("/review/<int:submission_id>", methods=["POST"])
@teacher_required
def review(submission_id):
    action = request.form.get("action")
    feedback = request.form.get("feedback", "").strip()[:1000]
    stars = request.form.get("stars", type=int)
    if action == "accept" and stars in range(1, 6):
        status = "accepted"
    elif action == "reject":
        status, stars = "rejected", None
    else:
        flash("Qabul qilish uchun 1 dan 5 gacha yulduz tanlang.", "error")
        return redirect(url_for("dashboard"))
    with db() as con:
        row = con.execute("SELECT id FROM submissions WHERE id=?", (submission_id,)).fetchone()
        if not row:
            abort(404)
        con.execute("""UPDATE submissions SET status=?, stars=?, feedback=?, reviewed_at=?
                       WHERE id=?""",
                    (status, stars, feedback, datetime.now().isoformat(timespec="seconds"), submission_id))
    flash("Tekshiruv natijasi saqlandi.", "success")
    return redirect(url_for("dashboard"))

@app.route("/download/<int:submission_id>")
@teacher_required
def download(submission_id):
    with db() as con:
        row = con.execute("SELECT stored_name,filename FROM submissions WHERE id=?", (submission_id,)).fetchone()
    if not row:
        abort(404)
    return send_from_directory(UPLOAD_DIR, row["stored_name"], as_attachment=True, download_name=row["filename"])

@app.errorhandler(403)
def forbidden(_):
    return render_template("message.html", title="Ruxsat yo‘q", message="Bu sahifaga kirish uchun tegishli rol kerak."), 403

@app.errorhandler(413)
def too_large(_):
    return render_template("message.html", title="Fayl juda katta", message="Fayl hajmi 2 MB dan oshmasligi kerak."), 413

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
