// One place for talking to the Flask API.

class ApiError extends Error {
    constructor(message, status, details) {
        super(message);
        this.status = status;              // 0 means no usable reply arrived
        this.details = details || {};      // one message per wrong field
    }
}

async function api(path, method = "GET", body) {
    const options = { method };
    if (body !== undefined) {
        options.headers = { "Content-Type": "application/json" };
        options.body = JSON.stringify(body);
    }

    let response;
    let data;
    try {
        response = await fetch(path, options);
        data = await response.json();
    } catch (error) {
        throw new ApiError("No reply from the server. Check that the app is running.", 0);
    }
    if (response.status === 401) window.location.assign("/login");  // session ended
    // fetch() does not fail on 400 or 500, so we must check ourselves.
    if (!response.ok) {
        throw new ApiError(data.error || "The request failed.", response.status, data.details);
    }
    return data;
}
