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
2. **Django (latest, 6.1.x) + PostgreSQL on Supabase.** One project, small focused apps, server-rendered templates. No SPA, no API layer yet. SQLite is only the local fallback when `DATABASE_URL` is unset, and the test database.
3. **Plain CSS only.** No Tailwind, no Bootstrap, no CSS framework. All styling lives in `static/css/style.css` using CSS custom properties.
4. **Identity: IDH-style neutral + Dallni emerald** (decided 2026-12-24, replaced navy + emerald at the owner's request; modelled on the IDH console look with its red accent swapped for emerald). Graphite neutrals: text `#171C1F`, `--text-2 #4B5459`, `--muted #687075`, page `--page #F5F6F7`, white cards/header/footer with hairline borders (`--line rgba(23,28,31,.09)`, `--line-strong .16`), radius 16 for cards, 8 for buttons/inputs/navlinks, soft shadows (`--shadow-md 0 8px 24px rgba(0,0,0,.06)`). One accent: `--accent #10B981` (logo tile, open dot, badges), `--accent-ink #047857` (primary buttons with white text 5.5:1, active chips/nav, links, focus ring), `--accent-hover #065F46`, `--accent-soft #ECF7F2` (active nav, today's hours, new notifications). Icon tiles are neutral `--surface-2` with `--text-2` icons. Blue `--secondary #2563EB` only for the verified badge. Red `--danger #B42332` only for errors and the discount badge. Font **IBM Plex Sans Arabic** 400/500/600 (arabic, latin, latin-ext woff2 per weight) self-hosted in `static/fonts/`; Cairo was removed.
5. **Owners maintain their own data.** The admin does not enter shop data; the owner does. The admin only verifies shops and approves notices.
6. **One shop per account** in v1 (`OneToOneField`). Multi-branch comes later if ever.
7. **Verification:** every new shop starts unverified ("قيد المراجعة") and an admin marks it "موثّق" from the Django admin.
8. **Notices and the used market are published only after his review.** People post, he approves. In v1 only the noticeboard exists; the used market (سوق المستعمل) is planned, not built.
9. **OTP phone verification is planned**, not built. v1 uses phone number + password with no SMS step.
10. **Arabic copy throughout**, `dir="rtl" lang="ar"`, tap targets at least 44px, prices in جنيه (ج.م) with Western digits.
11. **Supabase is used as a managed Postgres + Storage only** (decided 2026-12-18). Django keeps its own auth, sessions and admin; we do not use Supabase Auth, PostgREST/Data API, Realtime or Edge Functions. Images go to Supabase Storage through its S3 endpoint (`django-storages`) when `SUPABASE_STORAGE_BUCKET` is set, otherwise to local `media/`. Every table has RLS enabled with no policies, so the Data API sees nothing.
12. **Three kinds of account** (decided 2026-12-18): **admin** = `is_staff` (the project owner; never pushed to create a shop, lands on the dashboard `/manage/`), **shop owner** = `account_type="owner"` (lands on "متجري"), **regular user** = `account_type="customer"` (lands on home; can post notices, later the used market). Signup asks which one; `?type=owner` preselects owner (all "سجّل متجرك" links use it). Creating a shop turns a customer into an owner (`User.make_owner()`). Redirects go through `accounts.models.home_url_for(user)`; `?next=` still wins.
13. **Admin works from `/manage/`** (the `panel` app, decided 2026-12-18): a Dallni-styled, mobile-friendly dashboard for the daily work (numbers, verify shops, publish/reject notices). Django's `/admin/` stays for full data editing, themed with `static/css/admin.css` + `templates/admin/base_site.html`. New moderation features go into `panel`, not into Django admin.
14. **Reviews publish immediately** (decided 2026-12-18): signed-in users rate a shop 1–5 with an optional comment, and rate products 1–5 (stars only). One rating per account per shop/product (posting again edits it). Owners cannot rate their own shop or products. Admin hides abusive reviews from `/manage/reviews/` (hidden reviews are not shown or counted). Reviewers appear by `User.public_name` ("مستخدم دلّني" when no name); **phone numbers are never shown publicly**.
15. **Craftsmen are a people directory** (decided 2026-12-24): category `craftsman` = a person, not a shop. Their page is name, photo, phone/WhatsApp, exact trade (`Shop.trade`: سبّاك، كهربائي، نجّار…), description, reviews. **No products and no opening hours** (price is agreed by phone); address is optional (the area they work in). On home, choosing "صنايعي" hides "مفتوح دلوقتي" and shows trade chips (`?category=craftsman&trade=plumber`). Photo (`Shop.photo`) is optional for everyone: logo for shops, a round face photo for craftsmen.
16. **Scale target: ~30,000 visitors** (people browsing, not shops). Public pages must do filtering, ordering and pagination in the database, never load all shops into Python.

