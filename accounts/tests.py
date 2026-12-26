import re
from io import BytesIO, StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from openpyxl import load_workbook

from accounts.owner import GROUP
from api.urls import urlpatterns
from exams.models import (WordNativeMonitoring, WordNativeScanResult, WordNativeScanSession,
                          WordNativeTest, WordNativeVariant)
from telegram_app.models import AllowedUser
from telegram_app.tests import signed_data

PASSWORD = "Qalam-2026"


@override_settings(ACCOUNTS=True)
class AccountTests(TestCase):
    def setUp(self):
        cache.clear()
        create = get_user_model().objects.create_user
        self.a, self.b = create("ali", password=PASSWORD), create("vali", password=PASSWORD)
        self.monitoring = WordNativeMonitoring.objects.create(title="Maxfiy", owner=self.a)
        self.test = WordNativeTest.objects.create(title="Maxfiy test", owner=self.a, monitoring=self.monitoring,
                                                  original_file="word_native/originals/a.docx")
        self.variant = WordNativeVariant.objects.create(native_test=self.test, variant_number=1,
                                                        docx_file="word_native/variants/a.docx")
        self.session = WordNativeScanSession.objects.create(native_test=self.test)
        self.result = WordNativeScanResult.objects.create(session=self.session, variant=self.variant,
                                                          file_name="a.jpg", student_first_name="Oquvchi")

    def paths(self):
        ids = {"test_id": self.test.pk, "variant_id": self.variant.pk, "session_id": self.session.pk,
               "result_id": self.result.pk, "monitoring_id": self.monitoring.pk, "question_number": 1}
        for pattern in urlpatterns:
            route = str(pattern.pattern)
            if "<" in route:
                yield "/api/" + re.sub(r"<\w+:(\w+)>", lambda m: str(ids[m[1]]), route)

    def test_anonymous_sees_nothing(self):
        for path in (*self.paths(), "/api/word-native/tests/", "/media/word_native/variants/a.docx"):
            self.assertEqual(self.client.get(path).status_code, 401, path)
        response = self.client.get("/django/dashboard/")
        self.assertRedirects(response, "/accounts/login/", fetch_redirect_response=False)

    def test_other_account_cannot_reach_any_object(self):
        self.client.force_login(self.b)
        self.assertEqual(self.client.get("/api/word-native/tests/").json(), [])
        self.assertEqual(self.client.get("/api/word-native/monitorings/").json(), [])
        checked = 0
        for path in self.paths():
            for method in ("get", "post", "patch", "delete"):
                body = {"answer": "A", "student_full_name": "X", "title": "X"}
                kwargs = {"content_type": "application/json"} if method in ("patch", "delete") else {}
                response = getattr(self.client, method)(path, body if method != "delete" else None, **kwargs)
                self.assertIn(response.status_code, (400, 404, 405, 415), f"{method} {path}")
                self.assertNotIn(b"Maxfiy", response.content)
                self.assertNotIn(b"Oquvchi", response.content)
                checked += response.status_code == 404
        self.assertGreater(checked, 20)
        self.test.refresh_from_db()
        self.result.refresh_from_db()
        self.assertEqual((self.test.title, self.result.student_first_name), ("Maxfiy test", "Oquvchi"))

    def test_other_account_cannot_attach_to_foreign_monitoring(self):
        from exams.scope import owned_by
        from exams.services.monitoring import resolve_monitoring
        with owned_by(self.b.pk), self.assertRaises(ValueError):
            resolve_monitoring(self.monitoring.pk)

    def test_owner_sees_own_and_new_objects_get_owner(self):
        self.client.force_login(self.a)
        self.assertEqual(len(self.client.get("/api/word-native/tests/").json()), 1)
        self.assertEqual(self.client.get(f"/api/word-native/check-sessions/{self.session.pk}/").status_code, 200)
        created = self.client.post("/api/word-native/monitorings/", {"title": "Yangi"}).json()
        self.assertEqual(WordNativeMonitoring.objects.get(pk=created["id"]).owner, self.a)

    def test_media_and_old_pages_are_closed_to_others(self):
        self.client.force_login(self.b)
        for path in ("/media/word_native/variants/a.docx", "/admin/", "/django/dashboard/",
                     f"/django/dashboard/native-tests/{self.test.pk}/"):
            self.assertEqual(self.client.get(path).status_code, 404, path)

    def register(self, **extra):
        return self.client.post("/accounts/register/", {
            "full_name": "Hasan Aliyev", "username": "Hasan", "password": PASSWORD, "password2": PASSWORD, **extra})

    def test_register_login_logout(self):
        self.assertEqual(self.register().status_code, 302)
        self.assertEqual(self.client.get("/accounts/me/").json()["name"], "Hasan Aliyev")
        self.assertFalse(get_user_model().objects.get(username="hasan").is_staff)
        self.client.post("/accounts/logout/")
        self.assertEqual(self.client.get("/api/word-native/tests/").status_code, 401)
        bad = self.client.post("/accounts/login/", {"username": "hasan", "password": "xato"})
        self.assertEqual(bad.status_code, 400)
        good = self.client.post("/accounts/login/", {"username": "HASAN", "password": PASSWORD})
        self.assertEqual(good.status_code, 302)

    def test_register_rejects_bad_input(self):
        for extra in ({"username": "ALI"}, {"username": "a b"}, {"password": "12345678", "password2": "12345678"},
                      {"password2": "boshqa"}, {"full_name": ""}):
            self.assertEqual(self.register(**extra).status_code, 400, extra)
        self.assertEqual(get_user_model().objects.count(), 2)

    def test_login_is_throttled(self):
        for _ in range(10):
            self.client.post("/accounts/login/", {"username": "ali", "password": "xato"})
        response = self.client.post("/accounts/login/", {"username": "ali", "password": PASSWORD})
        self.assertEqual(response.status_code, 429)

    def test_csrf_is_enforced(self):
        client = self.client_class(enforce_csrf_checks=True)
        client.force_login(self.a)
        self.assertEqual(client.post("/api/word-native/monitorings/", {"title": "X"}).status_code, 403)
        self.assertEqual(client.post("/accounts/login/", {"username": "ali"}).status_code, 403)

    def test_ensure_owner_takes_old_tests(self):
        old = WordNativeTest.objects.create(title="Eski", original_file="x.docx")
        self.assertIsNone(old.owner)
        AllowedUser.objects.create(user_id=5)
        with patch.dict("os.environ", {"SITE_USERNAME": "ustoz", "SITE_PASSWORD": "parol", "TELEGRAM_ALLOWED_IDS": "6"}):
            call_command("ensure_owner", stdout=StringIO())
        old.refresh_from_db()
        self.test.refresh_from_db()
        self.assertEqual((old.owner.username, self.test.owner), ("ustoz", self.a))
        # Egasi loginini o'zgartirsa ham qayta ishga tushirish yangi hisob ochmaydi.
        get_user_model().objects.filter(pk=old.owner_id).update(username="yangi_login")
        with patch.dict("os.environ", {"SITE_USERNAME": "ustoz", "SITE_PASSWORD": "parol", "TELEGRAM_ALLOWED_IDS": ""}):
            call_command("ensure_owner", stdout=StringIO())
        self.assertFalse(get_user_model().objects.filter(username="ustoz").exists())
        self.assertEqual(WordNativeTest.objects.create(title="Lokal", original_file="y.docx").owner, old.owner)
        self.assertEqual(AllowedUser.objects.filter(account=old.owner).count(), 2)


    def make_owner(self, user):
        user.groups.add(Group.objects.get_or_create(name=GROUP)[0])

    def test_only_owner_deletes_accounts(self):
        url = f"/accounts/users/{self.a.pk}/delete/"
        self.client.force_login(self.b)
        self.assertEqual(self.client.post(url, {"tests": 1}).status_code, 404)
        self.make_owner(self.b)
        own = WordNativeTest.objects.create(title="Egasiniki", owner=self.b, original_file="b.docx")
        self.assertEqual(self.client.post(f"/accounts/users/{self.b.pk}/delete/", {"tests": 1}).status_code, 400)
        self.assertEqual(self.client.post(url, {"tests": 5}).status_code, 409)
        row = next(u for u in self.client.get("/accounts/users/").json()["users"] if u["id"] == self.a.pk)
        self.assertEqual((row["tests"], row["scans"]), (1, 1))
        self.assertEqual(self.client.post(url, {"tests": 1}).status_code, 200)
        self.assertFalse(get_user_model().objects.filter(pk=self.a.pk).exists())
        self.assertEqual(list(WordNativeTest.objects.all()), [own])
        self.assertFalse(WordNativeMonitoring.objects.exists())

    @override_settings(ACCOUNTS=False, ALLOWED_HOSTS=["*"])
    def test_local_mode_shows_only_owners_tests(self):
        self.make_owner(self.b)
        WordNativeTest.objects.create(title="Egasiniki", owner=self.b, original_file="b.docx")
        local = {"HTTP_HOST": "localhost:8000"}
        self.assertEqual([t["title"] for t in self.client.get("/api/word-native/tests/", **local).json()], ["Egasiniki"])
        for path in (f"tests/{self.test.pk}/", f"variants/{self.variant.pk}/download/", f"tests/{self.test.pk}/backup/",
                     f"check-sessions/{self.session.pk}/"):
            self.assertEqual(self.client.get("/api/word-native/" + path, **local).status_code, 404, path)
        self.assertTrue(self.client.get("/accounts/me/", **local).json()["owner"])
        rows = {u["username"]: u for u in self.client.get("/accounts/users/", **local).json()["users"]}
        self.assertEqual((rows["ali"]["tests"], rows["ali"]["variants"], rows["vali"]["you"]), (1, 1, True))
        for outside in ({"HTTP_HOST": "192.168.1.5:8000"}, {**local, "HTTP_CF_CONNECTING_IP": "5.5.5.5"},
                        {**local, "HTTP_ORIGIN": "https://begona.uz"}, {**local, "REMOTE_ADDR": "192.168.1.7"}):
            self.assertEqual(self.client.get("/accounts/users/", **outside).status_code, 404)
        url = f"/accounts/users/{self.a.pk}/delete/"
        self.assertEqual(self.client.post(url, {"tests": 1}, **local, HTTP_ORIGIN="https://begona.uz").status_code, 404)
        self.assertEqual(self.client.post(url, {"tests": 1}, **local).status_code, 200)

    def test_users_page_is_only_for_owner(self):
        self.assertEqual(self.client.get("/accounts/users/").status_code, 404)
        self.client.force_login(self.b)
        self.assertEqual(self.client.get("/accounts/users/").status_code, 404)
        self.assertFalse(self.client.get("/accounts/me/").json()["owner"])
        self.make_owner(self.b)
        rows = {u["username"]: u for u in self.client.get("/accounts/users/").json()["users"]}
        self.assertEqual((rows["ali"]["tests"], rows["vali"]["tests"]), (1, 0))
        self.assertIsNotNone(rows["vali"]["last_seen"])
        self.assertIsNone(rows["ali"]["last_seen"])
        # Egasi ro'yxatni ko'radi, lekin birovning testini emas.
        self.assertEqual(self.client.get(f"/api/word-native/tests/{self.test.pk}/").status_code, 404)

    def test_start_data_takes_accounts_and_one_monitoring(self):
        import os
        import tempfile
        from docx import Document
        from django.core.management.base import CommandError
        self.make_owner(self.b)
        AllowedUser.objects.create(user_id=77, account=self.a)
        word = BytesIO()
        Document().save(word)
        with tempfile.TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder, ACCOUNTS=False):
            from django.core.files.base import ContentFile
            mine = WordNativeMonitoring.objects.create(title="Oxirgi", owner=self.b)
            test = WordNativeTest(title="5-sinf", owner=self.b, monitoring=mine, question_count=1)
            test.original_file.save("asl.docx", ContentFile(word.getvalue()), save=False)
            test.save()
            variant = WordNativeVariant(native_test=test, variant_number=1, answer_key={"1": "B"},
                                        answer_rows=[{"question_number": 1, "correct_answer": "B"}])
            variant.docx_file.save("v.docx", ContentFile(word.getvalue()), save=False)
            variant.save()
            WordNativeScanResult.objects.create(session=WordNativeScanSession.objects.create(native_test=test),
                                                variant=variant, file_name="b.jpg", student_first_name="Oquvchi")
            path = os.path.join(folder, "start.zip")
            call_command("start_data", "export", path, monitoring=mine.pk, stdout=StringIO())
            with self.assertRaises(CommandError):
                call_command("start_data", "import", path, stdout=StringIO())
            WordNativeTest.objects.all().delete()
            WordNativeMonitoring.objects.all().delete()
            get_user_model().objects.all().delete()
            with patch.dict("os.environ", {"SITE_USERNAME": "vali", "SITE_PASSWORD": "", "TELEGRAM_ALLOWED_IDS": ""}):
                call_command("ensure_owner", stdout=StringIO())
            call_command("start_data", "import", path, stdout=StringIO())
        restored = WordNativeTest.objects.get()
        self.assertEqual((restored.title, restored.owner.username, restored.monitoring.title), ("5-sinf", "vali", "Oxirgi"))
        self.assertEqual(restored.created_at, test.created_at)
        self.assertEqual(restored.variants.get().answer_key, {"1": "B"})
        self.assertFalse(WordNativeScanResult.objects.exists())
        self.assertEqual(AllowedUser.objects.get(user_id=77).account.username, "ali")
        for name, is_main in (("ali", False), ("vali", True)):
            client = self.client_class()
            self.assertEqual(client.post("/accounts/login/", {"username": name, "password": PASSWORD}).status_code, 302)
            self.assertEqual(client.get("/accounts/me/").json()["owner"], is_main)

    def test_remote_list_needs_key(self):
        self.make_owner(self.b)
        key, url = "k" * 40, "/accounts/api/users/"
        good = {"secure": True, "HTTP_AUTHORIZATION": f"Bearer {key}"}
        self.assertEqual(self.client.get(url, secure=True, HTTP_AUTHORIZATION="Bearer ").status_code, 404)
        with patch.dict("os.environ", {"ADMIN_API_KEY": "qisqa"}):
            self.assertEqual(self.client.get(url, secure=True, HTTP_AUTHORIZATION="Bearer qisqa").status_code, 404)
        with patch.dict("os.environ", {"ADMIN_API_KEY": key}):
            self.client.force_login(self.b)
            for bad in ({"secure": True}, {**good, "HTTP_AUTHORIZATION": "Bearer " + "x" * 40}, {**good, "secure": False}):
                self.assertEqual(self.client.get(url, **bad).status_code, 404)
            client = self.client_class(enforce_csrf_checks=True)
            answer = client.get(url, **good)
            rows = {u["username"]: u for u in answer.json()["users"]}
            self.assertEqual((rows["ali"]["tests"], rows["vali"]["you"]), (1, True))
            self.assertNotContains(answer, "Maxfiy")
            self.assertEqual(client.post(f"{url}{self.b.pk}/delete/", {"tests": 0}, **good).status_code, 400)
            self.assertEqual(client.post(f"{url}{self.a.pk}/delete/", {"tests": 9}, **good).status_code, 409)
            self.assertEqual(client.get(f"{url}{self.a.pk}/delete/", **good).status_code, 405)
            self.assertEqual(client.post(f"{url}{self.a.pk}/delete/", {"tests": 1}, **good).status_code, 200)
        self.assertFalse(get_user_model().objects.filter(pk=self.a.pk).exists())

    def test_tests_come_from_server(self):
        """Server va localhost shu bazada ikki egasi bilan: vali serverda, "uy" localhostda."""
        import tempfile
        from docx import Document
        from django.core.files.base import ContentFile
        from accounts import remote, sync
        from accounts.models import ServerTest
        self.make_owner(self.b)
        home = get_user_model().objects.create_user("uy")
        word = BytesIO()
        Document().save(word)

        def create(title, owner, monitoring=None):
            test = WordNativeTest(title=title, owner=owner, monitoring=monitoring, question_count=1)
            test.original_file.save("asl.docx", ContentFile(word.getvalue()), save=False)
            test.save()
            variant = WordNativeVariant(native_test=test, variant_number=1, answer_key={"1": "B"},
                                        answer_rows=[{"question_number": 1, "correct_answer": "B"}])
            variant.docx_file.save("v.docx", ContentFile(word.getvalue()), save=False)
            variant.save()
            return test

        key = {"secure": True, "HTTP_AUTHORIZATION": "Bearer " + "k" * 40}

        def call(path, data=None, raw=False):
            answer = self.client.get(path, **key)
            return answer.status_code, answer.content if raw else answer.json()

        with tempfile.TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder), \
                patch.dict("os.environ", {"ADMIN_API_KEY": "k" * 40}), patch.object(remote, "call", call):
            seeded = create("Boshlang'ich", self.b)
            original = create("Localhostniki", home)
            WordNativeTest.objects.filter(pk=original.pk).update(created_at=seeded.created_at)
            new = create("Botda tuzilgan", self.b)
            self.assertEqual(self.client.get(f"/accounts/api/tests/{self.test.pk}/", **key).status_code, 404)
            self.assertEqual(self.client.get("/accounts/api/tests/").status_code, 404)
            zero = {"added": 0, "updated": 0, "failed": 0, "remaining": 0}
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(sync.pull(home), {**zero, "added": 1})
            self.assertEqual(sync.pull(home), zero)
            copy = ServerTest.objects.get(remote_id=new.pk).test
            self.assertEqual((copy.owner, copy.monitoring.title, copy.created_at), (home, sync.NO_MONITORING, new.created_at))
            session = WordNativeScanSession.objects.create(native_test=copy)
            result = WordNativeScanResult.objects.create(session=session, variant=copy.variants.get(), file_name="a.jpg")
            new.variants.update(answer_key={"1": "C"})
            WordNativeTest.objects.filter(pk=new.pk).update(title="Yangi nom")
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(sync.pull(home), {**zero, "updated": 1})
            copy.refresh_from_db()
            result.refresh_from_db()
            self.assertEqual((copy.title, copy.variants.get().answer_key, result.variant), ("Yangi nom", {"1": "C"}, copy.variants.get()))
            self.assertTrue(copy.variants.get().docx_file.storage.exists(copy.variants.get().docx_file.name))
            original.refresh_from_db()
            self.assertEqual((original.title, original.owner), ("Localhostniki", home))
            # Localhostda o'chirilgan test qayta kelmaydi, serverda o'chirilgani localhostda qoladi.
            copy.delete()
            WordNativeTest.objects.filter(pk=new.pk).update(title="Yana")
            self.assertEqual(sync.pull(home), zero)
            self.assertEqual(WordNativeTest.objects.filter(owner=home).count(), 1)

    @override_settings(ACCOUNTS=False, ALLOWED_HOSTS=["*"])
    def test_local_panel_reads_server(self):
        self.make_owner(self.b)
        local, url = {"HTTP_HOST": "localhost:8000"}, "/accounts/server-users/"
        with patch("accounts.remote.connection", return_value=None):
            self.assertEqual(self.client.get(url, **local).json(), {"connected": False, "users": []})
        with patch("accounts.remote.connection", return_value=("https://s", "k")), patch("accounts.remote.call") as call:
            call.return_value = (200, {"users": [{"id": 3}]})
            self.assertEqual(self.client.get(url, **local).json(), {"connected": True, "users": [{"id": 3}]})
            self.assertEqual(self.client.get(url, HTTP_HOST="192.168.1.5:8000").status_code, 404)
            self.assertEqual(self.client.post(f"{url}3/delete/", {"tests": 2}, **local, HTTP_ORIGIN="https://begona.uz").status_code, 404)
            self.assertEqual(self.client.post(f"{url}3/delete/", {"tests": 2}, **local).status_code, 200)
            call.assert_called_with("/accounts/api/users/3/delete/", {"tests": "2"})
            call.side_effect = OSError
            self.assertEqual(self.client.get(url, **local).status_code, 502)
            self.assertEqual(self.client.get("/accounts/users/", **local).status_code, 200)

    def change(self, **extra):
        return self.client.post("/accounts/profile/", {"name": "Ali", "username": "ali", "current_password": PASSWORD, **extra})

    def test_profile_change(self):
        self.assertEqual(self.change().status_code, 401)
        self.client.force_login(self.a)
        for extra in ({"current_password": "xato"}, {"username": "vali"}, {"new_password": "123"}, {"name": ""}):
            self.assertEqual(self.change(**extra).status_code, 400, extra)
        self.assertEqual(self.change(username="ali_yangi", new_password="Daftar-2027").status_code, 200)
        self.assertEqual(self.client.get("/accounts/me/").json()["username"], "ali_yangi")
        self.client.post("/accounts/logout/")
        good = self.client.post("/accounts/login/", {"username": "ali_yangi", "password": "Daftar-2027"})
        self.assertEqual(good.status_code, 302)


