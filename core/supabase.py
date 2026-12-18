"""حماية الجداول على Supabase.

Supabase بيفتح أي جدول في schema "public" للـ Data API (PostgREST) بمفتاح
الـ anon. Django بيعمل جداوله في public، فمن غير RLS أي حد معاه المفتاح
يقدر يقرا جدول المستخدمين. هنا بنفعّل RLS على كل الجداول من غير أي policy،
فالـ Data API مبيشوفش حاجة، وDjango (صاحب الجداول) بيشتغل عادي.
"""
from django.db import connections

LOCK_SQL = """
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT tablename FROM pg_tables
           WHERE schemaname = 'public' AND NOT rowsecurity
  LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', r.tablename);
  END LOOP;
END $$;
"""


def lock_tables(using="default"):
    """يفعّل RLS على كل جداول public. بيرجع False لو القاعدة مش PostgreSQL."""
    connection = connections[using]
    if connection.vendor != "postgresql":
        return False
    with connection.cursor() as cursor:
        cursor.execute(LOCK_SQL)
    return True


def lock_public_tables(sender, using="default", **kwargs):
    """بيتنادى تلقائيًا بعد كل migrate."""
    lock_tables(using)
