// Show money and dates the way people read them in India.

const rupeeFormat = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
const dateFormat = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" });

function formatPaise(paise) {
    return rupeeFormat.format(paise / 100);
}

function formatDate(text) {
    const [year, month, day] = text.split("-").map(Number);
    const date = new Date(2000, month - 1, day);
    date.setFullYear(year);
    return dateFormat.format(date);
}

// Today on this computer, as YYYY-MM-DD.
function today() {
    const now = new Date();
    const two = (number) => String(number).padStart(2, "0");
    return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

// Add up whole paise, so there are no decimal rounding errors.
function totals(transactions) {
    const sum = { income: 0, expense: 0 };
    for (const item of transactions) {
        sum[item.type] += item.amount_paise;
    }
    return sum;
}

function showTotals(transactions) {
    const sum = totals(transactions);
    document.getElementById("sum-in").textContent = formatPaise(sum.income);
    document.getElementById("sum-out").textContent = formatPaise(sum.expense);
    document.getElementById("sum-net").textContent = formatPaise(sum.income - sum.expense);
}
