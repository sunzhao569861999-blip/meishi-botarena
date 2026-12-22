# Screenshot renderer for BotArena.
# Re-implements the game's seeded core (mulberry32, orders, bots, FNV-1a log
# hash) in Python, so the seed, scores and hash in the pictures are exactly
# what game/index.html shows for the same duel.
import math
import os

from PIL import Image, ImageDraw, ImageFont

W, H = 960, 540
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BG = (14, 18, 32)
PANEL = (23, 29, 49)
PANEL2 = (31, 39, 66)
INK = (238, 241, 255)
MUT = (154, 166, 199)
ACC = (255, 176, 32)
CA = (56, 189, 248)
CB = (251, 113, 133)
LINE = (43, 53, 87)
M32 = 0xFFFFFFFF


def font(size, bold=True):
    return ImageFont.truetype(FB if bold else FR, size)


# ---------- deterministic core (mirror of game/index.html) ----------
def imul(a, b):
    return (a * b) & M32


def seed_to_int(seed):
    h = 2166136261
    for ch in str(seed):
        h ^= ord(ch)
        h = imul(h, 16777619)
    return h


def mulberry32(a):
    state = [a & M32]

    def rnd():
        state[0] = (state[0] + 0x6D2B79F5) & M32
        t = state[0]
        t = imul(t ^ (t >> 15), t | 1)
        t ^= (t + imul(t ^ (t >> 7), t | 61)) & M32
        return ((t ^ (t >> 14)) & M32) / 4294967296

    return rnd


def make_orders(seed):
    rnd = mulberry32(seed_to_int("orders:" + str(seed)))
    orders = []
    for i in range(30):
        cap = 1 + int(rnd() * 5)
        ceil = 8 + int(rnd() * 21)
        orders.append({"index": i + 1, "capacity": cap, "ceiling": ceil,
                       "cost": 3 * cap})
    return orders


def fnv1a(s):
    h = 2166136261
    for ch in s:
        h ^= ord(ch)
        h = imul(h, 16777619)
    return format(h, "08x")


def bot_sprint(seed, seat):
    def bid(s):
        o = s["order"]
        if s["myCapacity"] < o["capacity"]:
            return None
        room = o["ceiling"] - o["cost"]
        if room <= 0:
            return None
        return o["cost"] + max(1, math.floor(room * 0.42 + 0.5))
    return bid


def bot_marge(seed, seat):
    def bid(s):
        o = s["order"]
        if s["myCapacity"] < o["capacity"] or o["ceiling"] - o["cost"] < 6:
            return None
        return max(o["cost"] + 1, o["ceiling"] - 4)
    return bid


def bot_taktik(seed, seat):
    def bid(s):
        o = s["order"]
        if s["myCapacity"] < o["capacity"]:
            return None
        room = o["ceiling"] - o["cost"]
        if room <= 0:
            return None
        per_cap = room / o["capacity"]
        scarcity = s["myCapacity"] / max(1, s["ordersLeft"])
        need = 3.0 if scarcity > 1.2 else 4.5 if scarcity > 0.7 else 6.0
        if s["ordersLeft"] <= 6:
            need = 1.5
        if per_cap < need:
            return None
        frac = 0.6 if scarcity > 1.0 else 0.74
        if s["myScore"] < s["oppScore"]:
            frac *= 0.9
        return min(o["ceiling"], o["cost"] + max(1, math.floor(room * frac + 0.5)))
    return bid


def bot_taktik_v2(seed, seat):
    def bid(s):
        o = s["order"]
        if s["myCapacity"] < o["capacity"]:
            return None
        room = o["ceiling"] - o["cost"]
        if room <= 0:
            return None
        per_cap = room / o["capacity"]
        scarcity = s["myCapacity"] / max(1, s["ordersLeft"])
        need = 2.4 if scarcity > 1.2 else 3.6 if scarcity > 0.7 else 5.0
        if s["ordersLeft"] <= 8:
            need = 1.2
        if per_cap < need:
            return None
        frac = 0.52 if scarcity > 1.0 else 0.66
        if s["myScore"] < s["oppScore"]:
            frac *= 0.82
        return min(o["ceiling"], o["cost"] + max(1, math.floor(room * frac + 0.5)))
    return bid


