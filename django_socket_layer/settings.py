from typing import Any

from django.conf import settings
from django.test.signals import setting_changed
from django.utils.module_loading import import_string

DEFAULTS: dict[str, Any] = {
    "MESSAGE_TYPE_ENUM": None,
}

IMPORT_STRINGS: list[str] = [
    "MESSAGE_TYPE_ENUM",
]

USER_SETTINGS_NAME: str = "DJANGO_SOCKET_LAYER"


class SocketLayerSettings:
    """Lazy settings loader for django-socket-layer configuration.

    Reads from ``settings.DJANGO_SOCKET_LAYER`` dict, supports import strings
    for dotted paths, and caches resolved values. Automatically reloads
    when Django settings change (useful in tests).

    Attributes:
        defaults: Default setting values.
        import_strings: Setting names that should be resolved via ``import_string``.
    """

    def __init__(
        self,
        user_settings: dict[str, Any] | None = None,
        defaults: dict[str, Any] | None = None,
        import_strings: list[str] | None = None,
    ) -> None:
        """Initialize settings.

        Args:
            user_settings: Override settings dict (None to read from Django settings).
            defaults: Default values for all settings.
            import_strings: List of setting names that are dotted import paths.
        """
        self._user_settings = user_settings
        self.defaults = defaults or DEFAULTS
        self.import_strings = import_strings or IMPORT_STRINGS
        self._cached_attrs: dict[str, Any] = {}

    @property
    def user_settings(self) -> dict[str, Any]:
        """Lazily load user settings from Django configuration.

        Returns:
            The user-defined settings dictionary.
        """
        if not self._user_settings:
            self._user_settings = getattr(settings, USER_SETTINGS_NAME, {})
        return self._user_settings

    def __getattr__(self, attr: str) -> Any:
        """Resolve a setting value by name with import string support.

        Args:
            attr: The setting name to resolve.

        Returns:
            The resolved setting value.

        Raises:
            AttributeError: If the setting name is not recognized.
            ImproperlyConfigured: If MESSAGE_TYPE_ENUM is not set.
        """
        if attr not in self.defaults:
            raise AttributeError(f"Invalid setting: '{attr}'")

        try:
            val = self.user_settings[attr]
        except KeyError:
            val = self.defaults[attr]

        if attr == "MESSAGE_TYPE_ENUM" and val is None:
            from django.core.exceptions import ImproperlyConfigured

            raise ImproperlyConfigured(
                f"The setting '{USER_SETTINGS_NAME}[\"MESSAGE_TYPE_ENUM\"]' is required."
            )

        if attr in self.import_strings:
            if isinstance(val, str):
                val = self.perform_import(val, attr)

        self._cached_attrs[attr] = val
        return val

    def perform_import(self, val: str, setting_name: str) -> Any:
        """Import a dotted path string.

        Args:
            val: The dotted import path (e.g. ``"myapp.constants.MessageType"``).
            setting_name: The setting name (for error messages).

        Returns:
            The imported object.

        Raises:
            ImportError: If the import path cannot be resolved.
        """
        try:
            return import_string(val)
        except ImportError as e:
            msg = f"Could not import '{val}' for setting '{setting_name}'. {e.__class__.__name__}: {e}."
            raise ImportError(msg)

    def reload(self) -> None:
        """Clear cached settings, forcing re-read on next access."""
        self._user_settings = None
        self._cached_attrs = {}


socket_layer_settings = SocketLayerSettings(None, DEFAULTS, IMPORT_STRINGS)


def reload_api_settings(*args: Any, **kwargs: Any) -> None:
    """Signal handler to reload settings when Django settings change.

    Args:
        *args: Signal positional arguments.
        **kwargs: Signal keyword arguments. Must contain ``setting`` key.
    """
    setting = kwargs["setting"]
    if setting == USER_SETTINGS_NAME:
        socket_layer_settings.reload()


setting_changed.connect(reload_api_settings)
