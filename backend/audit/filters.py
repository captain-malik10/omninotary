import django_filters

from .models import AuditEvent


class AuditEventFilter(django_filters.FilterSet):
    action = django_filters.CharFilter(field_name="action", lookup_expr="icontains")
    actor = django_filters.CharFilter(method="filter_actor", help_text="User id or (partial) email")
    object_type = django_filters.CharFilter(field_name="object_type", lookup_expr="iexact")
    object_id = django_filters.CharFilter(field_name="object_id")
    date_from = django_filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="gte")
    date_to = django_filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="lte")

    class Meta:
        model = AuditEvent
        fields = ["action", "actor", "object_type", "object_id", "date_from", "date_to"]

    def filter_actor(self, qs, name, value):
        if value.isdigit():
            return qs.filter(actor_id=int(value))
        return qs.filter(actor_email__icontains=value)
