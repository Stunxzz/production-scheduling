import csv
import json
from datetime import date

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, FormView, ListView, TemplateView, UpdateView

from . import services
from .forms import (
    DepartmentForm,
    EmployeeForm,
    EmployeeImportForm,
    RouteForm,
    StopForm,
)
from .models import Department, Employee, Route, ScheduleEntry, Stop, SHIFT_CHOICES


class StaffRequiredMixin(UserPassesTestMixin):
    """Only Admin (Master) users may manage departments."""

    def test_func(self):
        return self.request.user.is_staff


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = "scheduling/dashboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(services.dashboard_stats())
        return ctx


# ---------------------------------------------------------------------------
# Schedule grid
# ---------------------------------------------------------------------------
class ScheduleView(LoginRequiredMixin, TemplateView):
    template_name = "scheduling/schedule.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        cur_year, cur_week = services.current_iso_week()
        try:
            year = int(self.request.GET.get("year", cur_year))
            week = int(self.request.GET.get("week", cur_week))
            services.iso_week_monday(year, week)  # validates
        except ValueError:
            year, week = cur_year, cur_week
            messages.warning(self.request, "Invalid week – showing current week instead.")

        departments = Department.objects.filter(is_active=True).order_by("name")
        department = None
        dep_id = self.request.GET.get("department")
        if dep_id:
            department = departments.filter(pk=dep_id).first()
        if department is None:
            department = departments.first()

        week_obj = services.get_or_create_week(year, week)
        (prev_y, prev_w), (next_y, next_w) = services.week_navigation(year, week)

        dates, rows = ([], [])
        if department:
            dates, rows = services.build_schedule_grid(week_obj, department)

        ctx.update(
            {
                "week_obj": week_obj,
                "year": year,
                "week": week,
                "prev_year": prev_y,
                "prev_week": prev_w,
                "next_year": next_y,
                "next_week": next_w,
                "departments": departments,
                "department": department,
                "dates": dates,
                "rows": rows,
                "shift_choices": SHIFT_CHOICES,
                "week_dates": week_obj.week_dates(),
            }
        )
        return ctx


class ScheduleUpdateView(LoginRequiredMixin, View):
    """Receives JSON {year, week, entries: [...]} from the editable grid."""

    def post(self, request, *args, **kwargs):
        try:
            payload = json.loads(request.body.decode("utf-8"))
            year = int(payload["year"])
            week = int(payload["week"])
            updates = payload["entries"]
            assert isinstance(updates, list)
        except (ValueError, KeyError, AssertionError, json.JSONDecodeError):
            return JsonResponse({"ok": False, "error": "Malformed payload."}, status=400)

        week_obj = services.get_or_create_week(year, week)
        saved, deleted, errors = services.bulk_save_entries(week_obj, updates)
        return JsonResponse(
            {"ok": not errors, "saved": saved, "deleted": deleted, "errors": errors}
        )


class ScheduleExportView(LoginRequiredMixin, View):
    """CSV export of the schedule for a week + department."""

    def get(self, request, *args, **kwargs):
        cur_year, cur_week = services.current_iso_week()
        try:
            year = int(request.GET.get("year", cur_year))
            week = int(request.GET.get("week", cur_week))
            services.iso_week_monday(year, week)
        except ValueError:
            year, week = cur_year, cur_week

        department = None
        if request.GET.get("department"):
            department = Department.objects.filter(pk=request.GET["department"]).first()
        if department is None:
            department = Department.objects.order_by("name").first()

        week_obj = services.get_or_create_week(year, week)
        dates, rows = services.build_schedule_grid(week_obj, department)

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = (
            f'attachment; filename="schedule_{department.name}_W{week}_{year}.csv"'
        )
        writer = csv.writer(response)
        header = ["PIN", "Last name", "First name", "Route", "Stop"]
        header += [d.strftime("%a %d.%m.%Y") for d in dates]
        writer.writerow(header)
        for row in rows:
            emp = row["employee"]
            line = [emp.pin, emp.last_name, emp.first_name, emp.route.name, emp.stop.name]
            for cell in row["cells"]:
                value = cell["shift"]
                if cell["machine"]:
                    value = f"{value} / {cell['machine']}" if value else cell["machine"]
                line.append(value)
            writer.writerow(line)
        return response


# ---------------------------------------------------------------------------
# Employees
# ---------------------------------------------------------------------------
class EmployeeListView(LoginRequiredMixin, ListView):
    model = Employee
    template_name = "scheduling/employee_list.html"
    context_object_name = "employees"
    paginate_by = 50

    def get_queryset(self):
        qs = Employee.objects.select_related("department", "route", "stop", "stop__route")
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(pin__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
            )
        if self.request.GET.get("department"):
            qs = qs.filter(department_id=self.request.GET["department"])
        if self.request.GET.get("route"):
            qs = qs.filter(route_id=self.request.GET["route"])
        if self.request.GET.get("status") == "active":
            qs = qs.filter(is_active=True)
        elif self.request.GET.get("status") == "inactive":
            qs = qs.filter(is_active=False)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["departments"] = Department.objects.order_by("name")
        ctx["routes"] = Route.objects.order_by("name")
        ctx["query_string"] = self._querystring_without_page()
        return ctx

    def _querystring_without_page(self):
        params = self.request.GET.copy()
        params.pop("page", None)
        return params.urlencode()


