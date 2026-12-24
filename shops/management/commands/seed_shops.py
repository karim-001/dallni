"""بيانات تجريبية: 12 محل وصنايعي بحساباتها ومنتجاتها، عشان الموقع يبقى مليان من أول تشغيل."""
from datetime import time

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User
from shops.models import Notice, OpeningHours, Product, ProductRating, Review, Shop

SEED_PASSWORD = "Dallni@1234"

SHOPS = [
    {
        "owner_name": "محمود عبد الرحمن",
        "owner_phone": "01001234567",
        "name": "صيدلية النور",
        "category": Shop.Category.PHARMACY,
        "phone": "01001234567",
        "whatsapp": "01001234567",
        "address": "شارع الجمهورية، أمام مسجد النور",
        "description": "صيدلية فيها كل الأدوية والمستلزمات الطبية، وبنستقبل روشتات التأمين. خدمة توصيل داخل البلد.",
        "verified": True,
        "open": time(8, 0),
        "close": time(23, 30),
        "closed_days": [],
        "products": [
            ("بنادول 500 مجم", "45", "شريط 20 قرص"),
            ("فيتامين سي فوار", "60", "أنبوب 20 قرص"),
            ("مقياس حرارة رقمي", "210", ""),
            ("كمامات طبية", "15", "العلبة 50 كمامة"),
        ],
    },
    {
        "owner_name": "طارق السيد",
        "owner_phone": "01102345678",
        "name": "مطعم أبو طارق",
        "category": Shop.Category.RESTAURANT,
        "phone": "01102345678",
        "whatsapp": "01102345678",
        "address": "ميدان الساعة، بجوار البنك الأهلي",
        "description": "مشويات على الفحم وطواجن بلدي. بنجهز أوردرات للمناسبات، وبنوصّل لحد البيت.",
        "verified": True,
        "open": time(11, 0),
        "close": time(1, 0),
        "closed_days": [],
        "products": [
            ("كباب لحم", "180", "وجبة مع عيش وسلطة"),
            ("فراخ مشوية", "120", "نصف فرخة"),
            ("رز معمر", "40", ""),
            ("طاجن بامية باللحمة", "75", ""),
        ],
    },
    {
        "owner_name": "أمينة فتحي",
        "owner_phone": "01203456789",
        "name": "سوبر ماركت الأمانة",
        "category": Shop.Category.SUPERMARKET,
        "phone": "01203456789",
        "whatsapp": "",
        "address": "شارع الترعة، قبل مستشفى البلدة",
        "description": "بقالة وسوبر ماركت فيه كل حاجة البيت محتاجها، وأسعار الجملة للكميات.",
        "verified": True,
        "open": time(8, 0),
        "close": time(23, 0),
        "closed_days": [],
        "products": [
            ("أرز مصري 1 كجم", "35", ""),
            ("سكر 1 كجم", "32", ""),
            ("زيت عباد الشمس 1 لتر", "78", ""),
            ("لبن معلب 400 جم", "28", ""),
            ("مياه معدنية 1.5 لتر", "8", ""),
        ],
    },
    {
        "owner_name": "سيد إبراهيم",
        "owner_phone": "01004567890",
        "name": "مخبز الحاج سيد",
        "category": Shop.Category.BAKERY,
        "phone": "01004567890",
        "whatsapp": "01004567890",
        "address": "شارع المخبز، خلف المدرسة الإعدادية",
        "description": "عيش بلدي وفينو طازة كل يوم من الفجر. بنعمل كحك العيد والمناسبات بالطلب.",
        "verified": True,
        "open": time(5, 30),
        "close": time(14, 0),
        "closed_days": [],
        "products": [
            ("عيش بلدي", "2", "الرغيف"),
            ("عيش فينو", "3", "الرغيف"),
            ("كرواسون", "12", ""),
            ("كيكة عسل", "60", "بالكيلو"),
        ],
    },
    {
        "owner_name": "هشام الديب",
        "owner_phone": "01505678901",
        "name": "كافيه الميدان",
        "category": Shop.Category.CAFE,
        "phone": "01505678901",
        "whatsapp": "01505678901",
        "address": "ميدان الساعة، الدور الأول",
        "description": "كافيه هادي فيه تراس، قهوة تركي وفرنساوي، وشاشة لماتشات الكورة.",
        "verified": True,
        "open": time(16, 0),
        "close": time(2, 0),
        "closed_days": [],
        "products": [
            ("قهوة تركي", "25", ""),
            ("شاي بالنعناع", "15", ""),
            ("عصير مانجو طازة", "40", "موسم"),
            ("شيشة تفاح", "60", ""),
        ],
    },
    {
        "owner_name": "رجب عبد الله",
        "owner_phone": "01006789012",
        "name": "رجب عبد الله",
        "category": Shop.Category.CRAFTSMAN,
        "trade": Shop.Trade.CARPENTER,
        "phone": "01006789012",
        "whatsapp": "01006789012",
        "address": "شارع الورش، آخر البلد",
        "description": "نجارة موبيليا وأبواب ومطابخ. معاينة البيت ببلاش.",
        "verified": False,
        "products": [],
    },
    # الصنايعية: من غير منتجات ولا مواعيد (السعر بالاتفاق)
    {
        "owner_name": "سعيد فتحي",
        "owner_phone": "01211223344",
        "name": "سعيد فتحي",
        "category": Shop.Category.CRAFTSMAN,
        "trade": Shop.Trade.PLUMBER,
        "phone": "01211223344",
        "whatsapp": "",
        "address": "",
        "description": "تأسيس وصيانة سباكة، تركيب سخانات وخلاطات، وكشف تسريب المياه.",
        "verified": True,
        "products": [],
    },
    {
        "owner_name": "محمود الشافعي",
        "owner_phone": "01022334455",
        "name": "محمود الشافعي",
        "category": Shop.Category.CRAFTSMAN,
        "trade": Shop.Trade.ELECTRICIAN,
        "phone": "01022334455",
        "whatsapp": "01022334455",
        "address": "حي المحطة",
        "description": "تأسيس كهربا للشقق، تركيب نجف ولوحات، وتصليح أعطال سريع.",
        "verified": False,
        "products": [],
    },
    {
        "owner_name": "نادية صبري",
        "owner_phone": "01107890123",
        "name": "صيدلية الشفاء",
        "category": Shop.Category.PHARMACY,
        "phone": "01107890123",
        "whatsapp": "",
        "address": "شارع المستشفى، أمام مركز الأشعة",
        "description": "صيدلية ومركز تجميل، فيها مستحضرات عناية بالبشرة والشعر.",
        "verified": False,
        "open": time(9, 0),
        "close": time(22, 0),
        "closed_days": [],
        "products": [
            ("واقي شمس SPF 50", "180", ""),
            ("محلول معالجة الجفاف", "10", "الكيس"),
        ],
    },
    {
        "owner_name": "كريم منصور",
        "owner_phone": "01208901234",
        "name": "كشري التحرير",
        "category": Shop.Category.RESTAURANT,
        "phone": "01208901234",
        "whatsapp": "01208901234",
        "address": "شارع التحرير، مقابل الجمعية",
        "description": "كشري ومكرونة بالصلصة على أصوله. الطبق بيتجهز في 5 دقايق، وفيه مكان للعائلات.",
        "verified": True,
        "open": time(10, 0),
        "close": time(23, 30),
        "closed_days": [],
        "products": [
            ("طبق كشري وسط", "30", ""),
            ("طبق كشري كبير", "45", ""),
            ("مكرونة بالصلصة", "25", ""),
            ("سلطة بلدي", "10", ""),
        ],
    },
    {
        "owner_name": "علاء حسن",
        "owner_phone": "01009012345",
        "name": "سوبر ماركت السلام",
        "category": Shop.Category.SUPERMARKET,
        "phone": "01009012345",
        "whatsapp": "01009012345",
        "address": "مدخل البلد من ناحية الطريق الزراعي",
        "description": "بقالة وجبن وألبان، وبنستقبل أوردرات الواتساب لحد البيت.",
        "verified": False,
        "open": time(7, 0),
        "close": time(22, 30),
        "closed_days": [],
        "products": [
            ("بيض بلدي", "30", "طبق 30 بيضة"),
            ("جبنة رومي", "140", "بالكيلو"),
            ("تونة", "45", "علبة 140 جم"),
            ("عسل نحل", "120", "برطمان 500 جم"),
        ],
    },
    {
        "owner_name": "إيمان رشاد",
        "owner_phone": "01510123456",
        "name": "كافيه النخيل",
        "category": Shop.Category.CAFE,
        "phone": "01510123456",
        "whatsapp": "",
        "address": "شارع النخيل، بعد صيدلية النور",
        "description": "كافيه وحلويات شرقية وغربية، وبنعملك تورتة المناسبات بالطلب.",
        "verified": False,
        "open": time(12, 0),
        "close": time(1, 30),
        "closed_days": [4],
        "products": [
            ("قهوة فرنساوي", "30", ""),
            ("حلويات مشكلة", "50", "بالنص كيلو"),
            ("تورتة مناسبة", "350", "بالطلب قبلها بيوم"),
        ],
    },
]

