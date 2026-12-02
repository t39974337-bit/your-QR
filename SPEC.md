## IMPORTANT RULES

1. `SPEC.md` є єдиним джерелом вимог до проєкту.
2. Не можна додавати функціонал, якого немає у специфікації.
3. Не можна змінювати технологічний стек без дозволу власника проєкту.
4. Реалізація відбувається строго по фазах, у порядку, визначеному roadmap.
5. Не можна самостійно переходити до наступної фази — потрібен явний дозвіл власника проєкту.
6. Якщо вимога неоднозначна — спочатку запитати власника проєкту й отримати уточнення перед реалізацією.

# HyenaQR — специфікація та roadmap

Назва проєкту: HyenaQR

## Ідея проєкту

HyenaQR — вебсервіс для створення персональних або бізнес-сторінок, які відкриваються через QR-код або NFC-мітку.

Користувач реєструється на сайті, створює власну сторінку і отримує для неї постійне коротке посилання, наприклад:

https://ihavea.page/p/A7xK29

До цього посилання автоматично генерується QR-код. Це ж посилання у майбутньому можна записувати на NFC-мітку.

### Головна перевага сервісу

QR-код та NFC-мітка залишаються незмінними, але користувач може змінювати інформацію або кінцеве посилання, на яке вони ведуть.

Наприклад:
сьогодні QR-код веде на Google Reviews,
завтра власник може змінити його на Instagram,
але сам QR-код передруковувати не потрібно.

Сервіс також має збирати базову аналітику переходів:
- кількість відкриттів;
- дата та час переходу;
- тип пристрою;
- браузер;
- статистика за днями.

### Основна цільова аудиторія

- малий бізнес;
- кафе;
- магазини;
- салони;
- майстри;
- власники тварин;
- звичайні користувачі, яким потрібна персональна сторінка або QR-візитка.

## Типи сторінок

### 1. Redirect

Користувач задає посилання.
Після сканування QR-коду система автоматично перенаправляє відвідувача на заданий сайт.

Приклад:
QR → ihavea.page/p/123 → Google Reviews.

### 2. Social Media Page

Міністорінка з посиланнями користувача:
- Instagram;
- Telegram;
- Facebook;
- TikTok;
- GitHub;
- інші соціальні мережі.

### 3. Animal ID

Сторінка домашньої тварини.
Може містити:
- фото;
- ім'я;
- опис;
- контакт власника;
- додаткову інформацію.

QR-код можна прикріпити до нашийника.

### 4. Payment / Bank Details

Сторінка з реквізитами або посиланнями для оплати.

## Основний функціонал

### 1. Авторизація

- реєстрація;
- вхід;
- вихід;
- особистий кабінет користувача.

### 2. Dashboard

Після входу користувач бачить:
- список своїх сторінок;
- тип сторінки;
- кількість переглядів;
- кнопку редагування;
- кнопку видалення;
- кнопку перегляду QR-коду;
- кнопку створення нової сторінки.

### 3. Створення сторінки

Форма повинна містити:
- назву сторінки;
- тип сторінки;
- дані сторінки залежно від типу.

Після створення:
- генерується унікальний slug;
- створюється постійне посилання;
- генерується QR-код.

Приклад:
https://site.com/p/A7xK29

### 4. Redirect system

При відкритті `/p/<slug>/` система повинна:
- знайти сторінку в базі;
- записати перегляд у статистику;
- визначити тип сторінки;
- або перенаправити користувача;
- або показати відповідну сторінку.

### 5. Редагування

Користувач може змінювати вміст сторінки.
При цьому slug та QR-код не повинні змінюватися.

### 6. QR generation

Для кожної сторінки автоматично створюється QR-код.
QR повинен містити постійне посилання на сторінку.

Користувач повинен мати можливість:
- переглянути QR;
- завантажити QR як PNG.

### 7. Analytics

Для кожного переходу зберігати:
- сторінку;
- дату;
- час;
- тип пристрою;
- браузер.

У dashboard показувати:
- загальну кількість переходів;
- переходи за останні 7 днів;
- переходи за останні 30 днів;
- простий графік статистики.

