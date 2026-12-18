from django.test import TestCase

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
