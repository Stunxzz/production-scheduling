from datetime import timedelta

from django.core.validators import RegexValidator
from django.db import models

PIN_VALIDATOR = RegexValidator(
    regex=r"^70\d{4}$",
    message="PIN must be exactly 6 digits and start with '70' (e.g. 701993).",
)

SHIFT_CHOICES = [
    ("1", "Shift 1"),
    ("2", "Shift 2"),
    ("3", "Shift 3"),
    ("S", "Sick Leave"),
    ("H", "Holiday"),
]


class Department(models.Model):
    """A production department (PCT1 … PCT8, extendable by admins)."""

    name = models.CharField(max_length=50, unique=True, help_text="e.g. PCT1")
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Department (PCT)"
        verbose_name_plural = "Departments (PCT)"

    def __str__(self):
        return self.name


class Route(models.Model):
    """A transport route (Route 1 … Route 8)."""

    name = models.CharField(max_length=50, unique=True, help_text="e.g. Route 1")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Stop(models.Model):
    """A stop that belongs to a route. Every employee is assigned a stop."""

    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name="stops")
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ["route__name", "name"]
        constraints = [
            models.UniqueConstraint(fields=["route", "name"], name="unique_stop_per_route"),
        ]
        indexes = [models.Index(fields=["route"])]

    def __str__(self):
        return f"{self.route.name} – {self.name}"


class Employee(models.Model):
    """A production employee identified by a unique 6-digit PIN starting with 70."""

    pin = models.CharField(
        "PIN",
        max_length=6,
        unique=True,
        validators=[PIN_VALIDATOR],
        db_index=True,
        help_text="6 digits, must start with 70. Example: 701993",
    )
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, related_name="employees"
    )
    route = models.ForeignKey(Route, on_delete=models.PROTECT, related_name="employees")
    stop = models.ForeignKey(Stop, on_delete=models.PROTECT, related_name="employees")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        indexes = [
            models.Index(fields=["department", "is_active"]),
            models.Index(fields=["last_name", "first_name"]),
        ]
        constraints = [
            # SQLite-safe DB-level guard; full format enforced by the validator.
            models.CheckConstraint(
                check=models.Q(pin__startswith="70"), name="employee_pin_starts_with_70"
            ),
        ]

    def __str__(self):
        return f"{self.pin} – {self.last_name}, {self.first_name}"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"


class ScheduleWeek(models.Model):
    """A production schedule for one ISO week."""

    year = models.PositiveIntegerField()
    week = models.PositiveSmallIntegerField(help_text="ISO week number (1–53)")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-year", "-week"]
        constraints = [
            models.UniqueConstraint(fields=["year", "week"], name="unique_year_week"),
        ]
        indexes = [models.Index(fields=["year", "week"])]

    def __str__(self):
        return f"Week {self.week}/{self.year}"

    # --- date helpers -----------------------------------------------------
    def monday(self):
        from datetime import date

        return date.fromisocalendar(self.year, self.week, 1)

    def week_dates(self):
        """Monday → Sunday of this ISO week."""
        monday = self.monday()
        return [monday + timedelta(days=i) for i in range(7)]

    def planning_dates(self):
        """Thursday-based rolling planning view:
        Friday/Saturday/Sunday of the previous week + Monday → Sunday of this week
        (10 days total)."""
        start = self.monday() - timedelta(days=3)  # previous Friday
        return [start + timedelta(days=i) for i in range(10)]


class ScheduleEntry(models.Model):
    """One cell of the schedule grid: employee × date → shift (+ machine)."""

    week = models.ForeignKey(
        ScheduleWeek, on_delete=models.CASCADE, related_name="entries"
    )
    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name="schedule_entries"
    )
    date = models.DateField(db_index=True)
    shift = models.CharField(max_length=1, choices=SHIFT_CHOICES)
    machine = models.CharField(
        max_length=50, blank=True, help_text="Free text, e.g. SWE-1, MCH-03"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "employee__last_name"]
        verbose_name_plural = "Schedule entries"
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "date"], name="unique_employee_date"
            ),
        ]
        indexes = [
            models.Index(fields=["week", "employee"]),
            models.Index(fields=["date", "shift"]),
        ]

    def __str__(self):
        return f"{self.employee.pin} {self.date} → {self.shift}"
