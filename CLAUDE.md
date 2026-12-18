# CLAUDE.md — دلّني (Dallni)

Read this file first. It is the complete handover for this project: what it is, what was decided, how it is built, and what to do next. Nothing else needs to be asked before continuing the work.

---

## 1. What this is

**دلّني** ("guide me") is a mobile-first Arabic directory site for one small Egyptian town. Shop owners sign up, create their own shop page, and maintain their own data (hours, phone, WhatsApp, address, products, prices). Visitors search, filter by category, filter by "open now", and call or WhatsApp a shop directly.

It is a **website only** — no native mobile app, no app store. Everything is Arabic, RTL, and designed at phone width first.

The owner of the project (the person this is built for) lives in a small town in Egypt, works in AI/Data Science, and is not a Django developer. He will run this locally on Windows and will hand the repo to Claude Code for further work. Write code and docs he can read, keep the Arabic copy natural Egyptian Arabic, and never leave the project in a broken state.

---

## 2. Decisions already made (do not re-litigate)

1. **Mobile-first web, not an app.** No React Native, no Flutter, no PWA requirement.
2. **Django + SQLite.** One project, small focused apps, server-rendered templates. No SPA, no API layer yet.
3. **Plain CSS only.** No Tailwind, no Bootstrap, no CSS framework. All styling lives in `static/css/style.css` using CSS custom properties.
4. **Identity is fixed:** primary `#0FB981` (emerald), secondary `#0EA5E9` (sky), soft `#D9F6EC`, background `#FFFFFF`, text `#0F172A` (navy). Green for buttons, icons, active states; navy for all body text. Arabic font **Almarai**, Latin font **Manrope** (both self-hosted, see `static/fonts/`).
5. **Owners maintain their own data.** The admin does not enter shop data; the owner does. The admin only verifies shops and approves notices.
6. **One shop per account** in v1 (`OneToOneField`). Multi-branch comes later if ever.
7. **Verification:** every new shop starts unverified ("قيد المراجعة") and an admin marks it "موثّق" from the Django admin.
8. **Notices and the used market are published only after his review.** People post, he approves. In v1 only the noticeboard exists; the used market (سوق المستعمل) is planned, not built.
9. **OTP phone verification is planned**, not built. v1 uses phone number + password with no SMS step.
10. **Arabic copy throughout**, `dir="rtl" lang="ar"`, tap targets at least 44px, prices in جنيه (ج.م) with Western digits.

---

## 3. Stack and how to run

- Python 3.10+ (built and tested on 3.10.12), **Django 5.2.20** (LTS). Django 6.x needs Python 3.12+; the code uses nothing version-specific, but only 5.2 is verified.
- SQLite at `db.sqlite3` (gitignored, created by `migrate`).
- No frontend build step, no npm, no Tailwind.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_shops          # 10 demo shops + products + 3 notices
python manage.py createsuperuser     # asks for a phone number (the username)
python manage.py runserver           # http://127.0.0.1:8000/
```

Demo shop logins created by `seed_shops`: `01001234567`, `01102345678`, `01203456789`, `01004567890`, `01505678901`, `01006789012`, `01107890123`, `01208901234`, `01009012345`, `01510123456` — password for all: `Dallni@1234`. `seed_shops --reset` deletes and recreates only those seeded accounts (it does not touch the superuser).

Environment variables (safe dev defaults if unset):

| Variable | Default | Notes |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | insecure dev key | must be set in production |
| `DJANGO_DEBUG` | `1` | `0` for production |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` | comma separated |

`.env.example` documents them, but **nothing loads `.env` automatically** — set real environment variables.

---

## 4. Project structure

