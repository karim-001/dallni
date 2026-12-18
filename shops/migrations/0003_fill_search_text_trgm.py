"""يملأ نص البحث للمحلات الموجودة، ويعمل index trigram على PostgreSQL بس."""
from django.db import migrations

from core.text import normalize_arabic

CATEGORY_LABELS = {
    "pharmacy": "صيدلية", "restaurant": "مطعم", "supermarket": "سوبر ماركت",
    "bakery": "مخبز", "cafe": "كافيه", "craftsman": "صنايعي", "other": "أخرى",
}


def fill_search_text(apps, schema_editor):
    Shop = apps.get_model("shops", "Shop")
    Product = apps.get_model("shops", "Product")
    for shop in Shop.objects.all():
        products = Product.objects.filter(shop=shop).values_list("name", flat=True)
        parts = [shop.name, shop.description, shop.address, CATEGORY_LABELS.get(shop.category, "")]
        parts += list(products)
        shop.search_text = normalize_arabic(" ".join(p for p in parts if p))
        shop.save(update_fields=["search_text"])


def add_trigram_index(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        # على Supabase الإضافة بتبقى غالبًا في schema اسمها extensions
        cursor.execute(
            "SELECT n.nspname FROM pg_extension e "
            "JOIN pg_namespace n ON n.oid = e.extnamespace WHERE e.extname = 'pg_trgm'"
        )
        schema = cursor.fetchone()[0]
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS shop_search_trgm_idx ON shops_shop "
            f'USING gin (search_text "{schema}".gin_trgm_ops)'
        )


def drop_trigram_index(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("DROP INDEX IF EXISTS shop_search_trgm_idx")


class Migration(migrations.Migration):
    dependencies = [("shops", "0002_search_indexes_price")]

    operations = [
        migrations.RunPython(fill_search_text, migrations.RunPython.noop),
        migrations.RunPython(add_trigram_index, drop_trigram_index),
    ]
