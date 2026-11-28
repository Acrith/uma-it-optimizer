"""How often a spark fires at an inspiration, from stored IT receipts.

SuccessionFactorGainInfo holds, per inspiration, the sparks that fired; Parents holds both parents'
and their parents' full spark lists. A first look for the career module's Inspiration card
(2026-11-28): the rate per spark kind and stars, per inspiration, over all affinities. A fired id
is counted once per instance across the 6 ancestors (the gain list doesn't say which ancestor).

    python3 inspiration_rates.py <runs dir> [sample] [master.mdb]
"""

import gzip
import json
import random
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

runs = sorted(Path(sys.argv[1]).rglob("*.json.gz"))
n = int(sys.argv[2]) if len(sys.argv) > 2 else 4000
random.seed(7)
runs = random.sample(runs, min(n, len(runs)))
db = sqlite3.connect(
    sys.argv[3]
    if len(sys.argv) > 3
    else str(Path.home() / "workspace/uma-it-web-local/masters/master-global-20261127.mdb")
)
FT = {
    r[0]: (r[1], r[2])
    for r in db.execute("select factor_id, factor_type, rarity from succession_factor")
}
KIND = {
    1: "blue (stat)",
    2: "pink (aptitude)",
    3: "green (unique)",
    4: "white (skill)",
    5: "white (race)",
    6: "white (scenario)",
}
trials = defaultdict(int)
fired = defaultdict(int)
used = 0
per_year = defaultdict(list)


def factors(o):
    return [
        f.get("<FactorId>k__BackingField")
        for f in (o.get("<FactorDataArray>k__BackingField") or [])
        if isinstance(f, dict)
    ]


for p in runs:
    try:
        d = json.loads(gzip.decompress(p.read_bytes()))
    except Exception:
        continue
    gains = d.get("SuccessionFactorGainInfo") or []
    parents = d.get("Parents") or []
    if not gains or len(parents) != 2:
        continue
    anc = []
    for par in parents:
        anc += factors(par)
        sc = par.get("<SuccessionCharaList>k__BackingField") or {}
        for g in (sc.get("_items") if isinstance(sc, dict) else sc) or []:
            if isinstance(g, dict) and g.get("_positionId") not in (None,):
                anc += factors(g)
    anc = [f for f in anc if f in FT]
    if not anc:
        continue
    used += 1
    for y in gains:
        yr = y.get("<Year>k__BackingField")
        got = [
            g.get("<FactorId>k__BackingField")
            for g in y.get("<GainFactorInfoArray>k__BackingField") or []
        ]
        per_year[yr].append(len(got))
        for f in anc:
            trials[(yr, FT[f][0], FT[f][1])] += 1
        for f in got:
            if f in FT:
                fired[(yr, FT[f][0], FT[f][1])] += 1

print(f"runs used {used} of {len(runs)} sampled")
for yr in sorted(per_year):
    xs = per_year[yr]
    print(f"inspiration {yr}: {sum(xs) / len(xs):.1f} sparks fired on average")
print(
    f"{'kind':18} {'stars':5} "
    + " ".join(f"insp{y:>2} rate (n)".rjust(18) for y in sorted(per_year))
)
for kind in sorted({k[1] for k in trials}):
    for stars in (1, 2, 3):
        cells = []
        for yr in sorted(per_year):
            t, f = trials.get((yr, kind, stars), 0), fired.get((yr, kind, stars), 0)
            cells.append(f"{(f / t if t else 0):6.1%} ({t:>6})".rjust(18))
        if any(trials.get((yr, kind, stars)) for yr in per_year):
            print(f"{KIND.get(kind, kind):18} {stars:5} " + " ".join(cells))