def bot_zufall(seed, seat):
    rnd = mulberry32(seed_to_int("zufall:" + str(seed) + ":" + seat))

    def bid(s):
        o = s["order"]
        if s["myCapacity"] < o["capacity"]:
            return None
        if rnd() < 0.12:
            return None
        room = o["ceiling"] - o["cost"]
        if room <= 0:
            return None
        r = rnd()
        skewed = 1 - (1 - r) * (1 - r)
        return o["cost"] + 1 + int(skewed * (room - 1)) if room > 1 else o["cost"] + 1
    return bid


BOTS = {"Sprint": bot_sprint, "Marge": bot_marge, "Taktik": bot_taktik,
        "Zufall-fix": bot_zufall, "Taktik v1": bot_taktik, "Taktik v2": bot_taktik_v2}


def play_leg(name_a, name_b, orders, seed):
    fn_a, fn_b = BOTS[name_a](seed, "A"), BOTS[name_b](seed, "B")
    cap_a = cap_b = 24
    score_a = score_b = 0
    rows = []
    for i, o in enumerate(orders):
        raw_a = fn_a({"order": o, "ordersLeft": 30 - i, "myCapacity": cap_a,
                      "oppCapacity": cap_b, "myScore": score_a, "oppScore": score_b})
        raw_b = fn_b({"order": o, "ordersLeft": 30 - i, "myCapacity": cap_b,
                      "oppCapacity": cap_a, "myScore": score_b, "oppScore": score_a})

        def valid(bid, cap):
            return bid if isinstance(bid, int) and o["cost"] < bid <= o["ceiling"] \
                and cap >= o["capacity"] else None

        bid_a, bid_b = valid(raw_a, cap_a), valid(raw_b, cap_b)
        if bid_a is not None and bid_b is not None:
            if bid_a < bid_b:
                winner, reason = "A", f"lower bid ({bid_a} < {bid_b})"
            elif bid_b < bid_a:
                winner, reason = "B", f"lower bid ({bid_b} < {bid_a})"
            else:
                winner = "A"
                reason = f"tie at {bid_a} — Seat A wins ties (fixed seat priority)"
        elif bid_a is not None:
            winner, reason = "A", "only valid bid"
        elif bid_b is not None:
            winner, reason = "B", "only valid bid"
        else:
            winner, reason = None, "both passed — order unfilled"
        profit = 0
        if winner == "A":
            profit = bid_a - o["cost"]
            cap_a -= o["capacity"]
            score_a += profit
        elif winner == "B":
            profit = bid_b - o["cost"]
            cap_b -= o["capacity"]
            score_b += profit
        rows.append({**o, "bidA": bid_a, "bidB": bid_b, "winner": winner,
                     "reason": reason, "profit": profit, "capA": cap_a,
                     "capB": cap_b, "scoreA": score_a, "scoreB": score_b})
    return rows, score_a, score_b


def run_duel(name_a, name_b, seed):
    orders = make_orders(seed)
    rows1, s1a, s1b = play_leg(name_a, name_b, orders, seed)
    rows2, s2a, s2b = play_leg(name_b, name_a, orders, seed)
    log = ([{**r, "leg": 1, "seatAName": name_a, "seatBName": name_b} for r in rows1] +
           [{**r, "leg": 2, "seatAName": name_b, "seatBName": name_a} for r in rows2])

    def js(v):
        # JS Array.join renders null as an empty string
        return "" if v is None else str(v)

    canonical = "|".join([str(seed), name_a, name_b]) + "\n" + "\n".join(
        ",".join(js(r[k]) for k in ("leg", "index", "capacity", "ceiling", "bidA",
                                    "bidB", "winner", "scoreA", "scoreB", "capA", "capB"))
        for r in log)
    return {"seed": str(seed), "nameA": name_a, "nameB": name_b, "log": log,
            "totalA": s1a + s2b, "totalB": s1b + s2a, "hash": fnv1a(canonical)}


# ---------- drawing helpers ----------
def card(d, x, y, w, h, fill=PANEL):
    d.rounded_rectangle([x, y, x + w, y + h], 14, fill=fill, outline=LINE, width=1)


