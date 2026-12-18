from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .models import User, normalize_phone

PASSWORD = "Strong-pass-123"


class PhoneTests(TestCase):
    def test_normalize_phone(self):
        self.assertEqual(normalize_phone("٠١٠١٢٣٤٥٦٧٨"), "01012345678")
        self.assertEqual(normalize_phone("+20 101-234-5678"), "01012345678")
        self.assertEqual(normalize_phone("00201012345678"), "01012345678")


class SignUpTests(TestCase):
    def setUp(self):
        cache.clear()

    def signup(self, phone, ip="1.1.1.1"):
        return self.client.post(
            reverse("signup"),
            {"name": "", "phone": phone, "password1": PASSWORD, "password2": PASSWORD},
            REMOTE_ADDR=ip,
        )

    def test_signup_with_arabic_digits_logs_in(self):
        response = self.signup("٠١٠١٢٣٤٥٦٧٨")
        self.assertRedirects(response, reverse("my_shop"), fetch_redirect_response=False)
        self.assertTrue(User.objects.filter(phone="01012345678").exists())

    def test_duplicate_phone_rejected(self):
        User.objects.create_user(phone="01012345678", password=PASSWORD)
        response = self.signup("+201012345678")
        self.assertEqual(response.status_code, 200)
        self.assertIn("phone", response.context["form"].errors)

    def test_signup_rate_limit_per_ip(self):
        for i in range(6):
            self.client.logout()
            self.signup(f"0101234560{i}")
        self.assertEqual(User.objects.count(), 5)


class LoginRateLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user(phone="01012345678", password=PASSWORD)

    def login(self, password):
        return self.client.post(reverse("login"), {"username": "01012345678", "password": password})

    def test_correct_password_works(self):
        response = self.login(PASSWORD)
        self.assertEqual(response.status_code, 302)

    def test_blocked_after_too_many_failures(self):
        for _ in range(10):
            self.login("wrong-password")
        response = self.login(PASSWORD)
        self.assertEqual(response.status_code, 200)
        self.assertIn("محاولات دخول كتير", response.content.decode())
