from django.core.management.base import BaseCommand

from core.supabase import lock_tables


class Command(BaseCommand):
    help = "تفعيل Row Level Security على كل جداول public (حماية Supabase Data API)."

    def handle(self, *args, **options):
        if lock_tables():
            self.stdout.write(self.style.SUCCESS("تم تفعيل RLS على كل الجداول."))
        else:
            self.stdout.write("القاعدة مش PostgreSQL، مفيش حاجة تتعمل.")
