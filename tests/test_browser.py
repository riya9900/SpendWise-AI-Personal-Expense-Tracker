"""Click through the real pages in a real browser.

These are skipped unless Playwright is installed (see README.md).
They use a temporary database, never your own data.
"""
import re
import threading
from datetime import date, timedelta

from ml.train import train

import pytest
from werkzeug.serving import make_server

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def url(app):
    """Run the app on a free port for the length of one test."""
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.fixture
def page(browser):
    page = browser.new_page(viewport={"width": 1200, "height": 800})
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on("console", lambda message: problems.append(message.text)
            if "Content Security Policy" in message.text else None)
    yield page
    page.close()
    assert problems == []  # no JavaScript crashes


def add(page, amount, category, description="", kind="Expense", date=None):
    page.locator("#add-button").click()
    editor = page.locator("#editor")
    editor.get_by_text(kind, exact=True).click()
    editor.get_by_label("Amount").fill(amount)
    editor.get_by_label("Category").select_option(label=category)
    if date:
        editor.get_by_label("Date").fill(date)
    editor.get_by_label("Description").fill(description)
    editor.get_by_role("button", name="Save transaction").click()
    expect(editor).to_be_hidden()


def rows(page):
    return page.locator("#results tbody tr")


def test_add_edit_and_delete(page, url):
    page.goto(url + "/transactions")
    expect(page.get_by_text("No transactions yet")).to_be_visible()

    add(page, "250.50", "Food", "Dinner")
    expect(rows(page)).to_have_count(1)
    expect(page.locator("#toast")).to_have_text("Transaction added.")
    expect(rows(page)).to_contain_text("₹250.50")

    add(page, "50000", "Salary", "Pay", kind="Income")
    expect(page.locator("#sum-in")).to_have_text("₹50,000.00")
    expect(page.locator("#sum-out")).to_have_text("₹250.50")
    expect(page.locator("#sum-net")).to_have_text("₹49,749.50")

    page.get_by_role("button", name="Edit: Expense").click()
    editor = page.locator("#editor")
    expect(editor.get_by_label("Amount")).to_have_value("250.50")
    editor.get_by_label("Amount").fill("300")
    editor.get_by_label("Payment method").fill("UPI")
    editor.get_by_role("button", name="Save transaction").click()
    expect(page.locator("#toast")).to_have_text("Transaction updated.")
    expect(page.locator("#sum-out")).to_have_text("₹300.00")
    expect(rows(page).filter(has_text="Dinner")).to_contain_text("UPI")

    # Cancel keeps the record; Delete removes it.
    page.get_by_role("button", name="Delete: Expense").click()
    page.locator("#confirm").get_by_role("button", name="Cancel").click()
    expect(rows(page)).to_have_count(2)
    page.get_by_role("button", name="Delete: Expense").click()
    page.locator("#delete-button").click()
    expect(rows(page)).to_have_count(1)
    expect(page.locator("#toast")).to_have_text("Transaction deleted.")


def test_search_and_filters(page, url):
    page.goto(url + "/transactions")
    add(page, "80", "Transport", "Metro card", date="2026-11-05")
    add(page, "400", "Food", "Pizza", date="2026-12-10")
    add(page, "900", "Salary", "Stipend", kind="Income", date="2026-12-01")

    filters = page.locator("#filters")
    search = filters.get_by_label("Search")
    search.fill("piz")
    expect(rows(page)).to_have_count(1)
    search.fill("zzz")
    expect(page.get_by_text("Nothing matches")).to_be_visible()
    filters.get_by_role("button", name="Clear filters").click()
    expect(rows(page)).to_have_count(3)

    filters.locator("[name=type]").select_option("income")
    expect(rows(page)).to_have_count(1)
    filters.locator("[name=type]").select_option("")
    expect(rows(page)).to_have_count(3)  # wait for this reload first
    filters.locator("[name=category_id]").select_option(label="Transport (expense)")
    expect(rows(page)).to_have_count(1)
    expect(rows(page)).to_contain_text("Metro card")
    filters.locator("[name=category_id]").select_option("")
    expect(rows(page)).to_have_count(3)
    filters.get_by_label("From date").fill("2026-12-05")
    expect(rows(page)).to_have_count(1)
    filters.get_by_label("From date").fill("2026-12-20")
    filters.get_by_label("To date").fill("2026-12-01")
    expect(page.get_by_text("cannot be greater than")).to_be_visible()
    expect(page.locator("#sum-net")).to_have_text("–")

    # A new record that the filters hide is still reported honestly.
    filters.get_by_role("button", name="Clear filters").click()
    filters.locator("[name=type]").select_option("income")
    expect(rows(page)).to_have_count(1)
    add(page, "10", "Food", "Tea")
    expect(page.locator("#toast")).to_contain_text("hidden by your current filters")