---

## 3. Stack and how to run

- Python 3.12+ (tested on 3.14.8), **Django 6.1.4**. `requirements.txt` lists only the project's direct dependencies, pinned: Django, `psycopg[binary]`, `dj-database-url`, `python-dotenv`, `whitenoise`, `Pillow`, `django-storages[s3]`, `gunicorn`, `tzdata`. **Never overwrite it with `pip freeze`.**
- Database: `DATABASE_URL` set → Postgres (Supabase **Session pooler**, port 5432, IPv4). If the URL uses port 6543 (transaction pooler), settings disable server-side cursors and persistent connections automatically. Unset → SQLite at `db.sqlite3`.
- `python manage.py test` always uses SQLite (or `TEST_DATABASE_URL` if set), never Supabase.
- `.env` in the project root is loaded automatically by `python-dotenv` (real env vars win).
- Static files: WhiteNoise. In production (`DEBUG=0`) storage is `CompressedManifestStaticFilesStorage`, so `collectstatic` is required before starting.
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

Demo logins created by `seed_shops` (9 shops + 3 craftsmen): `01001234567`, `01102345678`, `01203456789`, `01004567890`, `01505678901`, `01006789012` (carpenter), `01107890123`, `01208901234`, `01009012345`, `01510123456`, `01211223344` (plumber), `01022334455` (electrician) — password for all: `Dallni@1234`. `seed_shops --reset` deletes and recreates only those seeded accounts (it does not touch the superuser).

Environment variables (from the environment or `.env`; see `.env.example`):

| Variable | Default | Notes |
| --- | --- | --- |
| `DJANGO_DEBUG` | `1` | `0` turns on HTTPS redirect, secure cookies, HSTS (30 days), proxy SSL header |
| `DJANGO_SECRET_KEY` | dev key | startup fails if empty while `DEBUG=0` |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` | comma separated |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | empty | `https://domain` in production |
| `DATABASE_URL` | empty (SQLite) | Supabase session pooler URL |
| `DB_CONN_MAX_AGE` / `DB_SSL_REQUIRE` | `60` / `1` | persistent connections + health checks |
| `DJANGO_CACHE` | empty (LocMem) | `db` → `DatabaseCache` table `dallni_cache` (run `createcachetable`); use it in production so rate limits are shared across gunicorn workers |
| `TEST_DATABASE_URL` | empty | optional Postgres for `manage.py test` |
| `SUPABASE_STORAGE_BUCKET` | empty (local `media/`) | public bucket name; also needs `SUPABASE_URL`, `SUPABASE_S3_ACCESS_KEY_ID`, `SUPABASE_S3_SECRET_ACCESS_KEY`, `SUPABASE_S3_REGION` |

---

## 4. Project structure

