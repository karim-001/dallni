from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from shops.models import Notice
from shops.tests import make_shop, make_user


class PanelTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(phone="01000000099", password="Strong-pass-123")
        self.author = make_user()

    def test_only_staff_can_open(self):
        for user in (None, self.author):
            self.client.logout()
            if user:
                self.client.force_login(user)
            response = self.client.get(reverse("panel:index"))
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse("login"), response["Location"])

    def test_index_shows_pending_queues(self):
        make_shop(name="محل مستني")
        Notice.objects.create(author=self.author, title="إعلان مستني", body="b")
        self.client.force_login(self.admin)
        html = self.client.get(reverse("panel:index")).content.decode()
        self.assertIn("محل مستني", html)
        self.assertIn("إعلان مستني", html)

    def test_verify_shop(self):
        shop = make_shop()
        self.client.force_login(self.admin)
        self.client.post(reverse("panel:shop_verify", args=[shop.pk]), {"verify": "1"})
        shop.refresh_from_db()
        self.assertTrue(shop.is_verified)
        self.client.post(reverse("panel:shop_verify", args=[shop.pk]), {"verify": "0"})
        shop.refresh_from_db()
        self.assertFalse(shop.is_verified)

    def test_approve_and_reject_notice(self):
        notice = Notice.objects.create(author=self.author, title="t", body="b")
        self.client.force_login(self.admin)
        self.client.post(reverse("panel:notice_reject", args=[notice.pk]))
        notice.refresh_from_db()
        self.assertFalse(notice.is_approved)
        self.assertIsNotNone(notice.rejected_at)
        # صاحب الإعلان بيشوفه "اترفض"
        self.client.force_login(self.author)
        self.assertIn("اترفض", self.client.get(reverse("notice_create")).content.decode())
        self.client.force_login(self.admin)
        self.client.post(reverse("panel:notice_approve", args=[notice.pk]))
        notice.refresh_from_db()
        self.assertTrue(notice.is_approved)
        self.assertIsNone(notice.rejected_at)

    def test_actions_need_post(self):
        notice = Notice.objects.create(author=self.author, title="t", body="b")
        self.client.force_login(self.admin)
        response = self.client.get(reverse("panel:notice_approve", args=[notice.pk]))
        self.assertEqual(response.status_code, 405)

    def test_next_redirect_is_safe(self):
        shop = make_shop()
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("panel:shop_verify", args=[shop.pk]), {"verify": "1", "next": "https://evil.example/"}
        )
        self.assertEqual(response["Location"], reverse("panel:shops"))

    def test_shop_search_by_owner_phone(self):
        owner = make_user(phone="01298765432")
        make_shop(owner=owner, name="ورشة")
        make_shop(name="غيره")
        self.client.force_login(self.admin)
        response = self.client.get(reverse("panel:shops"), {"status": "all", "q": "98765"})
        self.assertEqual([s.name for s in response.context["page"].object_list], ["ورشة"])

    def test_django_admin_still_works_with_theme(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "css/admin.css")


class PanelReviewTests(TestCase):
    def test_hide_review_updates_average(self):
        from shops.models import Review

        admin = User.objects.create_superuser(phone="01000000098", password="Strong-pass-123")
        shop = make_shop()
        review = Review.objects.create(shop=shop, author=make_user(), rating=1, comment="سيء")
        self.client.force_login(admin)
        self.assertContains(self.client.get(reverse("panel:reviews")), "سيء")
        self.client.post(reverse("panel:review_hide", args=[review.pk]), {"hide": "1"})
        shop.refresh_from_db()
        self.assertEqual(shop.rating_count, 0)
        self.client.post(reverse("panel:review_hide", args=[review.pk]), {"hide": "0"})
        shop.refresh_from_db()
        self.assertEqual(shop.rating_count, 1)
