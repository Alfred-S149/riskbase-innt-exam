from ..core.errors import UserFacingError


class RunAlreadyActiveError(UserFacingError):
    def __init__(self) -> None:
        super().__init__("A run is already in progress for this screening")


class ScreeningNotFoundError(UserFacingError):
    def __init__(self) -> None:
        super().__init__("Screening not found, or it has no template")


class RunNotFoundError(UserFacingError):
    def __init__(self) -> None:
        super().__init__("Run not found")


class AINotConfiguredError(UserFacingError):
    def __init__(self) -> None:
        super().__init__("AI is not configured on the server (OPENAI_API_KEY / OPENAI_MODEL)")
