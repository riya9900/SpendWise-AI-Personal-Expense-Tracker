// The "Smart Financial Insights" cards on the dashboard.

let insightRequest = 0;
const SEVERITY_LABELS = { attention: "Worth a look", positive: "Good sign", info: "For information" };

function insightCard(item) {
    const card = element("li", `insight ${item.severity}`);
    card.append(element("small", "insight-label", SEVERITY_LABELS[item.severity]),
        element("h3", "", item.title),
        element("p", "", item.description));
    return card;
}

async function loadInsights(period) {
    const request = ++insightRequest;
    const box = document.getElementById("insights");
    const month = period.end_date.slice(0, 7);
    if (month > today().slice(0, 7)) {
        box.replaceChildren(element("p", "", "That month has not started yet, so there are no insights."));
        return;
    }
    box.replaceChildren(element("p", "muted", "Reading your records..."));

    let data;
    try {
        data = await api(`/api/insights?month=${month}`);
    } catch (error) {
        if (request !== insightRequest) return;
        box.replaceChildren(emptyState("Could not load insights",
            error.message, "Try again", () => loadInsights(period)));
        return;
    }
    if (request !== insightRequest) return;

    const parts = [element("p", "muted", `For ${data.period.text}${data.period.in_progress ? " (month in progress)" : ""}.`)];
    if (data.status === "no_data") {
        parts.push(element("p", "", "No transactions in this month yet, so there is nothing to report."));
    } else {
        const list = element("ul", "insight-grid");
        list.append(...data.insights.map(insightCard));
        parts.push(list);
    }
    parts.push(...data.notes.map((note) => element("p", "muted", note)),
        element("p", "muted", data.disclaimer));
    box.replaceChildren(...parts);
}