# تقييمات تجريبية: (رقم صاحب المحل، رقم اللي بيقيّم، النجوم، التعليق)
# اللي بيقيّموا هم أصحاب المحلات التجريبيين التانيين (عشان منعملش حسابات زيادة)
REVIEWS = [
    ("01001234567", "01102345678", 5, "الدكتور محترم جدًا وبيشرح الدوا كويس. والتوصيل للبيت سريع."),
    ("01001234567", "01505678901", 4, "الأسعار كويسة والصيدلية دايمًا فيها اللي محتاجه، بس الزحمة بالليل."),
    ("01001234567", "01208901234", 5, ""),
    ("01102345678", "01001234567", 5, "أحسن مشويات في البلد، والكفتة تحفة. خدمة سريعة."),
    ("01102345678", "01009012345", 4, "الأكل حلو بس الانتظار طويل شوية يوم الجمعة."),
    ("01505678901", "01107890123", 4, "مكان هادي ومناسب للمذاكرة، والقهوة مظبوطة."),
    ("01208901234", "01102345678", 5, "الكشري ده طعم زمان. الطبق الكبير يكفي اتنين."),
    ("01208901234", "01510123456", 3, "الطعم حلو بس المكان محتاج تهوية أحسن."),
    ("01004567890", "01203456789", 5, "العيش سخن كل يوم الصبح، والفينو طري."),
    ("01211223344", "01001234567", 5, "جه في نفس اليوم وصلّح التسريب، وسعره معقول."),
]

