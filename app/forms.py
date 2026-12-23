import re
from datetime import date, time

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    BooleanField,
    DateField,
    DecimalField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
    TimeField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)

PHONE_RE = re.compile(r"^[0-9+\-\s()]{7,20}$")
CODE_RE = re.compile(r"^[A-Z0-9\-_]{2,20}$")

GENDER_CHOICES = [
    ("", "Select gender"),
    ("Male", "Male"),
    ("Female", "Female"),
    ("Other", "Other"),
]

BLOOD_GROUP_CHOICES = [
    ("", "Select blood group"),
    ("A+", "A+"),
    ("A-", "A-"),
    ("B+", "B+"),
    ("B-", "B-"),
    ("AB+", "AB+"),
    ("AB-", "AB-"),
    ("O+", "O+"),
    ("O-", "O-"),
]

PAYMENT_METHOD_CHOICES = [
    ("UPI", "UPI"),
    ("Card", "Credit / Debit Card"),
    ("Cash", "Cash"),
    ("Bank Transfer", "Bank Transfer"),
    ("Insurance", "Insurance"),
]

DAYS_OF_WEEK = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def validate_phone(form, field):
    if field.data and not PHONE_RE.match(field.data.strip()):
        raise ValidationError("Enter a valid phone number (digits, +, -, spaces, 7–20 chars).")


def validate_not_future_date(form, field):
    if field.data and field.data > date.today():
        raise ValidationError("Date of birth cannot be in the future.")


def validate_strong_password(form, field):
    pwd = field.data or ""
    if len(pwd) < 8:
        raise ValidationError("Password must be at least 8 characters long.")
    if not re.search(r"[A-Za-z]", pwd) or not re.search(r"\d", pwd):
        raise ValidationError("Password must include at least one letter and one number.")


class LoginForm(FlaskForm):
    email = StringField(
        "Email Address",
        validators=[DataRequired(), Email(message="Enter a valid email address."), Length(max=150)],
    )
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Keep me signed in")
    submit = SubmitField("Sign In")


class PatientRegisterForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField(
        "Email Address",
        validators=[DataRequired(), Email(message="Enter a valid email address."), Length(max=150)],
    )
    phone = StringField("Phone Number", validators=[DataRequired(), validate_phone])
    date_of_birth = DateField("Date of Birth", validators=[Optional(), validate_not_future_date])
    gender = SelectField("Gender", choices=GENDER_CHOICES, validators=[Optional()])
    blood_group = SelectField("Blood Group", choices=BLOOD_GROUP_CHOICES, validators=[Optional()])
    address = TextAreaField("Address", validators=[Optional(), Length(max=500)])
    password = PasswordField(
        "Password",
        validators=[DataRequired(), validate_strong_password],
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Create Patient Account")


class PasswordChangeForm(FlaskForm):
    current_password = PasswordField("Current Password", validators=[DataRequired()])
    new_password = PasswordField("New Password", validators=[DataRequired(), validate_strong_password])
    confirm_password = PasswordField(
        "Confirm New Password",
        validators=[DataRequired(), EqualTo("new_password", message="New passwords must match.")],
    )
    submit = SubmitField("Update Password")


class DepartmentForm(FlaskForm):
    name = StringField("Department Name", validators=[DataRequired(), Length(min=2, max=100)])
    code = StringField("Department Code", validators=[DataRequired(), Length(min=2, max=20)])
    floor_location = StringField("Floor / Wing", validators=[Optional(), Length(max=60)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=600)])
    is_active = BooleanField("Active Department", default=True)
    submit = SubmitField("Save Department")

    def validate_code(self, field):
        if field.data:
            upper = field.data.strip().upper()
            if not CODE_RE.match(upper):
                raise ValidationError("Code must be 2–20 uppercase letters, numbers, or hyphens.")


class DoctorForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    phone = StringField("Phone Number", validators=[Optional(), validate_phone])
    password = PasswordField("Password", validators=[Optional()])
    department_id = SelectField("Department", coerce=int, validators=[DataRequired()])
    specialization = StringField("Specialization", validators=[DataRequired(), Length(min=2, max=120)])
    qualification = StringField("Qualification", validators=[DataRequired(), Length(min=2, max=150)])
    experience_years = IntegerField(
        "Experience (Years)", validators=[DataRequired(), NumberRange(min=0, max=65)]
    )
    consultation_fee = DecimalField(
        "Consultation Fee", places=2, validators=[DataRequired(), NumberRange(min=0, max=100000)]
    )
    room_number = StringField("Room / Cabin", validators=[Optional(), Length(max=20)])
    available_days = StringField(
        "Available Days (comma-separated)",
        default="Mon,Tue,Wed,Thu,Fri",
        validators=[DataRequired(), Length(max=100)],
    )
    slot_start_time = TimeField("Start Time", default=time(9, 0), validators=[DataRequired()])
    slot_end_time = TimeField("End Time", default=time(17, 0), validators=[DataRequired()])
    slot_duration_minutes = SelectField(
        "Slot Duration (Minutes)",
        coerce=int,
        choices=[(15, "15 min"), (20, "20 min"), (30, "30 min"), (45, "45 min"), (60, "60 min")],
        default=30,
        validators=[DataRequired()],
    )
    bio = TextAreaField("Short Biography", validators=[Optional(), Length(max=600)])
    availability_status = SelectField(
        "Availability Status",
        choices=[("available", "Available"), ("busy", "Busy / In Surgery"), ("on_leave", "On Leave")],
        default="available",
    )
    photo = FileField(
        "Profile Photo (Optional)",
        validators=[FileAllowed(["jpg", "jpeg", "png", "webp"], "Images only (JPG, PNG, WEBP).")],
    )
    is_active = BooleanField("Active Account", default=True)
    submit = SubmitField("Save Doctor")

    def validate_slot_end_time(self, field):
        if self.slot_start_time.data and field.data and field.data <= self.slot_start_time.data:
            raise ValidationError("End time must be after start time.")

    def validate_available_days(self, field):
        parts = [p.strip() for p in (field.data or "").split(",") if p.strip()]
        invalid = [p for p in parts if p not in DAYS_OF_WEEK]
        if not parts or invalid:
            raise ValidationError("Use comma-separated days: Mon,Tue,Wed,Thu,Fri,Sat,Sun.")


class PatientForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    phone = StringField("Phone Number", validators=[Optional(), validate_phone])
    password = PasswordField("Password", validators=[Optional()])
    date_of_birth = DateField("Date of Birth", validators=[Optional(), validate_not_future_date])
    gender = SelectField("Gender", choices=GENDER_CHOICES, validators=[Optional()])
    blood_group = SelectField("Blood Group", choices=BLOOD_GROUP_CHOICES, validators=[Optional()])
    address = TextAreaField("Address", validators=[Optional(), Length(max=500)])
    emergency_contact_name = StringField("Emergency Contact Name", validators=[Optional(), Length(max=120)])
    emergency_contact_phone = StringField("Emergency Contact Phone", validators=[Optional(), validate_phone])
    allergies = TextAreaField("Known Allergies", validators=[Optional(), Length(max=500)])
    medical_history = TextAreaField("Medical History", validators=[Optional(), Length(max=1000)])
    is_active = BooleanField("Active Account", default=True)
    submit = SubmitField("Save Patient")


class AppointmentBookingForm(FlaskForm):
    department_id = SelectField("Department", coerce=int, validators=[DataRequired()])
    doctor_id = SelectField("Doctor", coerce=int, validators=[DataRequired()])
    patient_id = SelectField("Patient", coerce=int, validators=[Optional()])
    appointment_date = DateField("Appointment Date", validators=[DataRequired()])
    time_slot = SelectField("Time Slot", choices=[], validators=[DataRequired()])
    reason = StringField("Reason for Visit", validators=[DataRequired(), Length(min=3, max=255)])
    notes = TextAreaField("Additional Notes (Optional)", validators=[Optional(), Length(max=600)])
    submit = SubmitField("Confirm Appointment")

    def validate_appointment_date(self, field):
        if field.data and field.data < date.today():
            raise ValidationError("Appointment date cannot be in the past.")


class AppointmentCancelForm(FlaskForm):
    cancellation_reason = StringField(
        "Cancellation Reason", validators=[DataRequired(), Length(min=3, max=255)]
    )
    submit = SubmitField("Cancel Appointment")


