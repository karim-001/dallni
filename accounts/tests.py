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
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)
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


class AccountTypeTests(TestCase):
    """3 أنواع: الإدارة (is_staff)، صاحب محل، مستخدم عادي."""

    def setUp(self):
        cache.clear()

    def signup(self, phone, account_type):
        return self.client.post(
            reverse("signup"),
            {"account_type": account_type, "name": "", "phone": phone,
             "password1": PASSWORD, "password2": PASSWORD},
        )

    def login(self, phone):
        return self.client.post(reverse("login"), {"username": phone, "password": PASSWORD})

    def test_customer_signup_goes_home(self):
        response = self.signup("01011111111", "customer")
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)
        self.assertFalse(User.objects.get(phone="01011111111").is_owner)

    def test_owner_signup_goes_to_shop_create(self):
        response = self.signup("01022222222", "owner")
        self.assertRedirects(response, reverse("shop_create"), fetch_redirect_response=False)
        self.assertTrue(User.objects.get(phone="01022222222").is_owner)

    def test_signup_link_preselects_owner(self):
        response = self.client.get(reverse("signup") + "?type=owner")
        self.assertEqual(response.context["form"]["account_type"].value(), "owner")

    def test_login_redirect_per_type(self):
        User.objects.create_superuser(phone="01000000001", password=PASSWORD)
        User.objects.create_user(phone="01000000002", password=PASSWORD, account_type="owner")
        User.objects.create_user(phone="01000000003", password=PASSWORD)
        expected = {
            "01000000001": reverse("panel:index"),
            "01000000002": reverse("my_shop"),
            "01000000003": reverse("home"),
        }
        for phone, url in expected.items():
            self.client.logout()
            self.assertRedirects(self.login(phone), url, fetch_redirect_response=False)

    def test_next_parameter_still_wins(self):
        User.objects.create_user(phone="01000000004", password=PASSWORD)
        response = self.client.post(
            reverse("login") + "?next=/notices/",
            {"username": "01000000004", "password": PASSWORD, "next": "/notices/"},
        )
        self.assertRedirects(response, "/notices/", fetch_redirect_response=False)

    def test_superuser_is_not_pushed_to_create_a_shop(self):
        User.objects.create_superuser(phone="01000000005", password=PASSWORD)
        self.client.force_login(User.objects.get(phone="01000000005"))
        home = self.client.get(reverse("home")).content.decode()
        self.assertIn(reverse("panel:index"), home)
        self.assertNotIn(reverse("my_shop"), home)

    def test_creating_a_shop_makes_customer_an_owner(self):
        from shops.views import _hours_initial
        from shops.models import Shop

        user = User.objects.create_user(phone="01000000006", password=PASSWORD)
        self.client.force_login(user)
        data = {
            "name": "محل جديد", "category": "other", "phone": "01000000006",
            "whatsapp": "", "address": "شارع", "description": "",
            "form-TOTAL_FORMS": "7", "form-INITIAL_FORMS": "0",
        }
        for i, row in enumerate(_hours_initial(Shop())):
            data[f"form-{i}-weekday"] = row["weekday"]
            data[f"form-{i}-open_time"] = row["open_time"]
            data[f"form-{i}-close_time"] = row["close_time"]
        response = self.client.post(reverse("shop_create"), data)
        self.assertRedirects(response, reverse("my_shop"), fetch_redirect_response=False)
        user.refresh_from_db()
        self.assertTrue(user.is_owner)
