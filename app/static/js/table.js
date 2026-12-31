// Build the transaction table. Text is added with textContent only, so a
// description such as "<b>hi</b>" is shown as text and never run as HTML.

function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

function iconButton(icon, label, onClick) {
    const button = element("button", "icon-button");
    button.type = "button";
    button.setAttribute("aria-label", label);
    button.title = label;
    button.innerHTML = `<svg class="icon" aria-hidden="true"><use href="#${icon}"/></svg>`;
    button.addEventListener("click", onClick);
    return button;
}

function describe(item) {
    return `${item.type === "income" ? "Income" : "Expense"} of ${formatPaise(item.amount_paise)}, ` +
        `${item.category}, ${formatDate(item.date)}` +
        (item.description ? ` (${item.description})` : "");
}

function buildTable(transactions, withActions) {
    const table = element("table");
    const headings = ["Date", "Description", "Category", "Type", "Amount"];
    if (withActions) headings.push("Actions");

    const headRow = table.createTHead().insertRow();
    for (const heading of headings) {
        const cell = element("th", heading === "Amount" ? "number" : "", heading);
        cell.scope = "col";
        headRow.append(cell);
    }

    const body = table.createTBody();
    for (const item of transactions) {
        const row = body.insertRow();
        row.dataset.id = item.id;
        const description = element("td", "description", item.description || "No description");
        if (item.payment_method) description.append(element("small", "", item.payment_method));
        const sign = item.type === "income" ? "+" : "−";

        row.append(
            element("td", "date", formatDate(item.date)),
            description,
            element("td", "category", item.category),
        );
        const type = element("td", "type");
        type.append(element("span", `tag ${item.type}`, item.type === "income" ? "Income" : "Expense"));
        row.append(type, element("td", `number amount ${item.type}`, `${sign} ${formatPaise(item.amount_paise)}`));

        if (withActions) {
            const actions = element("td", "actions");
            const name = describe(item);
            actions.append(
                iconButton("i-edit", `Edit: ${name}`, () => editTransaction(item.id)),
                iconButton("i-trash", `Delete: ${name}`, () => confirmDelete(item)),
            );
            row.append(actions);
        }
    }
    return table;
}

function emptyState(title, text, buttonLabel, onClick) {
    const box = element("div", "empty");
    box.append(element("h3", "", title), element("p", "", text));
    const button = element("button", "button", buttonLabel);
    button.type = "button";
    button.addEventListener("click", onClick);
    box.append(button);
    return box;
}