class PrescriptionForm(FlaskForm):
    diagnosis = TextAreaField("Diagnosis", validators=[DataRequired(), Length(min=3, max=1000)])
    symptoms = TextAreaField("Symptoms / Presenting Complaints", validators=[Optional(), Length(max=1000)])
    vital_signs = StringField("Vital Signs (e.g., BP, Pulse, Temp)", validators=[Optional(), Length(max=255)])
    advice = TextAreaField("Medical Advice & Diet", validators=[Optional(), Length(max=1000)])
    follow_up_date = DateField("Follow-up Date (Optional)", validators=[Optional()])
    submit = SubmitField("Save Prescription")

    def validate_follow_up_date(self, field):
        if field.data and field.data < date.today():
            raise ValidationError("Follow-up date cannot be in the past.")


class InvoiceForm(FlaskForm):
    patient_id = SelectField("Patient", coerce=int, validators=[DataRequired()])
    appointment_id = SelectField("Linked Appointment (Optional)", coerce=int, validators=[Optional()])
    due_date = DateField("Due Date", validators=[Optional()])
    discount = DecimalField("Discount", places=2, default=0, validators=[Optional(), NumberRange(min=0, max=1000000)])
    tax_rate = DecimalField("Tax Rate (%)", places=2, default=5, validators=[Optional(), NumberRange(min=0, max=50)])
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=600)])
    submit = SubmitField("Generate Invoice")


class PaymentForm(FlaskForm):
    amount = DecimalField("Payment Amount", places=2, validators=[DataRequired(), NumberRange(min=0.01, max=10000000)])
    payment_method = SelectField("Payment Method", choices=PAYMENT_METHOD_CHOICES, validators=[DataRequired()])
    reference_number = StringField("Transaction / Reference No.", validators=[Optional(), Length(max=100)])
    notes = StringField("Notes", validators=[Optional(), Length(max=255)])
    submit = SubmitField("Record Payment")


class ForgotPasswordForm(FlaskForm):
    email = StringField(
        "Registered Email Address",
        validators=[DataRequired(), Email(message="Enter a valid email address."), Length(max=150)],
    )
    submit = SubmitField("Generate Recovery Link")


class ResetPasswordForm(FlaskForm):
    new_password = PasswordField("New Password", validators=[DataRequired(), validate_strong_password])
    confirm_password = PasswordField(
        "Confirm New Password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords must match.")],
    )
    submit = SubmitField("Reset Password")


class AppointmentRescheduleForm(FlaskForm):
    appointment_date = DateField("New Appointment Date", validators=[DataRequired()])
    time_slot = SelectField("New Time Slot", choices=[], validators=[DataRequired()])
    reason = StringField("Reschedule Reason (Optional)", validators=[Optional(), Length(max=255)])
    submit = SubmitField("Reschedule Appointment")

    def validate_appointment_date(self, field):
        if field.data and field.data < date.today():
            raise ValidationError("New appointment date cannot be in the past.")


ROOM_CATEGORY_CHOICES = [
    ("General Ward", "General Ward"),
    ("Semi-Private Room", "Semi-Private Room"),
    ("Private Room", "Private Room"),
    ("ICU", "ICU"),
    ("Emergency Ward", "Emergency Ward"),
]

BED_STATUS_CHOICES = [
    ("available", "Available"),
    ("occupied", "Occupied"),
    ("maintenance", "Maintenance"),
]

STAFF_ROLE_CHOICES = [
    ("Nurse", "Nurse"),
    ("Receptionist", "Receptionist"),
    ("Lab Technician", "Lab Technician"),
    ("Pharmacist", "Pharmacist"),
    ("Administrative Staff", "Administrative Staff"),
]


class RoomForm(FlaskForm):
    room_number = StringField("Room Number", validators=[DataRequired(), Length(min=1, max=20)])
    category = SelectField("Category", choices=ROOM_CATEGORY_CHOICES, validators=[DataRequired()])
    floor = StringField("Floor / Wing", validators=[Optional(), Length(max=40)])
    daily_rate = DecimalField("Daily Rate", places=2, validators=[DataRequired(), NumberRange(min=0, max=500000)])
    initial_beds = IntegerField("Initial Beds (on create)", default=2, validators=[Optional(), NumberRange(min=0, max=30)])
    description = StringField("Description", validators=[Optional(), Length(max=255)])
    is_active = BooleanField("Active Room", default=True)
    submit = SubmitField("Save Room")


class BedForm(FlaskForm):
    room_id = SelectField("Room", coerce=int, validators=[DataRequired()])
    bed_number = StringField("Bed Number", validators=[DataRequired(), Length(min=1, max=20)])
    status = SelectField("Status", choices=BED_STATUS_CHOICES, default="available")
    notes = StringField("Notes", validators=[Optional(), Length(max=255)])
    submit = SubmitField("Save Bed")


