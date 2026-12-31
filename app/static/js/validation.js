// Quick checks in the browser. The server checks everything again.

function validateForm(values, categories) {
    const errors = {};
    const amount = values.amount;

    if (amount === "") {
        errors.amount = "Enter an amount.";
    } else if (!/^[0-9]+(\.[0-9]{1,2})?$/.test(amount)) {
        errors.amount = "Use digits only, with at most 2 decimal places (no commas).";
    } else if (Number(amount) <= 0) {
        errors.amount = "Amount must be greater than 0.";
    } else if (Number(amount) > 100000000) {
        errors.amount = "Amount cannot be more than 100000000.";
    }

    const category = categories.find((c) => String(c.id) === values.category_id);
    if (!category || category.type !== values.type) {
        errors.category_id = "Choose a category.";
    }

    if (!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(values.date) || values.date.startsWith("0000")) {
        errors.date = "Enter a complete, real date.";
    }
    return errors;
}
