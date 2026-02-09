# Django Socket Layer

A structured WebSocket integration library for Django Channels. Define message types, map them to Pydantic schemas and handlers, inherit `BaseConsumer` — done.

## Installation

### Using pip

```bash
pip install django-socket-layer
```

### Using poetry

```bash
poetry add django-socket-layer
```

### Using uv

```bash
uv add django-socket-layer
```

## Quick Start

### 1. Define your message types

```python
# myapp/constants.py
from enum import StrEnum

class MessageType(StrEnum):
    CHAT = "chat"
    NEW_CHAT = "new_chat"
```

### 2. Define payload schemas

```python
# myapp/schemas.py
from pydantic import BaseModel

class ChatPayload(BaseModel):
    message: str
    chat_id: int

class NewChatPayload(BaseModel):
    title: str
```

### 3. Write handlers

Handlers are standalone async functions. They receive a validated payload and a context object, and return a list of messages to send back.

```python
# myapp/handlers.py
from django_socket_layer import SuccessWebsocketMessage, EventWebsocketMessage

from .constants import MessageType
from .schemas import ChatPayload, NewChatPayload


async def handle_chat(payload: ChatPayload, context: dict) -> list:
    # Your business logic here
    result = await process_chat_message(payload.message, context["user"])
    return [SuccessWebsocketMessage(type=MessageType.CHAT, payload=result)]


async def handle_new_chat(payload: NewChatPayload, context: dict) -> list:
    chat = await create_chat(payload.title, context["user"])
    return [
        SuccessWebsocketMessage(type=MessageType.NEW_CHAT, payload={"chat_id": chat.id}),
        EventWebsocketMessage(type=MessageType.CHAT, payload={"message": "Welcome!", "chat_id": chat.id}),
    ]
```

Return an empty list `[]` when no response is needed.

### 4. Create your consumer

```python
# myapp/consumers.py
from django_socket_layer import BaseConsumer

from .constants import MessageType
from .schemas import ChatPayload, NewChatPayload
from .handlers import handle_chat, handle_new_chat


class ChatConsumer(BaseConsumer):
    AVAILABLE_MESSAGE_TYPES = {
        MessageType.CHAT: ChatPayload,
        MessageType.NEW_CHAT: NewChatPayload,
    }
    MESSAGE_HANDLERS = {
        MessageType.CHAT: handle_chat,
        MessageType.NEW_CHAT: handle_new_chat,
    }

    def get_context(self):
        return {"user": self.scope["user"]}
```

### 5. Configure settings

```python
# settings.py
DJANGO_SOCKET_LAYER = {
    "MESSAGE_TYPE_ENUM": "myapp.constants.MessageType",
}
```

### 6. Add routing

```python
# myapp/routing.py
from django.urls import path
from .consumers import ChatConsumer

websocket_urlpatterns = [
    path("ws/chat/", ChatConsumer.as_asgi()),
]
```

## Message Format

### Incoming (client -> server)

```json
{
    "type": "chat",
    "payload": {
        "message": "Hello!",
        "chat_id": 1
    }
}
```

The `type` field is validated against your `MESSAGE_TYPE_ENUM`. The `payload` is validated against the Pydantic schema mapped in `AVAILABLE_MESSAGE_TYPES`.

### Outgoing (server -> client)

```json
{
    "status": "success",
    "type": "chat",
    "payload": { ... }
}
```

Three status types are available:

| Class | Status | Use case |
|-------|--------|----------|
| `SuccessWebsocketMessage` | `"success"` | Successful responses |
| `ErrorWebsocketMessage` | `"error"` | Error responses |
| `EventWebsocketMessage` | `"event"` | Server-initiated events |

### Built-in error responses

`BaseConsumer` automatically sends error messages for:

| Error | Code | When |
|-------|------|------|
| Wrong message structure | 400 | JSON doesn't have `type` and `payload` fields |
| Validation error | 422 | Payload doesn't match Pydantic schema |
| Unprocessable message type | 403 | Message type not in `AVAILABLE_MESSAGE_TYPES` |
| Server error | 500 | Unhandled exception during parsing |

## BaseConsumer

### Class Attributes

| Attribute | Required | Description |
|-----------|----------|-------------|
| `AVAILABLE_MESSAGE_TYPES` | Yes | `dict[Enum, type[BaseModel]]` — maps message types to payload schemas |
| `MESSAGE_HANDLERS` | Yes | `dict[Enum, Callable]` — maps message types to handler functions |

### Methods to Override

**`connect()`** — Called when a WebSocket connection is opened. Default implementation just accepts the connection. Override for authentication, group joins, or any setup logic.

```python
async def connect(self):
    await self.accept()
```

**`disconnect(code)`** — Standard Django Channels disconnect. Override for cleanup (leave groups, etc.).

**`get_context()`** — Returns the context object passed to all handlers. Default returns `{}`.

```python
def get_context(self):
    return {"user": self.scope["user"], "session": self.scope["session"]}
```

### Helper Methods

**`send_message(message)`** — Sends a `WebsocketMessage` to the client as JSON.

## Authentication

The library does not implement authentication. Every project has different auth requirements (JWT, session, OAuth, API keys). Instead, override `connect()` on your consumer.

