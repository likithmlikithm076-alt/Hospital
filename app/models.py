from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager

MONEY_PLACES = Decimal("0.01")


def utc_now() -> datetime:
    """Return current UTC timestamp as a naive datetime for cross-DB consistency."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def quantize_money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(MONEY_PLACES, rounding=ROUND_HALF_UP)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, index=True)  # admin | doctor | patient
    phone = db.Column(db.String(20), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    doctor_profile = db.relationship(
        "Doctor", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    patient_profile = db.relationship(
        "Patient", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    notifications = db.relationship(
        "Notification",
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="Notification.created_at.desc()",
    )

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_doctor(self) -> bool:
        return self.role == "doctor"

    @property
    def is_patient(self) -> bool:
        return self.role == "patient"

    @property
    def initials(self) -> str:
        parts = [p for p in self.full_name.strip().split() if p]
        if not parts:
            return "U"
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    def __repr__(self) -> str:
        return f"<User {self.email} ({self.role})>"


@login_manager.user_loader
def load_user(user_id: str):
    if not user_id:
        return None
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        return None
    user = db.session.get(User, uid)
    if user and not user.is_active:
        return None
    return user


class Department(db.Model):
    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    code = db.Column(db.String(20), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)
    floor_location = db.Column(db.String(60), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    doctors = db.relationship("Doctor", back_populates="department", lazy="dynamic")
    appointments = db.relationship("Appointment", back_populates="department", lazy="dynamic")

    def __repr__(self) -> str:
        return f"<Department {self.code}: {self.name}>"


class Doctor(db.Model):
    __tablename__ = "doctors"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False, index=True)
    employee_code = db.Column(db.String(30), unique=True, nullable=False)
    specialization = db.Column(db.String(120), nullable=False)
    qualification = db.Column(db.String(150), nullable=False)
    experience_years = db.Column(db.Integer, default=0, nullable=False)
    consultation_fee = db.Column(db.Numeric(10, 2), default=Decimal("500.00"), nullable=False)
    room_number = db.Column(db.String(20), nullable=True)
    available_days = db.Column(db.String(100), default="Mon,Tue,Wed,Thu,Fri", nullable=False)
    slot_start_time = db.Column(db.Time, default=time(9, 0), nullable=False)
    slot_end_time = db.Column(db.Time, default=time(17, 0), nullable=False)
    slot_duration_minutes = db.Column(db.Integer, default=30, nullable=False)
    photo_filename = db.Column(db.String(255), nullable=True)
    availability_status = db.Column(
        db.String(30), default="available", server_default="available", nullable=False
    )  # available | busy | on_leave
    bio = db.Column(db.Text, nullable=True)

    user = db.relationship("User", back_populates="doctor_profile")
    department = db.relationship("Department", back_populates="doctors")
    appointments = db.relationship("Appointment", back_populates="doctor", lazy="dynamic")
    prescriptions = db.relationship("Prescription", back_populates="doctor", lazy="dynamic")
    availabilities = db.relationship(
        "DoctorAvailability", back_populates="doctor", cascade="all, delete-orphan"
    )

    @property
    def display_name(self) -> str:
        name = self.user.full_name.strip()
        if name.lower().startswith("dr.") or name.lower().startswith("dr "):
            return name
        return f"Dr. {name}"

    @property
    def available_day_list(self) -> list[str]:
        return [d.strip() for d in (self.available_days or "").split(",") if d.strip()]

    def is_available_on_date(self, target_date: date) -> bool:
        weekday_short = target_date.strftime("%a")
        return weekday_short in self.available_day_list

    def generate_time_slots(self) -> list[time]:
        duration = max(15, min(120, int(self.slot_duration_minutes or 30)))
        start_dt = datetime.combine(date.today(), self.slot_start_time)
        end_dt = datetime.combine(date.today(), self.slot_end_time)
        slots: list[time] = []
        cursor = start_dt
        while cursor + timedelta(minutes=duration) <= end_dt:
            slots.append(cursor.time())
            cursor += timedelta(minutes=duration)
        return slots

    def __repr__(self) -> str:
        return f"<Doctor {self.employee_code}: {self.user.full_name}>"


class Patient(db.Model):
    __tablename__ = "patients"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    patient_code = db.Column(db.String(30), unique=True, nullable=False)
    date_of_birth = db.Column(db.Date, nullable=True)
    gender = db.Column(db.String(20), nullable=True)
    blood_group = db.Column(db.String(5), nullable=True)
    address = db.Column(db.Text, nullable=True)
    emergency_contact_name = db.Column(db.String(120), nullable=True)
    emergency_contact_phone = db.Column(db.String(20), nullable=True)
    allergies = db.Column(db.Text, nullable=True)
    medical_history = db.Column(db.Text, nullable=True)

    user = db.relationship("User", back_populates="patient_profile")
    appointments = db.relationship("Appointment", back_populates="patient", lazy="dynamic")
    prescriptions = db.relationship("Prescription", back_populates="patient", lazy="dynamic")
    invoices = db.relationship("Invoice", back_populates="patient", lazy="dynamic")
    admissions = db.relationship("Admission", back_populates="patient", lazy="dynamic")
    lab_orders = db.relationship("LabOrder", back_populates="patient", lazy="dynamic")
    medical_reports = db.relationship("MedicalReport", back_populates="patient", lazy="dynamic")

    @property
    def age(self) -> int | None:
        if not self.date_of_birth:
            return None
        today = date.today()
        return (
            today.year
            - self.date_of_birth.year
            - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))
        )

    def __repr__(self) -> str:
        return f"<Patient {self.patient_code}: {self.user.full_name}>"


class Appointment(db.Model):
    __tablename__ = "appointments"

    id = db.Column(db.Integer, primary_key=True)
    appointment_code = db.Column(db.String(30), unique=True, nullable=False)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False, index=True)
    appointment_date = db.Column(db.Date, nullable=False, index=True)
    time_slot = db.Column(db.Time, nullable=False)

    # DB-level double-booking guard: NULL when cancelled/no_show so the slot can be re-booked.
    # Both MySQL and SQLite permit multiple NULL values in a UNIQUE index.
    active_slot_key = db.Column(db.String(80), unique=True, nullable=True)
    patient_active_slot_key = db.Column(db.String(80), unique=True, nullable=True)

    status = db.Column(
        db.String(20), default="scheduled", nullable=False, index=True
    )  # pending | confirmed | scheduled | rescheduled | completed | cancelled | no_show
    reason = db.Column(db.String(255), nullable=False)
    notes = db.Column(db.Text, nullable=True)
    rescheduled_from = db.Column(db.String(60), nullable=True)
    cancellation_reason = db.Column(db.String(255), nullable=True)
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    patient = db.relationship("Patient", back_populates="appointments")
    doctor = db.relationship("Doctor", back_populates="appointments")
    department = db.relationship("Department", back_populates="appointments")
    cancelled_by = db.relationship("User", foreign_keys=[cancelled_by_id])
    prescription = db.relationship(
        "Prescription", back_populates="appointment", uselist=False, cascade="all, delete-orphan"
    )
    invoice = db.relationship("Invoice", back_populates="appointment", uselist=False)

    @staticmethod
    def build_doctor_slot_key(doctor_id: int, appt_date: date, slot: time) -> str:
        return f"D:{doctor_id}:{appt_date.isoformat()}:{slot.strftime('%H:%M')}"

    @staticmethod
    def build_patient_slot_key(patient_id: int, appt_date: date, slot: time) -> str:
        return f"P:{patient_id}:{appt_date.isoformat()}:{slot.strftime('%H:%M')}"

    def sync_slot_keys(self) -> None:
        if self.status in ("pending", "confirmed", "scheduled", "rescheduled", "completed"):
            self.active_slot_key = self.build_doctor_slot_key(
                self.doctor_id, self.appointment_date, self.time_slot
            )
            self.patient_active_slot_key = self.build_patient_slot_key(
                self.patient_id, self.appointment_date, self.time_slot
            )
        else:
            self.active_slot_key = None
            self.patient_active_slot_key = None

    @property
    def slot_label(self) -> str:
        return self.time_slot.strftime("%I:%M %p").lstrip("0")

    @property
    def can_cancel(self) -> bool:
        return self.status in ("pending", "confirmed", "scheduled", "rescheduled")

    @property
    def can_reschedule(self) -> bool:
        return self.status in ("pending", "confirmed", "scheduled", "rescheduled")

    def __repr__(self) -> str:
        return f"<Appointment {self.appointment_code} ({self.status})>"


class Prescription(db.Model):
    __tablename__ = "prescriptions"

    id = db.Column(db.Integer, primary_key=True)
    prescription_code = db.Column(db.String(30), unique=True, nullable=False)
    appointment_id = db.Column(
        db.Integer, db.ForeignKey("appointments.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    diagnosis = db.Column(db.Text, nullable=False)
    symptoms = db.Column(db.Text, nullable=True)
    vital_signs = db.Column(db.String(255), nullable=True)
    advice = db.Column(db.Text, nullable=True)
    follow_up_date = db.Column(db.Date, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    appointment = db.relationship("Appointment", back_populates="prescription")
    doctor = db.relationship("Doctor", back_populates="prescriptions")
    patient = db.relationship("Patient", back_populates="prescriptions")
    items = db.relationship(
        "PrescriptionItem", back_populates="prescription", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Prescription {self.prescription_code}>"


class PrescriptionItem(db.Model):
    __tablename__ = "prescription_items"

    id = db.Column(db.Integer, primary_key=True)
    prescription_id = db.Column(
        db.Integer, db.ForeignKey("prescriptions.id", ondelete="CASCADE"), nullable=False
    )
    medicine_id = db.Column(
        db.Integer, db.ForeignKey("medicines.id", ondelete="SET NULL"), nullable=True
    )
    medicine_name = db.Column(db.String(150), nullable=False)
    dosage = db.Column(db.String(80), nullable=False)
    frequency = db.Column(db.String(80), nullable=False)
    duration = db.Column(db.String(80), nullable=False)
    instructions = db.Column(db.String(255), nullable=True)

    prescription = db.relationship("Prescription", back_populates="items")
    medicine = db.relationship("Medicine", foreign_keys=[medicine_id])


class Invoice(db.Model):
    __tablename__ = "invoices"

    id = db.Column(db.Integer, primary_key=True)
    invoice_number = db.Column(db.String(30), unique=True, nullable=False)
    appointment_id = db.Column(
        db.Integer, db.ForeignKey("appointments.id", ondelete="SET NULL"), unique=True, nullable=True
    )
    admission_id = db.Column(
        db.Integer, db.ForeignKey("admissions.id", ondelete="SET NULL"), nullable=True
    )
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    issue_date = db.Column(db.Date, default=date.today, nullable=False)
    due_date = db.Column(db.Date, nullable=True)
    subtotal = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    discount = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    tax_rate = db.Column(db.Numeric(5, 2), default=Decimal("5.00"), nullable=False)
    tax_amount = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    total_amount = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    amount_paid = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    status = db.Column(
        db.String(20), default="unpaid", nullable=False, index=True
    )  # unpaid | partial | paid | void
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    appointment = db.relationship("Appointment", back_populates="invoice")
    admission = db.relationship("Admission", back_populates="invoices")
    patient = db.relationship("Patient", back_populates="invoices")
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    items = db.relationship(
        "InvoiceItem", back_populates="invoice", cascade="all, delete-orphan"
    )
    payments = db.relationship(
        "Payment",
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="Payment.paid_at.desc()",
    )

    @property
    def balance_due(self) -> Decimal:
        if self.status == "void":
            return Decimal("0.00")
        due = quantize_money(self.total_amount) - quantize_money(self.amount_paid)
        return due if due > Decimal("0.00") else Decimal("0.00")

    def recalculate_totals(self) -> None:
        subtotal = Decimal("0.00")
        for item in self.items:
            item.line_total = quantize_money(Decimal(str(item.quantity)) * quantize_money(item.unit_price))
            subtotal += item.line_total

        self.subtotal = quantize_money(subtotal)
        discount = min(quantize_money(self.discount), self.subtotal)
        if discount < Decimal("0.00"):
            discount = Decimal("0.00")
        self.discount = discount

        taxable = self.subtotal - self.discount
        tax_rate = quantize_money(self.tax_rate)
        self.tax_amount = quantize_money(taxable * tax_rate / Decimal("100"))
        self.total_amount = quantize_money(taxable + self.tax_amount)

        paid = sum((quantize_money(p.amount) for p in self.payments), Decimal("0.00"))
        self.amount_paid = quantize_money(paid)

        if self.status != "void":
            if self.total_amount <= Decimal("0.00") or self.amount_paid >= self.total_amount:
                self.status = "paid" if self.amount_paid > Decimal("0.00") or self.total_amount == Decimal("0.00") else "unpaid"
            elif self.amount_paid > Decimal("0.00"):
                self.status = "partial"
            else:
                self.status = "unpaid"

    def __repr__(self) -> str:
        return f"<Invoice {self.invoice_number} ({self.status})>"


class InvoiceItem(db.Model):
    __tablename__ = "invoice_items"

    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(
        db.Integer, db.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    description = db.Column(db.String(200), nullable=False)
    quantity = db.Column(db.Integer, default=1, nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    line_total = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)

    invoice = db.relationship("Invoice", back_populates="items")


class Payment(db.Model):
    __tablename__ = "payments"

    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(
        db.Integer, db.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    payment_method = db.Column(db.String(30), nullable=False)
    reference_number = db.Column(db.String(100), nullable=True)
    paid_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    recorded_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    notes = db.Column(db.String(255), nullable=True)

    invoice = db.relationship("Invoice", back_populates="payments")
    recorded_by = db.relationship("User", foreign_keys=[recorded_by_id])


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = db.Column(db.String(80), nullable=False)
    entity_type = db.Column(db.String(50), nullable=False)
    entity_id = db.Column(db.Integer, nullable=True)
    details = db.Column(db.String(255), nullable=True)
    ip_address = db.Column(db.String(45), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False, index=True)

    user = db.relationship("User", foreign_keys=[user_id])


# ---------------------------------------------------------------------------
# Roles & Doctor Availability
# ---------------------------------------------------------------------------
class Role(db.Model):
    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(30), unique=True, nullable=False)
    display_name = db.Column(db.String(60), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)


class DoctorAvailability(db.Model):
    __tablename__ = "doctor_availability"

    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(
        db.Integer, db.ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True
    )
    day_of_week = db.Column(db.String(10), nullable=False)  # Mon..Sun
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    slot_duration_minutes = db.Column(db.Integer, default=30, nullable=False)
    is_available = db.Column(db.Boolean, default=True, nullable=False)

    doctor = db.relationship("Doctor", back_populates="availabilities")


# ---------------------------------------------------------------------------
# Rooms, Beds & Admissions
# ---------------------------------------------------------------------------
class Room(db.Model):
    __tablename__ = "rooms"

    id = db.Column(db.Integer, primary_key=True)
    room_number = db.Column(db.String(20), unique=True, nullable=False)
    category = db.Column(
        db.String(40), nullable=False, index=True
    )  # General Ward | Private Room | Semi-Private Room | ICU | Emergency Ward
    floor = db.Column(db.String(40), nullable=True)
    daily_rate = db.Column(db.Numeric(10, 2), default=Decimal("1000.00"), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    beds = db.relationship(
        "Bed", back_populates="room", cascade="all, delete-orphan", order_by="Bed.bed_number.asc()"
    )

    @property
    def available_bed_count(self) -> int:
        return sum(1 for b in self.beds if b.status == "available")

    @property
    def occupied_bed_count(self) -> int:
        return sum(1 for b in self.beds if b.status == "occupied")


class Bed(db.Model):
    __tablename__ = "beds"

    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(
        db.Integer, db.ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bed_number = db.Column(db.String(20), nullable=False)
    status = db.Column(
        db.String(20), default="available", nullable=False, index=True
    )  # available | occupied | maintenance
    notes = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    __table_args__ = (db.UniqueConstraint("room_id", "bed_number", name="uq_room_bed_number"),)

    room = db.relationship("Room", back_populates="beds")
    admissions = db.relationship("Admission", back_populates="bed", lazy="dynamic")

    @property
    def active_admission(self):
        return self.admissions.filter_by(status="admitted").first()

    @property
    def label(self) -> str:
        return f"{self.room.room_number} - Bed {self.bed_number}"


class Admission(db.Model):
    __tablename__ = "admissions"

    id = db.Column(db.Integer, primary_key=True)
    admission_code = db.Column(db.String(30), unique=True, nullable=False)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=True, index=True)
    bed_id = db.Column(db.Integer, db.ForeignKey("beds.id"), nullable=False, index=True)
    # DB-level guard preventing double assignment of an occupied bed
    active_bed_key = db.Column(db.String(40), unique=True, nullable=True)
    admission_type = db.Column(
        db.String(20), default="regular", nullable=False
    )  # regular | emergency
    admitted_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    discharged_at = db.Column(db.DateTime, nullable=True)
    status = db.Column(
        db.String(20), default="admitted", nullable=False, index=True
    )  # admitted | discharged
    reason = db.Column(db.String(255), nullable=False)
    diagnosis = db.Column(db.Text, nullable=True)
    discharge_summary = db.Column(db.Text, nullable=True)
    daily_rate_snapshot = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    total_room_charge = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    patient = db.relationship("Patient", back_populates="admissions")
    doctor = db.relationship("Doctor", foreign_keys=[doctor_id])
    bed = db.relationship("Bed", back_populates="admissions")
    invoices = db.relationship("Invoice", back_populates="admission")

    def sync_bed_key(self) -> None:
        self.active_bed_key = f"BED:{self.bed_id}" if self.status == "admitted" else None

    @property
    def stay_days(self) -> int:
        end = self.discharged_at or utc_now()
        delta_days = (end.date() - self.admitted_at.date()).days
        return max(1, delta_days)

    @property
    def computed_room_charge(self) -> Decimal:
        if self.status == "discharged" and self.total_room_charge > Decimal("0.00"):
            return quantize_money(self.total_room_charge)
        return quantize_money(Decimal(self.stay_days) * quantize_money(self.daily_rate_snapshot))


# ---------------------------------------------------------------------------
# Laboratory Tests, Orders & Medical Reports
# ---------------------------------------------------------------------------
class LaboratoryTest(db.Model):
    __tablename__ = "laboratory_tests"

    id = db.Column(db.Integer, primary_key=True)
    test_code = db.Column(db.String(30), unique=True, nullable=False)
    name = db.Column(db.String(150), unique=True, nullable=False)
    category = db.Column(db.String(80), nullable=False)
    price = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    normal_range = db.Column(db.String(150), nullable=True)
    description = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    orders = db.relationship("LabOrder", back_populates="test", lazy="dynamic")


class LabOrder(db.Model):
    __tablename__ = "lab_orders"

    id = db.Column(db.Integer, primary_key=True)
    order_code = db.Column(db.String(30), unique=True, nullable=False)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=True, index=True)
    test_id = db.Column(db.Integer, db.ForeignKey("laboratory_tests.id"), nullable=False, index=True)
    ordered_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    completed_at = db.Column(db.DateTime, nullable=True)
    status = db.Column(
        db.String(20), default="ordered", nullable=False, index=True
    )  # ordered | in_progress | completed
    result_value = db.Column(db.Text, nullable=True)
    technician_notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    patient = db.relationship("Patient", back_populates="lab_orders")
    doctor = db.relationship("Doctor", foreign_keys=[doctor_id])
    test = db.relationship("LaboratoryTest", back_populates="orders")
    reports = db.relationship(
        "MedicalReport", back_populates="lab_order", cascade="all, delete-orphan"
    )


class MedicalReport(db.Model):
    __tablename__ = "medical_reports"

    id = db.Column(db.Integer, primary_key=True)
    report_code = db.Column(db.String(30), unique=True, nullable=False)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    lab_order_id = db.Column(
        db.Integer, db.ForeignKey("lab_orders.id", ondelete="SET NULL"), nullable=True
    )
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    title = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(60), default="Lab Report", nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), unique=True, nullable=False)
    mime_type = db.Column(db.String(100), nullable=True)
    file_size = db.Column(db.Integer, default=0, nullable=False)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    patient = db.relationship("Patient", back_populates="medical_reports")
    lab_order = db.relationship("LabOrder", back_populates="reports")
    uploaded_by = db.relationship("User", foreign_keys=[uploaded_by_id])


# ---------------------------------------------------------------------------
# Pharmacy & Medicine Inventory
# ---------------------------------------------------------------------------
class Medicine(db.Model):
    __tablename__ = "medicines"

    id = db.Column(db.Integer, primary_key=True)
    medicine_code = db.Column(db.String(30), unique=True, nullable=False)
    name = db.Column(db.String(150), nullable=False, index=True)
    category = db.Column(db.String(80), nullable=False)
    manufacturer = db.Column(db.String(120), nullable=False)
    batch_number = db.Column(db.String(60), nullable=False)
    quantity = db.Column(db.Integer, default=0, nullable=False)
    reorder_level = db.Column(db.Integer, default=20, nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    manufacturing_date = db.Column(db.Date, nullable=True)
    expiry_date = db.Column(db.Date, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    transactions = db.relationship(
        "InventoryTransaction",
        back_populates="medicine",
        cascade="all, delete-orphan",
        order_by="InventoryTransaction.created_at.desc()",
    )

    @property
    def is_expired(self) -> bool:
        return self.expiry_date < date.today()

    @property
    def is_expiring_soon(self) -> bool:
        return not self.is_expired and self.expiry_date <= date.today() + timedelta(days=30)

    @property
    def is_low_stock(self) -> bool:
        return self.quantity <= self.reorder_level

    @property
    def stock_status(self) -> str:
        if self.is_expired:
            return "expired"
        if self.quantity <= 0:
            return "out_of_stock"
        if self.is_low_stock:
            return "low_stock"
        return "in_stock"


class InventoryTransaction(db.Model):
    __tablename__ = "inventory_transactions"

    id = db.Column(db.Integer, primary_key=True)
    medicine_id = db.Column(
        db.Integer, db.ForeignKey("medicines.id", ondelete="CASCADE"), nullable=False, index=True
    )
    transaction_type = db.Column(db.String(20), nullable=False)  # in | out | adjustment
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    reason = db.Column(db.String(255), nullable=True)
    performed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    medicine = db.relationship("Medicine", back_populates="transactions")
    performed_by = db.relationship("User", foreign_keys=[performed_by_id])


# ---------------------------------------------------------------------------
# Staff Management
# ---------------------------------------------------------------------------
class Staff(db.Model):
    __tablename__ = "staff"

    id = db.Column(db.Integer, primary_key=True)
    staff_code = db.Column(db.String(30), unique=True, nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    role_title = db.Column(
        db.String(60), nullable=False, index=True
    )  # Nurse | Receptionist | Lab Technician | Administrative Staff | Pharmacist
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=True)
    email = db.Column(db.String(150), unique=True, nullable=False)
    phone = db.Column(db.String(20), nullable=True)
    shift = db.Column(db.String(30), default="Day", nullable=False)  # Day | Evening | Night
    join_date = db.Column(db.Date, default=date.today, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    notes = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    department = db.relationship("Department", foreign_keys=[department_id])


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = db.Column(db.String(120), nullable=False)
    message = db.Column(db.String(350), nullable=False)
    category = db.Column(db.String(40), default="general", nullable=False)
    link_url = db.Column(db.String(255), nullable=True)
    is_read = db.Column(db.Boolean, default=False, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False, index=True)

    user = db.relationship("User", back_populates="notifications")
