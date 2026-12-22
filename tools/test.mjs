// Determinism + rules self-check for BotArena.
// Contains the same core as game/index.html (RNG, orders, bots, duel)
// so it can run headless:  node tools/test.mjs
import assert from "node:assert";

function seedToInt(seed) {
  const s = String(seed);
  let h = 2166136261 >>> 0;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}
function mulberry32(a) {
  return function () {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function makeOrders(seed) {
  const rnd = mulberry32(seedToInt("orders:" + seed));
  const orders = [];
  for (let i = 0; i < 30; i++) {
    const capacity = 1 + Math.floor(rnd() * 5);
    const ceiling = 8 + Math.floor(rnd() * 21);
    orders.push({ index: i + 1, capacity, ceiling, cost: 3 * capacity });
  }
  return orders;
}
function fnv1a(str) {
  let h = 2166136261 >>> 0;
  for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
  return ("0000000" + (h >>> 0).toString(16)).slice(-8);
}

const BOTS = {
  "Sprint": { make() {
    return s => {
      if (s.myCapacity < s.order.capacity) return null;
      const room = s.order.ceiling - s.order.cost;
      if (room <= 0) return null;
      return s.order.cost + Math.max(1, Math.round(room * 0.42));
    };
  } },
  "Marge": { make() {
    return s => {
      if (s.myCapacity < s.order.capacity) return null;
      if (s.order.ceiling - s.order.cost < 6) return null;
      return Math.max(s.order.cost + 1, s.order.ceiling - 4);
    };
  } },
  "Taktik": { make() {
    return s => {
      if (s.myCapacity < s.order.capacity) return null;
      const room = s.order.ceiling - s.order.cost;
      if (room <= 0) return null;
      const perCap = room / s.order.capacity;
      const scarcity = s.myCapacity / Math.max(1, s.ordersLeft);
      let need = scarcity > 1.2 ? 3.0 : scarcity > 0.7 ? 4.5 : 6.0;
      if (s.ordersLeft <= 6) need = 1.5;
      if (perCap < need) return null;
      let frac = scarcity > 1.0 ? 0.6 : 0.74;
      if (s.myScore < s.oppScore) frac *= 0.9;
      return Math.min(s.order.ceiling, s.order.cost + Math.max(1, Math.round(room * frac)));
    };
  } },
  "Zufall-fix": { make(seed, seat) {
    const rnd = mulberry32(seedToInt("zufall:" + seed + ":" + seat));
    return s => {
      if (s.myCapacity < s.order.capacity) return null;
      if (rnd() < 0.12) return null;
      const room = s.order.ceiling - s.order.cost;
      if (room <= 0) return null;
      const r = rnd(), skewed = 1 - (1 - r) * (1 - r);
      return room > 1 ? s.order.cost + 1 + Math.floor(skewed * (room - 1))
                      : s.order.cost + 1;
    };
  } }
};

function validBid(bid, order, capacity) {
  return Number.isInteger(bid) && bid > order.cost && bid <= order.ceiling &&
         capacity >= order.capacity;
}
function playLeg(botSeatA, botSeatB, orders, seed) {
  const fnA = botSeatA.make(seed, "A"), fnB = botSeatB.make(seed, "B");
  let capA = 24, capB = 24, scoreA = 0, scoreB = 0;
  const rows = [];
  orders.forEach((order, i) => {
    const base = { order, ordersLeft: 30 - i };
    const rawA = fnA({ ...base, myCapacity: capA, oppCapacity: capB,
                       myScore: scoreA, oppScore: scoreB, seat: "A" });
    const rawB = fnB({ ...base, myCapacity: capB, oppCapacity: capA,
                       myScore: scoreB, oppScore: scoreA, seat: "B" });
    const bidA = validBid(rawA, order, capA) ? rawA : null;
    const bidB = validBid(rawB, order, capB) ? rawB : null;
    let winner = null, reason;
    if (bidA !== null && bidB !== null) {
      if (bidA < bidB) { winner = "A"; reason = "lower bid (" + bidA + " < " + bidB + ")"; }
      else if (bidB < bidA) { winner = "B"; reason = "lower bid (" + bidB + " < " + bidA + ")"; }
      else { winner = "A"; reason = "tie at " + bidA + " — Seat A wins ties (fixed seat priority)"; }
    } else if (bidA !== null) { winner = "A"; reason = "only valid bid"; }
    else if (bidB !== null) { winner = "B"; reason = "only valid bid"; }
    else reason = "both passed — order unfilled";
    let profit = 0;
    if (winner === "A") { profit = bidA - order.cost; capA -= order.capacity; scoreA += profit; }
    if (winner === "B") { profit = bidB - order.cost; capB -= order.capacity; scoreB += profit; }
    rows.push({ index: order.index, capacity: order.capacity, ceiling: order.ceiling,
                cost: order.cost, bidA, bidB, winner, reason, profit,
                capA, capB, scoreA, scoreB });
  });
  return { rows, scoreA, scoreB, capA, capB };
}
function runDuel(nameA, nameB, seed) {
  const orders = makeOrders(seed);
  const leg1 = playLeg(BOTS[nameA], BOTS[nameB], orders, seed);
  const leg2 = playLeg(BOTS[nameB], BOTS[nameA], orders, seed);
  const totalA = leg1.scoreA + leg2.scoreB;
  const totalB = leg1.scoreB + leg2.scoreA;
  const log = [];
  leg1.rows.forEach(r => log.push({ leg: 1, ...r, seatAName: nameA, seatBName: nameB }));
  leg2.rows.forEach(r => log.push({ leg: 2, ...r, seatAName: nameB, seatBName: nameA }));
  const canonical = [seed, nameA, nameB].join("|") + "\n" + log.map(r =>
    [r.leg, r.index, r.capacity, r.ceiling, r.bidA, r.bidB, r.winner,
     r.scoreA, r.scoreB, r.capA, r.capB].join(",")).join("\n");
  return { seed: String(seed), nameA, nameB, orders, leg1, leg2, totalA, totalB,
           winner: totalA > totalB ? nameA : totalB > totalA ? nameB : null,
           log, hash: fnv1a(canonical) };
}

/* ---- checks ---- */
const names = Object.keys(BOTS);
assert.equal(names.length, 4, "four deterministic bots");

// orders: 30, ranges, cost rule
for (const seed of ["42", "1", "hello"]) {
  const orders = makeOrders(seed);
  assert.equal(orders.length, 30);
  for (const o of orders) {
    assert.ok(o.capacity >= 1 && o.capacity <= 5, "capacity 1..5");
    assert.ok(o.ceiling >= 8 && o.ceiling <= 28, "ceiling 8..28");
    assert.equal(o.cost, 3 * o.capacity);
  }
}

// every pairing, several seeds: determinism + invariants
let ties = 0;
for (const a of names) for (const b of names) {
  if (a === b) continue;
  for (const seed of ["42", "7", "2026"]) {
    const d1 = runDuel(a, b, seed);
    const d2 = runDuel(a, b, seed);
    assert.equal(d1.hash, d2.hash, `hash stable ${a} vs ${b} seed ${seed}`);
    assert.deepEqual(d1.log, d2.log, "log identical on re-run");
    assert.equal(d1.log.length, 60, "30 orders x 2 legs");
    for (const r of d1.log) {
      assert.ok(r.capA >= 0 && r.capB >= 0, "capacity never negative");
      assert.ok(r.capA <= 24 && r.capB <= 24);
      for (const bid of [r.bidA, r.bidB])
        if (bid !== null) assert.ok(bid > r.cost && bid <= r.ceiling, "bid in range");
      if (r.bidA !== null && r.bidA === r.bidB) {
        ties++;
        assert.equal(r.winner, "A", "tie goes to Seat A");
        assert.match(r.reason, /Seat A wins ties/);
      }
      if (r.winner) assert.equal(r.profit,
        (r.winner === "A" ? r.bidA : r.bidB) - r.cost, "profit = bid - cost");
    }
    // totals = sum of leg scores with seats swapped
    assert.equal(d1.totalA, d1.leg1.scoreA + d1.leg2.scoreB);
    assert.equal(d1.totalB, d1.leg1.scoreB + d1.leg2.scoreA);
    // same order sequence in both legs
    for (let i = 0; i < 30; i++) {
      assert.equal(d1.log[i].capacity, d1.log[i + 30].capacity);
      assert.equal(d1.log[i].ceiling, d1.log[i + 30].ceiling);
      assert.equal(d1.log[i + 30].seatAName, b, "seats swapped in leg 2");
    }
  }
}
assert.ok(ties > 0, "tie rule actually exercised (" + ties + " ties)");

const sample = runDuel("Sprint", "Taktik", "42");
console.log("sample duel Sprint vs Taktik seed 42:",
            sample.totalA + ":" + sample.totalB, "winner", sample.winner,
            "hash", sample.hash);
console.log("ALL CHECKS PASSED");
