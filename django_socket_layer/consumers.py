import logging
from typing import Any, Callable, Awaitable, ClassVar

from channels.generic.websocket import AsyncWebsocketConsumer
from pydantic import BaseModel, ValidationError

from .settings import socket_layer_settings
from .messages import (
    IncomingMessage,
    WebsocketMessage,
    ErrorWebsocketMessage,
    WRONG_MESSAGE_STRUCTURE_ERROR,
    VALIDATION_ERROR,
    SERVER_ERROR,
    UNPROCESSABLE_MESSAGE_TYPE_ERROR,
)

logger = logging.getLogger(__name__)


class BaseConsumer(AsyncWebsocketConsumer):
    """Base consumer that handles message parsing, validation, and routing to handlers.

    Subclasses must define:
        AVAILABLE_MESSAGE_TYPES: Mapping of message type enum members to Pydantic schema classes.
        MESSAGE_HANDLERS: Mapping of message type enum members to async handler functions.

    Attributes:
        AVAILABLE_MESSAGE_TYPES: Dict mapping message type enum values to their
            corresponding Pydantic payload schema classes.
        MESSAGE_HANDLERS: Dict mapping message type enum values to async handler
            functions. Handler signature:
            ``async def handler(payload: BaseModel, context: Any) -> list[WebsocketMessage]``
    """

    AVAILABLE_MESSAGE_TYPES: ClassVar[dict[Any, type[BaseModel]]]
    MESSAGE_HANDLERS: ClassVar[
        dict[Any, Callable[..., Awaitable[list[WebsocketMessage]]]]
    ]


    def get_context(self) -> Any:
        """Create the context object passed to message handlers.

        Override this method to return a custom context (dict, object, etc.)
        that will be passed as the second argument to every handler.

        Returns:
            The context object. Defaults to an empty dict.
        """
        return dict()

    async def send_message(self, message: WebsocketMessage) -> None:
        """Send a WebSocket message to the client as JSON.

        Args:
            message: The WebSocket message to send.
        """
        await self.send(text_data=message.model_dump_json())

    async def parse_text_data(self, text: str) -> tuple[Any, BaseModel] | None:
        """Parse and validate incoming WebSocket text data.

        Validates the message structure, resolves the message type enum,
        and validates the payload against the registered Pydantic schema.

        Args:
            text: Raw JSON text received from the WebSocket.

        Returns:
            A tuple of (message_type, validated_payload) on success,
            or None if parsing/validation failed (error response is sent automatically).
        """
        try:
            incoming = IncomingMessage.model_validate_json(text)
        except ValidationError:
            await self.wrong_message_structure()
            return None
        except Exception:
            logger.exception("Failed to parse incoming message")
            await self.server_error(detail="Unable to process incoming message")
            return None

        message_enum = socket_layer_settings.MESSAGE_TYPE_ENUM
        try:
            message_type = message_enum(incoming.type)
        except ValueError:
            await self.unprocessable_message_type()
            return None

        payload_schema = self.AVAILABLE_MESSAGE_TYPES.get(message_type)
        if not payload_schema:
            await self.unprocessable_message_type()
            return None

        try:
            payload = payload_schema.model_validate(incoming.payload)
        except ValidationError:
            await self.validation_error()
            return None

        return message_type, payload

    async def receive(
        self, text_data: str | None = None, bytes_data: bytes | None = None
    ) -> None:
        """Handle incoming WebSocket data.

        Parses text data and routes to the appropriate message handler.

        Args:
            text_data: Text data received from the WebSocket.
            bytes_data: Binary data received from the WebSocket (not used).
        """
        if text_data:
            result = await self.parse_text_data(text_data)
            if result:
                message_type, payload = result
                await self.process_message(message_type, payload)

    async def process_message(self, message_type: Any, payload: BaseModel) -> None:
        """Route a validated message to its registered handler and send responses.

        Args:
            message_type: The resolved message type enum member.
            payload: The validated Pydantic payload.
        """
        handler = self.MESSAGE_HANDLERS.get(message_type)
        if not handler:
            return
        context = self.get_context()
        for msg in await handler(payload, context):
            await self.send_message(msg)

    async def wrong_message_structure(self) -> None:
        """Send a 400 error response for malformed message structure."""
        await self.send_message(
            message=ErrorWebsocketMessage(
                type="error", payload=WRONG_MESSAGE_STRUCTURE_ERROR
            )
        )

    async def validation_error(self) -> None:
        """Send a 422 error response for payload validation failure."""
        await self.send_message(
            message=ErrorWebsocketMessage(type="error", payload=VALIDATION_ERROR)
        )

    async def server_error(self, detail: str) -> None:
        """Send a 500 error response for unexpected server errors.

        Args:
            detail: A description of what went wrong.
        """
        await self.send_message(
            message=ErrorWebsocketMessage(
                type="error",
                payload=SERVER_ERROR.model_copy(update={"detail": detail}),
            )
        )

    async def unprocessable_message_type(self) -> None:
        """Send a 403 error response for unrecognized message types."""
        await self.send_message(
            message=ErrorWebsocketMessage(
                type="error", payload=UNPROCESSABLE_MESSAGE_TYPE_ERROR
            )
        )