```
manage.py
dallni/                     project config
  settings.py               .env + env-driven settings: DATABASE_URL, CACHES, WhiteNoise, production security, PAGE_SIZE=20
core/                       shared helpers (no models)
  text.py                   normalize_arabic(): tashkeel/tatweel removed, أإآٱ→ا, ة→ه, ى/ئ→ي, ؤ→و, Arabic digits, lowercase
  ratelimit.py              too_many(key, limit, window), reset(key), client_ip(request) — cache based
  images.py                 process_image(upload) → WebP ContentFile (max side 1600, EXIF/GPS stripped, 8 MB limit, Arabic errors); delete_file()
  supabase.py               lock_tables(): ENABLE ROW LEVEL SECURITY on every public table (Postgres only); run on post_migrate
  management/commands/lock_tables.py
  urls.py                   /admin/, /accounts/, / (shops app), /favicon.ico redirect
accounts/                   authentication
  models.py                 User (phone as USERNAME_FIELD), UserManager, normalize_phone(), is_valid_egypt_phone()
  forms.py                  SignUpForm (account_type radio, name, phone, password1/2), PhoneLoginForm
  views.py                  SignUpView (auto-login; owner → shop_create, customer → home), PhoneLoginView (redirect by account kind), PhoneLogoutView (POST)
  admin.py                  custom UserAdmin keyed on phone
panel/                      admin dashboard at /manage/ (staff only, staff_member_required → login)
  views.py                  index (KPIs + pending queues), shops (filter/search incl. owner phone), shop_verify,
                            notices (pending/approved/rejected), notice_approve, notice_reject,
                            reviews (recent/low/hidden), review_hide — all actions POST, safe `next`
  tests.py
shops/                      the product itself
  models.py                 Shop, OpeningHours, Product, Notice, OpenState, Shop.open_state()
  views.py                  home, shop_detail, my_shop, shop_create, shop_edit,
                            product_create/edit/delete, notices, review_submit, review_delete, product_rate
  forms.py                  ShopForm, HoursRowForm + HoursFormSet, ProductForm (image + remove_image), NoticeForm (images: MultipleImageField, max 3),
                            ReviewForm, ProductRatingForm
  formatting.py             WEEKDAY_ORDER, WEEKDAY_NAMES, fmt_time(), fmt_money(), fmt_datetime()
  admin.py                  ShopAdmin (is_verified editable + bulk actions), NoticeAdmin (approve actions)
  templatetags/dallni.py    filters: money, clock, ar_datetime, count_ar, rating (4.6), stars (avg → 0..50 half-star step for CSS)
  management/commands/seed_shops.py
  tests.py                  open_state, DB open filter == open_state, search, pagination, ownership, notices
accounts/tests.py           phone normalization, signup, login/signup rate limits
core/tests.py
templates/
  base.html                 header, nav, flash messages, footer, static links
  partials/                 shop_card.html, icons.html (inline SVG by `name`), logo.svg, pager.html (expects `page`), notice_images.html (gallery, expects `notice`),
                            stars.html (`value`, optional `size` sm/lg; width via `data-v`, no inline style),
                            star_input.html (radios 5→1 + row-reverse so `~` lights lower stars; `prefix`, `selected`, `label`)
                            Templatetag `count_ar` for Egyptian Arabic counts: {{ n|count_ar:"محل,محلين,محلات" }}
  accounts/                 signup.html, login.html
  panel/                    base.html (tabs), index.html, shops.html, notices.html, reviews.html, _shop_row.html, _notice_row.html
  admin/base_site.html      Django admin branding + admin.css
  shops/                    home.html, shop_detail.html, shop_form.html, my_shop.html,
                            product_form.html, product_confirm_delete.html, notices.html
static/
  css/style.css             all styles + design tokens (top of file)
  css/fonts.css             @font-face for local IBM Plex Sans Arabic (400/500/600 × arabic, latin, latin-ext)
  css/admin.css             Dallni theme for Django admin (maps Django's CSS variables; light only)
  js/upload.js              Arabic "اختار صور" button + previews for image inputs (progressive enhancement)
  fonts/                    woff2 files
  img/favicon.svg
```

URLs (names in parentheses): `/manage/` (panel:index), `/manage/shops/` (panel:shops), `/manage/notices/` (panel:notices), `/manage/reviews/` (panel:reviews), `/` (home), `/shop/<pk>/` (shop_detail), `/shop/<pk>/review/` (review_submit, POST), `/shop/<pk>/review/delete/` (review_delete, POST), `/product/<pk>/rate/` (product_rate, POST), `/notices/` (notices, view only), `/notices/new/` (notice_create, login), `/notices/<pk>/` (notice_detail), `/notices/<pk>/like/` (notice_like, POST toggle), `/notices/<pk>/comment/` (notice_comment, POST), `/notices/comments/<pk>/delete/` (notice_comment_delete, POST), `/manage/comments/` (panel:comments), `/notifications/` (notifications, login; opening it marks the shown ones read), `/notifications/read/` (notifications_read_all, POST), `/accounts/signup/` (signup), `/accounts/login/` (login), `/accounts/logout/` (logout, POST only), `/accounts/profile/` (profile: name, avatar, password change; login), `/manage/users/` (panel:users), `/manage/users/<pk>/toggle/` (panel:user_toggle, POST), `/manage/users/<pk>/delete/` (panel:user_delete, confirm page + type the phone), `/my/shop/` (my_shop), `/my/shop/create/` (shop_create), `/my/shop/edit/` (shop_edit), `/my/shop/products/new/` (product_create), `/my/shop/products/<pk>/edit/` (product_edit), `/my/shop/products/<pk>/delete/` (product_delete), `/admin/`.

---

## 5. Data model, field by field

