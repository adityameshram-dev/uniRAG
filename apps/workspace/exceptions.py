class UploadValidationError(Exception):
    """Raised when an upload request fails validation."""

    def __init__(self, message: str, status: int = 400) -> None:
        self.message = message
        self.status = status
        super().__init__(message)


class UploadSaveError(Exception):
    """Raised when a validated file cannot be written to disk."""

    def __init__(self, message: str = "Could not save file.") -> None:
        self.message = message
        super().__init__(message)
