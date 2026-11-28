"""Every trainee card, the ones Global has and the ones still to come in JP's release order (Global follows it),
with what each brings a loop as the TRAINEE: the loop targets she owns (white, ◎ or gold) at which potential, the
targets her own events hint, her skill evolutions (JP), her aptitudes, and per loop preset a multiplier on the chance
of a child carrying every needed target (owner, 2026-10-17: "which umas would work with what loops, what are the
must pull ... umas specifically").

Sources: GameTora's datasets (references/gametora_data_2026-10-17: character-cards, skills, evolutions, foresight
predicted releases), the companion's names.json (skill groups) and loop_data.json (Global's own skills by potential,
from the master), the loop sheet presets (companion ui/src/loop/data.json) plus the owner's 7, and the scenario hints
measured on the site (tools/loop: scenario_hint).

The multiplier: a mature loop family (5 of the 6 ancestors carry each target, inspiration hints a white 85% of runs
before the scenario's own hints; the deck not counted), one roll; per needed target her own skill changes
  - a white she owns: hinted every run (her skill needs no hint);
  - a ◎ she owns: hinted every run, rolls at the ◎ rate (25.5% base);
  - a gold she owns: bought as gold, 40% base;
against a trainee who owns none of it; the product over the needed targets she owns at that potential. The scenario's
every-run golds (Unity Cup: Nimble Navigator, Ramp Up) make owning those worth nothing there. Box-free: a real box's
number comes from the loop sim (uma-loop-local/study.py --add-trainee).

    python uma_roster.py [--out roster.json] [--today 2026-10-17]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
REFS = HERE / "../../references/gametora_data_2026-10-17"
COMP = HERE / "../../../umaladder-companion"
sys.path.insert(0, str(HERE / "../loop"))
from loopdata import scenario_hint  # noqa: E402

RATE = {"white": 0.20, "double": 0.255, "gold": 0.40}
CARRIERS, INSPIRED = 5, 0.85
SCENARIO_GOLDS = {2: {"Nimble Navigator", "Ramp Up"}}
OWNER_7 = ["Racing Spirit: Stamina", "Racing Spirit: Power", "Uma Stan", "Nimble Navigator", "Pedal to the Metal",
           "Ramp Up", "Playtime's Over!"]
APT = ["turf", "dirt", "short", "mile", "medium", "long", "front", "pace", "late", "end"]


def load(name: str):
    return json.loads((REFS / name).read_text(encoding="utf-8"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default="uma_roster.json")
    ap.add_argument("--today", default="2026-10-17")
    args = ap.parse_args()

    cards = load("character-cards.json")
    gt_skills = {s["id"]: s for s in load("skills.json")}
    evo_all = load("evolutions.json")
    evolutions = {e["card_id"]: e["evolutions"] for e in evo_all if "card_id" in e}
    scenario_evolutions = [e for e in evo_all if "scenario_id" in e]
    predicted = load("en_foresight_predicted_releases.json")["char_cards"]
    names = json.loads((COMP / "data/names.json").read_text(encoding="utf-8"))
    own_global = json.loads((COMP / "data/loop_data.json").read_text(encoding="utf-8"))["own_skills"]
    sheet = json.loads((COMP / "ui/src/loop/data.json").read_text(encoding="utf-8"))["presets"]
    presets = [{"id": p["id"], "name": p["name"], "needed": p["needed"], "nice": p["nice"]} for p in sheet]
    late = next(p for p in presets if p["id"] == "loop-late")
    presets.append({"id": "owner-7", "name": "Late + Ramp Up + PTO (the owner's 7)", "needed": OWNER_7,
                    "nice": [t for t in late["nice"] if t not in OWNER_7]})

    # Skill -> (its white's name = the spark/target, kind). Groups as in the master: names.json, else id // 10.
    sk = names["skills"]
    white_of: dict[int, str] = {}
    for _sid, (nm, rarity, _x, group, rate) in sk.items():
        if rarity == 1 and rate == 1 and group not in white_of:
            white_of[group] = nm
    for sid, s in gt_skills.items():                     # JP-only groups: GameTora's white of the group
        g = sid // 10
        if s.get("rarity") == 1 and g not in white_of and len(str(sid)) == 6:
            white_of[g] = s.get("name_en") or s.get("enname") or str(sid)

    def skill(sid: int) -> dict:
        e = sk.get(str(sid))
        s = gt_skills.get(sid, {})
        name = e[0] if e else (s.get("name_en") or s.get("enname") or str(sid))
        rarity = e[1] if e else s.get("rarity", 0)
        group = e[3] if e else sid // 10
        double = bool(e and e[4] == 2) or "◎" in name
        kind = "gold" if rarity == 2 else "unique" if rarity in (3, 4, 5) else "evo" if rarity == 6 else "double" if double else "white"
        return {"id": sid, "name": name, "kind": kind, "target": white_of.get(group) if kind in ("white", "double", "gold") else None}

    targets = sorted({t for p in presets for t in p["needed"] + p["nice"]})
    scen = {sc: {t: (scenario_hint(sc, next((e[3] for e in sk.values() if e[0] == t), 0)) or 0.0) for t in targets} for sc in (1, 2)}

    def spark(t: str, sc: int, own: str | None) -> float:
        g0 = 1.0 if t in SCENARIO_GOLDS.get(sc, set()) else 0.0
        h0 = 1 - (1 - scen[sc][t]) * (1 - INSPIRED)
        bonus = 1.1 ** CARRIERS
        if own is None:
            return ((h0 - g0) * RATE["white"] + g0 * RATE["gold"]) * bonus
        if own == "gold" or g0:
            return RATE["gold"] * bonus
        return RATE[own] * bonus

    today = args.today
    out = []
    upcoming = sorted((c for c in cards if not (c.get("release_en") and c["release_en"] <= today)),
                      key=lambda c: (c["release"], c["card_id"]))
    order = {c["card_id"]: i + 1 for i, c in enumerate(upcoming)}
    for c in sorted(cards, key=lambda c: (c["release"], c["card_id"])):
        cid = c["card_id"]
        on_global = bool(c.get("release_en") and c["release_en"] <= today)
        # Her own skills by potential: Global's master when it has her (exact ranks), else GameTora's lists
        # (innate = 1; the awakening skills potential 2-5 in order; JP's later extra ones as 6+).
        if str(cid) in own_global:
            own = [(sid, max(1, rank)) for sid, rank in own_global[str(cid)]]
            src = "global master"
        else:
            own = [(sid, 1) for sid in c.get("skills_innate") or []]
            own += [(sid, 2 + i) for i, sid in enumerate(c.get("skills_awakening") or [])]
            src = "gametora"
        owned = []
        for sid, pot in own:
            s = skill(sid)
            if s["kind"] in ("white", "double", "gold"):
                owned.append({**s, "potential": pot})
        events = [skill(sid) for sid in c.get("skills_event") or []]
        evo = []
        for e in evolutions.get(cid, []):
            evo.append({"old": skill(e["old"])["name"], "new": (gt_skills.get(e["new"], {}).get("name_en")
                                                                  or gt_skills.get(e["new"], {}).get("enname") or str(e["new"])),
                        "servers": e.get("servers", []), "conditions": e.get("conditions")})
        per = {}
        for p in presets:
            want = set(p["needed"]) | set(p["nice"])
            mine = [o for o in owned if o["target"] in want]
            hinted = sorted({e["target"] for e in events if e["target"] in want})
            mult = {}
            for sc in (1, 2):
                for pot in (1, 3, 5):
                    best: dict[str, str] = {}
                    for o in mine:
                        if o["potential"] <= pot and o["target"] in p["needed"]:
                            rank = {"white": 0, "double": 1, "gold": 2}
                            if rank[o["kind"]] >= rank.get(best.get(o["target"], ""), -1):
                                best[o["target"]] = o["kind"]
                    m = 1.0
                    for t, kind in best.items():
                        m *= spark(t, sc, kind) / spark(t, sc, None)
                    mult[f"{'URA' if sc == 1 else 'UC'} p{pot}"] = round(m, 3)
            if mine or hinted:
                per[p["id"]] = {"owned": [{"target": o["target"], "kind": o["kind"], "skill": o["name"], "potential": o["potential"],
                                           "needed": o["target"] in p["needed"]} for o in mine],
                                "event_hints": hinted, "mult": mult}
        out.append({
            "card_id": cid, "chara_id": c["char_id"], "name": c["name_en"], "title": (c.get("title_en_gl") or c.get("title") or "").strip("[]"),
            "stars": c.get("rarity"), "obtained": c.get("obtained"),
            "jp_release": c["release"], "global_release": c.get("release_en") if on_global else None,
            "global_predicted": None if on_global else (predicted.get(str(cid)) or {}).get("release_date"),
            "status": "global" if on_global else "upcoming", "order": order.get(cid),
            "aptitude": dict(zip(APT, c.get("aptitude") or [])), "own_source": src,
            "evolutions": evo, "presets": per,
        })
    # Support cards: the loop skills each can hint (training hints, events) or give as a gold (events), Global's and
    # JP's still to come in order, with the site's measured Unity Cup rates (card_hints.json) where it has them.
    supports_gt = load("support-cards.json")
    sup_pred = load("en_foresight_predicted_releases.json").get("support_cards", {})
    card_hints = json.loads((COMP / "data/card_hints.json").read_text(encoding="utf-8"))["cards"]
    import sqlite3
    master = HERE / "../../../uma-loop-local/master.mdb"
    barred: dict[int, list[int]] = {}
    if master.exists():
        for sc_id, cid in sqlite3.connect(master).execute("select scenario_id, support_card_id from single_mode_restrict_support"):
            barred.setdefault(cid, []).append(sc_id)
    sup_up = sorted((s for s in supports_gt if not (s.get("release_en") and s["release_en"] <= today)),
                    key=lambda s: (s["release"], s["support_id"]))
    sup_order = {s["support_id"]: i + 1 for i, s in enumerate(sup_up)}
    group_of_target = {}
    for _sid, (nm, rarity, _x, group, rate) in sk.items():
        if rarity == 1 and rate == 1:
            group_of_target.setdefault(nm, group)
    supports = []
    for s in sorted(supports_gt, key=lambda s: (s["release"], s["support_id"])):
        sid_ = s["support_id"]
        on_global = bool(s.get("release_en") and s["release_en"] <= today)
        hints = [skill(x) for x in (s.get("hints") or {}).get("hint_skills") or []]
        events = [skill(x) for x in s.get("event_skills") or []]
        # "Agemasen" chains: the last event gives the white OR the gold of a skill (both in its events).
        agemasen = {x["target"] for x in events if x["kind"] == "gold"} & {x["target"] for x in events if x["kind"] == "white"}
        measured = card_hints.get(str(sid_), {}).get("by", {})
        cell = (measured.get("2") or {}).get("all") or (measured.get("0") or {}).get("all") or {}
        per = {}
        for p in presets:
            want = set(p["needed"]) | set(p["nice"])
            got: dict[str, dict] = {}
            for x, how in [(x, "train") for x in hints] + [(x, "event") for x in events]:
                t = x["target"]
                if t not in want:
                    continue
                g = got.setdefault(t, {"target": t, "needed": t in p["needed"], "gold": False, "how": set()})
                g["gold"] |= x["kind"] == "gold"
                g["how"].add(how)
            if got:
                rows = []
                for t, g in got.items():
                    grp = str(group_of_target.get(t, 0))
                    rows.append({"target": t, "needed": g["needed"], "gold": g["gold"], "how": sorted(g["how"]),
                             "agemasen": g["gold"] and t in agemasen,
                                 "hint_rate": (cell.get("hint") or {}).get(grp), "gold_rate": (cell.get("gold") or {}).get(grp)})
                per[p["id"]] = rows
        supports.append({
            "support_id": sid_, "name": s["char_name"], "title": ((s.get("title_en") or s.get("title_ja") or "").strip("[]")),
            "rarity": ["", "R", "SR", "SSR"][s.get("rarity", 0)], "type": s.get("type"), "obtained": s.get("obtained"),
            "jp_release": s["release"], "global_release": s.get("release_en") if on_global else None,
            "global_predicted": None if on_global else (sup_pred.get(str(sid_)) or {}).get("release_date"),
            "status": "global" if on_global else "upcoming", "order": sup_order.get(sid_),
            "measured": bool(cell), "barred_scenarios": barred.get(sid_, []), "presets": per})

    scen_evo = [{"scenario_id": e["scenario_id"], "old": skill(x["old"])["name"],
                 "new": gt_skills.get(x["new"], {}).get("name_en") or gt_skills.get(x["new"], {}).get("enname") or str(x["new"]),
                 "servers": x.get("servers", []), "conditions": x.get("conditions")}
                for e in scenario_evolutions for x in e["evolutions"]]
    meta = {"generated": today, "presets": presets, "scenario_evolutions": scen_evo, "assumptions": {
        "carriers": CARRIERS, "inspired_white_hint": INSPIRED, "rates": RATE,
        "scenario_golds": {str(k): sorted(v) for k, v in SCENARIO_GOLDS.items()},
        "note": "multiplier on one roll's chance of every needed target vs a trainee owning none of them; deck not counted"}}
    Path(args.out).write_text(json.dumps({"meta": meta, "cards": out, "supports": supports}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(out)} umas ({sum(1 for x in out if x['status'] == 'global')} on Global, {len(upcoming)} upcoming), "
          f"{len(supports)} support cards ({len(supports) - len(sup_up)} on Global) -> {args.out}")


if __name__ == "__main__":
    main()
