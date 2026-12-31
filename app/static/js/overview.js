// The Dashboard page. Every figure and chart comes from the database
// through the API, for the period chosen at the top.

const overview = document.getElementById("overview");
const overviewState = document.getElementById("load-state");
const periodForm = document.getElementById("period");
const periodError = document.getElementById("period-error");
let latestRequest = 0;
let shown = null;  // the period whose figures are on screen

function monthRange(monthsBack) {
    const [year, month] = today().split("-").map(Number);
    const first = new Date(year, month - 1 - monthsBack, 1);
    const prefix = `${first.getFullYear()}-${String(first.getMonth() + 1).padStart(2, "0")}`;
    const days = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
    return { start_date: `${prefix}-01`, end_date: `${prefix}-${days}` };
}

function chosenPeriod() {
    const { period, start_date, end_date } = periodForm.elements;
    if (period.value !== "custom") {
        return monthRange(period.value === "previous" ? 1 : 0);
    }
    return { start_date: start_date.value, end_date: end_date.value };
}

function rangeText(period) {
    return `${formatDate(period.start_date)} to ${formatDate(period.end_date)}`;
}

function changeText(change, previous) {
    const when = rangeText(previous);
    if (change.difference_paise === 0) return `Same as ${when}`;
    const direction = change.difference_paise > 0 ? "Up" : "Down";
    const percent = change.percent === null ? "" : ` (${Math.abs(change.percent)}%)`;
    return `${direction} ${formatPaise(Math.abs(change.difference_paise))}${percent} from ${when}`;
}

function showSummary(data) {
    const current = data.current;
    document.getElementById("period-title").textContent = rangeText(current);
    document.getElementById("sum-in").textContent = formatPaise(current.income_paise);
    document.getElementById("sum-out").textContent = formatPaise(current.expense_paise);
    document.getElementById("sum-net").textContent = formatPaise(current.net_paise);
    for (const name of ["income", "expense", "net"]) {
        document.getElementById(`change-${name}`).textContent =
            data.changes ? changeText(data.changes[name], data.previous) : "";
    }
    const rate = data.savings_rate;
    document.getElementById("savings-rate").textContent = rate === null ? "–" : `${rate}%`;
    document.getElementById("savings-note").textContent = rate === null
        ? "Needs some income in this period"
        : "Net balance as a share of income";
}

function showMonthlyTable(months) {
    const table = element("table", "plain");
    const head = table.createTHead().insertRow();
    for (const title of ["Month", "Income", "Expense"]) {
        head.append(element("th", title === "Month" ? "" : "number", title));
    }
    const body = table.createTBody();
    for (const month of months) {
        body.insertRow().append(
            element("td", "", formatMonth(month.month)),
            element("td", "number", formatPaise(month.income_paise)),
            element("td", "number", formatPaise(month.expense_paise)),
        );
    }
    document.getElementById("monthly-table").replaceChildren(table);
}

function showRecent(found, hasTransactions) {
    const recent = document.getElementById("recent");
    if (found.length) {
        recent.replaceChildren(buildTable(found.slice(0, 5), false));
    } else if (hasTransactions) {
        recent.replaceChildren(emptyState("Nothing in this period",
            "Choose another period, or add a transaction.", "Add transaction", () => startEditor()));
    } else {
        recent.replaceChildren(emptyState("No transactions yet", "Add your first expense or income.",
            "Add your first transaction", () => startEditor()));
    }
}

async function loadOverview(savedId) {
    const request = ++latestRequest;
    const period = shown || monthRange(0);
    const query = new URLSearchParams(period);
    exportButton.disabled = true;
    overviewState.hidden = false;
    overviewState.className = "state";
    overviewState.textContent = "Loading...";
    overview.setAttribute("aria-busy", "true");

    let data;
    try {
        data = await Promise.all([
            api(`/api/analytics/summary?${query}`),
            api(`/api/analytics/categories?${query}`),
            api(`/api/analytics/monthly?end_month=${period.end_date.slice(0, 7)}&months=12`),
            api(`/api/transactions?${query}`),
        ]);
    } catch (error) {
        if (request !== latestRequest) return;
        overview.hidden = true;  // never leave old figures on screen
        overviewState.className = "state error";
        overviewState.replaceChildren(emptyState("Could not load your dashboard",
            error.message, "Try again", () => loadOverview()));
        return;
    }
    if (request !== latestRequest) return;  // a newer choice is loading

    const [summary, categories, monthly, list] = data;
    overviewState.hidden = true;
    overview.hidden = false;
    overview.removeAttribute("aria-busy");
    showSummary(summary);
    showRecent(list.transactions, summary.has_transactions);
    showMonthlyTable(monthly.months);
    drawMonthly(monthly.months);
    drawCategories(categories.categories);
    loadInsights(period);
    loadAnomalies(period);
    loadForecast();
    exportButton.disabled = list.count === 0;

    if (typeof savedId === "number" && !list.transactions.some((item) => item.id === savedId)) {
        toast("Saved. It is outside the period shown.");
    }
}

function applyPeriod() {
    const period = chosenPeriod();
    let problem = "";
    if (!period.start_date || !period.end_date) {
        problem = "Choose both a from date and a to date.";
    } else if (period.start_date > period.end_date) {
        problem = "The from date cannot be after the to date.";
    }
    periodError.textContent = problem;
    periodError.hidden = !problem;
    if (problem) return;
    shown = period;
    loadOverview();
}

periodForm.elements.period.addEventListener("change", () => {
    const custom = periodForm.elements.period.value === "custom";
    for (const node of periodForm.querySelectorAll(".custom")) node.hidden = !custom;
    periodError.hidden = true;
    if (!custom) applyPeriod();
});
periodForm.addEventListener("submit", (event) => {
    event.preventDefault();
    applyPeriod();
});
exportButton.addEventListener("click", () => downloadCsv(new URLSearchParams(shown)));

window.refreshData = loadOverview;
shown = monthRange(0);
loadOverview();