class AdmissionForm(FlaskForm):
    patient_id = SelectField("Patient", coerce=int, validators=[DataRequired()])
    doctor_id = SelectField("Attending Doctor", coerce=int, validators=[Optional()])
    bed_id = SelectField("Available Bed", coerce=int, validators=[DataRequired()])
    admission_type = SelectField(
        "Admission Type",
        choices=[("regular", "Regular Admission"), ("emergency", "Emergency Admission")],
        default="regular",
    )
    reason = StringField("Reason for Admission", validators=[DataRequired(), Length(min=3, max=255)])
    diagnosis = TextAreaField("Initial Diagnosis / Notes", validators=[Optional(), Length(max=1000)])
    submit = SubmitField("Admit Patient")


class LabTestForm(FlaskForm):
    name = StringField("Test Name", validators=[DataRequired(), Length(min=2, max=150)])
    category = StringField("Category", validators=[DataRequired(), Length(min=2, max=80)])
    price = DecimalField("Test Price", places=2, validators=[DataRequired(), NumberRange(min=0, max=100000)])
    normal_range = StringField("Normal Reference Range", validators=[Optional(), Length(max=150)])
    description = StringField("Description", validators=[Optional(), Length(max=255)])
    is_active = BooleanField("Active Test", default=True)
    submit = SubmitField("Save Lab Test")


class LabOrderForm(FlaskForm):
    patient_id = SelectField("Patient", coerce=int, validators=[DataRequired()])
    doctor_id = SelectField("Ordering Doctor (Optional)", coerce=int, validators=[Optional()])
    test_id = SelectField("Laboratory Test", coerce=int, validators=[DataRequired()])
    technician_notes = TextAreaField("Clinical Notes", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Create Lab Order")


class MedicineForm(FlaskForm):
    name = StringField("Medicine Name", validators=[DataRequired(), Length(min=2, max=150)])
    category = StringField("Category", validators=[DataRequired(), Length(min=2, max=80)])
    manufacturer = StringField("Manufacturer", validators=[DataRequired(), Length(min=2, max=120)])
    batch_number = StringField("Batch Number", validators=[DataRequired(), Length(min=1, max=60)])
    quantity = IntegerField("Quantity in Stock", default=0, validators=[DataRequired(), NumberRange(min=0, max=1000000)])
    reorder_level = IntegerField("Low-Stock Reorder Level", default=20, validators=[DataRequired(), NumberRange(min=0, max=100000)])
    unit_price = DecimalField("Unit Price", places=2, validators=[DataRequired(), NumberRange(min=0, max=100000)])
    manufacturing_date = DateField("Manufacturing Date", validators=[Optional()])
    expiry_date = DateField("Expiry Date", validators=[DataRequired()])
    submit = SubmitField("Save Medicine")

    def validate_expiry_date(self, field):
        if self.manufacturing_date.data and field.data and field.data <= self.manufacturing_date.data:
            raise ValidationError("Expiry date must be after manufacturing date.")


class StockTransactionForm(FlaskForm):
    transaction_type = SelectField(
        "Transaction Type",
        choices=[("in", "Stock In (+)"), ("out", "Stock Out (-)"), ("adjustment", "Set Exact Quantity")],
        validators=[DataRequired()],
    )
    quantity = IntegerField("Quantity", validators=[DataRequired(), NumberRange(min=0, max=1000000)])
    reason = StringField("Reason / Reference", validators=[DataRequired(), Length(min=2, max=255)])
    submit = SubmitField("Update Stock")


class StaffForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    role_title = SelectField("Staff Role", choices=STAFF_ROLE_CHOICES, validators=[DataRequired()])
    department_id = SelectField("Department", coerce=int, validators=[Optional()])
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    phone = StringField("Phone Number", validators=[Optional(), validate_phone])
    shift = SelectField(
        "Shift",
        choices=[("Day", "Day Shift"), ("Evening", "Evening Shift"), ("Night", "Night Shift")],
        default="Day",
    )
    join_date = DateField("Join Date", default=date.today, validators=[DataRequired()])
    notes = StringField("Notes", validators=[Optional(), Length(max=255)])
    is_active = BooleanField("Active Staff", default=True)
    submit = SubmitField("Save Staff Member")
