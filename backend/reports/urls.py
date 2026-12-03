from django.urls import re_path

from .views import ExportView, OverviewView

urlpatterns = [
    re_path(r"^reports/overview/?$", OverviewView.as_view(), name="reports-overview"),
    re_path(r"^reports/export/?$", ExportView.as_view(), name="reports-export"),
]
