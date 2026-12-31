"""GET /api/insights. The rules are in services/insights.py. Read-only."""
from datetime import date

from flask import Blueprint, jsonify, request

from ..services import insights
from ..services.validation import ValidationError, parse_month
from .analytics import check_names
from .transactions import handle_validation_error

bp = Blueprint("insights", __name__, url_prefix="/api")
bp.register_error_handler(ValidationError, handle_validation_error)


def read_month(today):
    """Optional ?month=YYYY-MM. Without it, the current month."""
    check_names(("month",))
    text = request.args.get("month")
    if text is None:
        return today.replace(day=1)
    try:
        month = date.fromisoformat(f"{parse_month(text)}-01")
    except ValueError as error:
        raise ValidationError({"month": str(error)}) from None
    if month > today:
        raise ValidationError({"month": "That month has not started yet."})
    return month


@bp.get("/insights")
def get_insights():
    today = date.today()
    return jsonify(insights.build_insights(read_month(today), today))
