"""Service layer: all scheduling business logic lives here (no fat views)."""
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Count

from .models import Department, Employee, ScheduleEntry, ScheduleWeek, SHIFT_CHOICES

VALID_SHIFTS = {key for key, _ in SHIFT_CHOICES}


# --------------------------------------------------------------------------
# Week / date helpers
# --------------------------------------------------------------------------
def current_iso_week(today=None):
    today = today or date.today()
    iso = today.isocalendar()
    return iso[0], iso[1]


def iso_week_monday(year, week):
    return date.fromisocalendar(year, week, 1)


def get_week_dates(year, week):
    """Monday → Sunday for an ISO week."""
    monday = iso_week_monday(year, week)
    return [monday + timedelta(days=i) for i in range(7)]


def get_planning_dates(year, week):
    """Thursday-based rolling view: previous Fri/Sat/Sun + Mon→Sun (10 days)."""
    start = iso_week_monday(year, week) - timedelta(days=3)
    return [start + timedelta(days=i) for i in range(10)]


def get_or_create_week(year, week):
    obj, _ = ScheduleWeek.objects.get_or_create(year=year, week=week)
    return obj


def week_navigation(year, week):
    """Return (prev_year, prev_week), (next_year, next_week) handling rollover."""
    monday = iso_week_monday(year, week)
    prev_iso = (monday - timedelta(days=7)).isocalendar()
    next_iso = (monday + timedelta(days=7)).isocalendar()
    return (prev_iso[0], prev_iso[1]), (next_iso[0], next_iso[1])


# --------------------------------------------------------------------------
# Schedule grid
# --------------------------------------------------------------------------
def build_schedule_grid(week_obj, department):
    """Build the grid: rows = employees of the department, columns = dates.

    Uses two queries total (employees + entries) to avoid N+1.
    """
    dates = week_obj.planning_dates()
    employees = (
        Employee.objects.filter(department=department, is_active=True)
        .select_related("route", "stop", "stop__route")
        .order_by("last_name", "first_name")
    )
    entries = ScheduleEntry.objects.filter(
        employee__department=department, date__in=dates
    ).only("employee_id", "date", "shift", "machine")
    entry_map = {(e.employee_id, e.date): e for e in entries}

    rows = []
    for emp in employees:
        cells = []
        for d in dates:
            entry = entry_map.get((emp.id, d))
            cells.append(
                {
                    "date": d,
                    "shift": entry.shift if entry else "",
                    "machine": entry.machine if entry else "",
                }
            )
        rows.append({"employee": emp, "cells": cells})
    return dates, rows


@transaction.atomic
def bulk_save_entries(week_obj, updates):
    """Apply a list of cell updates.

    Each update: {"employee": id, "date": "YYYY-MM-DD", "shift": "1|2|3|S|H|''",
                  "machine": "..."}.
    Empty shift deletes the entry. Returns (saved, deleted, errors).
    """
    saved = deleted = 0
    errors = []
    for item in updates:
        try:
            employee_id = int(item["employee"])
            entry_date = date.fromisoformat(item["date"])
            shift = (item.get("shift") or "").strip().upper()
            machine = (item.get("machine") or "").strip()[:50]
        except (KeyError, ValueError, TypeError):
            errors.append(f"Malformed update: {item!r}")
            continue

        if shift == "":
            n, _ = ScheduleEntry.objects.filter(
                employee_id=employee_id, date=entry_date
            ).delete()
            deleted += n
            continue

        if shift not in VALID_SHIFTS:
            errors.append(f"Invalid shift '{shift}' for employee {employee_id}.")
            continue

        # The entry is attached to the ISO week the date actually belongs to,
        # so the rolling view can safely edit days of the previous week too.
        iso = entry_date.isocalendar()
        target_week = (
            week_obj
            if (iso[0], iso[1]) == (week_obj.year, week_obj.week)
            else get_or_create_week(iso[0], iso[1])
        )
        ScheduleEntry.objects.update_or_create(
            employee_id=employee_id,
            date=entry_date,
            defaults={"week": target_week, "shift": shift, "machine": machine},
        )
        saved += 1
    return saved, deleted, errors


# --------------------------------------------------------------------------
# Dashboard statistics
# --------------------------------------------------------------------------
def dashboard_stats():
    year, week = current_iso_week()
    departments = (
        Department.objects.filter(is_active=True)
        .annotate(employee_count=Count("employees", filter=None))
        .order_by("name")
    )
    total_employees = Employee.objects.filter(is_active=True).count()

    week_obj = ScheduleWeek.objects.filter(year=year, week=week).first()
    shift_distribution = []
    if week_obj:
        counts = (
            ScheduleEntry.objects.filter(week=week_obj)
            .values("shift")
            .annotate(total=Count("id"))
        )
        by_key = {c["shift"]: c["total"] for c in counts}
        shift_distribution = [
            {"shift": key, "label": label, "total": by_key.get(key, 0)}
            for key, label in SHIFT_CHOICES
        ]
    return {
        "year": year,
        "week": week,
        "week_obj": week_obj,
        "departments": departments,
        "total_employees": total_employees,
        "shift_distribution": shift_distribution,
    }


# --------------------------------------------------------------------------
# Display board (kiosk) support
# --------------------------------------------------------------------------
def schedule_version(department, year, week):
    """A cheap fingerprint of the schedule shown on the display board.

    Changes whenever: an entry is added/edited (Max(updated_at) moves),
    an entry is deleted (Count drops), or the current ISO week rolls over
    (year/week are part of the string). The kiosk page polls this and
    reloads itself when the value differs.
    """
    from django.db.models import Count, Max

    dates = get_planning_dates(year, week)
    agg = ScheduleEntry.objects.filter(
        employee__department=department, date__in=dates
    ).aggregate(n=Count("id"), last=Max("updated_at"))
    last = agg["last"].isoformat() if agg["last"] else "empty"
    return f"{year}-W{week}|{agg['n']}|{last}"
