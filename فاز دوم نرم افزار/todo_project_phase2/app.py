import os
import re
import sqlite3
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, unquote
from jinja2 import Environment, FileSystemLoader

# مسیر پوشه قالب‌های HTML
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
env = Environment(loader=FileSystemLoader(TEMPLATE_DIR), autoescape=True)

# مسیر پیش‌فرض پایگاه داده SQLite
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "todo.db")


def get_db_connection(db_path=None):
    """ایجاد اتصال به پایگاه داده SQLite و تنظیم بازگشت ردیف‌ها به صورت دیکشنری"""
    target_db = db_path or os.environ.get("TODO_DB_PATH", DEFAULT_DB_PATH)
    conn = sqlite3.connect(target_db)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path=None):
    """ساخت جدول وظایف (tasks) در پایگاه داده در صورت عدم وجود"""
    conn = get_db_connection(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            is_done INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


def validate_task_input(title, description=""):
    """
    اعتبارسنجی داده‌های ورودی وظیفه در سمت سرور:
    - عنوان نباید خالی یا فقط شامل فاصله باشد.
    - طول عنوان باید بین ۳ تا ۱۰۰ کاراکتر باشد.
    - طول توضیحات نباید بیشتر از ۲۵۰ کاراکتر باشد.
    """
    if title is None:
        return False, "عنوان وظیفه الزامی است."

    clean_title = title.strip()
    if len(clean_title) == 0:
        return False, "عنوان وظیفه نمی‌تواند خالی یا فقط شامل فاصله باشد."

    if len(clean_title) < 3:
        return False, "عنوان وظیفه باید حداقل ۳ کاراکتر باشد."

    if len(clean_title) > 100:
        return False, "عنوان وظیفه نمی‌تواند بیشتر از ۱۰۰ کاراکتر باشد."

    clean_desc = (description or "").strip()
    if len(clean_desc) > 250:
        return False, "توضیحات وظیفه نمی‌تواند بیشتر از ۲۵۰ کاراکتر باشد."

    return True, ""


def handle_request(method, path, form_data=None, db_path=None):
    """
    مسیریاب مرکزی برنامه (Router & Controller):
    تمام درخواست‌های HTTP را پردازش کرده و خروجی (کد وضعیت، هدرها، محتوای HTML) را برمی‌گرداند.
    جدا کردن این تابع باعث می‌شود اجرای آزمون‌های خودکار بسیار سریع و دقیق باشد.
    """
    form_data = form_data or {}

    # ۱. صفحه اصلی: مشاهده فهرست وظایف (GET /)
    if path == "/":
        if method != "GET":
            return render_error(405, "متد درخواست برای صفحه اصلی مجاز نیست.")
        conn = get_db_connection(db_path)
        tasks = conn.execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()
        conn.close()
        template = env.get_template("index.html")
        return 200, {}, template.render(tasks=tasks, error=None, success=None)

    # ۲. افزودن وظیفه جدید (POST /add)
    if path == "/add":
        if method != "POST":
            return render_error(405, "برای افزودن وظیفه فقط متد POST مجاز است.")
        title = form_data.get("title", "")
        description = form_data.get("description", "")

        is_valid, error_msg = validate_task_input(title, description)
        conn = get_db_connection(db_path)
        if not is_valid:
            tasks = conn.execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()
            conn.close()
            template = env.get_template("index.html")
            return 400, {}, template.render(tasks=tasks, error=error_msg, success=None)

        conn.execute(
            "INSERT INTO tasks (title, description, is_done) VALUES (?, ?, 0)",
            (title.strip(), (description or "").strip())
        )
        conn.commit()
        conn.close()
        return 303, {"Location": "/"}, ""

    # ۳. ویرایش وظیفه (GET و POST روی /edit/<id>)
    edit_match = re.fullmatch(r"/edit/(\d+)", path)
    if edit_match:
        task_id = int(edit_match.group(1))
        conn = get_db_connection(db_path)
        task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()

        if task is None:
            conn.close()
            return render_error(404, "وظیفه مورد نظر برای ویرایش یافت نشد.")

        if method == "GET":
            conn.close()
            template = env.get_template("edit.html")
            return 200, {}, template.render(task=task, error=None)

        if method == "POST":
            title = form_data.get("title", "")
            description = form_data.get("description", "")
            is_valid, error_msg = validate_task_input(title, description)
            if not is_valid:
                conn.close()
                template = env.get_template("edit.html")
                return 400, {}, template.render(task=task, error=error_msg)

            conn.execute(
                "UPDATE tasks SET title = ?, description = ? WHERE id = ?",
                (title.strip(), (description or "").strip(), task_id)
            )
            conn.commit()
            conn.close()
            return 303, {"Location": "/"}, ""

        conn.close()
        return render_error(405, "متد درخواست مجاز نیست.")

    # ۴. تغییر وضعیت وظیفه (POST /toggle/<id>)
    toggle_match = re.fullmatch(r"/toggle/(\d+)", path)
    if toggle_match:
        if method != "POST":
            return render_error(405, "برای تغییر وضعیت فقط متد POST مجاز است.")
        task_id = int(toggle_match.group(1))
        conn = get_db_connection(db_path)
        task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()

        if task is None:
            conn.close()
            return render_error(404, "وظیفه مورد نظر یافت نشد.")

        new_status = 0 if task["is_done"] == 1 else 1
        conn.execute("UPDATE tasks SET is_done = ? WHERE id = ?", (new_status, task_id))
        conn.commit()
        conn.close()
        return 303, {"Location": "/"}, ""

    # ۵. حذف وظیفه (POST /delete/<id>)
    delete_match = re.fullmatch(r"/delete/(\d+)", path)
    if delete_match:
        if method != "POST":
            return render_error(405, "برای حذف وظیفه فقط متد POST مجاز است (امنیت عملیات).")
        task_id = int(delete_match.group(1))
        conn = get_db_connection(db_path)
        task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()

        if task is None:
            conn.close()
            return render_error(404, "وظیفه مورد نظر برای حذف یافت نشد.")

        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
        conn.close()
        return 303, {"Location": "/"}, ""

    # سایر مسیرهای نامعتبر
    return render_error(404, "صفحه یا عملیات مورد نظر یافت نشد (خطای 404).")


def render_error(status_code, message):
    """نمایش صفحه خطای فارسی با کد وضعیت HTTP مناسب"""
    template = env.get_template("error.html")
    return status_code, {}, template.render(status_code=status_code, message=message)


class TodoHTTPRequestHandler(BaseHTTPRequestHandler):
    """مدیریت درخواست‌های مرورگر و ارسال به تابع handle_request"""

    def _send_response(self, status_code, headers, body):
        self.send_response(status_code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        for key, val in headers.items():
            self.send_header(key, val)
        self.end_headers()
        if body:
            self.wfile.write(body.encode("utf-8"))

    def do_GET(self):
        clean_path = unquote(self.path.split("?")[0])
        status, headers, body = handle_request("GET", clean_path)
        self._send_response(status, headers, body)

    def do_POST(self):
        clean_path = unquote(self.path.split("?")[0])
        content_length = int(self.headers.get("Content-Length", 0))
        raw_body = self.rfile.read(content_length).decode("utf-8")
        parsed = parse_qs(raw_body, keep_blank_values=True)
        form_data = {k: v[0] for k, v in parsed.items()}
        status, headers, body = handle_request("POST", clean_path, form_data=form_data)
        self._send_response(status, headers, body)


if __name__ == "__main__":
    init_db()
    server_address = ("127.0.0.1", 8000)
    httpd = HTTPServer(server_address, TodoHTTPRequestHandler)
    print("سرور اجرا شد! در مرورگر باز کنید: http://127.0.0.1:8000")
    httpd.serve_forever()
