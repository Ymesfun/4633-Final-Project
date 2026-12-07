
function calculateRankings(participants) {
    const sorted = [...participants].sort(
        (a, b) =>
            Number(b.score) - Number(a.score) ||
            String(a.name).localeCompare(String(b.name))
    );

    let previousScore = null;
    let previousRank = 0;

    return sorted.map((participant, index) => {
        const score = Number(participant.score);

        // Competition ranking: 1, 2, 2, 4
        const rank =
            index > 0 && score === previousScore
                ? previousRank
                : index + 1;

        previousScore = score;
        previousRank = rank;

        return {
            ...participant,
            rank
        };
    });
}

// Allows the same function to be tested with Node.js.
if (typeof module !== "undefined" && module.exports) {
    module.exports = { calculateRankings };
}
