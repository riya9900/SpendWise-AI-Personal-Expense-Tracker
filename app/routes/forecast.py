"""GET /api/forecast. The method is in ml/forecast.py. Read-only."""
from datetime import date

from flask import Blueprint, current_app, jsonify, request

from ml.forecast import forecast

from ..services import transactions as transaction_service
from ..services.validation import ValidationError, parse_month
from .analytics import check_names
from .transactions import handle_validation_error

bp = Blueprint("forecast", __name__, url_prefix="/api")
bp.register_error_handler(ValidationError, handle_validation_error)


def read_end_month():
    """Optional ?end_month=YYYY-MM: forecast as if that were the latest month."""
    check_names(("end_month",))
    text = request.args.get("end_month")
    if text is None:
        return None
    try:
        parse_month(text)
    except ValueError as error:
        raise ValidationError({"end_month": str(error)}) from None
    if text >= date.today().strftime("%Y-%m"):
        raise ValidationError({"end_month": "Choose a month that has already finished."})
    return text


@bp.get("/forecast")
def get_forecast():
    end_month = read_end_month()
    history = transaction_service.list_transactions({"type": "expense"})
    try:
        return jsonify(forecast(history, date.today(), end_month))
    except ImportError:
        current_app.logger.exception("scikit-learn is not available")
        return jsonify(error="Forecasting is unavailable. "
                             "Run: python -m pip install -r requirements.txt"), 503
