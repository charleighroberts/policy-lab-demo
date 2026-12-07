from django.urls import path

from simulation import views

urlpatterns = [
    path("scenarios", views.scenarios, name="scenarios"),
    path("runs/start", views.start, name="start_run"),
    path("main", views.main_page, name="main"),
    path("main/move", views.submit_move, name="submit_move"),
    path("main/submitted", views.submitted, name="submitted"),
    path("main/next", views.next_round, name="next_round"),
    path("main/restart", views.restart, name="restart"),
    path("results", views.results, name="results"),
    path("results/report.pdf", views.report_pdf, name="report_pdf"),
    path("api/runs/current", views.api_current_run, name="api_current_run"),
    path("cluster", views.cluster, name="cluster"),
]