### accounts.User (`AUTH_USER_MODEL = "accounts.User"`)
| Field | Type | Notes |
| --- | --- | --- |
| `phone` | CharField(20), unique | `USERNAME_FIELD`. Normalized in `save()` and in the manager: Arabic-Indic digits converted, spaces/dashes/`()`/`.` stripped, `+20`/`0020`/`20…` → leading `0`. |
| `name` | CharField(80), blank | optional display name |
| `avatar` | ImageField `avatars/`, blank | profile photo, WebP via `process_image` in `ProfileForm`; old file deleted on replace/delete (signals in `accounts/models.py`). Shown everywhere through `partials/avatar.html` (`person`, `size` xs/sm/lg; initial letter when empty) |
| `is_active` | Boolean, default True | admin disables/enables from `/manage/users/`. Disabled = cannot log in (login says the account is disabled, only when the password is right) and **all their activity is hidden**: `Shop.objects.public()`, `Review.objects.visible()`, and `author__is_active=True` / `user__is_active=True` on notices, comments, replies, likes, product ratings and notifications. Cached counts (`rating_*`, `like_count`, `comment_count`) exclude them; `shops.models.refresh_activity_counts(user)` recomputes after a toggle. Staff still see a disabled owner's shop page. Any new public query must apply the same filter. |
| `account_type` | CharField(10), choices `customer` مستخدم / `owner` صاحب محل, default `customer` | migration 0003 marks every user who already has a shop as owner; `seed_shops` sets owner |
| `is_staff` | Boolean, default False | admin access (the "admin" account kind) |
| `date_joined` | DateTime, default now | |
| password | inherited | |
`UserManager.create_user(phone, password)` / `create_superuser(...)`. `is_owner`, `make_owner()`. `display_name`, `get_full_name()`, `get_short_name()` return `name or phone`.
Phone rule (`is_valid_egypt_phone`): `^01\d{9}$` (mobile) or `^0[2-9]\d{7,8}$` (landline).

### shops.Shop
| Field | Type | Notes |
| --- | --- | --- |
| `owner` | OneToOne → User, related_name `shop` | one shop per account |
| `name` | CharField(120) | |
| `category` | CharField(20), choices | `pharmacy` صيدلية, `restaurant` مطعم, `supermarket` سوبر ماركت, `bakery` مخبز, `cafe` كافيه, `craftsman` صنايعي, `other` أخرى |
| `phone` | CharField(20) | normalized on save |
| `whatsapp` | CharField(20), blank | falls back to `phone` in `whatsapp_number` |
| `trade` | CharField(20), choices `Shop.Trade`, blank | craftsmen only (required for them by `ShopForm.clean`, cleared for shops) |
| `photo` | ImageField `shops/`, blank | logo or craftsman photo; WebP via `process_image`; old file deleted on replace/delete |
| `address` | CharField(200), blank | required for shops by the form, optional for craftsmen |
| `description` | TextField(600), blank | short blurb |
| `is_verified` | Boolean, default False | set by admin only |
| `created_at` / `updated_at` | auto | `updated_at` drives "آخر تحديث" |
| `search_text` | TextField, not editable | `normalize_arabic(name + description + address + category label + product names)`. Rebuilt in `Shop.save()` and by a `post_save`/`post_delete` signal on `Product` (`refresh_search_text()`, which does not touch `updated_at`). On Postgres it has a `pg_trgm` GIN index (`shop_search_trgm_idx`, created in migration 0003). |
`rating_avg` (Decimal 3,2) / `rating_count`: cached from visible reviews by signals (`refresh_rating`, queryset `update`, does not touch `updated_at`). Same two fields on `Product` from `ProductRating`.
Indexes: `category`, `is_verified`. Manager `ShopQuerySet`: `with_open_now(now)` annotates `is_open_now` via `Exists` on OpeningHours; `search(q)` requires every normalized word in `search_text`.
Properties: `is_craftsman`, `kind_label` (trade label for craftsmen, category label otherwise), `whatsapp_number` (international digits: leading `0` → `20`), `tel_link`, `whatsapp_link` (`https://wa.me/<number>`), `hours_map()`, `ordered_hours()` (Saturday-first order), `open_state(now=None)`.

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
| `price` | DecimalField(10,2), `MinValueValidator(0)` | Egyptian pounds; rendered via `|money` filter |
| `sale_price` | DecimalField(10,2), null/blank | offer price; must be lower than `price` (`ProductForm.clean`). Properties `on_sale`, `current_price`, `discount_percent` (rounded, min 1), `saving` |
| `note` | CharField(120), blank | e.g. "بالكيلو" |
| `image` | ImageField `products/`, blank | WebP via `process_image`; old file deleted on replace/remove/delete (signals) |
| `created_at` | auto | |

