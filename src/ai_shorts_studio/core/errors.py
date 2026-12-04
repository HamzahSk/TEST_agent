"""Errors that carry a useful stage name to the CLI and GitHub Actions."""

class StudioError(RuntimeError):
    """Base error for expected, user-facing pipeline failures."""


class DependencyError(StudioError):
    """A required executable or Python package is unavailable."""


class StageError(StudioError):
    """An individual pipeline stage failed."""

    def __init__(self, stage: str, message: str, cause: Exception | None = None):
        self.stage = stage
        self.cause = cause
        super().__init__(f"[{stage}] {message}")
