// The three charts, drawn with Chart.js from the numbers the server sends.

const COLOURS = ["#0f4c5c", "#f2b134", "#a8323e", "#12704a", "#5b6abf",
    "#d9734e", "#3b9ab2", "#8e5a9f", "#7a8b3c", "#8a9ba3"];
const charts = {};
const monthFormat = new Intl.DateTimeFormat("en-IN", { month: "short", year: "numeric" });

function formatMonth(text) {
    const [year, month] = text.split("-").map(Number);
    const date = new Date(2000, month - 1, 1);
    date.setFullYear(year);
    return monthFormat.format(date);
}

// Draw a chart, or show a message when there is nothing to draw.
function drawChart(name, hasData, emptyText, config) {
    charts[name]?.destroy();
    delete charts[name];
    const canvas = document.getElementById(`${name}-chart`);
    const message = document.getElementById(`${name}-empty`);
    const missing = typeof Chart === "undefined";
    message.hidden = hasData && !missing;
    message.textContent = missing ? "The chart library did not load. The figures are still correct." : emptyText;
    canvas.parentElement.hidden = !hasData || missing;
    if (hasData && !missing) {
        config.options = {
            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            ...config.options,
        };
        charts[name] = new Chart(canvas, config);
    }
}

const moneyTooltip = {
    callbacks: {
        label: (item) => `${item.dataset.label || item.label}: ${formatPaise(Math.round(item.raw * 100))}`,
    },
};

const moneyAxis = {
    beginAtZero: true,
    ticks: { callback: (value) => `₹${new Intl.NumberFormat("en-IN", { notation: "compact" }).format(value)}` },
};

function drawMonthly(months) {
    const lastSix = months.slice(-6);
    const rupees = (list, key) => list.map((m) => m[key] / 100);
    const range = (list) => `Whole months, ${formatMonth(list[0].month)} to ` +
        `${formatMonth(list.at(-1).month)}. A month with no records shows ₹0.`;
    document.getElementById("bar-note").textContent = range(lastSix);
    document.getElementById("trend-note").textContent = range(months);

    drawChart("bar", lastSix.some((m) => m.income_paise || m.expense_paise),
        "No transactions in these months.", {
            type: "bar",
            data: {
                labels: lastSix.map((m) => formatMonth(m.month)),
                datasets: [
                    { label: "Income", data: rupees(lastSix, "income_paise"), backgroundColor: "#12704a" },
                    { label: "Expense", data: rupees(lastSix, "expense_paise"), backgroundColor: "#a8323e" },
                ],
            },
            options: { scales: { y: moneyAxis }, plugins: { tooltip: moneyTooltip } },
        });

    drawChart("trend", months.some((m) => m.expense_paise), "No expenses in these months.", {
        type: "line",
        data: {
            labels: months.map((m) => formatMonth(m.month)),
            datasets: [{
                label: "Expense",
                data: rupees(months, "expense_paise"),
                borderColor: "#0f4c5c",
                backgroundColor: "#0f4c5c",
            }],
        },
        options: { scales: { y: moneyAxis }, plugins: { legend: { display: false }, tooltip: moneyTooltip } },
    });
}

function drawCategories(categories) {
    drawChart("category", categories.length > 0, "No expenses in this period.", {
        type: "doughnut",
        data: {
            labels: categories.map((c) => c.category),
            datasets: [{
                data: categories.map((c) => c.amount_paise / 100),
                backgroundColor: COLOURS,
            }],
        },
        options: { plugins: { legend: { display: false }, tooltip: moneyTooltip } },
    });

    const list = document.getElementById("category-list");
    list.replaceChildren();
    categories.forEach((c, index) => {
        const item = element("li");
        const swatch = element("span", "swatch");
        swatch.style.background = COLOURS[index % COLOURS.length];
        item.append(swatch, element("span", "", c.category),
            element("strong", "", `${formatPaise(c.amount_paise)} (${c.percent}%)`));
        list.append(item);
    });
}
