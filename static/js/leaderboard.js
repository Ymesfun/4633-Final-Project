
const API_URL = "/api/v1/scores/leaderboard/";
const REFRESH_INTERVAL = 5000;

const challengeInput = document.getElementById("challenge-id");
const loadButton = document.getElementById("load-button");
const tableBody = document.getElementById("leaderboard-body");
const statusMessage = document.getElementById("status");

let currentChallenge = null;
let previousScores = new Map();
let loading = false;

function setStatus(message) {
    statusMessage.textContent = message;
}

function createCell(row, value) {
    const cell = document.createElement("td");
    cell.textContent = value;
    row.appendChild(cell);
}

function renderLeaderboard(entries) {
    tableBody.replaceChildren();

    if (entries.length === 0) {
        setStatus("No scores have been submitted for this challenge.");
        return;
    }

    const fragment = document.createDocumentFragment();
    const nextScores = new Map();

    entries.forEach((entry, index) => {
        const row = document.createElement("tr");
        const score = Number(entry.score);

        // Competition ranking: 1, 2, 2, 4
        const rank = index > 0 && score === Number(entries[index - 1].score)
            ? entries[index - 1].displayRank
            : index + 1;

        entry.displayRank = rank;

        const oldScore = previousScores.get(entry.user_id);
        let change = "—";

        if (oldScore !== undefined) {
            if (score > oldScore) change = "↑ Increased";
            if (score < oldScore) change = "↓ Decreased";
        } else if (previousScores.size > 0) {
            change = "New";
        } else if (entry.was_corrected) {
            change = "Corrected";
        }

        createCell(row, String(rank));
        createCell(row, entry.name);
        createCell(row, score.toFixed(2));
        createCell(row, change);

        fragment.appendChild(row);
        nextScores.set(entry.user_id, score);
    });

    tableBody.appendChild(fragment);
    previousScores = nextScores;

    setStatus(
        `Showing ${entries.length} participants. Updated at ${new Date().toLocaleTimeString()}.`
    );
}

async function loadLeaderboard() {
    if (loading || currentChallenge === null) return;

    loading = true;
    const challengeId = currentChallenge;

    try {
        const response = await fetch(
            API_URL + encodeURIComponent(challengeId),
            { cache: "no-store" }
        );

        if (!response.ok) {
            throw new Error(`Server returned HTTP ${response.status}`);
        }

        const data = await response.json();

        if (!Array.isArray(data.leaderboard)) {
            throw new Error("Unexpected leaderboard response");
        }

        if (challengeId !== currentChallenge) return;

        const entries = [...data.leaderboard].sort(
            (a, b) => Number(b.score) - Number(a.score) ||
                String(a.name).localeCompare(String(b.name))
        );

        renderLeaderboard(entries);

    } catch (error) {
        if (challengeId === currentChallenge) {
            setStatus(
                "Unable to update leaderboard. Retrying automatically."
            );
            console.error("Leaderboard error:", error);
        }
    } finally {
        loading = false;
    }
}

function selectChallenge() {
    const id = Number(challengeInput.value);

    if (!Number.isSafeInteger(id) || id <= 0) {
        setStatus("Enter a valid positive challenge ID.");
        return;
    }

    currentChallenge = id;
    previousScores.clear();
    tableBody.replaceChildren();
    setStatus("Loading leaderboard...");

    loadLeaderboard();
}

loadButton.addEventListener("click", selectChallenge);

challengeInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") selectChallenge();
});

selectChallenge();

setInterval(() => {
    if (!document.hidden) {
        loadLeaderboard();
    }
}, REFRESH_INTERVAL);