### shops.Notice
| Field | Type | Notes |
| --- | --- | --- |
| `author` | FK → User, related_name `notices` | must be signed in to post |
| `title` | CharField(120) | |
| `body` | TextField(600) | |
| `is_approved` | Boolean, default False | admin-only; public list filters on it |
| `created_at` | auto | |
| `approved_at` | DateTime, nullable | set by `NoticeAdmin.save_model` / bulk action / panel |
| `rejected_at` | DateTime, nullable | set by panel "ارفض"; author still sees it as "اترفض"; approving clears it |
`like_count` / `comment_count`: cached by signals on `NoticeLike` / `NoticeComment` (visible comments only). `is_pending` = not approved and not rejected; `published_at` = `approved_at or created_at` (shown as "نُشر …"; the feed orders by it).

### shops.NoticeLike / shops.NoticeComment
`NoticeLike`: `notice` (related_name `likes`), `user`, unique `(notice, user)`; pressing again removes it. `NoticeComment`: `notice` (related_name `comments`), `author`, `body` (500), `is_hidden` (admin), `created_at`; index `notice_comment_idx`. Only approved notices can be liked/commented; comments publish immediately, signed-in users only; authors (and staff) delete their own; admin hides from `/manage/comments/`. Replies: `NoticeComment.parent` (one level, like Facebook): replying to a reply attaches to the top-level comment; the feed preview shows top-level comments only.

### shops.Notification
`recipient`, `actor` (nullable), `kind` (`like`, `comment`, `reply`, `approved`, `rejected`), `notice`, `comment` (nullable), `is_read`, `created_at`; index `notification_inbox_idx (recipient, is_read, -created_at)`. Always create through `Notification.send()` (never notifies yourself). Sent from views, not signals: like → notice author (unlike deletes the unread one); comment → notice author; reply → everyone in that thread + notice author; panel approve/reject → author (only on a real change). `url` points to the notice/comment anchor (rejected → `/notices/new/`). `core.context_processors.notifications` adds `unread_notifications` (one indexed count) for the header bell.

### shops.Review
`shop` (FK, related_name `reviews`), `author` (FK User, related_name `reviews`), `rating` 1–5, `comment` (Text 500, blank), `is_hidden` (admin only), `created_at`, `updated_at`. Unique `(shop, author)`; index `review_shop_idx (shop, is_hidden, -updated_at)`. Shop page lists only reviews with a comment (10 per page, `#reviews`); the star distribution counts all visible ones.

### shops.ProductRating
`product` (FK, related_name `ratings`), `author`, `rating` 1–5, timestamps. Unique `(product, author)`.

### shops.NoticeImage
`notice` (FK, related_name `images`), `image` (ImageField `notices/`, WebP), `created_at`. Up to `settings.MAX_NOTICE_IMAGES` (3) per notice; file deleted from storage on row delete.
Index `notice_public_idx` on `(is_approved, -created_at)`.

---

## 6. Conventions to follow

