// Download the CSV. Using fetch lets us show an error instead of saving it.

const exportButton = document.getElementById("export-button");

async function downloadCsv(query) {
    exportButton.disabled = true;
    try {
        const response = await fetch(`/api/export/csv?${query}`);
        if (!response.ok) {
            const data = await response.json();
            const details = Object.values(data.details || {}).join(" ");
            throw new Error(details || data.error);
        }
        const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition"));
        const link = document.createElement("a");
        link.href = URL.createObjectURL(await response.blob());
        link.download = name ? name[1] : "spendwise-transactions.csv";
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 1000);
        toast("CSV download started.");
    } catch (error) {
        toast(`Could not export. ${error.message}`, true);
    } finally {
        exportButton.disabled = false;
    }
}