### 8. Admin panel

Адміністратор повинен мати можливість:
- переглядати користувачів;
- переглядати сторінки;
- переглядати статистику;
- блокувати або видаляти проблемні сторінки.

## Technology Stack

Backend:
- Python
- Django

Database:
- SQLite для локальної розробки
- PostgreSQL для production

Frontend:
- HTML
- CSS
- JavaScript
- Bootstrap 5

QR generation:
- Python qrcode library
- Pillow

Analytics charts:
- Chart.js

Authentication:
- Django built-in authentication system

Version control:
- Git
- GitHub

Deployment:
- PythonAnywhere або Render

Static files:
- Django static files

Media files:
- Django media uploads

## Database models

Page:
- id
- owner
- name
- slug
- page_type
- target_url
- created_at
- updated_at
- is_active

Visit:
- id
- page
- visited_at
- device_type
- browser

SocialMediaPage:
- page
- instagram
- telegram
- facebook
- tiktok
- github

AnimalProfile:
- page
- pet_name
- photo
- description
- owner_name
- owner_phone

PaymentPage:
- page
- payment_title
- card_number
- iban
- additional_info

## DEVELOPMENT ROADMAP

### PHASE 1 — CORE MVP

Goal:
Create the basic working flow of the platform.

Implement:

1. Django project setup.
2. User registration.
3. Login/logout.
4. User dashboard.
5. Create Redirect Page.
6. Generate a unique permanent slug for every page.

Example:
https://site.com/p/A7xK29

7. Allow the user to specify a target URL.

Example:
```text
site.com/p/A7xK29
→
https://google.com/...
```

8. Generate a QR code containing the permanent page URL.
9. Display the QR code in the dashboard.
10. Allow downloading the QR code as PNG.
11. Allow editing the target URL without changing the slug or QR code.
12. Allow deleting/deactivating a page.
13. Track every visit to `/p/<slug>/`.
14. Store:
    - page;
    - visit date/time.

15. Display:
    - total number of visits.

Required working flow:

```text
Register
→ Login
→ Create Redirect Page
→ Get permanent URL
→ Generate QR
→ Scan QR
→ Visit /p/<slug>/
→ Save Visit
→ Redirect to target URL
→ Show visit in dashboard
```

Do not continue to Phase 2 until this flow works correctly.

### PHASE 2 — PAGE TYPES

Goal:
Allow one platform to provide multiple types of smart pages.

Add page types:

#### 1. Redirect Page

Already implemented in Phase 1.

Fields:
- name;
- target_url.

#### 2. Social Media Page

Instead of redirecting immediately, display a public profile page.

Fields:
- title/name;
- profile image;
- description;
- Instagram;
- Telegram;
- Facebook;
- TikTok;
- YouTube;
- GitHub;
- website.

Only display links that the owner has provided.

Example:

```text
site.com/p/Tanya123

→

[Tanya]
description

[Instagram]
[Telegram]
[GitHub]
```

#### 3. Animal ID Page

Create a public identification page for a pet.

Fields:
- pet name;
- photo;
- species;
- short description;
- owner name;
- contact phone;
- optional contact information;
- additional notes.

Potential use:
The permanent QR code can be placed on a pet tag/collar.

Important:
Do not publicly expose unnecessary private information.
The owner chooses which contact information is visible.

#### 4. Payment / Bank Details Page

Fields:
- page title;
- recipient name;
- IBAN;
- optional payment link;
- additional information.

Add convenient copy buttons for textual payment details.

Do not process payments directly.
The platform only displays user-provided payment information or links.

#### 5. Page type architecture

The core Page model must remain responsible for:
- owner;
- slug;
- page type;
- creation date;
- active status.

Type-specific information should be stored separately.

Changing content must NEVER change the permanent slug.

### PHASE 3 — ADVANCED ANALYTICS

Goal:
Provide useful analytics to page owners.

Extend Visit model.

Collect:
- visited_at;
- page;
- device category;
- browser;
- operating system;
- referrer when available.

Do not use invasive fingerprinting.

Dashboard analytics:

1. Total visits.
2. Visits today.
3. Visits during last 7 days.
4. Visits during last 30 days.
5. Visits grouped by day.
6. Device distribution.
7. Browser distribution.

Use Chart.js for graphs.

Create an analytics page:

`/dashboard/pages/<id>/analytics/`

Display:

- total scans/visits;
- daily chart;
- device statistics;
- browser statistics;
- recent activity.

Analytics must work for all page types.

### PHASE 4 — QR MANAGEMENT

Goal:
Improve QR functionality and make it suitable for real use.

Implement:

1. QR preview.
2. PNG download.
3. High-resolution QR generation.
4. Optional QR customization:
   - size;
   - error correction level.

5. Show the permanent URL near the QR code.

6. Add a printable QR layout.

Example:

```text
-------------------------
|                       |
|       [ QR CODE ]      |
|                       |
|      Scan here        |
|                       |
-------------------------
```

7. Validate generated QR codes.

Important:
The QR code always points to the permanent platform URL.

Never generate a QR directly to target_url.

Correct:

```text
QR
→ site.com/p/A7xK29
→ platform
→ destination
```

Incorrect:

```text
QR
→ instagram.com/...
```

### PHASE 5 — NFC SUPPORT

Goal:
Make platform pages usable with physical NFC tags.

NFC does NOT require a separate backend system.

QR and NFC must use the same permanent URL.

Example:

QR:
site.com/p/A7xK29

NFC:
site.com/p/A7xK29

Both open the same Page.

Add an NFC instructions section where the user can see:

"Write this URL to your NFC tag:"

https://site.com/p/A7xK29

Provide:
- Copy URL button;
- basic instructions;
- QR alternative.

Do not attempt to directly control arbitrary NFC hardware from the Django backend.

The web platform manages the destination.
The physical NFC tag only stores the URL.

### PHASE 6 — BUSINESS USE CASES

Goal:
Make the product useful for small businesses.

Add page templates/use cases:

1. Google Review redirect.
2. Digital business card.
3. Social links.
4. Restaurant/menu redirect.
5. Contact page.
6. Wi-Fi information page if implemented safely.
7. Business information page.

When creating a page, allow:

```text
Create Page
→ Choose purpose
```

Examples:

```text
[Google Reviews]
[Social Media]
[Business Card]
[Animal ID]
[Payment Details]
[Custom Redirect]
```

Templates should reuse the existing Page system instead of creating separate unrelated systems.

### PHASE 7 — USER EXPERIENCE

Goal:
Make the platform understandable for non-technical users.

Redesign dashboard.

Dashboard structure:

Overview

- Total pages
- Total visits
- Visits this month

My Pages

Each card displays:

- page name;
- type;
- permanent URL;
- total visits;
- QR preview.

Actions:

```text
[Open]
[Analytics]
[Edit]
[QR]
[Delete]
```

Add:

1. Empty states.
2. Form validation.
3. Success/error notifications.
4. Confirmation before deletion.
5. Responsive mobile design.
6. Helpful explanations for page types.
7. Copy-to-clipboard buttons.
8. Proper 404 pages.
9. Loading/error states where necessary.

The interface should work well on mobile because most visitors will access pages by scanning QR/NFC with a phone.

### PHASE 8 — PAGE CUSTOMIZATION

Goal:
Allow owners to personalize public pages.

For page types that display content, allow:

- profile/logo image;
- page title;
- description;
- button labels;
- optional theme;
- optional background;
- basic layout selection.

Do not create a complex drag-and-drop page builder.

Keep customization simple.

Possible templates:

Minimal
Business
Personal
Pet

Redirect pages do not need visual customization because visitors are immediately redirected.

### PHASE 9 — ADMINISTRATION

Goal:
Allow platform administrators to manage the service.

Use Django Admin and, if needed, create a custom admin dashboard.

Admin should be able to:

- view users;
- view pages;
- search pages;
- view page type;
- view creation date;
- view number of visits;
- deactivate pages;
- delete inappropriate pages;
- inspect reported content.

Add:

Page.is_active

If false:

`/p/<slug>/`