- **RTL + Arabic.** `base.html` sets `dir="rtl" lang="ar"`. All user-facing strings are Egyptian Arabic. No English UI copy. Use the `{% load dallni %}` filters for money (`{{ price|money }}` → `85` / `12.50`), time (`{{ t|clock }}` → `9:00 ص`), and datetimes (`{{ dt|ar_datetime }}` → `18 ديسمبر 2026، 8:00 م`). Never rely on Django's automatic localization for prices or dates.
- **Design tokens only.** Use the CSS variables at the top of `static/css/style.css` (`--primary`, `--secondary`, `--soft`, `--text`, `--muted`, `--line`, `--radius`, `--tap`). Do not hard-code hex values in templates.
- **Type, spacing and motion scales** (decided 2026-12-24, design-system phase 1). Font sizes only from the 9 `--fs-*` tokens (`caption` 12, `meta` 13, `ui` 14, `body-sm` 15, `body` 16, `title` 18, `h2` 22, `h1` 28, `display` 36); hierarchy by size and colour, weight 400/700 (600 rarely). Gaps, paddings and margins from `--space-1/2/3/4/5/6/8/12` (4–48px, 4px grid); 2px nudges inside small controls (6px icon gaps, 14px chip padding) stay literal. Transitions use `var(--dur-fast|--dur|--dur-slow) var(--ease)` (120/180/240ms, one curve) and name their properties, never `all`. Shadows: `--shadow-sm`, `--shadow-md` (hover), `--shadow-float` (floating header).
- **Control sizes** (decided 2026-12-18, the 44px buttons looked too big): buttons look 40px (`--control`), small buttons and chips 34px (`--control-sm`), inputs 44px. The **tap area stays ≥ 44px** (`--tap`) through `.btn::after` / `.chip::after`; any new clickable control smaller than 44px needs the same `::after` (and `position: relative`, and room so an `overflow` parent does not clip it).
- **Buttons:** `btn--primary` (and its alias `btn--accent`) is `--accent-ink` with white text (save, sign in, search, add); `btn--call` is the same green and is used for every call link; secondary actions are `btn--ghost` with a `--line-strong` border. Header, hero and footer are white with hairlines; there is no dark chrome any more.
- **Mobile-first.** Base styles target a 390px viewport; the two breakpoints are 560px and 860px. The shop list becomes two columns at 860px.
- **Inline SVG icons** come from `{% include "partials/icons.html" with name="phone" %}`. Add new icons there, never external icon fonts.
- **Server-rendered forms** with manual field loops (label + widget + hint + errors), no third-party form styling.
- **Function-based views**, `messages.success(...)` after mutations, `login_required` for owner pages, `getattr(request.user, "shop", None)` for the one-shop rule.
- **Arabic labels on model fields** (`verbose_name`) so the Django admin reads naturally; admin UI language is Arabic because `LANGUAGE_CODE = "ar"`.
- **No secrets in the repo.** `SECRET_KEY`/`DEBUG`/`ALLOWED_HOSTS` come from the environment with dev defaults; `db.sqlite3` and `.venv` are gitignored.
- **Public lists are paginated in the database** (`_page()` in `shops/views.py`, `settings.PAGE_SIZE`), and filters/ordering are querysets. Compute `open_state()` only for the shops on the current page.
- **Rate limits** (`core.ratelimit`): login 10/phone and 30/IP per 15 min (reset on success), signup 5/IP per hour, notices 5/user per day, ratings (shop + product) 30/user per day. Add one to any new public write endpoint.
- **Search** goes through `Shop.objects.search()`; never `icontains` on raw Arabic fields.
- `python manage.py test` must pass before finishing any change; add tests with every feature.
- Keep comments and docstrings in Arabic where they explain product behaviour (matching the existing code), and keep them short.

---

## 7. What is finished in v1

