"""Web addresses for the dashboard figures and the CSV download."""
import re
from datetime import date

from flask import Blueprint, Response, jsonify, request

from ..services import analytics, export
from ..services import transactions as transaction_service
from ..services.validation import ValidationError, parse_date, validate_filters
from .transactions import handle_validation_error

bp = Blueprint("analytics", __name__, url_prefix="/api")
bp.register_error_handler(ValidationError, handle_validation_error)


def check_names(allowed):
    unknown = {name: "This option does not exist." for name in request.args
               if name not in allowed}
    if unknown:
        raise ValidationError(unknown)


def read_period():
    """Read ?start_date=&end_date=. With neither, use the current month."""
    check_names(("start_date", "end_date"))
    if not request.args:
        today = date.today()
        return today.replace(day=1), analytics.last_day(today)

    errors = {}
    values = {}
    for name in ("start_date", "end_date"):
        try:
            values[name] = date.fromisoformat(parse_date(request.args.get(name)))
        except ValueError as error:
            errors[name] = str(error)
    if not errors and values["start_date"] > values["end_date"]:
        errors["start_date"] = "start_date cannot be greater than end_date."
    if errors:
        raise ValidationError(errors)
    return values["start_date"], values["end_date"]


@bp.get("/analytics/summary")
def summary():
    return jsonify(analytics.summary(*read_period()))


@bp.get("/analytics/categories")
def categories():
    return jsonify(analytics.expense_by_category(*read_period()))


@bp.get("/analytics/monthly")
def monthly():
    check_names(("end_month", "months"))
    errors = {}

    text = request.args.get("end_month", date.today().strftime("%Y-%m"))
    end_month = None
    try:
        end_month = date.fromisoformat(parse_date(f"{text}-01"))
    except ValueError:
        errors["end_month"] = "Use a real month written as YYYY-MM."

    months = request.args.get("months", "12")
    if not re.fullmatch(r"[0-9]{1,2}", months) or not 1 <= int(months) <= 24:
        errors["months"] = "Use a whole number from 1 to 24."

    if errors:
        raise ValidationError(errors)
    return jsonify(months=analytics.monthly(end_month, int(months)))


@bp.get("/export/csv")
def export_csv():
    """Download transactions. Accepts the same filters as the list."""
    filters = validate_filters(request.args)
    found = transaction_service.list_transactions(filters)
    name = f"spendwise-transactions-{date.today().isoformat()}.csv"
    return Response(
        export.to_csv(found),
        content_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",  # financial data: do not keep a copy
            "X-Content-Type-Options": "nosniff",
        },
    )
