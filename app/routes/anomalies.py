"""GET /api/anomalies. The model is in ml/anomaly.py. Read-only."""
from flask import Blueprint, current_app, jsonify, request

from ml.anomaly import detect_unusual

from ..services import transactions as transaction_service
from ..services.validation import ValidationError
from .analytics import check_names, read_period
from .transactions import handle_validation_error

bp = Blueprint("anomalies", __name__, url_prefix="/api")
bp.register_error_handler(ValidationError, handle_validation_error)


@bp.get("/anomalies")
def anomalies():
    """Optional ?start_date=&end_date= limit which results are SHOWN.

    The model always learns from the whole expense history.
    """
    check_names(("start_date", "end_date"))
    period = read_period() if request.args else None
    history = transaction_service.list_transactions({"type": "expense"})
    try:
        result = detect_unusual(history)
    except ImportError:
        current_app.logger.exception("scikit-learn is not available")
        return jsonify(error="Unusual spending detection is unavailable. "
                             "Run: python -m pip install -r requirements.txt"), 503
    if period:
        start, end = (day.isoformat() for day in period)
        result["anomalies"] = [a for a in result["anomalies"] if start <= a["date"] <= end]
    result["count"] = len(result["anomalies"])
    return jsonify(result)
