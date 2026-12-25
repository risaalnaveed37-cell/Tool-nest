class ApiError(Exception):
    """An error with a message that is safe to show to the visitor."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status