- Accounts: sign up with phone + password (auto-login), choosing "regular user" or "shop owner"; log in (redirect by account kind), log out (POST). Header shows "الإدارة" for staff, "متجري" for owners, nothing extra for regular users.
- My shop: create and edit name, category, phone, WhatsApp, address, description, and opening/closing time for each of the 7 weekdays, including closed days and shifts that cross midnight.
- Products: add, edit, delete (name, price in EGP, optional note), owner-scoped (`get_object_or_404(Product, pk=pk, shop=shop)`).
- Public home: search (shop name, description, address, product name), one filter bar ("مفتوح دلوقتي" chip, divider, category chips; one swipeable line under 860px), "مفتوح دلوقتي" filter computed from the hours and the current Cairo time, result count, shop cards with name, category, open/closed + closing time, call button. Card redesign (2026-12-24): category icon tile (`cat-<category>` icons in `partials/icons.html`, also on the filter chips), the whole card links to the shop page (stretched `.shop-card__link::after`; call button and rating link sit above it with `z-index: 1`), icon-only soft-green call button (`btn--call-soft`), address cut with an ellipsis. Grid: 1 column, 2 from 640px, 3 from 1080px.
- Public shop page: all owner data, call + WhatsApp buttons, weekly hours table with today highlighted, product list with prices, "آخر تحديث" line.
- Verification: shops start unverified; admin marks "موثّق" (list_editable + bulk actions). Public page shows "موثّق" or "قيد المراجعة".
- Notices: signed-in users submit a notice with up to 3 photos (stays pending), admins publish or reject from `/manage/`, approved notices appear publicly with author name, date and photo gallery.
- Images (2026-12-18): product photo and notice photos, resized to WebP with EXIF stripped; local `media/` or Supabase Storage. Shop logo not built yet.
- Admin dashboard `/manage/` (2026-12-18) and Dallni-themed Django admin.
- Phase 4 polish (2026-12-24): notices show the author (avatar initial + name + date) above the title, and a logged-out invite card with an icon; login/signup have the brand mark and icons on the account-type choices; "متجري" has the category tile and a 3-number summary (status, rating, products); the shop form's save/cancel bar is sticky at the bottom under 860px (`.form-actions--sticky`) and closed days fade their time inputs (`:has`).
- Shop page redesign + reviews (2026-12-18): hero (name, seal, rating line, address, status, call/WhatsApp), products with per-product stars and "قيّم المنتج" (`<details>`, no JS), sticky side column with contact + hours on ≥860px, reviews block (average, star distribution with `<progress>`, compose/edit/delete own review, paginated comments). Rating shown on home cards. `seed_shops` adds 9 demo reviews. Phase 3 (2026-12-24): category icon tile next to the shop name; under 860px the hero call/WhatsApp buttons are hidden and `.action-bar` (last child of `.shop-page`, `position: sticky; bottom: 0`, no JS) keeps them at the bottom of the screen; the hours table starts with today (rotated in `shop_detail`, labelled "النهاردة (اليوم)"). 64 tests passing.
- Error pages (2026-12-24): `templates/404.html`, `403.html`, `400.html`, `500.html` extend `errors/base_error.html` (Dallni layout, Arabic; shown only when `DEBUG=0`; 500 renders without context, so keep it free of request/user data). `CSRF_FAILURE_VIEW = core.views.csrf_failure`: a stale token (login in another tab, back button) redirects to the same-host referer with a warning message so the form reloads with a fresh token; no cookie or no safe referer → `errors/csrf.html` (403). Works in DEBUG too.
- Craftsmen directory (2026-12-24): see decision 15. Shop form toggles trade/hours with CSS `:has` on the category select (no JS); the server ignores the hours formset for craftsmen and deletes their hours rows; `product_create` redirects craftsmen back. Partial `partials/shop_avatar.html` (photo or category icon) is used on cards, the shop page and متجري.
- Product cards + offers (2026-12-24): the shop page shows products as cards (`.product-grid` / `.product-card`: photo or category placeholder, name, note, price, rating, "قيّم المنتج"); one column with the photo beside the text under 560px, two columns above. An owner sets "سعر العرض" in the product form; the card then shows a red "خصم N%" badge (`<bdi dir="ltr">` so the % stays after the number), the sale price in red, the old price struck through and "وفّر X ج.م". Offers are listed first; "متجري" shows the offer in the product table. `seed_shops` adds 3 demo offers (`SALES`).
- Notices as posts (2026-12-24): `/notices/` is view only: each notice is a post card (`partials/notice_post.html`: author avatar + name, "نُشر" date, title linking to its page, body, photos, likes/comments counts, "أعجبني" toggle + "علّق", the last 2 comments). `/notices/<pk>/` shows the full post and paginated comments (`partials/notice_comment.html`, bubbles) with the comment form for signed-in users. Writing moved to `/notices/new/` ("أضف إعلان" in the header, icon only under 420px), which also lists the author's pending/rejected notices. Rate limits: likes 300/user/day, comments 30/user/day.
- Notifications + replies (2026-12-24): bell in the header for signed-in users with a red unread count (+9 cap), `/notifications/` inbox (new ones highlighted, "علّم الكل كمقروء"), "رد" under each comment on the notice page (`<details>`, no JS), "صاحب الإعلان" label on the author's comments, linked comment highlighted via `:target`. Under 420px the header tightens its spacing to fit the bell.
- Comment composer (2026-12-24): comment and reply boxes are `.composer` (rounded input that grows with `field-sizing: content`, round send button); "رد" opens the reply box on its own row and turns into "إلغاء".
- Profiles + account admin (2026-12-24): header shows, for signed-in users, the bell and an account menu (`details.usermenu`, closed by `static/js/menu.js` on outside click/Esc; works without JS) with avatar + name and links to profile, panel/accounts (staff), my shop (owners) or "افتح صفحة لمحلك", notifications, my notices, noticeboard and logout. `/manage/users/` lists non-staff accounts (filters all/owners/customers/disabled, search), "عطّل/فعّل" and "احذف" (permanent, cascades shop, products, notices, comments, reviews, likes and image files; needs the phone typed). Staff/superuser accounts are never managed there.
- Seed command with 9 believable shops, 3 craftsmen, products, 3 notices.
- Self-hosted fonts, favicon, `.gitignore`, `.env.example`, `requirements.txt`, Arabic README for Windows.
- Structural cleanup (2026-12-18): git repo, Django 6.1.4, Supabase-ready settings, WhiteNoise, production security settings, Arabic-normalized search, DB-side "open now" filter and ordering, pagination (home + notices), rate limiting, non-negative prices, RLS lockdown, 27 tests passing. Verified on SQLite and in `DEBUG=0` with `collectstatic` + `check --deploy`; **not yet run against a real Supabase database.**
- Verified end to end in a real browser: signup → shop creation → product → public page → search/filter → admin approval → public notice. Screenshots exist outside the repo (not shipped in the zip).

---

## 8. Deliberately not built yet

