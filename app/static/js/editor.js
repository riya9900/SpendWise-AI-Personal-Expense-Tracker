// The add, edit and delete dialogs.
// Each page sets window.refreshData so it can reload after a change.

const editor = document.getElementById("editor");
const form = document.getElementById("editor-form");
const confirmBox = document.getElementById("confirm");
const saveButton = document.getElementById("save-button");
const deleteButton = document.getElementById("delete-button");

let categories = [];
let editingId = null;     // null means we are adding
let deletingId = null;
let busy = false;         // true while waiting for the server

let toastTimer;
function toast(message, isError = false) {
    const box = document.getElementById("toast");
    box.textContent = message;
    box.className = isError ? "show error-toast" : "show";
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { box.className = ""; }, 6000);
}

async function loadCategories() {
    if (categories.length === 0) {
        categories = (await api("/api/categories")).categories;
    }
    return categories;
}

// Only offer categories that match the chosen type.
function fillCategorySelect(selected = "") {
    const select = form.elements.category_id;
    const type = form.elements.type.value;
    select.replaceChildren(new Option("Choose a category", ""));
    for (const category of categories.filter((c) => c.type === type)) {
        select.add(new Option(category.name, category.id));
    }
    select.value = String(selected);
}

function showErrors(errors, message) {
    const others = [];
    for (const slot of form.querySelectorAll("[data-error]")) slot.textContent = "";
    for (const input of form.querySelectorAll("[aria-invalid]")) input.removeAttribute("aria-invalid");

    for (const [field, text] of Object.entries(errors)) {
        const slot = form.querySelector(`[data-error="${field}"]`);
        if (!slot) {
            others.push(`${field}: ${text}`);
            continue;
        }
        slot.textContent = text;
        const input = form.querySelector(`[name="${field}"]`);
        if (input) input.setAttribute("aria-invalid", "true");
    }

    const banner = document.getElementById("form-error");
    banner.textContent = [message, ...others].filter(Boolean).join(" ");
    banner.hidden = !banner.textContent;
    form.querySelector("[aria-invalid]")?.focus();
}

function openEditor(item) {
    editingId = item ? item.id : null;
    form.reset();
    showErrors({});
    document.getElementById("editor-title").textContent = item ? "Edit transaction" : "Add transaction";
    if (item) {
        form.elements.type.value = item.type;
        form.elements.amount.value = item.amount;
        form.elements.date.value = item.date;
        form.elements.description.value = item.description;
        form.elements.payment_method.value = item.payment_method || "";
    } else {
        form.elements.date.value = today();
    }
    fillCategorySelect(item ? item.category_id : "");
    resetSuggestion(Boolean(item));
    editor.showModal();
    form.elements.amount.focus();
}

let opening = false;
async function startEditor(id) {
    if (opening || editor.open) return;
    opening = true;
    try {
        await loadCategories();
        // Fetch the latest copy in case it changed in another tab.
        openEditor(id === undefined ? null : await api(`/api/transactions/${id}`));
    } catch (error) {
        toast(error.message, true);
        if (error.status === 404) window.refreshData();
    } finally {
        opening = false;
    }
}

function editTransaction(id) {
    startEditor(id);
}

async function save(event) {
    event.preventDefault();
    if (busy) return;

    const values = Object.fromEntries(new FormData(form));
    values.amount = values.amount.trim();
    const errors = validateForm(values, categories);
    // A half-typed date reads as empty, which validateForm also rejects.
    showErrors(errors);
    if (Object.keys(errors).length) return;

    values.category_id = Number(values.category_id);
    cancelSuggestion();  // a late reply must not change the form now
    const adding = editingId === null;
    busy = true;
    saveButton.disabled = true;
    saveButton.textContent = "Saving...";
    try {
        const saved = adding
            ? await api("/api/transactions", "POST", values)
            : await api(`/api/transactions/${editingId}`, "PUT", values);
        editor.close();
        toast(adding ? "Transaction added." : "Transaction updated.");
        window.refreshData(saved.id);
    } catch (error) {
        if (error.status === 0) {
            showErrors({}, "No reply from the server, so we cannot tell if this was saved. " +
                "Check the list before trying again.");
        } else {
            showErrors(error.details, error.message);
        }
    } finally {
        busy = false;
        saveButton.disabled = false;
        saveButton.textContent = "Save transaction";
    }
}

function confirmDelete(item) {
    deletingId = item.id;
    document.getElementById("confirm-text").textContent = describe(item);
    document.getElementById("confirm-error").hidden = true;
    confirmBox.showModal();
}

async function remove() {
    if (busy) return;
    busy = true;
    deleteButton.disabled = true;
    try {
        await api(`/api/transactions/${deletingId}`, "DELETE");
        confirmBox.close();
        toast("Transaction deleted.");
        window.refreshData();
    } catch (error) {
        const banner = document.getElementById("confirm-error");
        banner.textContent = error.message;
        banner.hidden = false;
        if (error.status === 404) window.refreshData();
    } finally {
        busy = false;
        deleteButton.disabled = false;
    }
}

document.getElementById("add-button").addEventListener("click", () => startEditor());
form.addEventListener("submit", save);
form.addEventListener("change", (event) => {
    if (event.target.name === "type") fillCategorySelect();
});
deleteButton.addEventListener("click", remove);
for (const dialog of [editor, confirmBox]) {
    dialog.querySelector("[data-close]").addEventListener("click", () => {
        if (!busy) dialog.close();
    });
    dialog.addEventListener("cancel", (event) => {  // the Esc key
        if (busy) event.preventDefault();
    });
}
