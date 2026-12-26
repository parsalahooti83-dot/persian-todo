import os
import sys
import tempfile
import unittest

# افزودن مسیر ریشه پروژه برای ایمپورت ماژول app
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from app import init_db, handle_request, get_db_connection


class TestTodoApplication(unittest.TestCase):
    """مجموعه ۱۴ مورد آزمون خودکار برای ارزیابی عملکرد، اعتبارسنجی، امنیت و رگرسیون سامانه"""

    def setUp(self):
        """ایجاد یک پایگاه داده موقت و ایزوله پیش از اجرای هر مورد آزمون"""
        self.db_fd, self.db_path = tempfile.mkstemp(suffix=".db")
        init_db(self.db_path)

    def tearDown(self):
        """حذف فایل پایگاه داده موقت پس از اتمام هر آزمون"""
        os.close(self.db_fd)
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def test_tc01_view_empty_task_list(self):
        """TC-01: مشاهده فهرست وظایف در حالت خالی (Positive)"""
        status, _, html = handle_request("GET", "/", db_path=self.db_path)
        self.assertEqual(status, 200)
        self.assertIn("هنوز هیچ وظیفه‌ای ثبت نشده است", html)

    def test_tc02_create_valid_task_ep(self):
        """TC-02: ایجاد وظیفه با داده‌های معتبر (Equivalence Partitioning - Valid)"""
        status, headers, _ = handle_request(
            "POST", "/add",
            form_data={"title": "مطالعه فصل آزمون نرم‌افزار", "description": "مرور تکنیک‌های جعبه سیاه"},
            db_path=self.db_path
        )
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], "/")

        _, _, html = handle_request("GET", "/", db_path=self.db_path)
        self.assertIn("مطالعه فصل آزمون نرم‌افزار", html)

    def test_tc03_create_task_empty_title_ep(self):
        """TC-03: ایجاد وظیفه با عنوان خالی (Equivalence Partitioning - Invalid)"""
        status, _, html = handle_request(
            "POST", "/add",
            form_data={"title": "", "description": "توضیح"},
            db_path=self.db_path
        )
        self.assertEqual(status, 400)
        self.assertIn("نمی‌تواند خالی", html)

    def test_tc04_create_task_whitespace_only_negative(self):
        """TC-04: ایجاد وظیفه با عنوان فقط شامل فاصله خالی (Negative / BUG-01 Regression)"""
        status, _, html = handle_request(
            "POST", "/add",
            form_data={"title": "     ", "description": ""},
            db_path=self.db_path
        )
        self.assertEqual(status, 400)
        self.assertIn("نمی‌تواند خالی", html)

    def test_tc05_bva_title_length_2_invalid(self):
        """TC-05: تحلیل مقدار مرزی پایین عنوان - ۲ کاراکتر نامعتبر (BVA Lower-1)"""
        status, _, html = handle_request(
            "POST", "/add",
            form_data={"title": "آب", "description": ""},
            db_path=self.db_path
        )
        self.assertEqual(status, 400)
        self.assertIn("حداقل ۳ کاراکتر", html)

    def test_tc06_bva_title_length_3_valid(self):
        """TC-06: تحلیل مقدار مرزی پایین عنوان - ۳ کاراکتر معتبر (BVA Lower)"""
        status, _, _ = handle_request(
            "POST", "/add",
            form_data={"title": "درس", "description": ""},
            db_path=self.db_path
        )
        self.assertEqual(status, 303)

    def test_tc07_bva_title_length_100_valid(self):
        """TC-07: تحلیل مقدار مرزی بالای عنوان - ۱۰۰ کاراکتر معتبر (BVA Upper)"""
        title_100 = "ا" * 100
        status, _, _ = handle_request(
            "POST", "/add",
            form_data={"title": title_100, "description": ""},
            db_path=self.db_path
        )
        self.assertEqual(status, 303)

    def test_tc08_bva_title_length_101_invalid(self):
        """TC-08: تحلیل مقدار مرزی بالای عنوان - ۱۰۱ کاراکتر نامعتبر (BVA Upper+1)"""
        title_101 = "ا" * 101
        status, _, html = handle_request(
            "POST", "/add",
            form_data={"title": title_101, "description": ""},
            db_path=self.db_path
        )
        self.assertEqual(status, 400)
        self.assertIn("بیشتر از ۱۰۰ کاراکتر", html)

    def test_tc09_edit_existing_task(self):
        """TC-09: ویرایش عنوان و توضیحات وظیفه موجود (Positive)"""
        handle_request("POST", "/add", form_data={"title": "عنوان اولیه", "description": "قدیمی"}, db_path=self.db_path)
        status, _, _ = handle_request(
            "POST", "/edit/1",
            form_data={"title": "عنوان ویرایش‌شده", "description": "توضیح جدید"},
            db_path=self.db_path
        )
        self.assertEqual(status, 303)
        _, _, html = handle_request("GET", "/", db_path=self.db_path)
        self.assertIn("عنوان ویرایش‌شده", html)

    def test_tc10_toggle_task_status(self):
        """TC-10: تغییر وضعیت وظیفه بین انجام‌شده و در حال انجام (State Transition)"""
        handle_request("POST", "/add", form_data={"title": "تمرین پایتون", "description": ""}, db_path=self.db_path)
        status1, _, _ = handle_request("POST", "/toggle/1", db_path=self.db_path)
        self.assertEqual(status1, 303)
        _, _, html1 = handle_request("GET", "/", db_path=self.db_path)
        self.assertIn("بازگردانی", html1)

        handle_request("POST", "/toggle/1", db_path=self.db_path)
        _, _, html2 = handle_request("GET", "/", db_path=self.db_path)
        self.assertIn("انجام شد", html2)

    def test_tc11_delete_existing_task(self):
        """TC-11: حذف وظیفه موجود از سامانه (Positive)"""
        handle_request("POST", "/add", form_data={"title": "وظیفه موقت", "description": ""}, db_path=self.db_path)
        status, _, _ = handle_request("POST", "/delete/1", db_path=self.db_path)
        self.assertEqual(status, 303)
        _, _, html = handle_request("GET", "/", db_path=self.db_path)
        self.assertNotIn("وظیفه موقت", html)

    def test_tc12_invalid_task_id_returns_404(self):
        """TC-12: مدیریت عملیات نامعتبر برای شناسه ناموجود (Negative / BUG-02 Regression)"""
        status_edit, _, html_edit = handle_request("GET", "/edit/9999", db_path=self.db_path)
        self.assertEqual(status_edit, 404)
        self.assertIn("خطای 404", html_edit)

        status_delete, _, _ = handle_request("POST", "/delete/9999", db_path=self.db_path)
        self.assertEqual(status_delete, 404)

    def test_tc13_invalid_http_method_on_delete(self):
        """TC-13: جلوگیری از حذف وظیفه با متد ناامن GET (Negative / BUG-03 Regression)"""
        handle_request("POST", "/add", form_data={"title": "وظیفه محافظت‌شده", "description": ""}, db_path=self.db_path)
        status, _, html = handle_request("GET", "/delete/1", db_path=self.db_path)
        self.assertEqual(status, 405)
        self.assertIn("خطای 405", html)

    def test_tc14_database_persistence(self):
        """TC-14: بررسی ماندگاری اطلاعات در پایگاه داده SQLite (Persistence)"""
        handle_request("POST", "/add", form_data={"title": "وظیفه ماندگار", "description": "تست دیتابیس"}, db_path=self.db_path)
        conn = get_db_connection(self.db_path)
        row = conn.execute("SELECT title, description, is_done FROM tasks WHERE id = 1").fetchone()
        conn.close()
        self.assertIsNotNone(row)
        self.assertEqual(row["title"], "وظیفه ماندگار")
        self.assertEqual(row["description"], "تست دیتابیس")
        self.assertEqual(row["is_done"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
