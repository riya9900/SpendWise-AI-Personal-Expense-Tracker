// The Transactions page: filters, table and totals.

const filters = document.getElementById("filters");
const results = document.getElementById("results");
const loadState = document.getElementById("load-state");
const resultCount = document.getElementById("result-count");
let latestRequest = 0;

function currentQuery() {
    const query = new URLSearchParams();
    for (const [name, value] of new FormData(filters)) {
        if (value.trim() !== "") query.set(name, value.trim());
    }
    return query;
}

function showProblem(message) {
    exportButton.disabled = true;
    results.replaceChildren();
    resultCount.textContent = "";
    for (const id of ["sum-in", "sum-out", "sum-net"]) {
        document.getElementById(id).textContent = "–";  // never show stale totals
    }
    loadState.hidden = false;
    loadState.className = "state error";
    loadState.replaceChildren(emptyState("Could not load transactions", message, "Try again", () => load()));
}

async function load(savedId) {
    const request = ++latestRequest;
    const query = currentQuery();
    loadState.hidden = false;
    loadState.className = "state";
    loadState.textContent = "Loading...";

    let found;
    try {
        found = (await api(`/api/transactions?${query}`)).transactions;
    } catch (error) {
        if (request !== latestRequest) return;
        const details = Object.values(error.details || {}).join(" ");
        showProblem(details || error.message);
        return;
    }
    // A newer search has started, so ignore this older answer.
    if (request !== latestRequest) return;

    loadState.hidden = true;
    showTotals(found);
    exportButton.disabled = found.length === 0;
    const filtered = [...query].length > 0;
    resultCount.textContent = `${found.length} ${found.length === 1 ? "transaction" : "transactions"}` +
        (filtered ? " match your filters" : "");

    if (found.length) {
        results.replaceChildren(buildTable(found, true));
    } else if (filtered) {
        results.replaceChildren(emptyState("Nothing matches", "Try a different search or date range.",
            "Clear all filters", () => filters.reset()));
    } else {
        results.replaceChildren(emptyState("No transactions yet", "Add your first expense or income.",
            "Add your first transaction", () => startEditor()));
    }

    if (typeof savedId === "number" && !found.some((item) => item.id === savedId)) {
        toast("Saved. It is hidden by your current filters.");
    }
}

function fillCategoryFilter() {
    const select = filters.elements.category_id;
    const type = filters.elements.type.value;
    const chosen = select.value;
    select.replaceChildren(new Option("All categories", ""));
    for (const category of categories.filter((c) => !type || c.type === type)) {
        // "Other" exists for both types, so say which one it is.
        const label = type ? category.name : `${category.name} (${category.type})`;
        select.add(new Option(label, category.id));
    }
    select.value = chosen;
    if (select.selectedIndex < 0) select.value = "";
}

let typingTimer;
filters.addEventListener("input", (event) => {
    if (event.target.name === "type") fillCategoryFilter();
    clearTimeout(typingTimer);
    // Wait until typing pauses instead of asking on every key.
    typingTimer = setTimeout(load, event.target.name === "q" ? 300 : 0);
});
filters.addEventListener("submit", (event) => event.preventDefault());
filters.addEventListener("reset", () => {
    clearTimeout(typingTimer);
    // The fields are cleared just after this event, so wait a moment.
    setTimeout(() => { fillCategoryFilter(); load(); });
});

window.refreshData = load;
// The download uses whatever filters are on screen when you click.
exportButton.addEventListener("click", () => downloadCsv(currentQuery()));
loadCategories().then(fillCategoryFilter).catch((error) => toast(error.message, true));
load();
