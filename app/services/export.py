"""Turn transactions into a CSV file that opens correctly in Excel."""
import csv
import io

HEADERS = ["Date", "Type", "Amount (INR)", "Category", "Description", "Payment method"]

# Spreadsheets may run a cell that starts with one of these as a formula.
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠")


def safe_cell(text):
    """A leading apostrophe makes the spreadsheet treat the cell as text."""
    text = text or ""
    return "'" + text if text.startswith(FORMULA_STARTS) else text


def to_csv(transactions):
    """Return the file as bytes."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)  # handles commas, quotes and new lines
    writer.writerow(HEADERS)
    for item in transactions:
        writer.writerow([
            item["date"],
            item["type"],
            item["amount"],
            safe_cell(item["category"]),
            safe_cell(item["description"]),
            safe_cell(item["payment_method"]),
        ])
    # "utf-8-sig" adds a marker so Excel reads ₹ and Indian languages correctly.
    return buffer.getvalue().encode("utf-8-sig")
