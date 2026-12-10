"""Distinguish a malformed submitted answer from an invalid question snapshot."""


class InvalidAnswerError(ValueError):
    """The supplied answer does not match the question's input format."""


class InvalidSnapshotError(ValueError):
    """Server-side question data is missing or inconsistent."""

    def __init__(self, field: str) -> None:
        self.field = field
        super().__init__(field)
