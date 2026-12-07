
const test = require("node:test");
const assert = require("node:assert/strict");

const {
    calculateRankings
} = require("../static/js/ranking.js");

test("Ranks participants by highest score", () => {
    const participants = [
        { name: "Alex", score: 700 },
        { name: "Bao", score: 950 },
        { name: "Casey", score: 800 }
    ];

    const result = calculateRankings(participants);

    assert.deepEqual(
        result.map(p => p.name),
        ["Bao", "Casey", "Alex"]
    );

    assert.deepEqual(
        result.map(p => p.rank),
        [1, 2, 3]
    );
});

test("Assigns the same rank to tied scores", () => {
    const participants = [
        { name: "Alex", score: 950 },
        { name: "Bao", score: 875 },
        { name: "Casey", score: 875 },
        { name: "Dana", score: 810 }
    ];

    const result = calculateRankings(participants);

    assert.deepEqual(
        result.map(p => p.rank),
        [1, 2, 2, 4]
    );
});

test("Returns an empty array for no participants", () => {
    const result = calculateRankings([]);

    assert.deepEqual(result, []);
});

test("Does not modify the original participant list", () => {
    const participants = [
        { name: "Alex", score: 700 },
        { name: "Bao", score: 950 }
    ];

    const original = structuredClone(participants);

    calculateRankings(participants);

    assert.deepEqual(participants, original);
});

test("Recalculates rankings after a score changes", () => {
    const participants = [
        { name: "Alex", score: 950 },
        { name: "Bao", score: 875 }
    ];

    let result = calculateRankings(participants);

    assert.equal(result[0].name, "Alex");

    participants[0].score = 700;

    result = calculateRankings(participants);

    assert.equal(result[0].name, "Bao");
    assert.equal(result[1].name, "Alex");
    assert.equal(result[1].rank, 2);
});
