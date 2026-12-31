"""The web addresses for categories and transactions (the REST API).

Routes only read the request and send the reply. Checking is done in
services/validation.py and SQL in services/transactions.py.
"""
import json
from decimal import Decimal

from flask import Blueprint, abort, jsonify, request, url_for

from ..services import transactions as service
from ..services.validation import (
    MAX_ID,
    ValidationError,
    validate_filters,
    validate_transaction,
)

bp = Blueprint("transactions", __name__, url_prefix="/api")


def read_json():
    """Read the JSON body, keeping decimal numbers exact."""
    if not request.is_json:
        abort(415, "Send JSON with the header Content-Type: application/json.")
    try:
        text = request.get_data().decode("utf-8")
        return json.loads(text, parse_float=Decimal)
    except (ValueError, RecursionError):
        abort(400, "The request body is not valid JSON.")


def find_or_404(transaction_id):
    transaction = None
    if transaction_id <= MAX_ID:
        transaction = service.get_transaction(transaction_id)
    if transaction is None:
        abort(404, "Transaction not found.")
    return transaction


@bp.errorhandler(ValidationError)
def handle_validation_error(error):
    return jsonify(error="Invalid data.", details=error.errors), 400


@bp.get("/categories")
def list_categories():
    return jsonify(categories=service.list_categories())


@bp.get("/transactions")
def list_transactions():
    filters = validate_filters(request.args)
    found = service.list_transactions(filters)
    return jsonify(transactions=found, count=len(found))


@bp.post("/transactions")
def create_transaction():
    data = validate_transaction(read_json(), service.category_types())
    created = service.create_transaction(data)
    location = url_for(".get_transaction", transaction_id=created["id"])
    return jsonify(created), 201, {"Location": location}


@bp.get("/transactions/<int:transaction_id>")
def get_transaction(transaction_id):
    return jsonify(find_or_404(transaction_id))


@bp.put("/transactions/<int:transaction_id>")
def update_transaction(transaction_id):
    find_or_404(transaction_id)
    data = validate_transaction(read_json(), service.category_types())
    return jsonify(service.update_transaction(transaction_id, data))


@bp.delete("/transactions/<int:transaction_id>")
def delete_transaction(transaction_id):
    find_or_404(transaction_id)
    service.delete_transaction(transaction_id)
    return jsonify(message="Transaction deleted.", id=transaction_id)
