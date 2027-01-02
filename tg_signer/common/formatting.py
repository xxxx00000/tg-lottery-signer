"""Safe string template rendering shared across monitor and automation."""

from typing import Any, Mapping


class SafeFormatDict(dict):
    """Preserve `{unknown}` placeholders instead of raising KeyError."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def render_template(template: str, variables: Mapping[str, Any]) -> str:
    return template.format_map(SafeFormatDict(variables))
