from django.test import Client, TestCase

from .supabase import lock_tables
from .text import normalize_arabic


class NormalizeArabicTests(TestCase):
    def test_letter_variants(self):
        self.assertEqual(normalize_arabic("صيدلية"), normalize_arabic("صيدليه"))
        self.assertEqual(normalize_arabic("أحمد"), "احمد")
        self.assertEqual(normalize_arabic("مستشفى"), "مستشفي")
        self.assertEqual(normalize_arabic("مُحَمَّد"), "محمد")
        self.assertEqual(normalize_arabic("  ١٢٣  Cafe "), "123 cafe")


class LockTablesTests(TestCase):
    def test_noop_on_sqlite(self):
        self.assertFalse(lock_tables())


class ErrorPagesTests(TestCase):
    def test_stale_csrf_token_goes_back_to_the_form(self):
        c = Client(enforce_csrf_checks=True)
        c.get("/accounts/login/")  # بيحط كوكي CSRF
        r = c.post(
            "/accounts/login/",
            {"username": "01000000000", "password": "x", "csrfmiddlewaretoken": "a" * 64},
            HTTP_REFERER="http://testserver/accounts/login/",
        )
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "http://testserver/accounts/login/")
        page = c.get("/accounts/login/")
        self.assertContains(page, "الصفحة كانت قديمة")

    def test_foreign_referer_is_not_followed(self):
        c = Client(enforce_csrf_checks=True)
        c.get("/accounts/login/")
        r = c.post("/accounts/login/", {"csrfmiddlewaretoken": "a" * 64},
                   HTTP_REFERER="https://evil.example/")
        self.assertEqual(r.status_code, 403)
        self.assertContains(r, "الصفحة كانت قديمة", status_code=403)

    def test_no_cookie_page_is_arabic(self):
        r = Client(enforce_csrf_checks=True).post("/accounts/login/", {})
        self.assertContains(r, "الكوكيز", status_code=403)

    def test_404_uses_dallni_page(self):
        r = self.client.get("/no-such-page/")
        self.assertContains(r, "الصفحة دي مش موجودة", status_code=404)
