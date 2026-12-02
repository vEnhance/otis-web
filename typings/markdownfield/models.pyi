from typing import Any, Self

from django.db.models import TextField
from markdownfield.validators import Validator

class MarkdownField(TextField[str]):
    def __new__(
        cls,
        *args: Any,
        rendered_field: str | None = ...,
        validator: Validator = ...,
        use_editor: bool = ...,
        use_admin_editor: bool = ...,
        **kwargs: Any,
    ) -> Self: ...
    def __init__(
        self,
        *args: Any,
        rendered_field: str | None = ...,
        validator: Validator = ...,
        use_editor: bool = ...,
        use_admin_editor: bool = ...,
        **kwargs: Any,
    ) -> None: ...

class RenderedMarkdownField(TextField[str]):
    def __new__(cls, *args: Any, **kwargs: Any) -> Self: ...
    def __init__(self, *args: Any, **kwargs: Any) -> None: ...