def test_form_validation(page, url):
    sent = []
    page.on("request", lambda r: sent.append(r) if r.method == "POST" else None)
    page.goto(url + "/transactions")
    page.locator("#add-button").click()
    editor = page.locator("#editor")
    editor.get_by_label("Date").fill("")
    editor.get_by_role("button", name="Save transaction").click()
    expect(editor).to_contain_text("Enter an amount.")
    expect(editor).to_contain_text("Choose a category.")
    expect(editor).to_contain_text("Enter a complete, real date.")

    for bad in ("-5", "0", "1,000", "1.005"):
        editor.get_by_label("Amount").fill(bad)
        editor.get_by_role("button", name="Save transaction").click()
        expect(editor.locator('[data-error="amount"]')).not_to_be_empty()
    assert sent == []

    # Changing the type clears a category that no longer fits.
    editor.get_by_label("Category").select_option(label="Food")
    editor.get_by_text("Income", exact=True).click()
    expect(editor.get_by_label("Category")).to_have_value("")
    assert "Food" not in editor.get_by_label("Category").inner_text()


def test_server_errors_are_shown_without_fake_success(page, url):
    page.goto(url + "/transactions")
    page.route("**/api/transactions", lambda route: route.fulfill(
        status=400, json={"error": "Invalid data.",
                          "details": {"amount": "Server says no."}})
        if route.request.method == "POST" else route.continue_())
    page.locator("#add-button").click()
    editor = page.locator("#editor")
    editor.get_by_label("Amount").fill("5")
    editor.get_by_label("Category").select_option(label="Food")
    editor.get_by_role("button", name="Save transaction").click()
    expect(editor).to_contain_text("Server says no.")
    expect(editor).to_be_visible()
    expect(page.locator("#toast")).to_be_empty()

    page.unroute("**/api/transactions")
    page.route("**/api/transactions", lambda route: route.abort())
    editor.get_by_role("button", name="Save transaction").click()
    expect(editor).to_contain_text("cannot tell if this was saved")
    expect(page.locator("#toast")).to_be_empty()


def test_load_failure_can_be_retried(page, url):
    page.route("**/api/transactions?*", lambda route: route.abort())
    page.goto(url + "/transactions")
    expect(page.get_by_text("Could not load transactions")).to_be_visible()
    page.unroute("**/api/transactions?*")
    page.get_by_role("button", name="Try again").click()
    expect(page.get_by_text("No transactions yet")).to_be_visible()


def test_overview_uses_real_data(page, url):
    page.goto(url)
    expect(page.get_by_text("No transactions yet")).to_be_visible()
    add(page, "120", "Food", "Lunch")
    expect(page.locator("#sum-out")).to_have_text("₹120.00")
    expect(page.locator("#recent")).to_contain_text("Lunch")


def test_typed_html_is_shown_as_text(page, url):
    page.goto(url + "/transactions")
    text = "<img src=x onerror=alert(1)>"
    add(page, "1", "Food", text)
    expect(rows(page)).to_contain_text(text)
    assert page.locator("#results img").count() == 0


