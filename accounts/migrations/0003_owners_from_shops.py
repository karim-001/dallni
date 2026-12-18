"""أي حساب عنده محل بالفعل يبقى "صاحب محل"."""
from django.db import migrations


def mark_owners(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    Shop = apps.get_model("shops", "Shop")
    owner_ids = Shop.objects.values_list("owner_id", flat=True)
    User.objects.filter(pk__in=owner_ids).update(account_type="owner")


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_account_type"),
        ("shops", "0003_fill_search_text_trgm"),
    ]

    operations = [migrations.RunPython(mark_owners, migrations.RunPython.noop)]