```
manage.py
dallni/                     project config
  settings.py               env-driven settings, AUTH_USER_MODEL, ar locale, Africa/Cairo, STATICFILES_DIRS
  urls.py                   /admin/, /accounts/, / (shops app), /favicon.ico redirect
accounts/                   authentication
  models.py                 User (phone as USERNAME_FIELD), UserManager, normalize_phone(), is_valid_egypt_phone()
  forms.py                  SignUpForm (name, phone, password1/2), PhoneLoginForm
  views.py                  SignUpView (auto-login, redirects to my_shop), PhoneLoginView, PhoneLogoutView (POST)
  admin.py                  custom UserAdmin keyed on phone
shops/                      the product itself
  models.py                 Shop, OpeningHours, Product, Notice, OpenState, Shop.open_state()
  views.py                  home, shop_detail, my_shop, shop_create, shop_edit,
                            product_create/edit/delete, notices
  forms.py                  ShopForm, HoursRowForm + HoursFormSet, ProductForm, NoticeForm
  formatting.py             WEEKDAY_ORDER, WEEKDAY_NAMES, fmt_time(), fmt_money(), fmt_datetime()
  admin.py                  ShopAdmin (is_verified editable + bulk actions), NoticeAdmin (approve actions)
  templatetags/dallni.py    filters: money, clock, ar_datetime
  management/commands/seed_shops.py
templates/
  base.html                 header, nav, flash messages, footer, static links
  partials/                 shop_card.html, icons.html (inline SVG by `name`), logo.svg
  accounts/                 signup.html, login.html
  shops/                    home.html, shop_detail.html, shop_form.html, my_shop.html,
                            product_form.html, product_confirm_delete.html, notices.html
static/
  css/style.css             all styles + design tokens (top of file)
  css/fonts.css             @font-face for local Almarai/Manrope
  fonts/                    woff2 files
  img/favicon.svg
```

URLs (names in parentheses): `/` (home), `/shop/<pk>/` (shop_detail), `/notices/` (notices), `/accounts/signup/` (signup), `/accounts/login/` (login), `/accounts/logout/` (logout, POST only), `/my/shop/` (my_shop), `/my/shop/create/` (shop_create), `/my/shop/edit/` (shop_edit), `/my/shop/products/new/` (product_create), `/my/shop/products/<pk>/edit/` (product_edit), `/my/shop/products/<pk>/delete/` (product_delete), `/admin/`.

---

## 5. Data model, field by field

### accounts.User (`AUTH_USER_MODEL = "accounts.User"`)
| Field | Type | Notes |
| --- | --- | --- |
| `phone` | CharField(20), unique | `USERNAME_FIELD`. Normalized in `save()` and in the manager: Arabic-Indic digits converted, spaces/dashes/`()`/`.` stripped, `+20`/`0020`/`20…` → leading `0`. |
| `name` | CharField(80), blank | optional display name |
| `is_active` | Boolean, default True | |
| `is_staff` | Boolean, default False | admin access |
| `date_joined` | DateTime, default now | |
| password | inherited | |
`UserManager.create_user(phone, password)` / `create_superuser(...)`. `display_name`, `get_full_name()`, `get_short_name()` return `name or phone`.
Phone rule (`is_valid_egypt_phone`): `^01\d{9}$` (mobile) or `^0[2-9]\d{7,8}$` (landline).

### shops.Shop
| Field | Type | Notes |
| --- | --- | --- |
| `owner` | OneToOne → User, related_name `shop` | one shop per account |
| `name` | CharField(120) | |
| `category` | CharField(20), choices | `pharmacy` صيدلية, `restaurant` مطعم, `supermarket` سوبر ماركت, `bakery` مخبز, `cafe` كافيه, `craftsman` صنايعي, `other` أخرى |
| `phone` | CharField(20) | normalized on save |
| `whatsapp` | CharField(20), blank | falls back to `phone` in `whatsapp_number` |
| `address` | CharField(200) | |
| `description` | TextField(600), blank | short blurb |
| `is_verified` | Boolean, default False | set by admin only |
| `created_at` / `updated_at` | auto | `updated_at` drives "آخر تحديث" |
Properties: `whatsapp_number` (international digits: leading `0` → `20`), `tel_link`, `whatsapp_link` (`https://wa.me/<number>`), `hours_map()`, `ordered_hours()` (Saturday-first order), `open_state(now=None)`.

