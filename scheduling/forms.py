import csv
import io

from django import forms
from django.core.exceptions import ValidationError

from .models import Department, Employee, Route, Stop, PIN_VALIDATOR


class TablerModelForm(forms.ModelForm):
    """Adds Tabler/Bootstrap classes to all widgets."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", "form-check-input")
            elif isinstance(widget, forms.Select):
                widget.attrs.setdefault("class", "form-select")
            else:
                widget.attrs.setdefault("class", "form-control")


class EmployeeForm(TablerModelForm):
    class Meta:
        model = Employee
        fields = ["pin", "first_name", "last_name", "department", "route", "stop", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["stop"].queryset = Stop.objects.select_related("route")
        self.fields["pin"].widget.attrs.update(
            {"placeholder": "701993", "maxlength": "6", "inputmode": "numeric"}
        )

    def clean_pin(self):
        pin = (self.cleaned_data.get("pin") or "").strip()
        PIN_VALIDATOR(pin)
        return pin

    def clean(self):
        cleaned = super().clean()
        route = cleaned.get("route")
        stop = cleaned.get("stop")
        if route and stop and stop.route_id != route.id:
            self.add_error("stop", "The selected stop does not belong to the selected route.")
        return cleaned


class DepartmentForm(TablerModelForm):
    class Meta:
        model = Department
        fields = ["name", "description", "is_active"]


class RouteForm(TablerModelForm):
    class Meta:
        model = Route
        fields = ["name"]


class StopForm(TablerModelForm):
    class Meta:
        model = Stop
        fields = ["route", "name"]


class EmployeeImportForm(forms.Form):
    """CSV import. Expected header:
    pin,first_name,last_name,department,route,stop
    """

    csv_file = forms.FileField(
        label="CSV file",
        widget=forms.ClearableFileInput(attrs={"class": "form-control", "accept": ".csv"}),
    )

    def clean_csv_file(self):
        f = self.cleaned_data["csv_file"]
        if not f.name.lower().endswith(".csv"):
            raise ValidationError("Please upload a .csv file.")
        try:
            decoded = f.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValidationError("File must be UTF-8 encoded.")
        reader = csv.DictReader(io.StringIO(decoded))
        required = {"pin", "first_name", "last_name", "department", "route", "stop"}
        if not reader.fieldnames or not required.issubset(
            {(h or "").strip().lower() for h in reader.fieldnames}
        ):
            raise ValidationError(
                "CSV header must contain: pin, first_name, last_name, department, route, stop"
            )
        self.cleaned_data["rows"] = [
            {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            for row in reader
        ]
        return f

    def import_rows(self):
        """Create/update employees from parsed rows. Returns (created, updated, errors)."""
        created = updated = 0
        errors = []
        for i, row in enumerate(self.cleaned_data["rows"], start=2):
            pin = row.get("pin", "")
            try:
                PIN_VALIDATOR(pin)
            except ValidationError:
                errors.append(f"Row {i}: invalid PIN '{pin}'.")
                continue
            if not row.get("first_name") or not row.get("last_name"):
                errors.append(f"Row {i}: missing first or last name.")
                continue
            department, _ = Department.objects.get_or_create(name=row["department"] or "PCT1")
            route, _ = Route.objects.get_or_create(name=row["route"] or "Route 1")
            stop, _ = Stop.objects.get_or_create(route=route, name=row["stop"] or "Stop 1")
            _, was_created = Employee.objects.update_or_create(
                pin=pin,
                defaults={
                    "first_name": row["first_name"],
                    "last_name": row["last_name"],
                    "department": department,
                    "route": route,
                    "stop": stop,
                    "is_active": True,
                },
            )
            created += 1 if was_created else 0
            updated += 0 if was_created else 1
        return created, updated, errors