class EmployeeCreateView(LoginRequiredMixin, CreateView):
    model = Employee
    form_class = EmployeeForm
    template_name = "scheduling/employee_form.html"
    success_url = reverse_lazy("scheduling:employee_list")

    def form_valid(self, form):
        messages.success(self.request, f"Employee {form.instance.pin} created.")
        return super().form_valid(form)


class EmployeeUpdateView(LoginRequiredMixin, UpdateView):
    model = Employee
    form_class = EmployeeForm
    template_name = "scheduling/employee_form.html"
    success_url = reverse_lazy("scheduling:employee_list")

    def form_valid(self, form):
        messages.success(self.request, f"Employee {form.instance.pin} updated.")
        return super().form_valid(form)


class EmployeeImportView(LoginRequiredMixin, FormView):
    form_class = EmployeeImportForm
    template_name = "scheduling/employee_import.html"
    success_url = reverse_lazy("scheduling:employee_list")

    def form_valid(self, form):
        created, updated, errors = form.import_rows()
        messages.success(
            self.request, f"Import finished: {created} created, {updated} updated."
        )
        for err in errors[:10]:
            messages.warning(self.request, err)
        if len(errors) > 10:
            messages.warning(self.request, f"... and {len(errors) - 10} more errors.")
        return super().form_valid(form)


# ---------------------------------------------------------------------------
# Departments (Admin / Master only)
# ---------------------------------------------------------------------------
class DepartmentListView(LoginRequiredMixin, ListView):
    model = Department
    template_name = "scheduling/department_list.html"
    context_object_name = "departments"

    def get_queryset(self):
        from django.db.models import Count

        return Department.objects.annotate(employee_count=Count("employees")).order_by("name")


class DepartmentCreateView(LoginRequiredMixin, StaffRequiredMixin, CreateView):
    model = Department
    form_class = DepartmentForm
    template_name = "scheduling/department_form.html"
    success_url = reverse_lazy("scheduling:department_list")

    def form_valid(self, form):
        messages.success(self.request, f"Department {form.instance.name} created.")
        return super().form_valid(form)


class DepartmentUpdateView(LoginRequiredMixin, StaffRequiredMixin, UpdateView):
    model = Department
    form_class = DepartmentForm
    template_name = "scheduling/department_form.html"
    success_url = reverse_lazy("scheduling:department_list")

    def form_valid(self, form):
        messages.success(self.request, f"Department {form.instance.name} updated.")
        return super().form_valid(form)


# ---------------------------------------------------------------------------
# Routes & stops
# ---------------------------------------------------------------------------
class RouteListView(LoginRequiredMixin, ListView):
    model = Route
    template_name = "scheduling/route_list.html"
    context_object_name = "routes"

    def get_queryset(self):
        return Route.objects.prefetch_related("stops").order_by("name")


class RouteCreateView(LoginRequiredMixin, CreateView):
    model = Route
    form_class = RouteForm
    template_name = "scheduling/route_form.html"
    success_url = reverse_lazy("scheduling:route_list")


class RouteUpdateView(LoginRequiredMixin, UpdateView):
    model = Route
    form_class = RouteForm
    template_name = "scheduling/route_form.html"
    success_url = reverse_lazy("scheduling:route_list")


class StopCreateView(LoginRequiredMixin, CreateView):
    model = Stop
    form_class = StopForm
    template_name = "scheduling/stop_form.html"
    success_url = reverse_lazy("scheduling:route_list")

    def get_initial(self):
        initial = super().get_initial()
        if self.request.GET.get("route"):
            initial["route"] = self.request.GET["route"]
        return initial


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@login_required
def stops_for_route(request):
    """Return stops for a given route id (used by the employee form)."""
    route_id = request.GET.get("route")
    stops = Stop.objects.none()
    if route_id:
        stops = Stop.objects.filter(route_id=route_id).order_by("name")
    return JsonResponse({"stops": [{"id": s.id, "name": s.name} for s in stops]})


# ---------------------------------------------------------------------------
# Display board (kiosk mode for the production floor)
# ---------------------------------------------------------------------------
class ScheduleDisplayView(TemplateView):
    """Read-only fullscreen board: /schedule/display/<department_id>/

    Intentionally NOT login-protected: it runs unattended on a wall-mounted
    monitor in the production hall (read-only, no actions possible).
    Always shows the CURRENT ISO week and reloads itself when data changes.
    """

    template_name = "scheduling/schedule_display.html"

    def get_context_data(self, **kwargs):
        from django.shortcuts import get_object_or_404

        ctx = super().get_context_data(**kwargs)
        department = get_object_or_404(
            Department, pk=self.kwargs["department_id"], is_active=True
        )
        year, week = services.current_iso_week()
        week_obj = services.get_or_create_week(year, week)
        dates, rows = services.build_schedule_grid(week_obj, department)
        ctx.update(
            {
                "department": department,
                "year": year,
                "week": week,
                "dates": dates,
                "rows": rows,
                "week_dates": week_obj.week_dates(),
                "today": date.today(),
                "version": services.schedule_version(department, year, week),
            }
        )
        return ctx


def schedule_version_api(request, department_id):
    """Tiny polling endpoint for the display board (returns ~80 bytes)."""
    from django.shortcuts import get_object_or_404

    department = get_object_or_404(Department, pk=department_id, is_active=True)
    year, week = services.current_iso_week()
    return JsonResponse(
        {"version": services.schedule_version(department, year, week)}
    )
