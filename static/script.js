const FIX_TYPES = {
    0: "0 (No Fix)",
    1: "1 (Dead Reckoning)",
    2: "2 (2D Fix)",
    3: "3 (3D Fix)",
    4: "4 (GNSS + DR)",
    5: "5 (Time Only)"
};

function pad2(value) {
    return String(value ?? 0).padStart(2, "0");
}

function renderGpsData(obj, suffix = "") {
    document.getElementById(`hour${suffix}`).textContent = pad2(obj.hour);
    document.getElementById(`min${suffix}`).textContent = pad2(obj.min);
    document.getElementById(`sec${suffix}`).textContent = pad2(obj.sec);
    document.getElementById(`lat${suffix}`).textContent = Number(obj.lat).toFixed(6);
    document.getElementById(`lon${suffix}`).textContent = Number(obj.lon).toFixed(6);
    document.getElementById(`fixType${suffix}`).textContent = FIX_TYPES[obj.fixType] ?? obj.fixType;
}

async function fetchUpdate() {
    try {
        const response = await fetch("/getupdate");

        if (!response.ok) {
            throw new Error(`HTTP error! Status: ${response.status}`);
        }

        const obj = await response.json();
        renderGpsData(obj, "");
    } catch (error) {
        console.error("Update error:", error);
    }
}

// WebSockets
const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
const gateway = `${protocol}//${window.location.host}/ws`;
let websocket;

function initWebSocket() {
    console.log(`Connecting WebSocket to ${gateway}...`);
    websocket = new WebSocket(gateway);

    websocket.onopen = () => {
        console.log("WebSocket connected");
    };

    websocket.onmessage = (event) => {
        try {
            const obj = JSON.parse(event.data);
            renderGpsData(obj, "-ws");
        } catch (error) {
            console.error("Invalid WebSocket JSON:", error);
        }
    };

    websocket.onclose = () => {
        console.warn("WebSocket closed — retrying in 3s...");
        setTimeout(initWebSocket, 3000);
    };

    websocket.onerror = (error) => {
        console.error("WebSocket error:", error);
        websocket.close();
    };
}

window.addEventListener("DOMContentLoaded", () => {
    const button = document.getElementById("updateBtn");
    button.addEventListener("click", fetchUpdate);

    initWebSocket();
    fetchUpdate();
});