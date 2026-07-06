"""Seed the database with realistic demo data.

Usage:  python manage.py seed
"""
import random
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from scheduling import services
from scheduling.models import (
    Department,
    Employee,
    Route,
    ScheduleEntry,
    ScheduleWeek,
    Stop,
)

FIRST_NAMES = [
    "Ivan", "Georgi", "Dimitar", "Nikolay", "Petar", "Stefan", "Hristo", "Vasil",
    "Maria", "Elena", "Ivanka", "Desislava", "Petya", "Silvia", "Tanya", "Viktoria",
    "Kaloyan", "Boris", "Emil", "Krasimir", "Radoslav", "Milen", "Yordan", "Todor",
    "Gergana", "Ralitsa", "Yana", "Kristina", "Nadezhda", "Tsvetelina",
]
LAST_NAMES = [
    "Ivanov", "Georgiev", "Dimitrov", "Nikolov", "Petrov", "Stefanov", "Hristov",
    "Vasilev", "Kolev", "Todorov", "Angelov", "Iliev", "Marinov", "Popov",
    "Stoyanov", "Petkov", "Mihaylov", "Krastev", "Pavlov", "Yankov",
]
SHIFT_POOL = ["1", "2", "3", "S", "H"]
SHIFT_WEIGHTS = [32, 32, 24, 4, 8]
MACHINE_PREFIXES = ["SWE", "MCH", "PRS", "CNC", "LSR"]


class Command(BaseCommand):
    help = "Seed departments, routes, stops, employees and 4 weeks of schedule data."

    @transaction.atomic
    def handle(self, *args, **options):
        random.seed(42)

        # ------------------------------------------------------------------
        # Superuser
        # ------------------------------------------------------------------
        User = get_user_model()
        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "admin@example.com", "admin123")
            self.stdout.write(self.style.SUCCESS("Superuser created: admin / admin123"))

        # ------------------------------------------------------------------
        # Departments PCT1–PCT8
        # ------------------------------------------------------------------
        departments = [
            Department.objects.get_or_create(
                name=f"PCT{i}", defaults={"description": f"Production line {i}"}
            )[0]
            for i in range(1, 9)
        ]
        self.stdout.write(f"Departments: {len(departments)}")

        # ------------------------------------------------------------------
        # Routes 1–8, each with 8–12 stops
        # ------------------------------------------------------------------
        routes = []
        for i in range(1, 9):
            route, _ = Route.objects.get_or_create(name=f"Route {i}")
            routes.append(route)
            existing = route.stops.count()
            target = random.randint(8, 12)
            for j in range(existing + 1, target + 1):
                Stop.objects.get_or_create(route=route, name=f"Stop {i}-{j:02d}")
        self.stdout.write(f"Routes: {len(routes)} (stops: {Stop.objects.count()})")

        # ------------------------------------------------------------------
        # Employees: ~120 per department (960 total)
        # ------------------------------------------------------------------
        stops_by_route = {r.id: list(r.stops.all()) for r in routes}
        existing_pins = set(Employee.objects.values_list("pin", flat=True))
        new_employees = []
        pins = set(existing_pins)
        per_department = 120
        for dept in departments:
            have = dept.employees.count()
            for _ in range(max(0, per_department - have)):
                while True:
                    pin = f"70{random.randint(0, 9999):04d}"
                    if pin not in pins:
                        pins.add(pin)
                        break
                route = random.choice(routes)
                stop = random.choice(stops_by_route[route.id])
                new_employees.append(
                    Employee(
                        pin=pin,
                        first_name=random.choice(FIRST_NAMES),
                        last_name=random.choice(LAST_NAMES),
                        department=dept,
                        route=route,
                        stop=stop,
                        is_active=random.random() > 0.03,
                    )
                )
        Employee.objects.bulk_create(new_employees, batch_size=500)
        self.stdout.write(f"Employees: {Employee.objects.count()} total (+{len(new_employees)} new)")

        # ------------------------------------------------------------------
        # Schedules: current ISO week + next 3 weeks
        # ------------------------------------------------------------------
        year, week = services.current_iso_week()
        monday = services.iso_week_monday(year, week)
        employees = list(Employee.objects.filter(is_active=True).only("id"))
        total_entries = 0
        for offset in range(4):
            wk_monday = monday + timedelta(days=7 * offset)
            iso = wk_monday.isocalendar()
            week_obj, _ = ScheduleWeek.objects.get_or_create(year=iso[0], week=iso[1])
            if week_obj.entries.exists():
                continue
            dates = week_obj.week_dates()
            entries = []
            for emp in employees:
                base_shift = random.choices(SHIFT_POOL, weights=SHIFT_WEIGHTS)[0]
                for d in dates:
                    shift = base_shift
                    if random.random() < 0.08:  # occasional deviation
                        shift = random.choices(SHIFT_POOL, weights=SHIFT_WEIGHTS)[0]
                    machine = ""
                    if shift in {"1", "2", "3"} and random.random() < 0.7:
                        machine = f"{random.choice(MACHINE_PREFIXES)}-{random.randint(1, 24):02d}"
                    entries.append(
                        ScheduleEntry(
                            week=week_obj,
                            employee=emp,
                            date=d,
                            shift=shift,
                            machine=machine,
                        )
                    )
            ScheduleEntry.objects.bulk_create(entries, batch_size=1000, ignore_conflicts=True)
            total_entries += len(entries)
            self.stdout.write(f"  {week_obj}: {len(entries)} entries")

        self.stdout.write(self.style.SUCCESS(f"Seeding done. {total_entries} schedule entries created."))
