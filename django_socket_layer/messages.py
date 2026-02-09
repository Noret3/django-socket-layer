from typing import Any, Generic, TypeVar
from enum import StrEnum
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class IncomingMessage(BaseModel):
    """Represents the raw incoming WebSocket message structure.

    Attributes:
        type: The message type identifier string.
        payload: The raw message payload as a dictionary.
    """

    type: str
    payload: dict[str, Any]


class WebsocketMessageStatuses(StrEnum):
    """Available statuses for outgoing WebSocket messages.

    Attributes:
        SUCCESS: Indicates a successful response.
        ERROR: Indicates an error response.
        EVENT: Indicates a server-initiated event.
    """

    SUCCESS = "success"
    ERROR = "error"
    EVENT = "event"


class WebsocketMessage(BaseModel, Generic[T]):
    """Base structure for all outgoing WebSocket messages.

    Attributes:
        status: The message status (success, error, or event).
        type: The message type identifier string.
        payload: The typed message payload.
    """

    status: WebsocketMessageStatuses
    type: str
    payload: T


class SuccessWebsocketMessage(WebsocketMessage[T], Generic[T]):
    """WebSocket message with status defaulting to SUCCESS.

    Attributes:
        status: Defaults to ``WebsocketMessageStatuses.SUCCESS``.
    """

    status: WebsocketMessageStatuses = WebsocketMessageStatuses.SUCCESS


class ErrorWebsocketMessage(WebsocketMessage[T], Generic[T]):
    """WebSocket message with status defaulting to ERROR.

    Attributes:
        status: Defaults to ``WebsocketMessageStatuses.ERROR``.
    """

    status: WebsocketMessageStatuses = WebsocketMessageStatuses.ERROR


class EventWebsocketMessage(WebsocketMessage[T], Generic[T]):
    """WebSocket message with status defaulting to EVENT.

    Attributes:
        status: Defaults to ``WebsocketMessageStatuses.EVENT``.
    """

    status: WebsocketMessageStatuses = WebsocketMessageStatuses.EVENT


class ErrorModel(BaseModel):
    """Payload schema for error responses.

    Attributes:
        code: HTTP-like error code (e.g. 400, 422, 500).
        title: Short error title.
        detail: Detailed error description.
    """

    code: int
    title: str
    detail: str


WRONG_MESSAGE_STRUCTURE_ERROR = ErrorModel(
    code=400,
    title="Wrong message structure",
    detail="Message should be like {'type': '...', 'payload': {}}",
)

VALIDATION_ERROR = ErrorModel(
    code=422,
    title="Validation error",
    detail="Payload should have correct structure",
)

SERVER_ERROR = ErrorModel(
    code=500,
    title="Internal server error",
    detail="An unexpected error occurred",
)

UNPROCESSABLE_MESSAGE_TYPE_ERROR = ErrorModel(
    code=403,
    title="Unprocessable",
    detail="Incoming message type is not available",
)
