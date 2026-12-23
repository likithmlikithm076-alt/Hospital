from datetime import date, time, timedelta
from decimal import Decimal

from app.extensions import db
from app.models import Appointment, Department, Doctor, Invoice, Patient, Prescription, User
from tests.conftest import get_csrf_token, login_as


def _next_weekday(target_days: list[str], start_offset: int = 1) -> date:
    cursor = date.today() + timedelta(days=start_offset)
    while cursor.strftime("%a") not in target_days:
        cursor += timedelta(days=1)
    return cursor


def test_public_pages_render(client):
    assert client.get("/").status_code == 200
    assert client.get("/doctors").status_code == 200
    assert client.get("/auth/login").status_code == 200
    assert client.get("/auth/register").status_code == 200


def test_password_hashing_and_login_roles(app, client):
    with app.app_context():
        admin = User.query.filter_by(email="admin@carepulse.example.com").first()
        assert admin is not None
        assert admin.password_hash != "Admin@12345"
        assert admin.check_password("Admin@12345")
        assert not admin.check_password("WrongPass123")

    # Wrong password rejected
    token = get_csrf_token(client, "/auth/login")
    bad = client.post(
        "/auth/login",
        data={"csrf_token": token, "email": "admin@carepulse.example.com", "password": "wrong"},
    )
    assert bad.status_code == 401

    # Admin login -> Admin dashboard ok, Doctor dashboard forbidden
    res = login_as(client, "admin@carepulse.example.com", "Admin@12345")
    assert res.status_code == 200
    assert client.get("/admin/dashboard").status_code == 200
    assert client.get("/doctor/dashboard").status_code == 403
    assert client.get("/patient/dashboard").status_code == 403


def test_csrf_protection_enforced(client):
    # POST without CSRF token should be rejected with 400
    resp = client.post(
        "/auth/login",
        data={"email": "admin@carepulse.example.com", "password": "Admin@12345"},
    )
    assert resp.status_code == 400