### Pattern 1: No auth (public WebSocket)

```python
class PublicConsumer(BaseConsumer):
    # connect() defaults to accept — nothing to do
    ...
```

### Pattern 2: Django session auth

Use Django Channels' built-in `AuthMiddlewareStack` in your ASGI config:

```python
# asgi.py
from channels.auth import AuthMiddlewareStack
from channels.routing import ProtocolTypeRouter, URLRouter

application = ProtocolTypeRouter({
    "websocket": AuthMiddlewareStack(
        URLRouter(websocket_urlpatterns)
    ),
})
```

Then check `self.scope["user"]` in your consumer:

```python
class ChatConsumer(BaseConsumer):
    async def connect(self):
        user = self.scope["user"]
        if user.is_anonymous:
            await self.close()
            return
        self.user = user
        await self.accept()

    def get_context(self):
        return {"user": self.user}
```

### Pattern 3: Token auth via query parameters

Write a custom middleware using `BaseWebsocketMiddleware`:

```python
# myapp/middleware.py
from django_socket_layer import BaseWebsocketMiddleware

class TokenAuthMiddleware(BaseWebsocketMiddleware):
    async def __call__(self, scope, receive, send):
        if scope["type"] != "websocket":
            return await self.app(scope, receive, send)

        params = self.parse_query_params(scope)
        token = params.get("token", [None])[0]
        scope["user"] = await self.get_user_from_token(token)
        await self.app(scope, receive, send)

    @staticmethod
    async def get_user_from_token(token):
        if not token:
            return None
        # Your token verification logic
        ...
```

```python
# asgi.py
application = ProtocolTypeRouter({
    "websocket": TokenAuthMiddleware(
        URLRouter(websocket_urlpatterns)
    ),
})
```

Then in your consumer, check `self.scope["user"]` in `connect()`.

### Pattern 4: Auth guard decorator

For reusable auth checks across multiple consumers, write a decorator in your project:

```python
# myapp/decorators.py
from functools import wraps
from channels.exceptions import StopConsumer

def require_auth(func):
    """
    Decorator for connect(). Rejects unauthenticated connections.

    Important:
        - You must call accept() before sending any messages.
        - After close(), raise StopConsumer to fully terminate the connection.
    """
    @wraps(func)
    async def wrapper(self, *args, **kwargs):
        user = self.scope.get("user")
        if not user or user.is_anonymous:
            await self.accept()
            await self.send_message(ErrorWebsocketMessage(
                type="error",
                payload=ErrorModel(code=4001, title="Unauthorized", detail="Authentication required"),
            ))
            await self.close(code=4001)
            raise StopConsumer()
        return await func(self, *args, **kwargs)
    return wrapper
```

Usage:

```python
from myapp.decorators import require_auth

class ChatConsumer(BaseConsumer):
    @require_auth
    async def connect(self):
        self.user = self.scope["user"]
        await self.channel_layer.group_add(f"user_{self.user.id}", self.channel_name)
        await self.accept()
```

## Group Broadcasting

Django Channels supports sending messages to groups of consumers. This is useful for pushing real-time events from outside the WebSocket connection (background tasks, signals, other views).

### Sending to a group

Use `send_to_group` to broadcast a message:

```python
from django_socket_layer import send_to_group, EventWebsocketMessage

await send_to_group(
    group_name="chat_42",
    payload=EventWebsocketMessage(type="new_message", payload=data),
    method_name="chat.new_message",
)
```

### Receiving group messages

The `method_name` parameter determines which method Django Channels calls on the consumer. Dots are converted to underscores (`"chat.new_message"` calls `self.chat_new_message()`).

Define the method on your consumer:

```python
class ChatConsumer(BaseConsumer):
    async def connect(self):
        self.room = f"chat_{self.scope['user'].id}"
        await self.channel_layer.group_add(self.room, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        await self.channel_layer.group_discard(self.room, self.channel_name)

    async def chat_new_message(self, event):
        """Receives group broadcast and forwards to the WebSocket client."""
        await self.send(text_data=event["message"])
```

## BaseWebsocketMiddleware

A minimal abstract base class for writing ASGI WebSocket middleware.

```python
from django_socket_layer import BaseWebsocketMiddleware

class MyMiddleware(BaseWebsocketMiddleware):
    async def __call__(self, scope, receive, send):
        if scope["type"] != "websocket":
            return await self.app(scope, receive, send)

        # Your logic: modify scope, check auth, etc.
        params = self.parse_query_params(scope)  # {"token": ["abc123"]}
        scope["custom_data"] = params.get("key", [None])[0]

        await self.app(scope, receive, send)
```

**Provided by the base class:**

| Member | Description |
|--------|-------------|
| `self.app` | The next ASGI application in the chain |
| `parse_query_params(scope)` | Parses query string into `dict[str, list[str]]` |

## Settings

Configure in your Django `settings.py`:

```python
DJANGO_SOCKET_LAYER = {
    "MESSAGE_TYPE_ENUM": "myapp.constants.MessageType",  # Required
}
```

| Setting | Required | Description |
|---------|----------|-------------|
| `MESSAGE_TYPE_ENUM` | Yes | Import path to your `StrEnum` class that defines all message types |