must NOT redirect or display the original content.

Instead display:

"This page is currently unavailable."

### PHASE 10 — SECURITY AND PRIVACY

Goal:
Prepare the project for public use.

Implement:

1. Django CSRF protection.
2. Secure authentication.
3. Server-side permission checks.

A user must NEVER be able to edit another user's page by changing an ID in the URL.

Always verify:

`page.owner == request.user`

4. Validate URLs.
5. Validate uploaded images.
6. Restrict upload size.
7. Prevent unsafe file uploads.
8. Rate-limit suspicious requests where appropriate.
9. Escape user-generated content.
10. Keep SECRET_KEY and credentials in environment variables.
11. DEBUG=False in production.
12. Configure ALLOWED_HOSTS.
13. Use HTTPS in production.

Privacy:

Only collect analytics necessary for the service.

Do not implement browser fingerprinting.

Do not expose raw visitor IP addresses to ordinary page owners.

Provide a simple privacy explanation describing what analytics are collected.

### PHASE 11 — PRODUCTION DATABASE AND DEPLOYMENT

Goal:
Move from development environment to a publicly accessible service.

Development:
SQLite

Production:
PostgreSQL

Deployment:

Preferred:
- Render

Alternative:
- PythonAnywhere

Configure:

- environment variables;
- PostgreSQL;
- migrations;
- static files;
- media files;
- production settings;
- HTTPS;
- custom domain later.

Create requirements.txt.

Use Git/GitHub for version control.

Never commit:
- .env;
- database passwords;
- SECRET_KEY;
- private credentials.

### PHASE 12 — LANDING PAGE

Goal:
Explain the product to potential users and business-incubator judges.

Create a public landing page.

Sections:

#### 1. Hero

Example concept:

"One QR. One NFC tag.
Change what happens behind it anytime."

#### 2. How it works

```text
Create page
→ Get QR/NFC link
→ Place it physically
→ Manage destination online
→ View analytics
```

#### 3. Use cases

- Google Reviews
- social media
- digital business cards
- pets
- menus
- payments

#### 4. Advantages

- permanent QR;
- editable destination;
- several page types;
- analytics;
- QR + NFC support;
- simple management.

#### 5. Call to action

[Create your page]

### PHASE 13 — DEMO FOR BUSINESS INCUBATOR

Goal:
Prepare a short reliable demonstration.

Create demo account.

Prepare at least 3 demo pages:

1. Google Review Redirect.
2. Social Media Page.
3. Animal ID Page.

Prepare a physical or printed QR code.

Demo scenario:

1. Show QR.
2. Scan it using a phone.
3. Page opens.
4. Return to dashboard.
5. Show that visit counter increased.
6. Change destination URL.
7. Scan SAME QR again.
8. Show that it now opens the new destination.
9. Show analytics.

The demonstration must clearly prove the main idea:

The physical QR/NFC remains the same,
while its online content/destination can be changed.

### PHASE 14 — OPTIONAL FUTURE FEATURES

These features are NOT required for MVP.

Only consider after the main platform is stable:

- custom domains;
- custom short links;
- teams/business accounts;
- multiple employees per business;
- CSV analytics export;
- more advanced statistics;
- bulk QR generation;
- scheduled redirects;
- expiration dates;
- password-protected pages;
- additional page templates;
- API;
- paid plans;
- subscription system;
- branding removal for paid accounts.

Do NOT implement these features unless explicitly requested.

## Уточнення архітектури HyenaQR

Це уточнення має пріоритет над попередніми пунктами специфікації у разі суперечності.

### Незмінність типу та прив'язки QR-коду

Кожен QR-код може бути прив'язаний лише до однієї сторінки та одного типу сторінки.

Під час активації користувач обирає один із чотирьох типів:

1. Animal ID;
2. Digital Business Card;
3. Payment Details;
4. Redirect.

Після остаточного підтвердження вибору тип фіксується назавжди. Власник може необмежено редагувати лише вміст обраного типу, але не може змінити тип сторінки через особистий кабінет, API або параметри запиту.

Постійне посилання, slug та QR-код залишаються незмінними протягом усього життєвого циклу сторінки.