def test_patient_registration_and_rbac(app, client):
    token = get_csrf_token(client, "/auth/register")
    resp = client.post(
        "/auth/register",
        data={
            "csrf_token": token,
            "full_name": "Tara Sengupta",
            "email": "tara.sengupta@example.com",
            "phone": "+91 98800 55511",
            "date_of_birth": "1999-05-15",
            "gender": "Female",
            "blood_group": "B+",
            "address": "12 Test Lane, Bengaluru",
            "password": "Password123",
            "confirm_password": "Password123",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Welcome to CarePulse" in resp.data

    # Patient cannot access admin or reports routes
    assert client.get("/admin/dashboard").status_code == 403
    assert client.get("/reports/").status_code == 403

    with app.app_context():
        user = User.query.filter_by(email="tara.sengupta@example.com").first()
        assert user is not None and user.role == "patient"
        assert user.patient_profile is not None


def test_admin_department_and_doctor_crud(app, client):
    login_as(client, "admin@carepulse.example.com", "Admin@12345")

    # Create department
    token = get_csrf_token(client, "/admin/departments/new")
    resp = client.post(
        "/admin/departments/new",
        data={
            "csrf_token": token,
            "name": "Ophthalmology",
            "code": "OPHT",
            "floor_location": "5th Floor",
            "description": "Eye care and diagnostics.",
            "is_active": "y",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Ophthalmology" in resp.data

    with app.app_context():
        dept = Department.query.filter_by(code="OPHT").first()
        assert dept is not None
        dept_id = dept.id

    # Edit department
    token = get_csrf_token(client, f"/admin/departments/{dept_id}/edit")
    resp = client.post(
        f"/admin/departments/{dept_id}/edit",
        data={
            "csrf_token": token,
            "name": "Ophthalmology & Vision",
            "code": "OPHT",
            "floor_location": "5th Floor East",
            "description": "Updated eye care unit.",
            "is_active": "y",
        },
        follow_redirects=True,
    )
    assert b"Ophthalmology &amp; Vision" in resp.data or b"Ophthalmology" in resp.data

    # Delete empty department
    token = get_csrf_token(client, "/admin/departments")
    resp = client.post(
        f"/admin/departments/{dept_id}/delete",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    with app.app_context():
        assert db.session.get(Department, dept_id) is None


def test_prevent_double_booking_and_release_on_cancel(app, client):
    with app.app_context():
        doc = Doctor.query.filter_by(employee_code="DOC-1001").first()
        doc_id = doc.id
        dept_id = doc.department_id
        appt_date = _next_weekday(doc.available_day_list, start_offset=2)
        slot_str = "11:00"

    # First patient books slot
    login_as(client, "aarav.sharma@example.com", "Patient@12345")
    token = get_csrf_token(client, "/appointments/book")
    first_booking = client.post(
        "/appointments/book",
        data={
            "csrf_token": token,
            "department_id": dept_id,
            "doctor_id": doc_id,
            "appointment_date": appt_date.isoformat(),
            "time_slot": slot_str,
            "reason": "Routine cardiac follow-up",
        },
        follow_redirects=True,
    )
    assert first_booking.status_code == 200
    assert b"confirmed" in first_booking.data

    with app.app_context():
        booked = Appointment.query.filter_by(
            doctor_id=doc_id, appointment_date=appt_date, time_slot=time(11, 0)
        ).first()
        assert booked is not None
        booked_id = booked.id

    # Logout and login as second patient
    logout_token = get_csrf_token(client, "/patient/dashboard")
    client.post("/auth/logout", data={"csrf_token": logout_token})
    login_as(client, "riya.malhotra@example.com", "Patient@12345")

    # Second patient attempts SAME doctor, date, and slot -> blocked with 409!
    token2 = get_csrf_token(client, "/appointments/book")
    dup_booking = client.post(
        "/appointments/book",
        data={
            "csrf_token": token2,
            "department_id": dept_id,
            "doctor_id": doc_id,
            "appointment_date": appt_date.isoformat(),
            "time_slot": slot_str,
            "reason": "Conflicting booking attempt",
        },
    )
    assert dup_booking.status_code == 409
    assert b"already booked" in dup_booking.data

    # Slot API must flag 11:00 as booked
    api_res = client.get(f"/appointments/api/slots?doctor_id={doc_id}&date={appt_date.isoformat()}")
    slots_payload = api_res.get_json()
    slot_entry = next(s for s in slots_payload["slots"] if s["value"] == slot_str)
    assert slot_entry["booked"] is True
    assert slot_entry["selectable"] is False

    # Log back in as first patient and cancel appointment
    logout_token = get_csrf_token(client, "/patient/dashboard")
    client.post("/auth/logout", data={"csrf_token": logout_token})
    login_as(client, "aarav.sharma@example.com", "Patient@12345")
    cancel_token = get_csrf_token(client, f"/appointments/{booked_id}")
    cancel_res = client.post(
        f"/appointments/{booked_id}/cancel",
        data={"csrf_token": cancel_token, "cancellation_reason": "Travel conflict"},
        follow_redirects=True,
    )
    assert cancel_res.status_code == 200
    assert b"slot is now released" in cancel_res.data

    # Second patient can now book the released slot!
    logout_token = get_csrf_token(client, "/patient/dashboard")
    client.post("/auth/logout", data={"csrf_token": logout_token})
    login_as(client, "riya.malhotra@example.com", "Patient@12345")
    token3 = get_csrf_token(client, "/appointments/book")
    rebook = client.post(
        "/appointments/book",
        data={
            "csrf_token": token3,
            "department_id": dept_id,
            "doctor_id": doc_id,
            "appointment_date": appt_date.isoformat(),
            "time_slot": slot_str,
            "reason": "Rebooking cancelled slot",
        },
        follow_redirects=True,
    )
    assert rebook.status_code == 200
    assert b"confirmed" in rebook.data


def test_doctor_prescription_and_admin_billing_flow(app, client):
    with app.app_context():
        appt = Appointment.query.filter_by(appointment_code="APT-DEMO-008").first()
        assert appt is not None
        appt_id = appt.id
        patient_id = appt.patient_id

    # Doctor writes prescription for APT-DEMO-008 (Dr. Kavita Nair)
    login_as(client, "kavita.nair@carepulse.example.com", "Doctor@12345")
    token = get_csrf_token(client, f"/prescriptions/create/{appt_id}")
    rx_res = client.post(
        f"/prescriptions/create/{appt_id}",
        data={
            "csrf_token": token,
            "diagnosis": "Mild palpitations, benign sinus rhythm",
            "symptoms": "Intermittent chest awareness",
            "vital_signs": "BP 122/78, HR 78",
            "advice": "Limit caffeine and review ECG report.",
            "medicine_name[]": ["Propranolol", "Electrolyte Mix"],
            "dosage[]": ["10 mg", "1 sachet"],
            "frequency[]": ["Once daily", "As needed"],
            "duration[]": ["14 days", "5 days"],
            "instructions[]": ["After breakfast", "In 250ml water"],
        },
        follow_redirects=True,
    )
    assert rx_res.status_code == 200
    assert b"Propranolol" in rx_res.data

    with app.app_context():
        refreshed = db.session.get(Appointment, appt_id)
        assert refreshed.status == "completed"
        assert Prescription.query.filter_by(appointment_id=appt_id).first() is not None

    # Admin generates invoice and records partial + full payment
    logout_token = get_csrf_token(client, "/doctor/dashboard")
    client.post("/auth/logout", data={"csrf_token": logout_token})
    login_as(client, "admin@carepulse.example.com", "Admin@12345")

    inv_token = get_csrf_token(client, f"/billing/create/appointment/{appt_id}")
    inv_res = client.post(
        f"/billing/create/appointment/{appt_id}",
        data={
            "csrf_token": inv_token,
            "patient_id": patient_id,
            "appointment_id": appt_id,
            "discount": "0.00",
            "tax_rate": "5.00",
            "item_description[]": ["Cardiology Consultation", "ECG"],
            "item_quantity[]": ["1", "1"],
            "item_unit_price[]": ["900.00", "300.00"],
        },
        follow_redirects=True,
    )
    assert inv_res.status_code == 200

    with app.app_context():
        inv = Invoice.query.filter_by(appointment_id=appt_id).first()
        assert inv is not None
        assert inv.total_amount == Decimal("1260.00")
        inv_id = inv.id

    # Partial payment
    pay_token = get_csrf_token(client, f"/billing/{inv_id}")
    client.post(
        f"/billing/{inv_id}/pay",
        data={
            "csrf_token": pay_token,
            "amount": "600.00",
            "payment_method": "UPI",
            "reference_number": "TEST-UPI-1",
        },
        follow_redirects=True,
    )
    with app.app_context():
        assert db.session.get(Invoice, inv_id).status == "partial"

    # Remaining payment
    pay_token2 = get_csrf_token(client, f"/billing/{inv_id}")
    client.post(
        f"/billing/{inv_id}/pay",
        data={
            "csrf_token": pay_token2,
            "amount": "660.00",
            "payment_method": "Card",
            "reference_number": "TEST-CARD-2",
        },
        follow_redirects=True,
    )
    with app.app_context():
        inv = db.session.get(Invoice, inv_id)
        assert inv.status == "paid"
        assert inv.balance_due == Decimal("0.00")

    # Reports page & CSV export
    assert client.get("/reports/").status_code == 200
    csv_res = client.get("/reports/export/appointments")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.content_type
    assert b"APT-DEMO-008" in csv_res.data
