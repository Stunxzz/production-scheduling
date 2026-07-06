from django.urls import path

from . import views

app_name = "scheduling"

urlpatterns = [
    path("", views.DashboardView.as_view(), name="dashboard"),
    # Schedule
    path("schedule/", views.ScheduleView.as_view(), name="schedule"),
    path("schedule/update/", views.ScheduleUpdateView.as_view(), name="schedule_update"),
    path("schedule/export/", views.ScheduleExportView.as_view(), name="schedule_export"),
    # Display board (kiosk mode – wall monitor in production)
    path("schedule/display/<int:department_id>/", views.ScheduleDisplayView.as_view(), name="schedule_display"),
    path("api/schedule-version/<int:department_id>/", views.schedule_version_api, name="api_schedule_version"),
    # Employees
    path("employees/", views.EmployeeListView.as_view(), name="employee_list"),
    path("employees/add/", views.EmployeeCreateView.as_view(), name="employee_add"),
    path("employees/<int:pk>/edit/", views.EmployeeUpdateView.as_view(), name="employee_edit"),
    path("employees/import/", views.EmployeeImportView.as_view(), name="employee_import"),
    # Departments (admin only)
    path("departments/", views.DepartmentListView.as_view(), name="department_list"),
    path("departments/add/", views.DepartmentCreateView.as_view(), name="department_add"),
    path("departments/<int:pk>/edit/", views.DepartmentUpdateView.as_view(), name="department_edit"),
    # Routes & stops
    path("routes/", views.RouteListView.as_view(), name="route_list"),
    path("routes/add/", views.RouteCreateView.as_view(), name="route_add"),
    path("routes/<int:pk>/edit/", views.RouteUpdateView.as_view(), name="route_edit"),
    path("stops/add/", views.StopCreateView.as_view(), name="stop_add"),
    # API
    path("api/stops/", views.stops_for_route, name="api_stops"),
]
