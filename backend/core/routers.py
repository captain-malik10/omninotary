from rest_framework.routers import SimpleRouter


class OptionalSlashRouter(SimpleRouter):
    """Routes match both `/api/clients` (PDF §6 style) and `/api/clients/` (DECISIONS D7)."""

    def __init__(self, *args, **kwargs):
        kwargs.pop("trailing_slash", None)
        super().__init__(*args, use_regex_path=True, **kwargs)
        self.trailing_slash = "/?"
