// Category suggestions from the ML model in the add/edit form.
// The model only suggests: a category the user picked is never replaced.

const categorySelect = form.elements.category_id;
const suggestionBox = document.getElementById("suggestion");
const suggestionText = document.getElementById("suggestion-text");
const suggestionMeter = document.getElementById("suggestion-meter");
const useButton = document.getElementById("suggestion-use");

let pickedByUser = false;  // then we only offer, never change
let autoFilled = "";       // category id we put in the list ourselves
let offered = "";
let suggestionTimer;
let suggestionRequest = 0;

function showSuggestion(text, { confidence = null, offer = "", busy = false } = {}) {
    suggestionBox.hidden = !text;
    suggestionBox.classList.toggle("busy", busy);
    suggestionText.textContent = text;
    suggestionMeter.hidden = confidence === null;
    if (confidence !== null) suggestionMeter.value = confidence;
    useButton.hidden = !offer;
    useButton.textContent = offer;
}

function cancelSuggestion() {
    clearTimeout(suggestionTimer);
    suggestionRequest += 1;  // replies already on their way are ignored
    showSuggestion("");
}

function resetSuggestion(editing) {
    cancelSuggestion();
    pickedByUser = editing;  // a saved category counts as your choice
    autoFilled = "";
}

// Wait until typing stops, so we do not send a request for every key.
function scheduleSuggestion(delay = 600) {
    cancelSuggestion();
    // Our earlier choice belonged to the earlier text.
    if (autoFilled && categorySelect.value === autoFilled) categorySelect.value = "";
    autoFilled = "";
    const description = form.elements.description.value.trim();
    if (form.elements.type.value !== "expense" || description.length < 3) return;
    suggestionTimer = setTimeout(() => askForSuggestion(description), delay);
}

async function askForSuggestion(description) {
    const request = ++suggestionRequest;
    showSuggestion("Looking for a suggestion...", { busy: true });
    let result;
    try {
        result = await api("/api/ml/predict-category", "POST", { description });
    } catch (error) {
        if (request === suggestionRequest) {
            showSuggestion("Suggestions are unavailable right now. Choose a category yourself.");
        }
        return;
    }
    if (request !== suggestionRequest) return;  // the text has changed since

    if (!result.suggestion_available) {
        showSuggestion("Not sure enough to suggest a category. Please choose one.");
        return;
    }
    const id = String(result.category_id);
    const percent = Math.round(result.confidence * 100);
    let text = `Suggested: ${result.category} (${percent}% confidence)`;
    let offer = "";
    offered = id;
    if (!pickedByUser) {
        categorySelect.value = id;
        autoFilled = id;
        text += ". Change it if this is wrong.";
    } else if (categorySelect.value !== id) {
        offer = `Use ${result.category}`;
    }
    showSuggestion(text, { confidence: result.confidence, offer });
}

form.elements.description.addEventListener("input", () => scheduleSuggestion());
categorySelect.addEventListener("change", () => {
    pickedByUser = categorySelect.value !== "";
    autoFilled = "";
    useButton.hidden = true;
});
form.addEventListener("change", (event) => {
    if (event.target.name !== "type") return;  // editor.js has refilled the list
    pickedByUser = false;
    autoFilled = "";
    scheduleSuggestion(0);
});
useButton.addEventListener("click", () => {
    categorySelect.value = offered;
    pickedByUser = true;
    autoFilled = "";
    useButton.hidden = true;
});
editor.addEventListener("close", cancelSuggestion);