### shops.OpeningHours
| Field | Type | Notes |
| --- | --- | --- |
| `shop` | FK → Shop, related_name `hours` | |
| `weekday` | PositiveSmallInteger 0–6 | Python weekday: Monday=0 … Sunday=6 |
| `is_closed` | Boolean | closed all day |
| `open_time` / `close_time` | TimeField, nullable | `close_time <= open_time` means the shift crosses midnight |
Unique constraint on `(shop, weekday)`. Exactly seven rows are created per shop by `shop_create` / `seed_shops`.

### shops.Product
| Field | Type | Notes |
| --- | --- | --- |
| `shop` | FK → Shop, related_name `products` | |
| `name` | CharField(120) | |
| `price` | DecimalField(10,2) | Egyptian pounds; rendered via `|money` filter |
| `note` | CharField(120), blank | e.g. "بالكيلو" |
| `created_at` | auto | |

### shops.Notice
| Field | Type | Notes |
| --- | --- | --- |
| `author` | FK → User, related_name `notices` | must be signed in to post |
| `title` | CharField(120) | |
| `body` | TextField(600) | |
| `is_approved` | Boolean, default False | admin-only; public list filters on it |
| `created_at` | auto | |
| `approved_at` | DateTime, nullable | set by `NoticeAdmin.save_model` / bulk action |

---

## 6. Conventions to follow

- **RTL + Arabic.** `base.html` sets `dir="rtl" lang="ar"`. All user-facing strings are Egyptian Arabic. No English UI copy. Use the `{% load dallni %}` filters for money (`{{ price|money }}` → `85` / `12.50`), time (`{{ t|clock }}` → `9:00 ص`), and datetimes (`{{ dt|ar_datetime }}` → `18 ديسمبر 2026، 8:00 م`). Never rely on Django's automatic localization for prices or dates.
- **Design tokens only.** Use the CSS variables at the top of `static/css/style.css` (`--primary`, `--secondary`, `--soft`, `--text`, `--muted`, `--line`, `--radius`, `--tap`). Do not hard-code hex values in templates.
- **Tap targets ≥ 44px** (`--tap`). Buttons and chips already comply; keep it that way.
- **Mobile-first.** Base styles target a 390px viewport; the two breakpoints are 560px and 860px. The shop list becomes two columns at 860px.
- **Inline SVG icons** come from `{% include "partials/icons.html" with name="phone" %}`. Add new icons there, never external icon fonts.
- **Server-rendered forms** with manual field loops (label + widget + hint + errors), no third-party form styling.
- **Function-based views**, `messages.success(...)` after mutations, `login_required` for owner pages, `getattr(request.user, "shop", None)` for the one-shop rule.
- **Arabic labels on model fields** (`verbose_name`) so the Django admin reads naturally; admin UI language is Arabic because `LANGUAGE_CODE = "ar"`.
- **No secrets in the repo.** `SECRET_KEY`/`DEBUG`/`ALLOWED_HOSTS` come from the environment with dev defaults; `db.sqlite3` and `.venv` are gitignored.
- Keep comments and docstrings in Arabic where they explain product behaviour (matching the existing code), and keep them short.

---

## 7. What is finished in v1

- Accounts: sign up with phone + password (auto-login), log in, log out (POST).
- My shop: create and edit name, category, phone, WhatsApp, address, description, and opening/closing time for each of the 7 weekdays, including closed days and shifts that cross midnight.
- Products: add, edit, delete (name, price in EGP, optional note), owner-scoped (`get_object_or_404(Product, pk=pk, shop=shop)`).
- Public home: search (shop name, description, address, product name), category chips, "مفتوح دلوقتي" filter computed from the hours and the current Cairo time, result count, shop cards with name, category, open/closed + closing time, call button.
- Public shop page: all owner data, call + WhatsApp buttons, weekly hours table with today highlighted, product list with prices, "آخر تحديث" line.
- Verification: shops start unverified; admin marks "موثّق" (list_editable + bulk actions). Public page shows "موثّق" or "قيد المراجعة".
- Notices: signed-in users submit a notice (stays pending), admins approve from the admin (checkbox or bulk action), approved notices appear publicly with author name and date.
- Seed command with 10 believable shops, 37 products, 3 notices.
- Self-hosted fonts, favicon, `.gitignore`, `.env.example`, `requirements.txt`, Arabic README for Windows.
- Verified end to end in a real browser: signup → shop creation → product → public page → search/filter → admin approval → public notice. Screenshots exist outside the repo (not shipped in the zip).