def header(d, active):
    d.rectangle([0, 0, W, H], fill=BG)
    d.text((36, 26), "Bot", font=font(34), fill=ACC)
    d.text((36 + d.textlength("Bot", font=font(34)), 26), "Arena",
           font=font(34), fill=INK)
    d.text((W - 36, 38), "sealed-bid duels · ties go to Seat A",
           font=font(14, False), fill=MUT, anchor="ra")
    tabs = ["Arena", "Replay", "Leaderboard", "Version comparison", "Developer"]
    x = 36
    for t in tabs:
        w = d.textlength(t, font=font(14)) + 30
        if t == active:
            d.rounded_rectangle([x, 78, x + w, 110], 16, fill=ACC)
            d.text((x + w / 2, 94), t, font=font(14), fill=(34, 26, 5), anchor="mm")
        else:
            d.rounded_rectangle([x, 78, x + w, 110], 16, fill=PANEL, outline=LINE)
            d.text((x + w / 2, 94), t, font=font(14), fill=MUT, anchor="mm")
        x += w + 10


def seed_hash(d, duel, x, y):
    for label, val in (("seed ", duel["seed"]), ("log hash ", duel["hash"])):
        txt = label + val
        w = d.textlength(txt, font=font(14)) + 24
        d.rounded_rectangle([x, y, x + w, y + 32], 8, fill=(11, 15, 30), outline=LINE)
        d.text((x + 12, y + 16), label, font=font(14, False), fill=MUT, anchor="lm")
        d.text((x + 12 + d.textlength(label, font=font(14, False)), y + 16), val,
               font=font(14), fill=ACC, anchor="lm")
        x += w + 10
    return x


def fighter(d, x, y, w, name, seat, score, cap, bid, winner, color, right=False):
    card(d, x, y, w, 168, PANEL2)
    d.rectangle([x + 2, y + 2, x + w - 2, y + 8], fill=color)
    tx = x + w - 18 if right else x + 18
    anchor = "ra" if right else "la"
    d.text((tx, y + 18), f"SEAT {seat}" + (" · WINS TIES" if seat == "A" else ""),
           font=font(11), fill=MUT, anchor=anchor)
    d.text((tx, y + 36), name, font=font(25), fill=INK, anchor=anchor)
    d.text((tx, y + 72), f"{score} pts", font=font(40), fill=INK, anchor=anchor)
    bid_txt = "pass" if bid is None else f"bid {bid} pts" + ("  WINNER" if winner else "")
    d.text((tx, y + 122), bid_txt, font=font(17), fill=color if winner else MUT,
           anchor=anchor)
    bx0, bx1 = x + 18, x + w - 18
    d.rounded_rectangle([bx0, y + 146, bx1, y + 157], 5, fill=(11, 15, 30))
    fw = (bx1 - bx0) * cap / 24
    if right:
        d.rounded_rectangle([bx1 - fw, y + 146, bx1, y + 157], 5, fill=color)
    else:
        d.rounded_rectangle([bx0, y + 146, bx0 + fw, y + 157], 5, fill=color)


def stage(d, duel, step, y=196):
    r = duel["log"][step - 1]
    fighter(d, 36, y, 330, r["seatAName"], "A", r["scoreA"], r["capA"], r["bidA"],
            r["winner"] == "A", CA)
    fighter(d, W - 366, y, 330, r["seatBName"], "B", r["scoreB"], r["capB"], r["bidB"],
            r["winner"] == "B", CB, right=True)
    cx = W // 2
    d.text((cx, y + 16), f"LEG {r['leg']} · ORDER {r['index']} / 30",
           font=font(12), fill=MUT, anchor="ma")
    d.text((cx, y + 38), f"{r['capacity']} cap", font=font(38), fill=ACC, anchor="ma")
    d.text((cx, y + 88), f"ceiling {r['ceiling']} pts · cost {r['cost']}",
           font=font(14, False), fill=INK, anchor="ma")
    d.text((cx, y + 116), "duel total", font=font(12, False), fill=MUT, anchor="ma")
    d.text((cx, y + 134), f"{duel['nameA']} {duel['totalA']} : {duel['totalB']} {duel['nameB']}",
           font=font(15), fill=INK, anchor="ma")
    return r