- OTP/SMS verification of phone numbers.
- The used market (سوق المستعمل): listings with photos, price, and admin review before publishing.
- Shop logo/cover image (product and notice images exist).
- Password reset by SMS or email; admin does `python manage.py changepassword <phone>` for now.
- Maps, GPS, distance sorting, delivery zones.
- Multi-branch shops, staff accounts, analytics.
- Owner replies to reviews, "helpful" votes, reporting a review (only admin hide exists).
- Production deployment itself: no hosting chosen yet, no backups/monitoring (Sentry) yet. Settings, WhiteNoise and gunicorn are ready.

---

## 9. Next steps, in order

1. **Connect Supabase.** Create `dallni-dev` and `dallni-prod` projects (region near Egypt, e.g. Frankfurt), put the session-pooler URL in `.env`, run `migrate` (verifies migration 0003 trigram index and RLS lockdown on real Postgres), `createcachetable`, `createsuperuser`, `seed_shops` on dev only.
2. **OTP verification.** Add a `PhoneVerification` model (phone, code hash, expires_at, attempts), a provider hook (Twilio/Vodafone SMS or a manual code in development), and require verification before a shop can be created. Keep a `DEBUG` bypass for local work.
3. **Images, the rest.** Create the public Supabase Storage bucket and set the `SUPABASE_*` vars (code is ready, not yet tried against real Storage). Add `Shop.logo` using `core.images.process_image`, shown on cards and the shop page.
4. **Used market (سوق المستعمل).** New app `market`: `Listing` (seller, title, description, price, condition, photos, `is_approved`, `sold_at`), submit → admin review → public list with filters. Reuse the Notice approval pattern.
5. **Owner dashboard improvements.** Show "your shop is missing X" hints, quick open/closed toggle ("مقفول مؤقتًا") for today, and a simple view counter.
6. **Search and SEO.** Add `?q=` ranking (verified first, open first), slug URLs (`/shop/<slug>/` keeping `<pk>` working), `sitemap.xml`, Open Graph tags, and JSON-LD `LocalBusiness`.
7. **Deployment.** Host Django in the same region as the Supabase project (every query crosses that network). One-page deployment note, gunicorn, daily backups (Supabase Pro has them; free tier does not and pauses idle projects), Sentry, uptime check.
8. **Moderation tools.** Notice/listing reject reasons, a "reported" flag, and admin email/SMS notification when something is waiting for review.

---

## 10. Gotchas

- `Shop.open_state()` is the only place that decides open/closed. Anything that needs the state (home cards, shop page, dashboard) calls it; do not re-implement the logic in templates.
- `opens_in_days` + `opens_weekday` are computed together so "يفتح بكرة/السبت" stays correct for the time passed in.
- The shop form uses a **plain formset** (`HoursFormSet`, 7 hidden `weekday` fields) rather than an inline formset, because the shop has no PK before the first save. `_save_hours()` upserts with `update_or_create(shop, weekday)`.
- `seed_shops --reset` only deletes the phones listed in `SHOPS`; never widen it to a prefix or you will delete the superuser.
- The Django admin is Arabic because of `LANGUAGE_CODE = "ar"`; changing that language changes the admin, not the public site (all public copy is hard-coded Arabic).
- Fonts are local (`static/css/fonts.css`), so the site renders correctly offline; do not swap in a Google Fonts `<link>`.
- `DEBUG=True` serves static files through `runserver`; production needs `collectstatic` (WhiteNoise serves them, no nginx needed).
- `Shop.objects.with_open_now()` duplicates the rule of `Shop.open_state()` in SQL so the DB can filter and sort. If you change one, change the other; `test_database_filter_matches_open_state` sweeps a week every 30 minutes to catch drift.
- Supabase: use the **Session pooler** URL (IPv4). The Direct connection is IPv6-only and fails on most Windows/home networks and many hosts.
- Rating rules (who can rate, one per account, owner blocked, rate limit 30/user/day) live in `shops.views._rating_guard`; every new rating endpoint goes through it.
- Uploaded images always go through `core.images.process_image` (in the form's `clean_*`), never saved raw. In `DEBUG` Django serves `/media/`; in production images must be on Supabase Storage (WhiteNoise does not serve media).
- New tables get RLS on the next `migrate` automatically; tables created outside migrations (e.g. `createcachetable`) need `python manage.py lock_tables`.
- On Windows consoles, management commands that print Arabic may need `$env:PYTHONIOENCODING="utf-8"` when output is piped.
- The project folder sits in OneDrive; recommend moving it out (SQLite and `.venv` do not like sync). The only virtual environment is `.venv/` (an old `venv/` was deleted on 2026-12-18).
