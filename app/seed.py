from datetime import date, time, timedelta
from decimal import Decimal

from app.extensions import db
from app.models import (
    Admission,
    Appointment,
    AuditLog,
    Bed,
    Department,
    Doctor,
    InventoryTransaction,
    Invoice,
    InvoiceItem,
    LabOrder,
    LaboratoryTest,
    Medicine,
    Notification,
    Patient,
    Payment,
    Prescription,
    PrescriptionItem,
    Role,
    Room,
    Staff,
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

    # 6. Roles
    for r_name, r_disp, r_desc in [
        ("admin", "Administrator", "Full hospital management access"),
        ("doctor", "Doctor", "Clinical desk, assigned patients, prescriptions, and lab orders"),
        ("patient", "Patient", "Self-service booking, prescriptions, reports, and invoices"),
    ]:
        if not Role.query.filter_by(name=r_name).first():
            db.session.add(Role(name=r_name, display_name=r_disp, description=r_desc))

    # 7. Additional Departments (reach 10+)
    extra_depts = [
        ("Dentistry", "DENT", "Dental Care Wing, 4th Floor", "General dentistry, orthodontics, and oral surgery."),
        ("Emergency", "EMER", "Ground Floor East", "24x7 trauma, acute care, and rapid triage unit."),
        ("Gynaecology", "GYNA", "Women's Health Wing, 1st Floor", "Obstetrics, gynaecology, and maternal wellness."),
        ("Radiology", "RADI", "Diagnostics Wing, Basement 1", "X-Ray, ultrasound, CT, and MRI imaging services."),
    ]
    for name, code, floor, desc in extra_depts:
        dept = Department.query.filter_by(code=code).first()
        if not dept:
            dept = Department(name=name, code=code, floor_location=floor, description=desc, is_active=True)
            db.session.add(dept)
            db.session.flush()
            created["departments"] += 1
        dept_map[code] = dept

    # 8. Additional Doctors (reach 10)
    extra_doctors = [
        ("Dr. Priya Subramanian", "priya.subramanian@carepulse.example.com", "+91 98450 11007", "DOC-1007", "GYNA", "Consultant Gynaecologist", "MBBS, MS (OBG)", 12, Decimal("750.00"), "W-104", "Mon,Tue,Wed,Thu,Fri,Sat"),
        ("Dr. Arjun Mehta", "arjun.mehta@carepulse.example.com", "+91 98450 11008", "DOC-1008", "DENT", "Dental Surgeon", "BDS, MDS", 7, Decimal("550.00"), "DE-402", "Mon,Tue,Wed,Thu,Fri"),
        ("Dr. Neha Kapoor", "neha.kapoor@carepulse.example.com", "+91 98450 11009", "DOC-1009", "EMER", "Emergency Physician", "MBBS, MD (Emergency Med)", 10, Decimal("700.00"), "ER-01", "Mon,Tue,Wed,Thu,Fri,Sat,Sun"),
        ("Dr. Rajesh Pillai", "rajesh.pillai@carepulse.example.com", "+91 98450 11010", "DOC-1010", "RADI", "Senior Radiologist", "MBBS, MD (Radiology)", 15, Decimal("600.00"), "R-B12", "Mon,Tue,Wed,Thu,Fri"),
    ]
    for name, email, phone, code, dept_code, spec, qual, exp, fee, room, days in extra_doctors:
        doc = Doctor.query.filter_by(employee_code=code).first()
        if not doc:
            user = User.query.filter_by(email=email).first()
            if not user:
                user = User(full_name=name, email=email, role="doctor", phone=phone, is_active=True)
                user.set_password("Doctor@12345")
                db.session.add(user)
                db.session.flush()
            doc = Doctor(
                user_id=user.id,
                department_id=dept_map[dept_code].id,
                employee_code=code,
                specialization=spec,
                qualification=qual,
                experience_years=exp,
                consultation_fee=fee,
                room_number=room,
                available_days=days,
                slot_start_time=time(9, 0),
                slot_end_time=time(17, 0),
                slot_duration_minutes=30,
                bio=f"Specialist in {spec.lower()} at CarePulse Multispecialty Hospital.",
            )
            db.session.add(doc)
            db.session.flush()
            created["doctors"] += 1
        doctor_map[code] = doc

    # 9. Additional Patients (reach 20)
    extra_patients = [
        ("Karan Verma", "karan.verma@example.com", "+91 90001 20009", "PAT-2009", date(1993, 3, 10), "Male", "A+"),
        ("Meenakshi Nair", "meenakshi.nair@example.com", "+91 90001 20010", "PAT-2010", date(1987, 8, 21), "Female", "B+"),
        ("Suresh Babu", "suresh.babu@example.com", "+91 90001 20011", "PAT-2011", date(1972, 5, 16), "Male", "O+"),
        ("Tanvi Joshi", "tanvi.joshi@example.com", "+91 90001 20012", "PAT-2012", date(2000, 12, 4), "Female", "AB-"),
        ("Rohan Deshpande", "rohan.deshpande@example.com", "+91 90001 20013", "PAT-2013", date(1995, 1, 29), "Male", "A-"),
        ("Shruti Kulkarni", "shruti.kulkarni@example.com", "+91 90001 20014", "PAT-2014", date(1990, 10, 11), "Female", "O-"),
        ("Varun Gowda", "varun.gowda@example.com", "+91 90001 20015", "PAT-2015", date(1985, 7, 7), "Male", "B-"),
        ("Aditi Rao", "aditi.rao@example.com", "+91 90001 20016", "PAT-2016", date(1999, 4, 2), "Female", "A+"),
        ("Harsh Patel", "harsh.patel@example.com", "+91 90001 20017", "PAT-2017", date(1982, 11, 18), "Male", "AB+"),
        ("Pooja Shetty", "pooja.shetty@example.com", "+91 90001 20018", "PAT-2018", date(1994, 6, 9), "Female", "O+"),
        ("Manish Tiwari", "manish.tiwari@example.com", "+91 90001 20019", "PAT-2019", date(1979, 9, 27), "Male", "B+"),
        ("Divya Menon", "divya.menon@example.com", "+91 90001 20020", "PAT-2020", date(2001, 2, 13), "Female", "A+"),
    ]
    for name, email, phone, code, dob, gender, bg in extra_patients:
        pat = Patient.query.filter_by(patient_code=code).first()
        if not pat:
            user = User.query.filter_by(email=email).first()
            if not user:
                user = User(full_name=name, email=email, role="patient", phone=phone, is_active=True)
                user.set_password("Patient@12345")
                db.session.add(user)
                db.session.flush()
            pat = Patient(
                user_id=user.id,
                patient_code=code,
                date_of_birth=dob,
                gender=gender,
                blood_group=bg,
                address="Bengaluru, Karnataka",
            )
            db.session.add(pat)
            db.session.flush()
            created["patients"] += 1
        patient_map[code] = pat

    # 10. Rooms & Beds
    if Room.query.count() == 0:
        room_specs = [
            ("GW-101", "General Ward", "1st Floor", Decimal("1200.00"), 4),
            ("SP-201", "Semi-Private Room", "2nd Floor", Decimal("2500.00"), 2),
            ("PR-301", "Private Room", "3rd Floor", Decimal("4500.00"), 2),
            ("ICU-01", "ICU", "2nd Floor East", Decimal("9000.00"), 2),
            ("ER-01", "Emergency Ward", "Ground Floor", Decimal("3500.00"), 2),
        ]
        for r_num, cat, floor, rate, count in room_specs:
            room = Room(room_number=r_num, category=cat, floor=floor, daily_rate=rate, is_active=True)
            db.session.add(room)
            db.session.flush()
            for idx in range(1, count + 1):
                db.session.add(Bed(room_id=room.id, bed_number=f"B{idx}", status="available"))

        db.session.flush()
        # 1 active emergency admission + 1 active regular admission
        er_bed = Bed.query.join(Room).filter(Room.room_number == "ER-01", Bed.bed_number == "B1").first()
        gw_bed = Bed.query.join(Room).filter(Room.room_number == "GW-101", Bed.bed_number == "B1").first()
        if er_bed and "PAT-2011" in patient_map:
            adm1 = Admission(
                admission_code="ADM-DEMO-0001",
                patient_id=patient_map["PAT-2011"].id,
                doctor_id=doctor_map["DOC-1009"].id,
                bed_id=er_bed.id,
                admission_type="emergency",
                status="admitted",
                reason="Acute chest discomfort under observation",
                daily_rate_snapshot=er_bed.room.daily_rate,
            )
            adm1.sync_bed_key()
            er_bed.status = "occupied"
            db.session.add(adm1)
        if gw_bed and "PAT-2013" in patient_map:
            adm2 = Admission(
                admission_code="ADM-DEMO-0002",
                patient_id=patient_map["PAT-2013"].id,
                doctor_id=doctor_map["DOC-1006"].id,
                bed_id=gw_bed.id,
                admission_type="regular",
                status="admitted",
                reason="Dehydration and IV fluid monitoring",
                daily_rate_snapshot=gw_bed.room.daily_rate,
            )
            adm2.sync_bed_key()
            gw_bed.status = "occupied"
            db.session.add(adm2)

    # 11. Laboratory Tests & Orders
    if LaboratoryTest.query.count() == 0:
        tests_data = [
            ("LAB-0001", "Complete Blood Count (CBC)", "Hematology", Decimal("450.00"), "WBC 4.5-11.0 x10^9/L"),
            ("LAB-0002", "HbA1c (Glycated Hemoglobin)", "Biochemistry", Decimal("550.00"), "< 5.7% normal"),
            ("LAB-0003", "Lipid Profile", "Biochemistry", Decimal("800.00"), "Total Cholesterol < 200 mg/dL"),
            ("LAB-0004", "Thyroid Panel (TSH/T3/T4)", "Endocrinology", Decimal("750.00"), "TSH 0.4-4.0 mIU/L"),
            ("LAB-0005", "Chest X-Ray (PA View)", "Radiology", Decimal("600.00"), "No acute cardiopulmonary disease"),
            ("LAB-0006", "12-Lead ECG", "Cardiology", Decimal("400.00"), "Normal sinus rhythm"),
        ]
        t_map = {}
        for code, name, cat, price, nrange in tests_data:
            t = LaboratoryTest(test_code=code, name=name, category=cat, price=price, normal_range=nrange, is_active=True)
            db.session.add(t)
            db.session.flush()
            t_map[code] = t

        db.session.add(
            LabOrder(
                order_code="ORD-DEMO-001",
                patient_id=patient_map["PAT-2003"].id,
                doctor_id=doctor_map["DOC-1001"].id,
                test_id=t_map["LAB-0006"].id,
                status="completed",
                result_value="Normal sinus rhythm, HR 72 bpm",
            )
        )
        db.session.add(
            LabOrder(
                order_code="ORD-DEMO-002",
                patient_id=patient_map["PAT-2007"].id,
                doctor_id=doctor_map["DOC-1006"].id,
                test_id=t_map["LAB-0002"].id,
                status="in_progress",
            )
        )
        db.session.add(
            LabOrder(
                order_code="ORD-DEMO-003",
                patient_id=patient_map["PAT-2001"].id,
                doctor_id=doctor_map["DOC-1001"].id,
                test_id=t_map["LAB-0003"].id,
                status="ordered",
            )
        )

    # 12. Pharmacy Medicines
    if Medicine.query.count() == 0:
        today = date.today()
        meds_data = [
            ("MED-0001", "Paracetamol 500mg", "Analgesic", "Cipla", "CP2401", 250, 40, Decimal("2.50"), today + timedelta(days=365)),
            ("MED-0002", "Amoxicillin 500mg", "Antibiotic", "Sun Pharma", "SP2408", 18, 25, Decimal("8.00"), today + timedelta(days=240)),
            ("MED-0003", "Telmisartan 40mg", "Cardiac", "Dr. Reddy's", "DR1902", 120, 30, Decimal("12.00"), today + timedelta(days=300)),
            ("MED-0004", "Metformin SR 500mg", "Diabetes", "Lupin", "LP3304", 180, 35, Decimal("4.50"), today + timedelta(days=400)),
            ("MED-0005", "Cetirizine 10mg", "Antihistamine", "Cipla", "CP8812", 15, 20, Decimal("3.00"), today + timedelta(days=18)),
            ("MED-0006", "Omeprazole 20mg", "Gastro", "Alkem", "AK5501", 95, 25, Decimal("5.00"), today + timedelta(days=280)),
            ("MED-0007", "Vitamin D3 60K", "Supplement", "Abbott", "AB9012", 60, 15, Decimal("35.00"), today + timedelta(days=320)),
            ("MED-0008", "Azithromycin 500mg", "Antibiotic", "Zydus", "ZD7710", 45, 20, Decimal("18.50"), today + timedelta(days=200)),
        ]
        for code, name, cat, mfg, batch, qty, reorder, price, exp in meds_data:
            med = Medicine(
                medicine_code=code,
                name=name,
                category=cat,
                manufacturer=mfg,
                batch_number=batch,
                quantity=qty,
                reorder_level=reorder,
                unit_price=price,
                manufacturing_date=today - timedelta(days=90),
                expiry_date=exp,
            )
            db.session.add(med)
            db.session.flush()
            db.session.add(
                InventoryTransaction(
                    medicine_id=med.id,
                    transaction_type="in",
                    quantity=qty,
                    unit_price=price,
                    reason="Initial seeded pharmacy stock",
                    performed_by_id=admin_user.id,
                )
            )

    # 13. Staff Members
    if Staff.query.count() == 0:
        staff_data = [
            ("STF-0001", "Kavya Ramesh", "Nurse", "EMER", "kavya.nurse@carepulse.example.com", "+91 98451 30001", "Day"),
            ("STF-0002", "Deepak Verma", "Receptionist", "GENM", "deepak.frontdesk@carepulse.example.com", "+91 98451 30002", "Day"),
            ("STF-0003", "Sonia Thomas", "Lab Technician", "RADI", "sonia.lab@carepulse.example.com", "+91 98451 30003", "Evening"),
            ("STF-0004", "Pradeep Kumar", "Pharmacist", "GENM", "pradeep.rx@carepulse.example.com", "+91 98451 30004", "Day"),
            ("STF-0005", "Anjali Menon", "Administrative Staff", None, "anjali.admin@carepulse.example.com", "+91 98451 30005", "Day"),
        ]
        for code, name, role_t, dept_code, email, phone, shift in staff_data:
            db.session.add(
                Staff(
                    staff_code=code,
                    full_name=name,
                    role_title=role_t,
                    department_id=dept_map[dept_code].id if dept_code else None,
                    email=email,
                    phone=phone,
                    shift=shift,
                    is_active=True,
                )
            )

    # 14. Welcome Notifications
    if Notification.query.count() == 0:
        db.session.add(
            Notification(
                user_id=admin_user.id,
                title="Welcome to CarePulse HMS",
                message="All hospital modules are active with seeded fictional demonstration data.",
                category="system",
                link_url="/admin/dashboard",
            )
        )
        db.session.add(
            Notification(
                user_id=admin_user.id,
                title="Low Stock Alert: Amoxicillin 500mg",
                message="Only 18 units remaining (reorder level: 25). Please restock soon.",
                category="pharmacy_stock",
                link_url="/pharmacy/?filter=low_stock",
            )
        )
        if "PAT-2001" in patient_map:
            db.session.add(
                Notification(
                    user_id=patient_map["PAT-2001"].user_id,
                    title="Upcoming Consultation Reminder",
                    message="You have an upcoming appointment scheduled with Dr. Kavita Nair.",
                    category="appointment",
                    link_url="/appointments/",
                )
            )

    db.session.commit()
    return created
