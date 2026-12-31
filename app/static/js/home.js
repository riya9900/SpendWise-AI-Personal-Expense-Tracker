// Ask the backend if it is healthy and show the answer on the page.
async function showStatus() {
    const status = document.getElementById("status");
    try {
        const response = await fetch("/api/health");
        const data = await response.json();
        if (data.database === "ok") {
            status.textContent = "App and database are working.";
            status.className = "ok";
        } else {
            status.textContent = "Database is not ready. Run the init-db command.";
            status.className = "error";
        }
    } catch (error) {
        status.textContent = "Could not reach the server.";
        status.className = "error";
    }
}

showStatus();