---

## 8. Deliberately not built yet

- OTP/SMS verification of phone numbers.
- The used market (سوق المستعمل): listings with photos, price, and admin review before publishing.
- Image upload for shops and products (no `MEDIA_ROOT`/Pillow setup yet).
- Password reset by SMS or email; admin does `python manage.py changepassword <phone>` for now.
- Maps, GPS, distance sorting, delivery zones.
- Multi-branch shops, staff accounts, analytics, ratings/reviews.
- Production deployment: no `collectstatic` run, no Gunicorn/WhiteNoise, no HTTPS settings, no backups.
- Tests: there is no test suite yet; the v1 proof was a scripted browser run.

---

## 9. Next steps, in order

1. **Tests first.** Add `shops/tests.py` covering `Shop.open_state()` (daytime shift, overnight shift, closed day, next-opening search), signup validation (duplicate phone, Arabic digits), one-shop-per-account, and notice visibility (pending vs approved). `python manage.py test` must pass.
2. **OTP verification.** Add a `PhoneVerification` model (phone, code hash, expires_at, attempts), a provider hook (Twilio/Vodafone SMS or a manual code in development), and require verification before a shop can be created. Keep a `DEBUG` bypass for local work.
3. **Images.** Add `ImageField` for `Shop.logo` and `Product.image`, configure `MEDIA_ROOT`/`MEDIA_URL`, Pillow in requirements, thumbnails in the shop page and cards.
4. **Used market (سوق المستعمل).** New app `market`: `Listing` (seller, title, description, price, condition, photos, `is_approved`, `sold_at`), submit → admin review → public list with filters. Reuse the Notice approval pattern.
5. **Owner dashboard improvements.** Show "your shop is missing X" hints, quick open/closed toggle ("مقفول مؤقتًا") for today, and a simple view counter.
6. **Search and SEO.** Add `?q=` ranking (verified first, open first), slug URLs (`/shop/<slug>/` keeping `<pk>` working), `sitemap.xml`, Open Graph tags, and JSON-LD `LocalBusiness`.
7. **Production readiness.** `whitenoise` + `collectstatic`, `DEBUG=0` settings review, `SECURE_*` headers, Postgres option, and a one-page deployment note for a cheap VPS or PythonAnywhere.
8. **Moderation tools.** Notice/listing reject reasons, a "reported" flag, and admin email/SMS notification when something is waiting for review.

---

## 10. Gotchas

- `Shop.open_state()` is the only place that decides open/closed. Anything that needs the state (home cards, shop page, dashboard) calls it; do not re-implement the logic in templates.
- `opens_in_days` + `opens_weekday` are computed together so "يفتح بكرة/السبت" stays correct for the time passed in.
- The shop form uses a **plain formset** (`HoursFormSet`, 7 hidden `weekday` fields) rather than an inline formset, because the shop has no PK before the first save. `_save_hours()` upserts with `update_or_create(shop, weekday)`.
- `seed_shops --reset` only deletes the phones listed in `SHOPS`; never widen it to a prefix or you will delete the superuser.
- The Django admin is Arabic because of `LANGUAGE_CODE = "ar"`; changing that language changes the admin, not the public site (all public copy is hard-coded Arabic).
- Fonts are local (`static/css/fonts.css`), so the site renders correctly offline; do not swap in a Google Fonts `<link>`.
- `DEBUG=True` serves static files through `runserver`; production needs `collectstatic` and a static server.
