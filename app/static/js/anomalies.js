// The "Unusual spending" section of the dashboard. It loads on its own, so a
// problem here never hides the rest of the dashboard.

let anomalyRequest = 0;

function anomalyItem(item) {
    const entry = element("li");
    const top = element("div", "anomaly-top");
    top.append(element("strong", "", item.description || "No description"),
        element("strong", "amount expense", formatPaise(item.amount_paise)));
    const reasons = element("ul", "reasons");
    for (const reason of item.reasons) reasons.append(element("li", "", reason));
    const bottom = element("div", "anomaly-top");
    const review = element("button", "button", "Review");
    review.type = "button";
    review.setAttribute("aria-label", `Review: ${describe(item)}`);
    review.addEventListener("click", () => startEditor(item.id));
    bottom.append(element("small", "muted", `Anomaly score ${item.score.toFixed(2)}`), review);
    entry.append(top,
        element("p", "muted", `${item.category}, ${formatDate(item.date)}`),
        reasons, bottom);
    return entry;
}

async function loadAnomalies(period) {
    const request = ++anomalyRequest;
    const box = document.getElementById("anomalies");
    box.replaceChildren(element("p", "muted", "Checking your spending..."));

    let data;
    try {
        data = await api(`/api/anomalies?${new URLSearchParams(period)}`);
    } catch (error) {
        if (request !== anomalyRequest) return;
        box.replaceChildren(emptyState("Could not check for unusual spending",
            error.message, "Try again", () => loadAnomalies(period)));
        return;
    }
    if (request !== anomalyRequest) return;

    if (data.status === "insufficient_data") {
        box.replaceChildren(element("p", "",
            `Not enough history yet. This needs at least ${data.required_expenses} expenses on ` +
            `${data.required_days} different days. You have ${data.expense_count} ` +
            `expenses on ${data.distinct_days} days.`));
    } else if (data.count === 0) {
        box.replaceChildren(element("p", "", "Nothing unusual found in this period."));
    } else {
        const list = element("ul", "anomaly-list");
        list.append(...data.anomalies.map(anomalyItem));
        box.replaceChildren(list);
    }
}
