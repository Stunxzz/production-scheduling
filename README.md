# Production Scheduling System

Internal enterprise tool for creating **weekly production schedules** per department
(PCT1–PCT8) in a manufacturing plant.

Built with **Python 3.9+ / Django 4.2 / SQLite / Django Templates / Tabler UI / vanilla JS**.
No DRF, no React, no Celery, no Docker.

## Quick start

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed        # demo data: 8 PCTs, 8 routes, ~960 employees, 4 weeks of schedules
python manage.py runserver
```

Open http://127.0.0.1:8000/ and sign in with **admin / admin123** (created by `seed`).

## Features

- **Week selection** by ISO week number; the grid shows a Thursday-based rolling
  planning view: previous Fri/Sat/Sun + Monday→Sunday of the selected week (10 days).
- **Shift types** with color coding: `1` yellow, `2` blue, `3` purple, `S` sick (red),
  `H` holiday (green). Every cell also holds a free-text **machine** (e.g. `SWE-1`, `MCH-03`).
- **Editable grid**: change any cell inline, then press *Save changes*
  (single JSON POST — no page reload).
- **Bulk editing**: tick employee rows (left) and day columns (header), choose a
  shift + optional machine, press *Apply*. No day ticked = all days.
- **Employees**: paginated list (50/page), search by PIN/name, filter by
  department/route/status, add/edit forms with route→stop dependent dropdown,
  **CSV import** and schedule **CSV export**.
- **Departments (PCT)**: viewable by everyone, editable only by Admin/staff users.
- **Routes & stops** management; every employee must have a route and a stop
  belonging to that route (validated).
- **PIN validation**: unique, exactly 6 digits, must start with `70`
  (form validator + DB check constraint).
- **Dashboard**: current week, employees per PCT, shift distribution.
- **Django admin**: filters by department/route/shift, search by PIN/name,
  inline stop editing on routes, inline `is_active` editing and bulk
  activate/deactivate actions for employees.

## Performance

- Grid is built with exactly **2 queries** (employees + entries) — no N+1.
- `select_related` / `prefetch_related` everywhere, `bulk_create` in seeding,
  indexes on hot columns. Handles 1000+ employees comfortably.

## CSV import format

```
pin,first_name,last_name,department,route,stop
701993,Ivan,Ivanov,PCT1,Route 1,Stop 1-01
```

Missing departments/routes/stops are created automatically; existing employees
(matched by PIN) are updated.

## Project layout

```
config/                 # settings, urls, wsgi/asgi
scheduling/             # single domain app
  models.py             # Department, Route, Stop, Employee, ScheduleWeek, ScheduleEntry
  services.py           # service layer: week math, grid building, bulk save, stats
  views.py              # thin CBVs
  forms.py              # Tabler-styled ModelForms + CSV import form
  admin.py              # customized admin
  management/commands/seed.py
templates/              # base + feature templates (Tabler via CDN)
static/css, static/js   # shift colors, sticky grid, editable-grid JS
```
