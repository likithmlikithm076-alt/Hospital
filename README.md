# CarePulse — Hospital Management System

A complete, responsive **Hospital Management System** built as a BCA final-year live project using **HTML5, CSS3, JavaScript, Bootstrap 5, Python Flask, SQLAlchemy, and MySQL**.

All patients, doctors, prescriptions, and billing entries in the seed script are **100% fictional demo data**.

---

## Key Features

- **Modern Blue & White Hospital UI** — Responsive Bootstrap 5 interface with collapsible mobile sidebar, KPI stat cards, interactive **Chart.js** dashboards, and print-ready prescription & invoice sheets.
- **Secure Role-Based Authentication** — Separate **Admin**, **Doctor**, and **Patient** portals powered by `Flask-Login`, strong `Werkzeug` password hashing, CSRF protection (`Flask-WTF`), open-redirect guards, security headers, and audit logging.
- **Double-Booking Prevention (App + DB Level)** — Real-time slot picker API checks availability dynamically, while unique nullable database lock columns (`active_slot_key`, `patient_active_slot_key`) prevent race-condition double bookings on both MySQL and SQLite. Cancelling an appointment releases the slot immediately for re-booking.
- **Full Database-Backed CRUD**
  - **Admin Dashboard:** Live statistics, 7-day appointment trend, status distribution, audit logs.
  - **Department Management:** Create, search, edit, deactivate, and safely delete departments.
  - **Doctor Management:** Manage doctor accounts, departments, fees, schedules, rooms, and active status.
  - **Patient Management:** Register/edit patients, view unified medical history (appointments, prescriptions, invoices).
  - **Appointments:** Smart booking flow, filtering, cancellation with reason, status updates (`completed` / `no_show`).
  - **Doctor Dashboard & Schedule:** Today's patient queue, upcoming schedule, personal patient list, self-managed slot hours.
  - **Digital Prescriptions:** Dynamic multi-medicine editor with diagnosis, vitals, follow-up date, printable Rx layout, and **PDF download** (`ReportLab`).
  - **Billing & Payments:** Itemized invoices with live subtotal/discount/tax calculation, partial & full payment tracking (UPI, Card, Cash, Bank Transfer, Insurance), voiding unpaid bills, and **PDF download**.
  - **Beds, Rooms & Admissions:** Visual bed board across General Ward, Semi-Private, Private, ICU, and Emergency Ward with DB-level double-occupancy lock, admission/discharge workflow, bed transfers, and automatic room charge invoicing.
  - **Laboratory & Medical Reports:** Test catalog & pricing, lab order tracking (`ordered` → `in_progress` → `completed`), validated file uploads (PDF/PNG/JPG, max 5 MB), and authorized downloads.
  - **Pharmacy & Medicine Inventory:** Stock tracking, batch/expiry monitoring, low-stock and expiry alerts, negative-stock prevention, and transaction ledger.
  - **Staff Management:** Manage nurses, receptionists, lab technicians, pharmacists, and administrative staff with shift and department assignment.
  - **Notifications:** Top-bar notification bell dropdown, unread counter badge, mark as read / mark all read, and full history.
  - **Security:** Login rate limiting, CSRF protection, RBAC, password change, timed **Forgot / Reset Password** tokens, audit logs, and open-redirect guards.
  - **Reports & Exports:** Date-range filtered analytics with department workload charts, payment method breakdown, and formula-safe **CSV & PDF** exports (`appointments`, `revenue`, `pending_payments`, `patients`, `doctors`, `beds`, `admissions`, `medicines`).

---

## Project Structure

