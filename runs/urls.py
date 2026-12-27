from django.urls import path

from . import views

urlpatterns = [
    path("status", views.status),
    path("admin", views.admin),
    path("lesson", views.lesson),
    path("pairs", views.pairs),
    path("bundle", views.bundle),
    path("start", views.start),
    path("list", views.listing),
    path("<uuid:run_id>", views.details),
    path("<uuid:run_id>/cancel", views.cancel),
    path("<uuid:run_id>/debug", views.debug),
    path("<uuid:run_id>/save", views.save),
    path("regressions", views.regressions),
    path("regressions/cases", views.regression_cases),
    path("regressions/<uuid:record_id>/archive", views.archived_case),
    path("templates", views.templates),
    path("templates/<uuid:template_id>", views.template_detail),
    path("templates/<uuid:template_id>/verify", views.verify),
    path("templates/<uuid:template_id>/delete", views.remove),
]
