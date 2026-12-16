from typing import Optional


class TrackingError(Exception):
    """Base exception for tracking-related errors."""


class InvalidTrackingNumberError(TrackingError):
    def __init__(self, tracking_number: str):
        self.tracking_number = tracking_number
        super().__init__(
            "Invalid tracking number. Use 4-40 characters containing only "
            "letters, digits and hyphens."
        )


class CourierNotFoundError(TrackingError):
    def __init__(self, courier_name: str):
        self.courier_name = courier_name
        super().__init__(f"Unknown courier: {courier_name}")


class NetworkError(TrackingError):
    """Retryable transport or server failure."""

    retryable = True

    def __init__(
        self,
        message: str,
        original_error: Optional[Exception] = None,
        courier: Optional[str] = None,
    ):
        self.original_error = original_error
        self.courier = courier
        super().__init__(f"Network error: {message}")


class CourierResponseError(NetworkError):
    """Unexpected or invalid courier response; not worth retrying."""

    retryable = False

    def __init__(
        self,
        message: str,
        original_error: Optional[Exception] = None,
        courier: Optional[str] = None,
    ):
        self.original_error = original_error
        self.courier = courier
        TrackingError.__init__(self, message)
