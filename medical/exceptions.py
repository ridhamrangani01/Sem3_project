"""
Custom exceptions  (Unit 8.2: Exception Handling - custom exceptions)

Every error in the project is a child of MedicalError, so the UI can catch
all of them with one `except MedicalError as e:` block.
"""


class MedicalError(Exception):
    """Base class for all errors in this project."""

    def __init__(self, message="Something went wrong"):
        self.message = message
        super().__init__(self.message)


# ----- Input / validation errors -----
class InvalidNameError(MedicalError):
    pass


class InvalidAgeError(MedicalError):
    def __init__(self, age):
        super().__init__(f"Invalid age: {age}. Age must be between 0 and 120.")


class InvalidPhoneError(MedicalError):
    def __init__(self, phone):
        super().__init__(f"Invalid phone: '{phone}'. Phone must be exactly 10 digits.")


class InvalidBloodGroupError(MedicalError):
    pass


# ----- Record errors -----
class PatientNotFoundError(MedicalError):
    def __init__(self, patient_id):
        super().__init__(f"Patient '{patient_id}' not found.")


class DoctorNotFoundError(MedicalError):
    def __init__(self, doctor_id):
        super().__init__(f"Doctor '{doctor_id}' not found.")


class DuplicatePatientError(MedicalError):
    pass


# ----- Appointment errors -----
class SlotNotAvailableError(MedicalError):
    pass


class DoctorNotAvailableError(MedicalError):
    pass


# ----- Pharmacy errors -----
class OutOfStockError(MedicalError):
    def __init__(self, medicine, available, asked):
        super().__init__(
            f"Not enough stock for {medicine}: available {available}, asked {asked}."
        )


class MedicineExpiredError(MedicalError):
    def __init__(self, medicine):
        super().__init__(f"{medicine} is expired and cannot be sold.")


# ----- Login / system errors -----
class InvalidLoginError(MedicalError):
    def __init__(self):
        super().__init__("Wrong username or password.")


class DatabaseError(MedicalError):
    pass


class FileOperationError(MedicalError):
    pass
