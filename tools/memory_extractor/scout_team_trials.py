"""One-shot, read-only probe: what Team Trials hands the client (2026-12-07, owner: a Team Trials tracker for the
Companion 0.7.7, HyperFirez's suggestion: "an overlay that tracks TT score and shows which umas are underperforming
consistently so you know which ones you need to remake"; with it, the Team Trials carats in Rewards planned 11-19).

What it reads, in two parts:
  1. metadata only (no freeze): every class in umamusume / umamusume.Http named like Team Stadium (the game's name for
     Team Trials), Team Race or Team Evaluation, with its fields and their types;
  2. Gallop.WorkDataManager's fields of those types (the singleton the Companion's reads start from: no heap scan),
     their values a few levels deep: numbers (CodeStage Obscured ints and bools decoded), strings, lists (their length
     and first items), objects by field.
No hooks, no writes to the game; detaches when done.

How (Windows, the game running, the Companion CLOSED: one agent at a time):
  - once on the Team Trials top screen (your team, your class and points):  py -3 scout_team_trials.py top
  - once on a round's results screen, after its races (never while a race plays: attaching around races crashed the
    game twice, 2026-11-28/29):                                             py -3 scout_team_trials.py result
Each run writes %TEMP%\\uma-scout\\<UTC date>\\team_trials_<label>.json and prints a short summary: outside the
repository on purpose (this repository is public; Team Trials data can hold other trainers' names and ids). Only
layouts (metadata) belong in scout_logs.
UMA_PROCESS picks another client (the JP one: UmamusumePrettyDerby_Jpn.exe), as dump_it_run.py.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
BRIDGE_JS = BASE_DIR / "vendor" / "il2cpp_bridge.js"
PROCESS_NAME = os.environ.get("UMA_PROCESS") or "UmamusumePrettyDerby.exe"

AGENT = r"""
setTimeout(() => {
  Il2Cpp.perform(() => {
    try {
      const RX = /TeamStadium|TeamRace|TeamEvaluation|TeamBuilding|TeamTrial/i;
      const out = {layouts: {}, work_fields: [], work: {}};
      const isNull = v => v === null || v === undefined || (typeof v.isNull === 'function' && v.isNull());
      const tname = f => (f.type && f.type.name) || '?';

      // 1. Layouts: metadata only.
      ['umamusume', 'umamusume.Http'].forEach(asm => {
        let img; try { img = Il2Cpp.domain.assembly(asm).image; } catch (e) { return; }
        img.classes.forEach(k => {
          const n = (k.type && k.type.name) || k.name || '';
          if (!RX.test(n)) return;
          const fields = [];
          try { k.fields.forEach(f => {
            if (f.isLiteral) return;
            fields.push((f.isStatic ? 'static ' : '') + f.name + ': ' + tname(f));
          }); } catch (e) { fields.push('<fields unreadable>'); }
          out.layouts['[' + asm + '] ' + n] = fields;
        });
      });

      // 2. WorkDataManager's Team Trials fields, their values.
      function num(v) {
        try {
          const plain = (v.field('hiddenValue').value ^ v.field('currentCryptoKey').value) | 0;
          let tn = ''; try { tn = v.type.name; } catch (e) { try { tn = v.class.type.name; } catch (x) {} }
          return /ObscuredBool$/.test(tn) ? (plain === 213 ? 1 : 0) : plain;
        } catch (e) { return '<obscured>'; }
      }
      function dump(v, t, depth) {
        if (isNull(v)) return null;
        if (typeof v === 'number' || typeof v === 'boolean') return v;
        if (typeof v === 'bigint') return v.toString();
        if (/Obscured(Int|Bool|Short|Byte)/.test(t)) return num(v);
        if (/Obscured/.test(t)) return '<' + t + '>';
        if (t === 'System.String') { try { const s = v.content; return s == null ? null : s.slice(0, 80); } catch (e) { return '<str>'; } }
        if (t === 'System.Int64' || t === 'System.UInt64') { try { return v.toString(); } catch (e) { return '?'; } }
        if (t.endsWith('[]') || /List`1|List</.test(t)) {
          let arr = v, n = 0;
          try {
            if (v.length !== undefined && v.get) n = v.length;
            else { arr = v.field('_items').value; n = v.field('_size').value; }
          } catch (e) { return '<list>'; }
          const o = {count: n};
          if (depth < 4) {
            o.first = [];
            for (let i = 0; i < Math.min(n, 3); i++) {
              try { const it = arr.get(i); o.first.push(dump(it, (it && it.class && it.class.type && it.class.type.name) || t.replace(/\[\]$/, ''), depth + 1)); } catch (e) { o.first.push('<err>'); }
            }
          }
          return o;
        }
        if (/Dictionary`2|Dictionary</.test(t)) { try { return {dictionary: v.field('_count').value}; } catch (e) { return '<dict>'; } }
        if (depth >= 4 || !v.class) return '<' + t + '>';
        const o = {};
        let k = 0;
        for (let c = v.class; c; c = c.parent) {
          const cn = (c.type && c.type.name) || '';
          if (/^(UnityEngine|System)\./.test(cn)) break;
          for (const f of c.fields) {
            if (f.isStatic || f.isLiteral || ++k > 80) continue;
            try { o[f.name] = dump(v.field(f.name).value, tname(f), depth + 1); } catch (e) { o[f.name] = '<err>'; }
          }
        }
        return o;
      }
      const W = Il2Cpp.domain.assembly('umamusume').image.class('Gallop.WorkDataManager');
      let work = null;
      for (let c = W; c && !work; c = c.parent) for (const f of c.fields) if (f.isStatic && tname(f) === 'Gallop.WorkDataManager') { work = f.value; break; }
      if (!isNull(work)) {
        for (let c = work.class; c; c = c.parent) for (const f of c.fields) {
          if (f.isStatic || !RX.test(tname(f) + ' ' + f.name)) continue;
          out.work_fields.push(f.name + ': ' + tname(f));
          try { out.work[f.name] = dump(work.field(f.name).value, tname(f), 0); } catch (e) { out.work[f.name] = '<err ' + e.message + '>'; }
        }
      } else out.work_error = 'WorkDataManager not found';
      send({type: 'result', data: out});
    } catch (e) {
      send({type: 'fatal', err: e.message, stack: e.stack});
    }
  });
}, 0);
"""


def main() -> int:
    label = (sys.argv[1] if len(sys.argv) > 1 else "probe").strip() or "probe"
    out_dir = Path(os.environ.get("TEMP") or Path.home()) / "uma-scout" / datetime.now(UTC).strftime("%Y-%m-%d")
    out_dir.mkdir(parents=True, exist_ok=True)
    if not BRIDGE_JS.exists():
        print(f"[X] {BRIDGE_JS} is missing: run python setup.py once")
        return 1
    import frida

    pid = next((p.pid for p in frida.get_local_device().enumerate_processes()
                if p.name.lower() == PROCESS_NAME.lower()), None)
    if pid is None:
        print(f"[X] {PROCESS_NAME} is not running")
        return 1
    done: dict[str, object] = {}

    def on_message(msg, _data):
        if msg["type"] == "error":
            done["error"] = msg.get("description")
            return
        p = msg["payload"]
        if p.get("type") == "result":
            done["result"] = p["data"]
        elif p.get("type") == "fatal":
            done["error"] = f"{p.get('err')}\n{p.get('stack')}"

    session = frida.attach(pid)
    script = session.create_script(BRIDGE_JS.read_text(encoding="utf-8") + "\n" + AGENT)
    script.on("message", on_message)
    script.load()
    deadline = time.time() + 120
    while not done and time.time() < deadline:
        time.sleep(0.2)
    session.detach()
    if "error" in done:
        print(f"[X] {done['error']}")
        return 1
    if "result" not in done:
        print("[X] no answer in 120 s")
        return 1
    r = done["result"]
    dest = out_dir / f"team_trials_{label}.json"
    dest.write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"[+] Team Trials classes: {len(r['layouts'])}")
    for name in sorted(r["layouts"])[:40]:
        print(f"    {name} ({len(r['layouts'][name])} fields)")
    print(f"[+] WorkDataManager's Team Trials fields: {len(r['work_fields'])}")
    for f in r["work_fields"]:
        v = r["work"].get(f.split(":")[0])
        shape = "null" if v is None else (f"{len(v)} fields" if isinstance(v, dict) else str(v)[:60])
        print(f"    {f} -> {shape}")
    if r.get("work_error"):
        print(f"[!] {r['work_error']}")
    print(f"[+] full answer: {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