def shot_arena():
    duel = run_duel("Sprint", "Taktik", "42")
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    header(d, "Arena")
    card(d, 36, 124, W - 72, 58)
    d.text((54, 153), "Bot A  Sprint    vs    Bot B  Taktik", font=font(17),
           fill=INK, anchor="lm")
    seed_hash(d, duel, 470, 137)
    r = stage(d, duel, 10)
    card(d, 36, 382, W - 72, 132)
    d.rounded_rectangle([54, 398, 150, 434], 8, fill=PANEL2, outline=LINE)
    d.text((102, 416), "Step back", font=font(13), fill=INK, anchor="mm")
    d.rounded_rectangle([162, 398, 262, 434], 8, fill=ACC)
    d.text((212, 416), "Play", font=font(15), fill=(34, 26, 5), anchor="mm")
    d.rounded_rectangle([274, 398, 392, 434], 8, fill=PANEL2, outline=LINE)
    d.text((333, 416), "Step forward", font=font(13), fill=INK, anchor="mm")
    d.text((410, 416), "order 10 / 60 (30 orders x 2 legs, seats swapped)",
           font=font(13, False), fill=MUT, anchor="lm")
    d.rounded_rectangle([54, 450, W - 54, 462], 6, fill=(11, 15, 30))
    d.rounded_rectangle([54, 450, 54 + (W - 108) * 10 / 60, 462], 6, fill=ACC)
    if r["winner"]:
        win = r["seatAName"] if r["winner"] == "A" else r["seatBName"]
        caption = f"Order 1.10: {win} takes it — {r['reason']}."
    else:
        caption = f"Order 1.10: unfilled — {r['reason']}."
    d.text((54, 486), caption, font=font(15, False), fill=INK, anchor="lm")
    return img


def shot_replay():
    duel = run_duel("Sprint", "Taktik", "42")
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    header(d, "Replay")
    card(d, 36, 124, W - 72, 58)
    d.text((54, 153), "Replay  Sprint vs Taktik", font=font(17), fill=INK, anchor="lm")
    seed_hash(d, duel, 470, 137)
    r = stage(d, duel, 26)
    card(d, 36, 382, W - 72, 132)
    d.rounded_rectangle([54, 398, 164, 434], 8, fill=PANEL2, outline=LINE)
    d.text((109, 416), "Prev order", font=font(13), fill=INK, anchor="mm")
    d.rounded_rectangle([176, 398, 286, 434], 8, fill=PANEL2, outline=LINE)
    d.text((231, 416), "Next order", font=font(13), fill=INK, anchor="mm")
    d.rounded_rectangle([306, 410, 760, 422], 6, fill=(11, 15, 30))
    d.rounded_rectangle([306, 410, 306 + 454 * 26 / 60, 422], 6, fill=ACC)
    d.text((W - 54, 416), "order 26 / 60", font=font(13, False), fill=MUT, anchor="rm")
    win = r["seatAName"] if r["winner"] == "A" else r["seatBName"]
    d.rectangle([54, 448, 58, 498], fill=ACC)
    d.text((72, 456), f"Why: {win} (Seat {r['winner']}) takes order 1.26 — {r['reason']}.",
           font=font(15), fill=INK, anchor="lm")
    d.text((72, 482), f"Profit {r['profit']} pts · capacity left "
           f"{r['capA'] if r['winner'] == 'A' else r['capB']} · "
           f"same seed always replays this exact log (hash {duel['hash']}).",
           font=font(13, False), fill=MUT, anchor="lm")
    return img


def shot_leaderboard():
    names = ["Sprint", "Marge", "Taktik", "Zufall-fix"]
    table = {n: {"w": 0, "d": 0, "l": 0, "pts": 0, "score": 0, "games": 0}
             for n in names}
    for i in range(4):
        for j in range(i + 1, 4):
            for seed in ("1", "2", "3", "4", "5"):
                duel = run_duel(names[i], names[j], seed)
                a, b = table[names[i]], table[names[j]]
                a["games"] += 1
                b["games"] += 1
                a["score"] += duel["totalA"]
                b["score"] += duel["totalB"]
                if duel["totalA"] > duel["totalB"]:
                    a["w"] += 1
                    b["l"] += 1
                    a["pts"] += 3
                elif duel["totalB"] > duel["totalA"]:
                    b["w"] += 1
                    a["l"] += 1
                    b["pts"] += 3
                else:
                    a["d"] += 1
                    b["d"] += 1
                    a["pts"] += 1
                    b["pts"] += 1
    ranked = sorted(names, key=lambda n: (-table[n]["pts"], -table[n]["score"]))
    desc = {"Sprint": "low bids, volume", "Marge": "protects margin",
            "Taktik": "adapts to capacity", "Zufall-fix": "seeded gambler"}
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    header(d, "Leaderboard")
    card(d, 36, 124, W - 72, 390)
    d.text((54, 142), "League — every bot vs every bot", font=font(22), fill=INK)
    d.text((54, 176), "Round robin, seeds 1-5 · both seats every duel · "
           "league points: win 3, draw 1, loss 0", font=font(13, False), fill=MUT)
    cols = [("# Bot", 54), ("Played", 470), ("W", 560), ("D", 610), ("L", 660),
            ("League pts", 720), ("Avg score", 840)]
    for label, x in cols:
        d.text((x, 212), label.upper(), font=font(11), fill=MUT)
    y = 244
    for i, n in enumerate(ranked):
        t = table[n]
        if i == 0:
            d.rounded_rectangle([48, y - 8, W - 48, y + 44], 10,
                                fill=(52, 42, 14), outline=ACC)
        d.text((54, y), f"{i + 1}. {n}", font=font(20), fill=ACC if i == 0 else INK)
        d.text((54, y + 26), desc[n], font=font(12, False), fill=MUT)
        for val, x in ((t["games"], 470), (t["w"], 560), (t["d"], 610), (t["l"], 660),
                       (t["pts"], 720), (f"{t['score'] / t['games']:.1f}", 840)):
            d.text((x, y + 4), str(val), font=font(18), fill=INK)
        y += 64
    return img


