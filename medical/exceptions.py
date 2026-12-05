"""
Custom exceptions. All are children of MedicalError, so the UI can catch
every expected problem with one `except MedicalError as e:` and show e.message.
"""


class MedicalError(Exception):
    def __init__(self, message="Something went wrong"):
        self.message = message
        super().__init__(message)


class ValidationError(MedicalError):
    """Wrong user input (name, phone, age, email ...)."""


class NotFoundError(MedicalError):
    """A record does not exist."""


class DuplicateError(MedicalError):
    """The record already exists."""


class AuthError(MedicalError):
    """Wrong login, blocked account, expired session."""


class PermissionDeniedError(MedicalError):
    pass


class SlotNotAvailableError(MedicalError):
    pass


class DoctorNotAvailableError(MedicalError):
    pass


class OutOfStockError(MedicalError):
    def __init__(self, medicine, available, asked):
        super().__init__(f"Not enough stock for {medicine}: available {available}, "
                         f"needed {asked}.")


class MedicineExpiredError(MedicalError):
    pass


class DatabaseError(MedicalError):
    pass


class FileOperationError(MedicalError):
    pass
