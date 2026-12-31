"""Check data sent by the user before it goes anywhere near the database."""
import re
from datetime import date
from decimal import Decimal

TYPES = ("income", "expense")
MAX_AMOUNT = Decimal("100000000")  # Rs 10 crore: catches typing mistakes
MAX_DESCRIPTION = 200
MAX_PAYMENT_METHOD = 30
MAX_ID = 2**63 - 1  # the largest whole number SQLite can hold

REQUIRED_FIELDS = ("type", "amount", "category_id", "date")
ALLOWED_FIELDS = REQUIRED_FIELDS + ("description", "payment_method")


class ValidationError(Exception):
    """Carries one message for each field that is wrong."""

    def __init__(self, errors):
        super().__init__("Invalid data")
        self.errors = errors


def rupees_to_paise(value):
    """Turn rupees (250, Decimal("250.50") or "250.50") into whole paise.

    Floats are refused: computers cannot store most decimals exactly.
    """
    if isinstance(value, str):
        if not re.fullmatch(r"[0-9]+(\.[0-9]{1,2})?", value):
            raise ValueError('Use a number such as 250 or "250.50".')
        value = Decimal(value)
    elif type(value) is int:  # type() so that true/false are not accepted
        value = Decimal(value)
    elif not isinstance(value, Decimal):
        raise ValueError("Amount must be a number.")

    if not value.is_finite() or value <= 0:
        raise ValueError("Amount must be greater than 0.")
    if value > MAX_AMOUNT:
        raise ValueError(f"Amount cannot be more than {MAX_AMOUNT}.")
    if value != value.quantize(Decimal("0.01")):
        raise ValueError("Amount can have at most 2 decimal places.")
    return int(value * 100)


def parse_date(value):
    """Accept only a real calendar date written as YYYY-MM-DD."""
    message = "Use a real date written as YYYY-MM-DD."
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
    ):
        raise ValueError(message)
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValueError(message) from None
    return value


def parse_month(value):
    """Accept only a real month written as YYYY-MM, from 1900 on."""
    message = "Use a real month written as YYYY-MM."
    if not isinstance(value, str) or not re.fullmatch(r"(19|[2-9][0-9])[0-9]{2}-[0-9]{2}", value):
        raise ValueError(message)
    try:
        parse_date(f"{value}-01")
    except ValueError:
        raise ValueError(message) from None
    return value


def clean_text(value, max_length):
    if not isinstance(value, str):
        raise ValueError("Must be text.")
    value = value.strip()
    if len(value) > max_length:
        raise ValueError(f"Cannot be longer than {max_length} characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Contains characters that cannot be saved.") from None
    return value


def validate_transaction(data, category_types):
    """Return clean values ready to save, or raise ValidationError.

    category_types maps each category id to "income" or "expense".
    """
    if not isinstance(data, dict):
        raise ValidationError({"body": "Send a JSON object."})

    errors = {}
    clean = {"description": "", "payment_method": None}

    for field in data:
        if field not in ALLOWED_FIELDS:
            errors[field] = "This field is not allowed."
    for field in REQUIRED_FIELDS:
        if data.get(field) is None:
            errors[field] = "This field is required."

    if "type" not in errors:
        if data["type"] in TYPES:
            clean["type"] = data["type"]
        else:
            errors["type"] = 'Type must be "income" or "expense".'

    if "amount" not in errors:
        try:
            clean["amount_paise"] = rupees_to_paise(data["amount"])
        except ValueError as error:
            errors["amount"] = str(error)

    if "date" not in errors:
        try:
            clean["txn_date"] = parse_date(data["date"])
        except ValueError as error:
            errors["date"] = str(error)

    if "category_id" not in errors:
        category_id = data["category_id"]
        if type(category_id) is not int or category_id not in category_types:
            errors["category_id"] = "No category has this id."
        elif "type" in clean and category_types[category_id] != clean["type"]:
            errors["category_id"] = (
                f"This category is for {category_types[category_id]}, "
                f"not {clean['type']}."
            )
        else:
            clean["category_id"] = category_id

    for field, limit in (
        ("description", MAX_DESCRIPTION),
        ("payment_method", MAX_PAYMENT_METHOD),
    ):
        if data.get(field) is not None:
            try:
                clean[field] = clean_text(data[field], limit)
            except ValueError as error:
                errors[field] = str(error)

    if errors:
        raise ValidationError(errors)

    clean["payment_method"] = clean["payment_method"] or None
    return clean


def validate_filters(args):
    """Check the ?name=value search options of the list address."""
    errors = {}
    filters = {}

    for name, value in args.items():
        try:
            if name == "q":
                filters[name] = clean_text(value, MAX_DESCRIPTION)
            elif name == "type":
                if value not in TYPES:
                    raise ValueError('Type must be "income" or "expense".')
                filters[name] = value
            elif name == "category_id":
                if not re.fullmatch(r"[0-9]{1,18}", value):
                    raise ValueError("Must be a whole number.")
                filters[name] = int(value)
            elif name in ("start_date", "end_date"):
                filters[name] = parse_date(value)
            elif name in ("min_amount", "max_amount"):
                filters[name] = rupees_to_paise(value)
            else:
                raise ValueError("This filter does not exist.")
        except ValueError as error:
            errors[name] = str(error)

    for low, high in (("start_date", "end_date"), ("min_amount", "max_amount")):
        if low in filters and high in filters and filters[low] > filters[high]:
            errors[low] = f"{low} cannot be greater than {high}."

    if errors:
        raise ValidationError(errors)
    return filters