def shot_versions():
    opponents = ["Sprint", "Marge", "Zufall-fix"]
    seeds = ["42", "43", "44"]

    def side(variant):
        total = w = dr = l = 0
        duels = []
        for opp in opponents:
            for seed in seeds:
                duel = run_duel(variant, opp, seed)
                total += duel["totalA"]
                if duel["totalA"] > duel["totalB"]:
                    w += 1
                elif duel["totalB"] > duel["totalA"]:
                    l += 1
                else:
                    dr += 1
                duels.append((opp, seed, duel))
        return total, w, dr, l, duels

    x = side("Taktik v1")
    yv = side("Taktik v2")
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    header(d, "Version comparison")
    d.text((36, 126), "Version comparison — same 3 opponents, same seeds 42, 43, 44",
           font=font(19), fill=INK)
    for k, (tag, name, s) in enumerate((("X", "Taktik v1", x), ("Y", "Taktik v2", yv))):
        x0 = 36 + k * 452
        card(d, x0, 162, 436, 252)
        d.text((x0 + 20, 178), f"VERSION {tag}", font=font(11), fill=MUT)
        d.text((x0 + 20, 196), name, font=font(26), fill=INK)
        d.text((x0 + 20, 230), f"{s[0]} pts total", font=font(34),
               fill=ACC if s[0] >= (yv if k == 0 else x)[0] else INK)
        d.text((x0 + 20, 274), f"{s[1]}W · {s[2]}D · {s[3]}L across 9 duels · "
               f"avg {s[0] / 9:.1f} / duel", font=font(13, False), fill=MUT)
        yy = 304
        for opp, seed, duel in s[4][:4]:
            d.text((x0 + 20, yy), f"vs {opp}", font=font(13, False), fill=INK)
            d.text((x0 + 190, yy), f"seed {seed}", font=font(13, False), fill=MUT)
            d.text((x0 + 272, yy), f"{duel['totalA']} : {duel['totalB']}",
                   font=font(12), fill=INK)
            d.text((x0 + 416, yy), duel["hash"], font=font(11, False), fill=MUT,
                   anchor="ra")
            yy += 24
        d.text((x0 + 20, yy), "… 5 more duels in the app", font=font(12, False), fill=MUT)
    diff = yv[0] - x[0]
    verdict = ("Taktik v2 is the stronger version on this test." if diff > 0 else
               "Taktik v1 is the stronger version on this test." if diff < 0 else
               "Dead even on this test.")
    card(d, 36, 430, W - 72, 84)
    d.rectangle([54, 446, 58, 498], fill=ACC)
    d.text((72, 452), verdict, font=font(17), fill=INK)
    d.text((72, 480), f"Difference: {diff:+d} pts for Taktik v2 vs Taktik v1 — "
           "identical opponents and seeds, changed orders listed in the app.",
           font=font(13, False), fill=MUT)
    return img


def main():
    out = os.path.join(os.path.dirname(__file__), "..", "screenshots")
    os.makedirs(out, exist_ok=True)
    shots = [("01-arena.png", shot_arena()), ("02-replay.png", shot_replay()),
             ("03-leaderboard.png", shot_leaderboard()),
             ("04-versions.png", shot_versions())]
    for name, img in shots:
        path = os.path.join(out, name)
        img.save(path, optimize=True)
        print(name, img.size, os.path.getsize(path), "bytes")


if __name__ == "__main__":
    main()