### Правила власності та активації

- Один QR-код має лише одного власника.
- Один QR-код може бути прив'язаний лише до однієї активованої сторінки.
- Після активації повторна активація цього QR-коду іншим користувачем заборонена.
- Видалення сторінки не звільняє QR-код для повторної активації іншою особою.
- Власник може змінювати поля власної сторінки, але не її тип.
- Для Animal ID, Digital Business Card і Payment Details потрібні окремі публічні шаблони та форми.
- Redirect є єдиним типом, який автоматично перенаправляє відвідувача на зовнішній URL.
- Перед остаточною активацією система повинна показати користувачу вибраний тип і вимагати явного підтвердження.

### Оновлений план архітектури

#### Базова сутність Page

`Page` залишається центральною сутністю постійного QR/NFC-посилання і містить щонайменше:

- власника (`owner`);
- незмінний `slug`;
- зафіксований тип (`page_type`);
- статус активації;
- дату створення;
- активний статус (`is_active`).

Зв'язок між QR-кодом і `Page` є одноразовим: після активації він не може бути переданий іншому власнику або іншій сторінці, зокрема після видалення сторінки.

#### Активація

1. Користувач створює або отримує постійне посилання та QR-код.
2. Обирає один із чотирьох дозволених типів.
3. Бачить екран підтвердження з обраним типом.
4. Після явного підтвердження система зберігає власника й тип як незмінні серверні дані.
5. Надалі сервер відхиляє будь-яку спробу змінити `page_type`, власника або повторно активувати цей QR-код.

#### Дані типів сторінок

Дані кожного типу зберігаються окремо та пов'язані з однією базовою `Page`:

- `AnimalProfile` — дані Animal ID;
- `BusinessCardProfile` — дані Digital Business Card;
- `PaymentPage` — реквізити Payment Details;
- дані Redirect — цільова URL-адреса в базовій `Page` або окремій пов'язаній сутності.

Публічний маршрут `/p/<slug>/` спочатку перевіряє активність сторінки та записує візит. Після цього він або відображає окремий публічний шаблон відповідного типу, або для Redirect виконує перенаправлення на дозволену зовнішню URL-адресу.

#### Серверні обмеження

Обмеження незмінності типу й власника мають перевірятися на сервері у формах, представленнях, API та на рівні моделі/бази даних. Приховування поля типу в інтерфейсі не є достатнім захистом.

### Активація чистого QR-коду

Сервіс може створювати QR-коди заздалегідь. До активації такий QR-код містить постійне посилання HyenaQR, але не має власника й не прив'язаний до сторінки.

У розділі «Активуйте сторінку» користувач сканує чистий QR-код камерою або вводить його URL вручну. Система перевіряє, що код належить сервісу та ще не активований. Після сканування користувач обирає тип, підтверджує його, заповнює відповідну форму, і система одноразово прив'язує QR-код до його облікового запису та нової сторінки.

Повторне сканування активованого QR-коду не дозволяє прив'язати його до іншого користувача або сторінки.

### Два способи отримати QR-код

У розділі «Активуйте сторінку» користувач може обрати один із двох способів:

1. відсканувати чистий QR-код HyenaQR і прив'язати до нього нову сторінку;
2. спочатку створити сторінку, після чого сервіс автоматично генерує для неї новий постійний QR-код.

Обидва способи завершуються вибором і підтвердженням незмінного типу сторінки.

### Перед деплоєм — технічні уточнення

Цей список не блокує локальну розробку, але його потрібно закрити перед публічним запуском:

1. Додати `STATIC_ROOT` і перевірити `collectstatic`.
2. Вимкнути `DEBUG` у production.
3. Задати коректний `ALLOWED_HOSTS` для домену.
4. Замінити development `SECRET_KEY` на секрет із змінних середовища.
5. Налаштувати production email backend замість console backend.
6. Увімкнути HTTPS/security settings після підключення домену.
7. Замінити демо-код авторизації `0000` на реальне SMS або Telegram-підтвердження.
8. Перевірити резервне копіювання бази даних і media-файлів.

