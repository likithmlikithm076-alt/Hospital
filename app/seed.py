from datetime import date, time, timedelta
from decimal import Decimal

from app.extensions import db
from app.models import (
    Appointment,
    AuditLog,
    Department,
    Doctor,
    Invoice,
    InvoiceItem,
    Patient,
    Payment,
    Prescription,
    PrescriptionItem,
    User,
)


def seed_demo_data() -> dict[str, int]:
    """Idempotently populate fictional demo data for CarePulse Hospital."""
    created = {
        "departments": 0,
        "doctors": 0,
        "patients": 0,
        "appointments": 0,
        "prescriptions": 0,
        "invoices": 0,
    }

    # 1. Admin Account
    admin_user = User.query.filter_by(email="admin@carepulse.example.com").first()
    if not admin_user:
        admin_user = User(
            full_name="Arjun Deshmukh",
            email="admin@carepulse.example.com",
            role="admin",
            phone="+91 80 4100 1001",
            is_active=True,
        )
        admin_user.set_password("Admin@12345")
        db.session.add(admin_user)
        db.session.flush()

    # 2. Departments
    dept_specs = [
        ("Cardiology", "CARD", "Heart & Vascular Wing, 2nd Floor", "Comprehensive cardiac diagnostics, ECG, echo, and preventive heart care."),
        ("Neurology", "NEUR", "Neuroscience Center, 3rd Floor", "Diagnosis and treatment of neurological disorders, migraine, and stroke care."),
        ("Pediatrics", "PEDI", "Mother & Child Wing, 1st Floor", "Dedicated healthcare for infants, children, and adolescents including vaccinations."),
        ("Orthopedics", "ORTH", "Bone & Joint Unit, 2nd Floor", "Fracture care, joint replacement consultations, sports injury, and physiotherapy."),
        ("Dermatology", "DERM", "Skin Care Clinic, 4th Floor", "Clinical dermatology, allergy testing, and evidence-based skin treatments."),
        ("General Medicine", "GENM", "OPD Block A, Ground Floor", "Primary care, fever clinics, chronic disease management, and preventive checkups."),
    ]
    dept_map: dict[str, Department] = {}
    for name, code, floor, desc in dept_specs:
        dept = Department.query.filter_by(code=code).first()
        if not dept:
            dept = Department(name=name, code=code, floor_location=floor, description=desc, is_active=True)
            db.session.add(dept)
            db.session.flush()
            created["departments"] += 1
        dept_map[code] = dept

    # 3. Doctors (all fictional)
    doctor_specs = [
        {
            "name": "Dr. Kavita Nair",
            "email": "kavita.nair@carepulse.example.com",
            "phone": "+91 98450 11001",
            "code": "DOC-1001",
            "dept": "CARD",
            "spec": "Interventional Cardiologist",
            "qual": "MBBS, MD, DM (Cardiology)",
            "exp": 14,
            "fee": Decimal("900.00"),
            "room": "C-204",
            "days": "Mon,Tue,Wed,Thu,Fri,Sat",
            "start": time(9, 0),
            "end": time(16, 0),
            "bio": "Specializes in preventive cardiology, hypertension, and non-invasive cardiac imaging.",
        },
        {
            "name": "Dr. Rohan Kulkarni",
            "email": "rohan.kulkarni@carepulse.example.com",
            "phone": "+91 98450 11002",
            "code": "DOC-1002",
            "dept": "NEUR",
            "spec": "Consultant Neurologist",
            "qual": "MBBS, MD, DM (Neurology)",
            "exp": 11,
            "fee": Decimal("850.00"),
            "room": "N-302",
            "days": "Mon,Tue,Wed,Thu,Fri",
            "start": time(10, 0),
            "end": time(17, 0),
            "bio": "Focuses on headache disorders, epilepsy management, and neuropathy evaluation.",
        },
        {
            "name": "Dr. Meera Iyer",
            "email": "meera.iyer@carepulse.example.com",
            "phone": "+91 98450 11003",
            "code": "DOC-1003",
            "dept": "PEDI",
            "spec": "Senior Pediatrician",
            "qual": "MBBS, MD (Pediatrics)",
            "exp": 9,
            "fee": Decimal("650.00"),
            "room": "P-108",
            "days": "Mon,Tue,Wed,Thu,Fri,Sat",
            "start": time(9, 0),
            "end": time(15, 0),
            "bio": "Passionate about newborn wellness, immunization schedules, and pediatric nutrition.",
        },
        {
            "name": "Dr. Vikramaditya Rao",
            "email": "vikram.rao@carepulse.example.com",
            "phone": "+91 98450 11004",
            "code": "DOC-1004",
            "dept": "ORTH",
            "spec": "Orthopedic Surgeon",
            "qual": "MBBS, MS (Orthopedics)",
            "exp": 13,
            "fee": Decimal("800.00"),
            "room": "O-211",
            "days": "Mon,Tue,Wed,Thu,Fri,Sat",
            "start": time(9, 30),
            "end": time(16, 30),
            "bio": "Experienced in sports injuries, spine ergonomics, and degenerative joint care.",
        },
        {
            "name": "Dr. Sneha Chatterjee",
            "email": "sneha.chatterjee@carepulse.example.com",
            "phone": "+91 98450 11005",
            "code": "DOC-1005",
            "dept": "DERM",
            "spec": "Clinical Dermatologist",
            "qual": "MBBS, MD (Dermatology)",
            "exp": 8,
            "fee": Decimal("700.00"),
            "room": "D-405",
            "days": "Tue,Wed,Thu,Fri,Sat",
            "start": time(10, 0),
            "end": time(17, 0),
            "bio": "Treats eczema, acne, contact dermatitis, and chronic scalp conditions.",
        },
        {
            "name": "Dr. Siddharth Menon",
            "email": "siddharth.menon@carepulse.example.com",
            "phone": "+91 98450 11006",
            "code": "DOC-1006",
            "dept": "GENM",
            "spec": "Internal Medicine Physician",
            "qual": "MBBS, MD (General Medicine)",
            "exp": 10,
            "fee": Decimal("500.00"),
            "room": "G-102",
            "days": "Mon,Tue,Wed,Thu,Fri,Sat,Sun",
            "start": time(9, 0),
            "end": time(18, 0),
            "bio": "Dedicated to diabetes care, respiratory infections, and annual health reviews.",
        },
    ]
    doctor_map: dict[str, Doctor] = {}
    for spec in doctor_specs:
        doc = Doctor.query.filter_by(employee_code=spec["code"]).first()
        if not doc:
            user = User.query.filter_by(email=spec["email"]).first()
            if not user:
                user = User(
                    full_name=spec["name"],
                    email=spec["email"],
                    role="doctor",
                    phone=spec["phone"],
                    is_active=True,
                )
                user.set_password("Doctor@12345")
                db.session.add(user)
                db.session.flush()
            doc = Doctor(
                user_id=user.id,
                department_id=dept_map[spec["dept"]].id,
                employee_code=spec["code"],
                specialization=spec["spec"],
                qualification=spec["qual"],
                experience_years=spec["exp"],
                consultation_fee=spec["fee"],
                room_number=spec["room"],
                available_days=spec["days"],
                slot_start_time=spec["start"],
                slot_end_time=spec["end"],
                slot_duration_minutes=30,
                bio=spec["bio"],
            )
            db.session.add(doc)
            db.session.flush()
            created["doctors"] += 1
        doctor_map[spec["code"]] = doc

    # 4. Patients (100% fictional)
    patient_specs = [
        ("Aarav Sharma", "aarav.sharma@example.com", "+91 90001 20001", "PAT-2001", date(1996, 4, 14), "Male", "O+", "14 Parkview Residency, Bengaluru", "Priya Sharma", "+91 90001 29901", "None known", "Mild seasonal asthma"),
        ("Ananya Verma", "ananya.verma@example.com", "+91 90001 20002", "PAT-2002", date(1991, 9, 22), "Female", "A+", "22 Lakeview Lane, Bengaluru", "Rakesh Verma", "+91 90001 29902", "Penicillin", "Migraine episodes since 2021"),
        ("Kabir Joshi", "kabir.joshi@example.com", "+91 90001 20003", "PAT-2003", date(1984, 1, 8), "Male", "B+", "7 Green Meadows, Bengaluru", "Neha Joshi", "+91 90001 29903", "Sulfa drugs", "Borderline hypertension"),
        ("Diya Krishnan", "diya.krishnan@example.com", "+91 90001 20004", "PAT-2004", date(2016, 11, 3), "Female", "AB+", "58 Maple Enclave, Bengaluru", "Karthik Krishnan", "+91 90001 29904", "Peanuts", "Up to date on routine vaccines"),
        ("Nikhil Bansal", "nikhil.bansal@example.com", "+91 90001 20005", "PAT-2005", date(1989, 6, 30), "Male", "O-", "91 Silver Oak Road, Bengaluru", "Pooja Bansal", "+91 90001 29905", "None known", "Right knee ACL sprain (2024)"),
        ("Ishita Das", "ishita.das@example.com", "+91 90001 20006", "PAT-2006", date(1998, 2, 19), "Female", "B-", "11 Lotus Court, Bengaluru", "Saurav Das", "+91 90001 29906", "Dust mites", "Mild atopic dermatitis"),
        ("Pranav Hegde", "pranav.hegde@example.com", "+91 90001 20007", "PAT-2007", date(1975, 12, 12), "Male", "A-", "34 Banyan Street, Bengaluru", "Latha Hegde", "+91 90001 29907", "None known", "Type 2 diabetes (well controlled)"),
        ("Riya Malhotra", "riya.malhotra@example.com", "+91 90001 20008", "PAT-2008", date(2002, 7, 25), "Female", "O+", "63 Horizon Homes, Bengaluru", "Deepak Malhotra", "+91 90001 29908", "None known", "No chronic conditions"),
    ]
    patient_map: dict[str, Patient] = {}
    for name, email, phone, code, dob, gender, bg, addr, ec_name, ec_phone, allergy, history in patient_specs:
        pat = Patient.query.filter_by(patient_code=code).first()
        if not pat:
            user = User.query.filter_by(email=email).first()
            if not user:
                user = User(
                    full_name=name,
                    email=email,
                    role="patient",
                    phone=phone,
                    is_active=True,
                )
                user.set_password("Patient@12345")
                db.session.add(user)
                db.session.flush()
            pat = Patient(
                user_id=user.id,
                patient_code=code,
                date_of_birth=dob,
                gender=gender,
                blood_group=bg,
                address=addr,
                emergency_contact_name=ec_name,
                emergency_contact_phone=ec_phone,
                allergies=allergy,
                medical_history=history,
            )
            db.session.add(pat)
            db.session.flush()
            created["patients"] += 1
        patient_map[code] = pat

    # 5. Appointments, Prescriptions & Invoices (only if none exist yet)
    if Appointment.query.count() == 0:
        today = date.today()
        appt_specs = [
            ("APT-DEMO-001", "PAT-2003", "DOC-1001", today - timedelta(days=38), time(10, 0), "completed", "Routine cardiac checkup and BP review", None),
            ("APT-DEMO-002", "PAT-2002", "DOC-1002", today - timedelta(days=28), time(11, 0), "completed", "Recurring tension headaches", None),
            ("APT-DEMO-003", "PAT-2004", "DOC-1003", today - timedelta(days=19), time(9, 30), "completed", "Annual growth & immunization review", None),
            ("APT-DEMO-004", "PAT-2005", "DOC-1004", today - timedelta(days=14), time(10, 30), "completed", "Knee discomfort after jogging", None),
            ("APT-DEMO-005", "PAT-2006", "DOC-1005", today - timedelta(days=10), time(11, 30), "completed", "Dry itchy patches on forearms", None),
            ("APT-DEMO-006", "PAT-2007", "DOC-1006", today - timedelta(days=6), time(9, 0), "completed", "Quarterly HbA1c and sugar check", None),
            ("APT-DEMO-007", "PAT-2001", "DOC-1006", today - timedelta(days=4), time(14, 0), "cancelled", "Mild viral fever follow-up", "Symptoms resolved; patient requested reschedule"),
            ("APT-DEMO-008", "PAT-2001", "DOC-1001", today, time(10, 0), "scheduled", "Chest tightness evaluation and ECG", None),
            ("APT-DEMO-009", "PAT-2008", "DOC-1006", today, time(11, 0), "scheduled", "Persistent cough for 4 days", None),
            ("APT-DEMO-010", "PAT-2002", "DOC-1002", today + timedelta(days=1), time(10, 30), "scheduled", "Migraine prophylaxis follow-up", None),
            ("APT-DEMO-011", "PAT-2004", "DOC-1003", today + timedelta(days=2), time(10, 0), "scheduled", "Seasonal allergy consultation", None),
            ("APT-DEMO-012", "PAT-2005", "DOC-1004", today + timedelta(days=3), time(12, 0), "scheduled", "Physiotherapy progress review", None),
        ]

        created_appts: dict[str, Appointment] = {}
        for code, p_code, d_code, a_date, a_slot, status, reason, cancel_reason in appt_specs:
            doc = doctor_map[d_code]
            pat = patient_map[p_code]
            appt = Appointment(
                appointment_code=code,
                patient_id=pat.id,
                doctor_id=doc.id,
                department_id=doc.department_id,
                appointment_date=a_date,
                time_slot=a_slot,
                status=status,
                reason=reason,
                cancellation_reason=cancel_reason,
                cancelled_by_id=pat.user_id if status == "cancelled" else None,
            )
            appt.sync_slot_keys()
            db.session.add(appt)
            db.session.flush()
            created_appts[code] = appt
            created["appointments"] += 1

        # Prescriptions for completed visits
        rx_specs = [
            (
                "RX-DEMO-0001",
                "APT-DEMO-001",
                "Stage 1 Essential Hypertension (well responding)",
                "Occasional morning fatigue",
                "BP: 134/86 mmHg, Pulse: 74 bpm, SpO2: 99%",
                "Reduce dietary sodium below 5g/day. Brisk walk 30 mins daily. Log home BP twice weekly.",
                today + timedelta(days=30),
                [
                    ("Telmisartan", "40 mg", "Once daily (Morning)", "30 days", "Take before breakfast"),
                    ("Vitamin D3", "60,000 IU", "Once weekly", "4 weeks", "With warm milk or meal"),
                ],
            ),
            (
                "RX-DEMO-0002",
                "APT-DEMO-002",
                "Episodic Migraine without Aura",
                "Throbbing unilateral headache, mild photophobia",
                "BP: 116/76 mmHg, Pulse: 78 bpm, Temp: 98.4°F",
                "Maintain regular sleep cycle and hydration. Track triggers in a headache diary.",
                today + timedelta(days=14),
                [
                    ("Naproxen", "250 mg", "As needed for pain", "5 days", "Take after food; max 2/day"),
                    ("Magnesium Glycinate", "200 mg", "Once daily (Night)", "30 days", "Supports headache prevention"),
                ],
            ),
            (
                "RX-DEMO-0004",
                "APT-DEMO-004",
                "Patellofemoral Pain Syndrome (Mild)",
                "Anterior knee ache after running on incline",
                "BP: 120/78 mmHg, Pulse: 68 bpm",
                "Avoid deep squats and high-impact runs for 2 weeks. Apply ice pack 15 mins after activity.",
                today + timedelta(days=21),
                [
                    ("Diclofenac Gel", "1% Topical", "Twice daily", "10 days", "Apply gently over affected knee"),
                    ("Paracetamol", "500 mg", "As needed", "5 days", "After food if uncomfortable"),
                ],
            ),
            (
                "RX-DEMO-0006",
                "APT-DEMO-006",
                "Type 2 Diabetes Mellitus (Good Glycemic Control)",
                "Routine review; no polyuria or dizziness",
                "BP: 126/80 mmHg, Pulse: 72 bpm, Weight: 71 kg",
                "Continue balanced high-fiber meals. Repeat fasting lipid profile before next visit.",
                today + timedelta(days=90),
                [
                    ("Metformin SR", "500 mg", "Twice daily", "60 days", "Take immediately after meals"),
                ],
            ),
        ]
        for rx_code, apt_code, diag, symp, vitals, advice, fup, items in rx_specs:
            appt = created_appts[apt_code]
            rx = Prescription(
                prescription_code=rx_code,
                appointment_id=appt.id,
                doctor_id=appt.doctor_id,
                patient_id=appt.patient_id,
                diagnosis=diag,
                symptoms=symp,
                vital_signs=vitals,
                advice=advice,
                follow_up_date=fup,
            )
            db.session.add(rx)
            db.session.flush()
            for med_name, dose, freq, dur, inst in items:
                db.session.add(
                    PrescriptionItem(
                        prescription_id=rx.id,
                        medicine_name=med_name,
                        dosage=dose,
                        frequency=freq,
                        duration=dur,
                        instructions=inst,
                    )
                )
            created["prescriptions"] += 1

        # Invoices & Payments
        inv_specs = [
            ("INV-DEMO-0001", "APT-DEMO-001", today - timedelta(days=38), Decimal("0.00"), [("Cardiology Consultation", 1, Decimal("900.00")), ("12-Lead ECG Test", 1, Decimal("450.00"))], [("UPI", Decimal("1417.50"), "UPI98421001")]),
            ("INV-DEMO-0002", "APT-DEMO-002", today - timedelta(days=28), Decimal("50.00"), [("Neurology Consultation", 1, Decimal("850.00"))], [("Card", Decimal("840.00"), "POS4419283")]),
            ("INV-DEMO-0003", "APT-DEMO-003", today - timedelta(days=19), Decimal("0.00"), [("Pediatric Consultation", 1, Decimal("650.00")), ("Growth Chart Assessment", 1, Decimal("250.00"))], [("UPI", Decimal("945.00"), "UPI98421009")]),
            ("INV-DEMO-0004", "APT-DEMO-004", today - timedelta(days=14), Decimal("0.00"), [("Orthopedic Consultation", 1, Decimal("800.00")), ("Knee X-Ray (AP/Lat)", 1, Decimal("600.00"))], [("Cash", Decimal("700.00"), "CSH-1004")]),
            ("INV-DEMO-0005", "APT-DEMO-005", today - timedelta(days=10), Decimal("0.00"), [("Dermatology Consultation", 1, Decimal("700.00"))], []),
            ("INV-DEMO-0006", "APT-DEMO-006", today - timedelta(days=6), Decimal("0.00"), [("General Medicine Consultation", 1, Decimal("500.00")), ("HbA1c Lab Panel", 1, Decimal("550.00"))], [("Bank Transfer", Decimal("1102.50"), "NEFT778123")]),
        ]
        for inv_num, apt_code, issue_dt, discount, lines, pays in inv_specs:
            appt = created_appts[apt_code]
            inv = Invoice(
                invoice_number=inv_num,
                appointment_id=appt.id,
                patient_id=appt.patient_id,
                created_by_id=admin_user.id,
                issue_date=issue_dt,
                due_date=issue_dt + timedelta(days=15),
                discount=discount,
                tax_rate=Decimal("5.00"),
                notes="Thank you for choosing CarePulse Multispecialty Hospital.",
            )
            db.session.add(inv)
            db.session.flush()
            for desc, qty, price in lines:
                db.session.add(
                    InvoiceItem(
                        invoice_id=inv.id,
                        description=desc,
                        quantity=qty,
                        unit_price=price,
                        line_total=price * qty,
                    )
                )
            for method, amt, ref in pays:
                db.session.add(
                    Payment(
                        invoice_id=inv.id,
                        amount=amt,
                        payment_method=method,
                        reference_number=ref,
                        recorded_by_id=admin_user.id,
                    )
                )
            db.session.flush()
            inv.recalculate_totals()
            created["invoices"] += 1

        db.session.add(
            AuditLog(
                user_id=admin_user.id,
                action="SEED_DEMO_DATA",
                entity_type="System",
                details="Initialized CarePulse fictional demo records.",
                ip_address="127.0.0.1",
            )
        )

    db.session.commit()
    return created
