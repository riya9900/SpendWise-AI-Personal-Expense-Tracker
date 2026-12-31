// The chat page. The conversation lives only in this page: reloading clears it.

const messagesBox = document.getElementById("messages");
const question = document.getElementById("question");
const sendButton = document.getElementById("send");
const consent = document.getElementById("consent");
const thinking = document.getElementById("thinking");

let conversation = [];  // successful question-and-answer pairs
let ready = false;
let waiting = false;
let generation = 0;     // goes up on "Clear", so a late reply is ignored

window.refreshData = () => {};  // nothing on this page needs reloading
document.getElementById("export-button").hidden = true;

function updateButtons() {
    sendButton.disabled = waiting || !ready || !consent.checked || !question.value.trim();
    for (const chip of document.querySelectorAll("#suggestions button")) {
        chip.disabled = waiting || !ready || !consent.checked;
    }
}

function bubble(kind, text, footers = []) {
    const box = element("div", `bubble ${kind}`);
    box.append(element("small", "", kind === "user" ? "You" : kind === "error" ? "Problem" : "Assistant"),
        element("p", "", text), ...footers.map((line) => element("small", "", line)));
    messagesBox.append(box);
    box.scrollIntoView({ block: "nearest" });
    return box;
}

function footers(data) {
    const looked = data.tools_used.filter((used) => used.ok)
        .map((used) => used.month ? `${used.label} (${used.month})` : used.label);
    const first = looked.length
        ? `Records looked up: ${[...new Set(looked)].join(", ")}`
        : "No records were looked up for this answer.";
    return [first, ...data.warnings];
}

async function send(text) {
    if (waiting || !ready || !consent.checked || !text.trim()) return;
    const mine = ++generation;
    const asked = { role: "user", content: text.trim() };
    const shown = bubble("user", asked.content);
    question.value = "";
    waiting = true;
    thinking.hidden = false;
    updateButtons();
    try {
        const data = await api("/api/assistant/chat", "POST",
            { messages: [...conversation.slice(-8), asked], consent: true });
        if (mine !== generation) return;
        conversation.push(asked, { role: "assistant", content: data.reply });
        bubble("assistant", data.reply, footers(data));
    } catch (error) {
        if (mine !== generation) return;
        shown.classList.add("unsent");
        question.value = asked.content;  // so it can be sent again
        bubble("error", Object.values(error.details)[0] || error.message);
    } finally {
        if (mine === generation) {
            waiting = false;
            thinking.hidden = true;
            updateButtons();
        }
    }
}

document.getElementById("chat-form").addEventListener("submit", (event) => {
    event.preventDefault();
    send(question.value);
});
question.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        send(question.value);
    }
});
question.addEventListener("input", updateButtons);
consent.addEventListener("change", updateButtons);
document.getElementById("suggestions").addEventListener("click", (event) => {
    if (event.target.tagName === "BUTTON") send(event.target.textContent.trim());
});
document.getElementById("clear").addEventListener("click", () => {
    generation += 1;
    conversation = [];
    waiting = false;
    thinking.hidden = true;
    messagesBox.replaceChildren();
    question.value = "";
    updateButtons();
});

(async () => {
    const setup = document.getElementById("setup");
    try {
        const status = await api("/api/assistant/status");
        ready = status.ready;
        if (ready) {
            document.getElementById("provider").textContent = `${status.provider} (${status.model})`;
        } else {
            setup.textContent = [status.message, ...status.problems].join("\n");
            setup.hidden = false;
        }
    } catch (error) {
        setup.textContent = error.message;
        setup.hidden = false;
    }
    updateButtons();
})();
