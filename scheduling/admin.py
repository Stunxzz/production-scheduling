from django.contrib import admin

from .models import Department, Employee, Route, ScheduleEntry, ScheduleWeek, Stop


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "description", "is_active", "employee_count")
    list_filter = ("is_active",)
    search_fields = ("name",)

    def employee_count(self, obj):
        return obj.employees.count()

    employee_count.short_description = "Employees"


class StopInline(admin.TabularInline):
    model = Stop
    extra = 1


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ("name", "stop_count")
    search_fields = ("name",)
    inlines = [StopInline]

    def stop_count(self, obj):
        return obj.stops.count()

    stop_count.short_description = "Stops"


@admin.register(Stop)
class StopAdmin(admin.ModelAdmin):
    list_display = ("name", "route")
    list_filter = ("route",)
    search_fields = ("name",)
    list_select_related = ("route",)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ("pin", "last_name", "first_name", "department", "route", "stop", "is_active")
    list_filter = ("department", "route", "is_active")
    search_fields = ("pin", "first_name", "last_name")
    list_editable = ("is_active",)
    list_select_related = ("department", "route", "stop", "stop__route")
    list_per_page = 50
    actions = ["activate_employees", "deactivate_employees"]

    @admin.action(description="Mark selected employees as active")
    def activate_employees(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f"{updated} employee(s) activated.")

    @admin.action(description="Mark selected employees as inactive")
    def deactivate_employees(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f"{updated} employee(s) deactivated.")


@admin.register(ScheduleWeek)
class ScheduleWeekAdmin(admin.ModelAdmin):
    list_display = ("__str__", "year", "week", "entry_count", "created_at")
    list_filter = ("year",)

    def entry_count(self, obj):
        return obj.entries.count()

    entry_count.short_description = "Entries"


@admin.register(ScheduleEntry)
class ScheduleEntryAdmin(admin.ModelAdmin):
    list_display = ("employee", "date", "shift", "machine", "week")
    list_filter = ("shift", "week", "employee__department")
    search_fields = ("employee__pin", "employee__first_name", "employee__last_name")
    date_hierarchy = "date"
    list_select_related = ("employee", "week")
    list_per_page = 100