```text
Hospital Mgmt/
├── app/
│   ├── __init__.py              # Flask app factory, headers, error handlers, CLI commands
│   ├── extensions.py            # SQLAlchemy, Migrate, LoginManager, CSRFProtect
│   ├── models.py                # All 11 relational database models
│   ├── forms.py                 # WTForms with strict server-side validation
│   ├── security.py              # RBAC decorator, safe redirects, audit logging
│   ├── utils.py                 # Code generators, currency filter, CSV injection guard
│   ├── seed.py                  # Idempotent fictional demo data seeder
│   ├── routes/
│   │   ├── main.py              # Landing page, public doctor directory, password change
│   │   ├── auth.py              # Login, patient registration, CSRF-protected logout
│   │   ├── admin.py             # Admin dashboard, department/doctor/patient CRUD, audit logs
│   │   ├── doctor.py            # Doctor dashboard, assigned patients, schedule settings
│   │   ├── patient.py           # Patient dashboard & health profile
│   │   ├── appointments.py      # Booking, slot API, cancellation, double-book guard
│   │   ├── prescriptions.py     # Multi-medicine Rx create/edit/print
│   │   ├── billing.py           # Invoice builder, live totals, payments, voiding
│   │   └── reports.py           # Analytics dashboard & CSV exports
│   ├── static/
│   │   ├── css/style.css        # Blue & white hospital theme + @media print styles
│   │   └── js/app.js            # Dynamic slot picker, Rx/Invoice rows, sidebar toggle
│   └── templates/               # Jinja2 Bootstrap 5 templates for all portals
├── migrations/                  # Alembic / Flask-Migrate database migrations
├── tests/
│   ├── conftest.py              # Isolated pytest fixtures (CSRF helpers, login helper)
│   └── test_app.py              # End-to-end tests for auth, RBAC, CSRF, CRUD, booking, Rx, billing
├── .env.example                 # Environment variable template
├── config.py                    # Development / Testing / Production configs
├── requirements.txt
└── run.py                       # Local server entry point
```

---

## Local Setup Instructions (Windows + MySQL)

### 1. Create and activate the virtual environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Create the MySQL database
Open MySQL Workbench or the MySQL CLI and run:
```sql
CREATE DATABASE hospital_mgmt CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 3. Configure environment variables
Copy `.env.example` to `.env` and update `SECRET_KEY` and your MySQL credentials:
```powershell
Copy-Item .env.example .env
```
Example `.env` values:
```env
FLASK_APP=run.py
FLASK_ENV=development
SECRET_KEY=generate-a-long-random-hex-secret
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_mysql_password
MYSQL_DATABASE=hospital_mgmt
```

### 4. Apply database migrations
```powershell
$env:FLASK_APP="run.py"
.\.venv\Scripts\flask.exe db upgrade
```
*(If you modify models later, run `flask db migrate -m "describe change"` then `flask db upgrade`.)*

### 5. Seed fictional demo data
```powershell
.\.venv\Scripts\flask.exe seed-db
```

### 6. Start the application
```powershell
.\.venv\Scripts\python.exe run.py
```
Open your browser at **http://127.0.0.1:5000**

---

## Seeded Demo Accounts (Fictional)

| Role | Email | Password |
| :--- | :--- | :--- |
| **Admin** | `admin@carepulse.example.com` | `Admin@12345` |
| **Doctor** (Cardiology) | `kavita.nair@carepulse.example.com` | `Doctor@12345` |
| **Doctor** (Neurology) | `rohan.kulkarni@carepulse.example.com` | `Doctor@12345` |
| **Doctor** (General Med) | `siddharth.menon@carepulse.example.com` | `Doctor@12345` |
| **Patient** | `aarav.sharma@example.com` | `Patient@12345` |
| **Patient** | `riya.malhotra@example.com` | `Patient@12345` |

> You can also create a new Admin securely from the terminal anytime:
> `flask create-admin`

---

## Running Automated Tests

The automated test suite runs cleanly against an isolated in-memory database (so your MySQL data is never modified):

```powershell
.\.venv\Scripts\pytest.exe -v
```

---

## Production Deployment Checklist

1. Set `FLASK_ENV=production` and a strong random `SECRET_KEY` (e.g., `python -c "import secrets; print(secrets.token_hex(32))"`).
2. Set `SESSION_COOKIE_SECURE=true` behind HTTPS.
3. Use a dedicated least-privilege MySQL user instead of `root`.
4. Run behind a production WSGI server such as **Gunicorn** (Linux: `gunicorn -w 4 -b 0.0.0.0:8000 run:app`) or **Waitress** (Windows: `waitress-serve --port=8000 run:app`) behind Nginx with TLS.
5. Schedule automated daily MySQL backups (`mysqldump`).
6. Disable or remove demo accounts before any real deployment.
