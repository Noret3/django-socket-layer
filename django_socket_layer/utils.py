from channels.layers import get_channel_layer
from django.http import QueryDict

from .messages import WebsocketMessage


def parse_query_params(query_string: str) -> QueryDict:
    """Parse a raw query string into a Django QueryDict.

    Args:
        query_string: The raw URL query string (e.g. ``"token=abc&page=1"``).

    Returns:
        A Django QueryDict with parsed parameters.
    """
    return QueryDict(query_string)


async def send_to_group(
    group_name: str,
    payload: WebsocketMessage,
    method_name: str,
) -> None:
    """Send a message to a Django Channels group.

    The ``method_name`` determines which method is called on consumers
    in the group. Django Channels converts dots to underscores
    (e.g. ``"chat.message"`` calls ``chat_message()``).

    Args:
        group_name: The name of the channel group to send to.
        payload: The WebSocket message to broadcast.
        method_name: The consumer method name (or dot-separated type)
            to invoke on receiving consumers.
    """
    channel_layer = get_channel_layer()
    await channel_layer.group_send(
        group_name,
        {
            "type": method_name,
            "message": payload.model_dump_json(),
        },
    )
