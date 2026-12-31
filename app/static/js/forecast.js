// The "Next month's forecast" section. Actual and predicted money are always
// labelled and drawn differently.

let forecastRequest = 0;

function forecastTable(headings, rows) {
    const table = element("table", "plain");
    const head = table.createTHead().insertRow();
    headings.forEach((title, i) => head.append(element("th", i ? "number" : "", title)));
    const body = table.createTBody();
    for (const cells of rows) {
        const row = body.insertRow();
        cells.forEach((text, i) => row.append(element("td", i ? "number" : "", text)));
    }
    return table;
}

function difference(item) {
    if (item.difference_paise === 0) return "Same";
    const word = item.difference_paise > 0 ? "higher" : "lower";
    const percent = item.percent === null ? "" : ` (${Math.abs(item.percent)}%)`;
    return `${formatPaise(Math.abs(item.difference_paise))}${percent} ${word}`;
}

function drawForecastChart(data) {
    const labels = [...data.history.map((m) => m.month), data.current_month.month, data.target_month];
    const unique = [...new Set(labels)].sort();
    const past = new Map(data.history.filter((m) => m.recorded).map((m) => [m.month, m.expense_paise / 100]));
    const only = (month, value) => unique.map((m) => (m === month ? value : null));

    drawChart("forecast", Boolean(data.forecast), "", {
        type: "bar",
        data: {
            labels: unique.map(formatMonth),
            datasets: data.forecast ? [
                { label: "Actual", data: unique.map((m) => past.get(m) ?? null), backgroundColor: "#0f4c5c" },
                { label: "This month so far (actual)", data: only(data.current_month.month, data.current_month.expense_paise / 100), backgroundColor: "#8a9ba3" },
                { label: "Forecast (not spent)", data: only(data.target_month, data.forecast.predicted_paise / 100), backgroundColor: "#fdf0d5", borderColor: "#b97d0a", borderWidth: 2, borderDash: [5, 4] },
            ] : [],
        },
        options: {
            scales: { x: { stacked: true, ticks: { autoSkip: false, maxRotation: 90 } }, y: moneyAxis },
            plugins: { tooltip: moneyTooltip },
        },
    });
}

function showForecast(data) {
    const box = document.getElementById("forecast");
    drawForecastChart(data);
    if (data.status !== "ok") {
        const parts = [element("p", "", `Not enough history to forecast. ${data.message}`)];
        parts.push(...data.notes.map((note) => element("p", "muted", note)));
        box.replaceChildren(...parts);
        return;
    }

    const { forecast, model } = data;
    const headline = element("p", "forecast-value");
    headline.append(element("span", "", `Predicted expenses for ${formatMonth(data.target_month)}`),
        element("strong", "", `about ${formatPaise(forecast.predicted_paise)}`),
        element("span", "", `Typical-error range: ${formatPaise(forecast.low_paise)} to ${formatPaise(forecast.high_paise)}`));

    const test = model.evaluation;
    let accuracy = "This method has not been tested on your data yet: there is too little history.";
    if (test.mae_paise !== null) {
        accuracy = `Tested on ${test.test_months} past month(s): wrong by ${formatPaise(test.mae_paise)} on average (MAE).`;
        if (model.key !== "last3") accuracy += ` The simple moving average was wrong by ${formatPaise(test.baseline_mae_paise)}.`;
        if (test.status === "limited") accuracy += " So few months is only a rough guide.";
    }

    const parts = [headline,
        element("p", "", `Method: ${model.name}. ${model.why}`),
        element("p", "", accuracy),
        element("p", "muted", `${forecast.range_basis} Based on finished months up to ${formatMonth(data.data_through)}.`),
        forecastTable(["Compared with", "Actual", "Forecast is"],
            data.comparisons.map((c) => [c.label, formatPaise(c.amount_paise), difference(c)]))];

    if (data.categories.length) {
        parts.push(element("h3", "", "By category"),
            element("p", "muted", "3-month averages for categories you use often. They need not add up to the total."),
            forecastTable(["Category", "Forecast", "Past average error"], data.categories.map((c) => [
                c.category, formatPaise(c.predicted_paise),
                c.mae_paise === null ? "Not tested" : formatPaise(c.mae_paise)])));
    } else {
        parts.push(element("p", "muted", "Category forecasts need at least 6 finished months, with the category used in 3 of the latest 6."));
    }
    if (data.notes.length) {
        const notes = element("ul", "reasons");
        for (const note of data.notes) notes.append(element("li", "", note));
        parts.push(element("h3", "", "Keep in mind"), notes);
    }
    box.replaceChildren(...parts);
}

async function loadForecast() {
    const request = ++forecastRequest;
    const box = document.getElementById("forecast");
    box.replaceChildren(element("p", "muted", "Working out the forecast..."));
    let data;
    try {
        data = await api("/api/forecast");
    } catch (error) {
        if (request !== forecastRequest) return;
        drawChart("forecast", false, "", {});
        document.getElementById("forecast-empty").hidden = true;
        box.replaceChildren(emptyState("Could not make a forecast",
            error.message, "Try again", loadForecast));
        return;
    }
    if (request === forecastRequest) showForecast(data);
}
