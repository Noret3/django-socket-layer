from abc import ABC, abstractmethod
from typing import Any

from django.http import QueryDict

from .utils import parse_query_params


class BaseWebsocketMiddleware(ABC):
    """Base ASGI middleware for WebSocket connections.

    Provides common utilities for WebSocket middleware (query parameter parsing, etc.).
    Subclasses must implement ``__call__`` with their own connection handling logic.

    Attributes:
        app: The next ASGI application in the middleware chain.
    """

    def __init__(self, app: Any) -> None:
        """Initialize the middleware.

        Args:
            app: The next ASGI application to call.
        """
        self.app = app

    @staticmethod
    def get_query_params(scope: dict[str, Any]) -> QueryDict:
        """Extract and parse query parameters from ASGI scope.

        Args:
            scope: The ASGI connection scope dictionary.

        Returns:
            A Django QueryDict with parsed query parameters.
        """
        query_string = scope.get("query_string", b"").decode()
        return parse_query_params(query_string)

    @abstractmethod
    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        """Handle an ASGI connection.

        Args:
            scope: The ASGI connection scope.
            receive: The ASGI receive callable.
            send: The ASGI send callable.
        """
        ...