# عروض تجريبية: (رقم صاحب المحل، اسم المنتج، السعر بعد الخصم)
SALES = [
    ("01203456789", "زيت عباد الشمس 1 لتر", "68"),
    ("01203456789", "سكر 1 كجم", "29"),
    ("01102345678", "كباب لحم", "160"),
]

NOTICES = [
    ("فرصة عمل في كافيه الميدان", "محتاجين شب يساعد في الكافيه من 5 العصر لـ 12 بالليل. الخبرة مش شرط، والمهم يكون أمين. للتواصل: 01505678901", True, "01505678901"),
    ("دورة تقوية مجانية للابتدائي", "مدرسة البلدة الابتدائية بتعمل دورة تقوية مجانية في الرياضيات واللغة العربية يوم السبت من 10 لـ 12. التسجيل في إدارة المدرسة.", False, "01001234567"),
    ("مفقود: مفتاح عربية", "لقيت مفتاح عربية في ميدان الساعة قدام البنك يوم الخميس بالليل. صاحبه يتواصل معايا في صيدلية النور.", False, "01001234567"),
]


class Command(BaseCommand):
    help = "ينشئ بيانات تجريبية: 9 محلات بمنتجاتها ومواعيدها و3 صنايعية، و3 إعلانات في لوحة الإعلانات."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="يمسح المحلات التجريبية القديمة (حسابات 0100...) قبل ما ينشئها من جديد.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options["reset"]:
            seeded_phones = [shop["owner_phone"] for shop in SHOPS]
            seeded = User.objects.filter(phone__in=seeded_phones)
            shops_deleted = Shop.objects.filter(owner__in=seeded).count()
            seeded.delete()
            self.stdout.write(f"تم مسح {shops_deleted} محل تجريبي.")

        created_shops = 0
        for data in SHOPS:
            user, _ = User.objects.get_or_create(
                phone=data["owner_phone"],
                defaults={"name": data["owner_name"]},
            )
            user.name = data["owner_name"]
            user.account_type = User.AccountType.OWNER
            user.set_password(SEED_PASSWORD)
            user.save()

            shop, shop_created = Shop.objects.get_or_create(
                owner=user,
                defaults={
                    "name": data["name"],
                    "category": data["category"],
                    "trade": data.get("trade", ""),
                    "phone": data["phone"],
                    "whatsapp": data["whatsapp"],
                    "address": data["address"],
                    "description": data["description"],
                    "is_verified": data["verified"],
                },
            )
            if not shop_created:
                shop.name = data["name"]
                shop.category = data["category"]
                shop.trade = data.get("trade", "")
                shop.phone = data["phone"]
                shop.whatsapp = data["whatsapp"]
                shop.address = data["address"]
                shop.description = data["description"]
                shop.is_verified = data["verified"]
                shop.save()
            else:
                created_shops += 1

            if shop.is_craftsman:
                # الصنايعي مالوش مواعيد ولا منتجات
                shop.hours.all().delete()
                shop.products.all().delete()
                continue

            for weekday in range(7):
                if weekday in data["closed_days"]:
                    defaults = {"is_closed": True, "open_time": None, "close_time": None}
                else:
                    defaults = {
                        "is_closed": False,
                        "open_time": data["open"],
                        "close_time": data["close"],
                    }
                OpeningHours.objects.update_or_create(
                    shop=shop, weekday=weekday, defaults=defaults
                )

            for name, price, note in data["products"]:
                Product.objects.get_or_create(
                    shop=shop, name=name, defaults={"price": price, "note": note}
                )

        for shop_phone, product_name, sale_price in SALES:
            Product.objects.filter(shop__owner__phone=shop_phone, name=product_name).update(sale_price=sale_price)

        for title, body, approved, author_phone in NOTICES:
            author = User.objects.filter(phone=author_phone).first()
            Notice.objects.get_or_create(
                title=title,
                defaults={"body": body, "is_approved": approved, "author": author},
            )

        for shop_phone, reviewer_phone, rating, comment in REVIEWS:
            shop = Shop.objects.filter(owner__phone=shop_phone).first()
            reviewer = User.objects.filter(phone=reviewer_phone).first()
            if shop and reviewer:
                Review.objects.update_or_create(
                    shop=shop, author=reviewer, defaults={"rating": rating, "comment": comment}
                )
                # نفس الشخص يقيّم أول منتج في المحل بنفس النجوم تقريبًا
                product = shop.products.order_by("pk").first()
                if product:
                    ProductRating.objects.update_or_create(
                        product=product, author=reviewer, defaults={"rating": max(3, rating - (reviewer.pk % 2))}
                    )

        self.stdout.write(
            self.style.SUCCESS(
                f"تم تجهيز {Shop.objects.count()} محل و{Product.objects.count()} منتج "
                f"و{Notice.objects.count()} إعلان (منهم {created_shops} محل جديد)."
            )
        )
        self.stdout.write(
            f"حسابات أصحاب المحلات التجريبية: 01001234567 / 01102345678 / ... "
            f"وكلمة السر لكلهم: {SEED_PASSWORD}"
        )
