"""POST /api/ml/predict-category. The machine learning itself is in the ml folder."""
from flask import Blueprint, current_app, jsonify

from ml.predict import ModelUnavailable, predict_category

from ..services import transactions as transaction_service
from ..services.validation import MAX_DESCRIPTION, ValidationError, clean_text
from .transactions import handle_validation_error, read_json

bp = Blueprint("suggestions", __name__, url_prefix="/api/ml")
bp.register_error_handler(ValidationError, handle_validation_error)


@bp.post("/predict-category")
def predict():
    data = read_json()
    if not isinstance(data, dict):
        raise ValidationError({"body": "Send a JSON object."})
    unknown = {name: "This field is not allowed." for name in data if name != "description"}
    if unknown:
        raise ValidationError(unknown)
    try:
        description = clean_text(data.get("description"), MAX_DESCRIPTION)
    except ValueError as error:
        raise ValidationError({"description": str(error)}) from None
    if not description:
        raise ValidationError({"description": "Description cannot be empty."})

    try:
        result = predict_category(description, current_app.config["ML_MODEL_PATH"])
    except ModelUnavailable as error:
        current_app.logger.warning("Category model unavailable: %s", error)
        return jsonify(error=str(error), suggestion_available=False), 503

    # Add the database id so the form can select the category.
    ids = {c["name"]: c["id"] for c in transaction_service.list_categories()
           if c["type"] == "expense"}
    result["category_id"] = ids.get(result["category"])
    return jsonify(result)