@override_settings(ACCOUNTS=True)
@patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "test-token"})
class TelegramAccountTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user("ali", password=PASSWORD)

    def open(self, telegram_id=777):
        return self.client.post("/telegram/session/", {"init_data": signed_data(telegram_id)})

    def test_forged_signature(self):
        response = self.client.post("/telegram/session/", {"init_data": signed_data(777).replace("777", "778")})
        self.assertEqual(response.status_code, 403)

    def test_first_login_links_then_opens_without_password(self):
        self.assertEqual(self.open().json()["url"], "/accounts/login/")
        self.assertEqual(self.client.get("/api/word-native/tests/").status_code, 401)
        self.client.post("/accounts/login/", {"username": "ali", "password": PASSWORD})
        self.assertEqual(AllowedUser.objects.get(user_id=777).account, self.user)
        self.client.cookies.clear()
        self.assertEqual(self.open().json()["url"], "/dashboard")
        self.assertEqual(self.client.get("/api/word-native/tests/").status_code, 200)

    def test_another_telegram_account_does_not_inherit_session(self):
        AllowedUser.objects.create(user_id=777, account=self.user)
        self.open()
        self.assertEqual(self.open(888).json()["url"], "/accounts/login/")
        self.assertEqual(self.client.get("/api/word-native/tests/").status_code, 401)

    def test_logout_unlinks(self):
        AllowedUser.objects.create(user_id=777, account=self.user)
        self.open()
        self.client.post("/accounts/logout/")
        self.assertFalse(AllowedUser.objects.exists())
        self.assertEqual(self.open().json()["url"], "/accounts/login/")

    def press(self, path):
        """Yuklab olish tugmasi: (javob, fon ishiga berilgan argumentlar)."""
        with patch("telegram_app.files._worker.submit") as submit, patch("telegram_app.miniapp.bot_call"):
            response = self.client.post("/telegram/send/", {"path": path})
        return response, submit.call_args and submit.call_args.args[1:]

    def test_download_goes_to_own_chat(self):
        self.assertEqual(self.press("/api/word-native/tests/1/zip/")[0].status_code, 403)
        AllowedUser.objects.create(user_id=777, account=self.user)
        self.open()
        for wrong in ("/admin/", "https://boshqa.uz/api/", "/api/x/?tgk=1"):
            self.assertEqual(self.press(wrong)[0].status_code, 400)
        test = WordNativeTest.objects.create(title="T", owner=self.user, original_file="x.docx")
        response, args = self.press(f"/api/word-native/tests/{test.pk}/answer-sheets.pdf/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(args[:2], (self.user, 777))
        self.assertIsNone(self.press(f"/api/word-native/tests/{test.pk}/answer-sheets.pdf/")[1])  # ikkinchi bosish

    @patch("telegram_app.files.bot_call")
    def test_file_is_sent_with_its_name_and_only_to_its_owner(self, bot):
        from django.http import HttpResponse
        from telegram_app.files import send_file
        from exams.scope import unchanged
        file = HttpResponse(b"%PDF", content_type="application/pdf",
                            headers={"Content-Disposition": "attachment; filename*=utf-8''1-test%20%CA%BBa.pdf"})
        test = WordNativeTest.objects.create(title="T", owner=self.user, original_file="x.docx")
        path = f"/api/word-native/tests/{test.pk}/zip/"
        with unchanged():
            with patch("telegram_app.files.resolve") as resolve:
                resolve.return_value.func = lambda request: file
                resolve.return_value.args, resolve.return_value.kwargs = (), {}
                send_file(self.user, 777, path, lambda: "https://sayt/x")
            self.assertEqual(bot.call_args.args, ("sendDocument", {"chat_id": 777}, ("1-test ʻa.pdf", b"%PDF")))
            with patch("telegram_app.files.resolve") as resolve, patch("telegram_app.files.MAX_FILE", 3):
                resolve.return_value.func = lambda request: file
                resolve.return_value.args, resolve.return_value.kwargs = (), {}
                send_file(self.user, 777, path, lambda: "https://sayt/x")
            self.assertIn("https://sayt/x", str(bot.call_args.args[1]["reply_markup"]))
            bot.reset_mock()
            send_file(get_user_model().objects.create_user("vali"), 888, path, None)
        self.assertEqual([c.args[0] for c in bot.call_args_list], ["sendMessage"])
        self.assertIn("topilmadi", bot.call_args.args[1]["text"].lower())

    def test_large_file_link(self):
        from telegram_app.miniapp import signed_path
        test = WordNativeTest.objects.create(title="T", owner=self.user, original_file="x.docx")
        url = signed_path(self.user, f"/api/word-native/tests/{test.pk}/?a=1")
        other = self.client_class()
        self.assertEqual(other.get(url).status_code, 200)
        self.assertEqual(other.delete(url).status_code, 401)
        self.assertEqual(other.get(url.replace("a=1", "a=2")).status_code, 401)
        with patch("telegram_app.miniapp.LINK_AGE", -1):
            self.assertEqual(other.get(url).status_code, 401)

    @patch("telegram_app.chat.bot_call")
    def test_chat_lists_only_own_tests(self, bot):
        from telegram_app.chat import handle
        other = get_user_model().objects.create_user("vali")
        WordNativeTest.objects.create(title="Begona", owner=other, original_file="x.docx")
        WordNativeTest.objects.create(title="Meniki", owner=self.user, original_file="x.docx")
        AllowedUser.objects.create(user_id=777, account=self.user)
        handle({"message": {"chat": {"id": 777, "type": "private"}, "from": {"id": 777}, "text": "Javoblarni tekshirish"}})
        self.assertIn("Meniki", str(bot.call_args_list))
        self.assertNotIn("Begona", str(bot.call_args_list))

    @patch("telegram_app.chat.bot_call")
    def test_stranger_gets_registration_button(self, bot):
        from telegram_app.chat import handle
        bot.side_effect = lambda method, payload=None, document=None: {
            "getWebhookInfo": {"url": "https://sayt/telegram/webhook/"}, "sendMessage": {"message_id": 9}}.get(method)
        for _ in range(2):
            handle({"message": {"chat": {"id": 805, "type": "private"}, "from": {"id": 805}, "text": "/start"}})
        sent = [c.args[1] for c in bot.call_args_list if c.args[0] == "sendMessage"]
        self.assertIn("ro‘yxatdan o‘ting", sent[0]["text"])
        self.assertIn("https://sayt/telegram/app/", str(sent[0]["reply_markup"]))
        self.assertEqual([c.args[0] for c in bot.call_args_list].count("editMessageReplyMarkup"), 1)

    @patch("exams.services.word_native_zip_builder.build_combined_questions_pdf_from_saved_variants", return_value=b"%PDF")
    @patch("exams.services.test_backup.build_backup", return_value=b"zip")
    @patch("telegram_app.notify.bot_call")
    def test_created_test_is_sent_only_to_owner(self, bot, backup, pdf):
        from telegram_app.notify import send_test
        AllowedUser.objects.create(user_id=777, account=self.user)
        AllowedUser.objects.create(user_id=888, account=get_user_model().objects.create_user("vali"))
        test = WordNativeTest.objects.create(title="6/A", owner=self.user, original_file="x.docx", question_count=2)
        variant = WordNativeVariant.objects.create(native_test=test, variant_number=1, answer_key={"1": "A", "2": ""},
                                                   answer_rows=[{}, {}])
        bot.return_value = {}
        send_test(test.pk, created=False)
        bot.assert_not_called()
        send_test(test.pk, created=True)
        self.assertEqual({c.args[1]["chat_id"] for c in bot.call_args_list}, {777})
        self.assertEqual([c.args[2][0] for c in bot.call_args_list if len(c.args) > 2], ["6 A - savollar.pdf", "6 A - tiklash fayli.testgen"])
        bot.reset_mock()
        variant.answer_key = {"1": "A", "2": "C"}
        variant.save()
        send_test(test.pk, created=False)
        name, data = next(c.args[2] for c in bot.call_args_list if len(c.args) > 2)
        self.assertEqual(name, "6 A - javob kaliti.xlsx")
        self.assertEqual([c.value for c in load_workbook(BytesIO(data)).active[2]], [1, "A", "C"])