def test_phone_layout_fits_the_screen(page, url):
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(url + "/transactions")
    add(page, "99999999.99", "Bills and Utilities", "A" * 120)
    expect(rows(page)).to_have_count(1)
    for path in ("/transactions", "/"):
        page.goto(url + path)
        expect(page.locator("#results tbody tr, #recent tbody tr")).to_have_count(1)
        if path == "/":
            page.get_by_text("Monthly figures as a table").click()
            expect(page.locator("#monthly-table tbody tr")).to_have_count(12)
        width = page.evaluate("document.documentElement.scrollWidth")
        assert width <= 360, f"{path} scrolls sideways: {width}px"
    page.get_by_role("button", name="Add transaction").click()
    expect(page.locator("#editor")).to_be_visible()


def chart_data(page, name):
    """The numbers Chart.js is actually drawing."""
    return page.evaluate(
        "id => Chart.getChart(document.getElementById(id))?.data.datasets"
        ".map(d => d.data) ?? null", f"{name}-chart")


def month_start(months_back):
    today = date.today()
    number = today.year * 12 + today.month - 1 - months_back
    return date(number // 12, number % 12 + 1, 1).isoformat()


def test_dashboard_periods_and_charts(page, url):
    page.goto(url)
    expect(page.locator("#export-button")).to_be_disabled()
    expect(page.locator("#category-empty")).to_be_visible()

    add(page, "1000", "Salary", "Pay", kind="Income", date=month_start(0))
    expect(page.locator("#sum-in")).to_have_text("₹1,000.00")
    add(page, "250", "Food", "Lunch", date=month_start(0))
    expect(page.locator("#sum-out")).to_have_text("₹250.00")
    add(page, "100", "Transport", "Bus", date=month_start(1))
    expect(page.locator("#toast")).to_contain_text("outside the period shown")

    expect(page.locator("#savings-rate")).to_have_text("75%")
    expect(page.locator("#change-expense")).to_contain_text("Up ₹150.00 (150%)")
    assert chart_data(page, "category") == [[250]]
    assert chart_data(page, "bar")[0][-2:] == [0, 1000]
    assert chart_data(page, "bar")[1][-2:] == [100, 250]
    assert len(chart_data(page, "trend")[0]) == 12

    period = page.locator("#period [name=period]")
    period.select_option("previous")
    expect(page.locator("#sum-out")).to_have_text("₹100.00")
    expect(page.locator("#savings-rate")).to_have_text("–")
    expect(page.locator("#recent")).to_contain_text("Bus")
    assert chart_data(page, "category") == [[100]]
    assert chart_data(page, "trend")[0][-1] == 100

    period.select_option("custom")
    page.get_by_role("button", name="Show range").click()
    expect(page.locator("#period-error")).to_contain_text("Choose both")
    page.locator("#period [name=start_date]").fill(month_start(1))
    page.locator("#period [name=end_date]").fill(month_start(0))
    page.get_by_role("button", name="Show range").click()
    expect(page.locator("#sum-out")).to_have_text("₹350.00")
    expect(page.locator("#sum-net")).to_have_text("₹650.00")


def test_csv_download_follows_the_screen(page, url):
    page.goto(url + "/transactions")
    expect(page.locator("#export-button")).to_be_disabled()
    add(page, "80", "Transport", "Metro")
    add(page, "400", "Food", "Pizza")
    page.locator("#filters [name=q]").fill("piz")
    expect(rows(page)).to_have_count(1)
    with page.expect_download() as info:
        page.locator("#export-button").click()
    text = info.value.path().read_text(encoding="utf-8-sig")
    assert info.value.suggested_filename.endswith(".csv")
    assert "Pizza" in text and "Metro" not in text

    page.goto(url)
    expect(page.locator("#export-button")).to_be_enabled()
    with page.expect_download() as info:
        page.locator("#export-button").click()
    assert "Metro" in info.value.path().read_text(encoding="utf-8-sig")


def test_dashboard_failure_hides_figures_and_retries(page, url):
    page.route("**/api/analytics/summary*", lambda route: route.abort())
    page.goto(url)
    expect(page.get_by_text("Could not load your dashboard")).to_be_visible()
    expect(page.locator("#overview")).to_be_hidden()
    page.unroute("**/api/analytics/summary*")
    page.get_by_role("button", name="Try again").click()
    expect(page.locator("#overview")).to_be_visible()


@pytest.fixture(scope="module")
def model_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("browser-model") / "model.joblib"
    train(model_path=path)
    return str(path)


def open_form(page, url):
    page.goto(url)
    page.get_by_role("button", name="Add transaction", exact=True).click()
    expect(page.locator("#editor")).to_be_visible()
    editor = page.locator("#editor")
    return (editor.locator("[name=description]"), editor.locator("[name=category_id]"),
            editor.locator("#suggestion"))


def chosen(select):
    return select.evaluate("s => s.options[s.selectedIndex].text")


def test_suggestion_fills_but_never_overrides(app, page, url, model_path):
    app.config["ML_MODEL_PATH"] = model_path
    calls = []
    page.on("request", lambda r: calls.append(r) if "predict-category" in r.url else None)
    description, category, box = open_form(page, url)

    description.press_sequentially("Uber Ride", delay=40)
    expect(box).to_contain_text("Suggested: Transport")
    expect(box).to_contain_text("% confidence")
    assert chosen(category) == "Transport"
    assert len(calls) == 1  # debounced: not one request per key

    category.select_option(label="Shopping")
    description.fill("Electricity Bill")
    expect(box).to_contain_text("Suggested: Bills and Utilities")
    assert chosen(category) == "Shopping"  # the user's choice stays
    box.get_by_role("button", name="Use Bills and Utilities").click()
    assert chosen(category) == "Bills and Utilities"

    page.locator("#editor [name=amount]").fill("900")
    page.get_by_role("button", name="Save transaction").click()
    expect(page.locator("#editor")).to_be_hidden()
    saved = page.evaluate("fetch('/api/transactions').then(r => r.json())")["transactions"]
    assert saved[0]["category"] == "Bills and Utilities"


def test_uncertain_text_clears_an_old_suggestion(app, page, url, model_path):
    app.config["ML_MODEL_PATH"] = model_path
    description, category, box = open_form(page, url)
    description.fill("Movie Ticket")
    expect(box).to_contain_text("Suggested: Entertainment")
    description.fill("qqqq")
    expect(box).to_contain_text("Not sure enough")
    assert chosen(category) == "Choose a category"


def test_form_works_without_a_model(app, page, url, tmp_path):
    app.config["ML_MODEL_PATH"] = str(tmp_path / "none.joblib")
    description, category, box = open_form(page, url)
    description.fill("pizza")
    expect(box).to_contain_text("unavailable")
    category.select_option(label="Food")
    page.locator("#editor [name=amount]").fill("50")
    page.get_by_role("button", name="Save transaction").click()
    expect(page.locator("#editor")).to_be_hidden()


def seed_history(client):
    categories = client.get("/api/categories").get_json()["categories"]
    food = next(c["id"] for c in categories if c["name"] == "Food")
    first = date.today().replace(day=1)
    rows = [(120 + (i * 37) % 80, first - timedelta(days=i + 1), "usual meal") for i in range(40)]
    rows.append((9000, first, "B" * 120))
    for amount, day, text in rows:
        client.post("/api/transactions", json={
            "type": "expense", "amount": amount, "category_id": food,
            "date": day.isoformat(), "description": text})


def test_unusual_spending_section(app, page, url):
    page.goto(url)
    expect(page.locator("#anomalies")).to_contain_text("Not enough history yet")

    seed_history(app.test_client())
    page.set_viewport_size({"width": 360, "height": 740})
    page.reload()
    box = page.locator("#anomalies")
    expect(box).to_contain_text("₹9,000.00")
    expect(box).to_contain_text("times your usual")
    expect(box).to_contain_text("Anomaly score")
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    box.get_by_role("button", name="Review").click()
    expect(page.locator("#editor [name=amount]")).to_have_value("9000.00")
    page.locator("#editor").get_by_role("button", name="Cancel").click()

    page.locator("#period [name=period]").select_option("previous")
    expect(box).to_contain_text("Nothing unusual found")


def test_unusual_spending_failure_keeps_dashboard(page, url):
    page.route("**/api/anomalies*", lambda route: route.abort())
    page.goto(url)
    expect(page.get_by_text("Could not check for unusual spending")).to_be_visible()
    expect(page.locator("#sum-out")).to_be_visible()
    page.unroute("**/api/anomalies*")
    page.locator("#anomalies").get_by_role("button", name="Try again").click()
    expect(page.locator("#anomalies")).to_contain_text("Not enough history yet")


def test_forecast_section(app, page, url):
    page.goto(url)
    box = page.locator("#forecast")
    expect(box).to_contain_text("Not enough history to forecast")

    client = app.test_client()
    food = next(c["id"] for c in client.get("/api/categories").get_json()["categories"]
                if c["name"] == "Food")
    today = date.today()
    number = today.year * 12 + today.month - 1
    for back in range(1, 9):
        month = number - back
        client.post("/api/transactions", json={
            "type": "expense", "amount": 1000, "category_id": food,
            "date": date(month // 12, month % 12 + 1, 2).isoformat()})

    page.set_viewport_size({"width": 360, "height": 740})
    page.reload()
    expect(box).to_contain_text("about ₹1,000.00")
    expect(box).to_contain_text("Method: 3-month moving average")
    expect(box).to_contain_text("By category")
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    actual, so_far, predicted = chart_data(page, "forecast")
    assert [v for v in predicted if v is not None] == [1000]
    assert actual[-1] is None  # the forecast month has no "actual" bar


def test_forecast_failure_keeps_dashboard(page, url):
    page.route("**/api/forecast", lambda route: route.abort())
    page.goto(url)
    expect(page.get_by_text("Could not make a forecast")).to_be_visible()
    expect(page.locator("#sum-out")).to_be_visible()
    page.unroute("**/api/forecast")
    page.locator("#forecast").get_by_role("button", name="Try again").click()
    expect(page.locator("#forecast")).to_contain_text("Not enough history")


def test_insight_cards(app, page, url):
    page.goto(url)
    box = page.locator("#insights")
    expect(box).to_contain_text("nothing to report")

    client = app.test_client()
    ids = {(c["name"], c["type"]): c["id"]
           for c in client.get("/api/categories").get_json()["categories"]}
    last = date.today().replace(day=1) - timedelta(days=1)
    before = last.replace(day=1) - timedelta(days=1)
    for month, rupees in ((before, 100), (last, 900)):
        for day in (1, 2, 3):
            client.post("/api/transactions", json={
                "type": "expense", "amount": rupees, "category_id": ids["Food", "expense"],
                "date": month.replace(day=day).isoformat()})

    page.set_viewport_size({"width": 360, "height": 740})
    page.reload()
    page.locator("#period [name=period]").select_option("previous")
    expect(box).to_contain_text("Your spending increased by 800%")
    expect(box).to_contain_text("Food is your highest expense category")
    expect(box).to_contain_text("Worth a look")
    expect(box).to_contain_text("Not financial advice")
    assert page.evaluate("document.documentElement.scrollWidth") <= 360


def test_insight_failure_keeps_dashboard(page, url):
    page.route("**/api/insights*", lambda route: route.abort())
    page.goto(url)
    expect(page.get_by_text("Could not load insights")).to_be_visible()
    expect(page.locator("#sum-out")).to_be_visible()
    page.unroute("**/api/insights*")
    page.locator("#insights").get_by_role("button", name="Try again").click()
    expect(page.locator("#insights")).to_contain_text("nothing to report")


def test_assistant_setup_message(page, url):
    page.goto(url + "/assistant")
    expect(page.locator("#setup")).to_contain_text("not set up")
    page.get_by_label("I agree").check()
    expect(page.locator("#send")).to_be_disabled()


def test_assistant_conversation(app, page, url, monkeypatch):
    from app.services import llm
    app.config["AI_SETTINGS"] = {"AI_PROVIDER": "groq", "AI_API_KEY": "k",
                                 "AI_MODEL": "m", "AI_DATA_CONSENT": "yes"}
    replies = [{"content": "First <b>answer</b>."}, llm.LLMError("Provider problem."),
               {"content": "Second answer."}]
    seen = []

    def fake(settings, messages, tools, tool_choice="auto"):
        seen.append(len(messages))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(llm, "chat", fake)
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(url + "/assistant")
    box = page.locator("#messages")
    expect(page.locator("#send")).to_be_disabled()
    page.get_by_label("I agree").check()
    page.get_by_role("button", name="What is my savings rate?").click()
    expect(box).to_contain_text("First <b>answer</b>.")  # shown as text, not HTML
    expect(box).to_contain_text("No records were looked up")

    page.get_by_label("Your question").fill("And food?")
    page.get_by_label("Your question").press("Enter")
    expect(box).to_contain_text("Provider problem.")
    expect(page.get_by_label("Your question")).to_have_value("And food?")
    page.get_by_role("button", name="Send").click()
    expect(box).to_contain_text("Second answer.")
    assert seen == [2, 4, 4]  # the failed turn is not kept as context
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    page.get_by_role("button", name="Clear conversation").click()
    expect(box).to_be_empty()


def test_login_in_the_browser(app, page, url):
    from werkzeug.security import generate_password_hash

    app.config.update(PASSWORD_HASH=generate_password_hash("correct horse battery"),
                      SECRET_KEY="k" * 40)
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(url)
    expect(page).to_have_url(url + "/login")
    page.get_by_label("Password").fill("wrong")
    page.get_by_role("button", name="Log in").click()
    expect(page.get_by_role("alert")).to_have_text("Wrong password.")
    page.get_by_label("Password").fill("correct horse battery")
    page.get_by_role("button", name="Log in").click()
    expect(page.locator("#sum-out")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    page.get_by_role("button", name="Log out").click()
    expect(page).to_have_url(url + "/login")


@pytest.mark.parametrize("width", [1200, 360])
def test_navigation_links_work_on_every_page(page, url, width):
    pages = {"Dashboard": "/", "Transactions": "/transactions", "AI Assistant": "/assistant"}
    page.set_viewport_size({"width": width, "height": 740})
    nav = page.get_by_role("navigation", name="Main")
    for start in pages.values():
        for name, path in pages.items():
            page.goto(url + start)
            expect(nav.get_by_role("link")).to_have_text(list(pages))
            nav.get_by_role("link", name=name).click()
            expect(page).to_have_url(url + path)
            expect(nav.locator('[aria-current="page"]')).to_have_text(name)
            expect(page.get_by_role("heading", level=1)).to_have_text(name)
            box = nav.get_by_role("link", name="AI Assistant").bounding_box()
            assert box["x"] >= 0 and box["x"] + box["width"] <= width
            assert page.evaluate("document.documentElement.scrollWidth") <= width


def test_demo_hides_controls_that_change_things(page):
    from app.demo import create_demo_app

    server = make_server("127.0.0.1", 0, create_demo_app(proxies=0), threaded=True)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        address = f"http://127.0.0.1:{server.server_port}"
        for path in ("/", "/transactions", "/assistant"):
            page.goto(address + path)
            expect(page.get_by_text("Public demo with invented data")).to_be_visible()
            expect(page.locator("#add-button")).to_be_hidden()
        page.goto(address + "/transactions")
        expect(page.locator("#results tbody tr").first).to_be_visible()
        expect(page.get_by_role("button", name=re.compile("^(Edit|Delete):"))).to_have_count(0)
        page.goto(address + "/assistant")
        expect(page.locator("#setup")).to_contain_text("turned off in this public demo")
        expect(page.locator("#send")).to_be_disabled()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
