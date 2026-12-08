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
  - once on the Race History screen (the Race History dialog open: past rounds; ONE heap scan, a short pause):  py -3 scout_team_trials.py history
  - on Runner Selection with an uma clicked (2026-12-08: which uma the list has selected; every run also reads the open
    screen's controller, no scan), twice with different umas clicked to tell the selection apart:
                                                                            py -3 scout_team_trials.py select1 / select2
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
      const MODE = '%MODE%';
      const RX = /TeamStadium|TeamRace|TeamEvaluation|TeamBuilding|TeamTrial/i;
      const out = {mode: MODE, layouts: {}, work_fields: [], work: {}, history_holders: []};
      const isNull = v => v === null || v === undefined || (typeof v.isNull === 'function' && v.isNull());
      const tname = f => (f.type && f.type.name) || '?';
      const classes = {};
      const scen = [];

      // 1. Layouts (metadata only), who holds a race history, and the history helper's methods.
      ['umamusume', 'umamusume.Http'].forEach(asm => {
        let img; try { img = Il2Cpp.domain.assembly(asm).image; } catch (e) { return; }
        img.classes.forEach(k => {
          const n = (k.type && k.type.name) || k.name || '';
          try { k.fields.forEach(f => {
            if (/TeamStadiumRaceHistoryUtil/.test(tname(f)) && !/TeamStadiumRaceHistoryUtil/.test(n))
              out.history_holders.push('[' + asm + '] ' + n + '.' + f.name + ': ' + tname(f) + (f.isStatic ? ' (static)' : ''));
          }); } catch (e) {}
          if (!RX.test(n)) return;
          classes[n] = k;
          const fields = [];
          try { k.fields.forEach(f => {
            if (f.isLiteral) return;
            fields.push((f.isStatic ? 'static ' : '') + f.name + ': ' + tname(f));
          }); } catch (e) { fields.push('<fields unreadable>'); }
          out.layouts['[' + asm + '] ' + n] = fields;
        });
      });
      try {
        out.history_methods = classes['Gallop.TeamStadiumRaceHistoryUtil'].methods.map(m =>
          (m.isStatic ? 'static ' : '') + m.name + '(' + m.parameters.map(p => p.type.name).join(', ') + '): ' + m.returnType.name);
      } catch (e) { out.history_methods = '<err ' + e.message + '>'; }

      // 2. Values: WorkDataManager's Team Trials fields (no scan).
      function num(v) {
        try {
          const plain = (v.field('hiddenValue').value ^ v.field('currentCryptoKey').value) | 0;
          let tn = ''; try { tn = v.type.name; } catch (e) { try { tn = v.class.type.name; } catch (x) {} }
          return /ObscuredBool$/.test(tn) ? (plain === 213 ? 1 : 0) : plain;
        } catch (e) { return '<obscured>'; }
      }
      const SHALLOW = {depth: 4, cap: 3};
      function dump(v, t, depth, lim) {
        if (isNull(v)) return null;
        if (typeof v === 'number' || typeof v === 'boolean') return v;
        if (typeof v === 'bigint') return v.toString();
        if (/Obscured(Int|Bool|Short|Byte)/.test(t)) return num(v);
        if (/ObscuredString/.test(t) && lim.scenario) {
          // A race's simulation (what Replay plays): its raw bytes go to the host, decoded there.
          try {
            const h = v.field('hiddenValue').value;
            const key = v.field('currentCryptoKey').value;
            if (isNull(h)) return null;
            const size = h.length * (h.elementSize || 1);
            const i = scen.length;
            scen.push({key: isNull(key) ? null : key.content, size: size, bytes: h.elements.handle.readByteArray(size)});
            return {scenario: i, bytes: size};
          } catch (e) { return '<scenario err ' + e.message + '>'; }
        }
        if (/Obscured/.test(t)) return '<' + t + '>';
        if (t === 'System.String') {
          try { const s = v.content; return s == null ? null : (s.length > 120 ? {len: s.length} : s); } catch (e) { return '<str>'; }
        }
        if (t === 'System.Int64' || t === 'System.UInt64') { try { return v.toString(); } catch (e) { return '?'; } }
        if (t.endsWith('[]') || /List`1|List</.test(t)) {
          let arr = v, n = 0;
          try {
            if (v.length !== undefined && v.get) n = v.length;
            else { arr = v.field('_items').value; n = v.field('_size').value; }
          } catch (e) { return '<list>'; }
          const o = {count: n};
          if (depth < lim.depth) {
            o.items = [];
            for (let i = 0; i < Math.min(n, lim.cap); i++) {
              try {
                const it = arr.get(i);
                const itt = (it && it.class && it.class.type && it.class.type.name) || t.replace(/\[\]$/, '');
                o.items.push(dump(it, itt, depth + 1, lim));
              } catch (e) { o.items.push('<err>'); }
            }
          }
          return o;
        }
        if (/Dictionary`2|Dictionary</.test(t)) { try { return {dictionary: v.field('_count').value}; } catch (e) { return '<dict>'; } }
        // Enums (value types): their number.
        try { const e = v.field('value__').value; if (typeof e === 'number') return e; } catch (e) {}
        const k = v.class || (v.type && v.type.class);
        if (!k) return '<' + t + '>';
        // A trained uma: her plain numbers only (ids, stats), not her whole record.
        const only = /TrainedCharaData$/.test(t) || /TrainedCharaData$/.test((k.type && k.type.name) || '');
        if (depth >= lim.depth && !only) return '<' + t + '>';
        const o = {};
        let count = 0;
        for (let c = k; c; c = c.parent) {
          const cn = (c.type && c.type.name) || '';
          if (/^(UnityEngine|System)\./.test(cn)) break;
          for (const f of c.fields) {
            if (f.isStatic || f.isLiteral || ++count > 80) continue;
            const ft = tname(f);
            if (only && !/^System\.(Int|UInt|Boolean)|ObscuredInt|ObscuredBool/.test(ft)) continue;
            try { o[f.name] = dump(v.field(f.name).value, ft, depth + 1, lim); } catch (e) { o[f.name] = '<err>'; }
          }
        }
        return o;
      }
      const field = (o, name) => { try { return o.field(name).value; } catch (e) { return null; } };
      const W = classes['Gallop.WorkDataManager'] || Il2Cpp.domain.assembly('umamusume').image.class('Gallop.WorkDataManager');
      let work = null;
      for (let c = W; c && !work; c = c.parent) for (const f of c.fields) if (f.isStatic && tname(f) === 'Gallop.WorkDataManager') { work = f.value; break; }
      if (!isNull(work)) {
        for (let c = work.class; c; c = c.parent) for (const f of c.fields) {
          if (f.isStatic || !RX.test(tname(f) + ' ' + f.name)) continue;
          out.work_fields.push(f.name + ': ' + tname(f));
          try { out.work[f.name] = dump(work.field(f.name).value, tname(f), 0, SHALLOW); } catch (e) { out.work[f.name] = '<err ' + e.message + '>'; }
        }
        // The round in full: every race, every uma's result and score lines.
        const tsd = field(work, '<TeamStadiumData>k__BackingField');
        const st = isNull(tsd) ? null : field(tsd, '<TeamStadiumStatus>k__BackingField');
        const FULL = {depth: 9, cap: 20};
        if (!isNull(st)) out.round = {
          state: dump(field(st, '<CurrentState>k__BackingField'), 'enum', 0, FULL),
          result: dump(field(st, '<Result>k__BackingField'), 'Gallop.WorkTeamStadiumData.TeamStadiumResult', 0, {depth: 9, cap: 20, scenario: true}),
          opponent: dump(field(st, '<OpponentData>k__BackingField'), 'Gallop.WorkTeamStadiumData.OpponentData', 0, {depth: 6, cap: 20}),
          all_race_end: dump(field(tsd, '<TeamStadiumAllRaceEndInfo>k__BackingField'), 'Gallop.TeamStadiumAllRaceEndInfo', 0, FULL),
          deck: dump(field(tsd, '<TeamStadiumDeckInfo>k__BackingField'), 'Gallop.TeamStadiumDeckInfo', 0, {depth: 5, cap: 20}),
          opponents: dump(field(tsd, '<OpponentDataList>k__BackingField'), 'List<OpponentData>', 0, {depth: 5, cap: 5}),
        };
      } else out.work_error = 'WorkDataManager not found';

      // 3. Mode 'history' only: ONE heap scan (a short pause) for the race history the Race History screen loads.
      if (MODE === 'history') {
        const name = 'Gallop.TeamStadiumRaceHistoryUtil.History';
        const k = classes[name];
        if (!k) out.history_error = name + ' not found';
        else {
          const t0 = Date.now();
          const found = Il2Cpp.gc.choose(k);
          out.history_scan = {class: name, ms: Date.now() - t0, instances: found.length};
          out.history_summary = found.map(h => ({
            time: dump(field(h, 'TimeStamp'), 'System.Int64', 0, SHALLOW),
            result: dump(field(h, 'AllRaceResult'), 'enum', 0, SHALLOW),
            score: field(h, 'RaceTotalScorePoint'),
            team_class: field(h, 'TeamClass'),
            races: dump(field(h, 'RaceList'), 'List<Race>', 0, {depth: 0, cap: 0}),
          }));
          out.history = found.slice(0, 2).map(h => dump(h, name, 0, {depth: 8, cap: 40}));
        }
      }
      // 4. The screen open now (SceneManager's current view and its child, as the Companion's setup read finds them; no
      // scan): its fields a few levels deep. On Runner Selection: where the uma clicked in the list lives (2026-12-08).
      try {
        const sm = (() => {
          const S = Il2Cpp.domain.assembly('umamusume').image.class('Gallop.SceneManager');
          for (let c = S; c; c = c.parent) for (const f of c.fields) if (f.isStatic && tname(f) === 'Gallop.SceneManager') return f.value;
          return null;
        })();
        const hub = isNull(sm) ? null : field(sm, '_currentViewController');
        const typeOf = o => { try { return o.class.type.name; } catch (e) { return null; } };
        const child = isNull(hub) ? null : field(hub, '<ChildCurrentController>k__BackingField');
        out.screen = {hub: typeOf(hub), child: isNull(child) ? null : typeOf(child)};
        const ctl = isNull(child) ? hub : child;
        if (!isNull(ctl)) {
          const k = ctl.class;
          const lay = [];
          for (let c = k; c; c = c.parent) {
            const cn = (c.type && c.type.name) || '';
            if (/^(UnityEngine|System)\./.test(cn)) break;
            c.fields.forEach(f => { if (!f.isLiteral) lay.push(cn + '.' + f.name + ': ' + tname(f) + (f.isStatic ? ' (static)' : '')); });
          }
          out.screen.layout = lay;
          out.screen.values = dump(ctl, typeOf(ctl), 0, {depth: 3, cap: 4});
          // Edit Team (2026-12-08): the team as edited (_deckBuilder._tempDeckInfo) beside the saved one (DeckInfo), as
          // [race, member, trained id, style] (a style changed and not saved should differ).
          if (typeOf(ctl) === 'Gallop.TeamStadiumDeckViewController') {
            const ev = v => { if (isNull(v)) return null; if (typeof v === 'number') return v; try { return v.field('value__').value; } catch (e) { return String(v); } };
            const rows = info => { try { const l = field(info, '_memberList'); const n = l.field('_size').value; const it = l.field('_items').value; const o = [];
              for (let i = 0; i < n; i++) { const m = it.get(i); const c = field(m, '_trainedCharaData');
                o.push([field(m, 'RaceNumber'), field(m, 'MemberId'), isNull(c) ? null : num(c.field('_id').value), ev(field(m, '_runningStyle'))]); } return o; } catch (e) { return '<' + e.message + '>'; } };
            const b = field(ctl, '_deckBuilder');
            out.screen.edit = {temp: rows(field(b, '_tempDeckInfo')), saved: rows(field(b, '<DeckInfo>k__BackingField')),
              changed: field(b, '<IsDeckChanged>k__BackingField')};
          }
          // Runner Selection: the list's pick (the uma clicked). Layouts only (metadata: a deep walk of these UI objects hit
          // an access violation, 2026-12-08), for PartsRaceEntryCharacterSelect and the types its pick fields hold.
          const img = Il2Cpp.domain.assembly('umamusume').image;
          const layOf = cls => { const l = []; try { for (let c = cls; c; c = c.parent) {
            const cn = (c.type && c.type.name) || ''; if (/^(UnityEngine|System)\./.test(cn)) break;
            c.fields.forEach(f => { if (!f.isLiteral) l.push(cn + '.' + f.name + ': ' + tname(f) + (f.isStatic ? ' (static)' : '')); }); } } catch (e) { l.push('<err ' + e.message + '>'); } return l; };
          const find = n => { try { return img.class(n); } catch (e) { return null; } };
          out.screen.pick_layouts = {};
          for (const n of ['Gallop.PartsRaceEntryCharacterSelect', 'Gallop.CharacterButtonInfo', 'Gallop.PartsRaceEntryCharacterSelect.SetupParam',
                           'Gallop.PartsCardListVertical', 'Gallop.PartsChangeBaseCharaInfoHeader', 'Gallop.PartsCharacterNamePlate']) {
            const k = find(n); out.screen.pick_layouts[n] = k ? layOf(k) : null;
          }
          // The candidates, narrowly: plain numbers only (a trained uma by her _id, as the Companion's team read).
          const ecs = field(field(ctl, '_view'), '<EntryCharacterSelect>k__BackingField');
          const tid = c => { if (isNull(c)) return null; try { return num(c.field('_id').value); } catch (e) { return '<' + e.message + '>'; } };
          const enumv = v => { if (isNull(v)) return null; if (typeof v === 'number') return v; try { return v.field('value__').value; } catch (e) { return String(v); } };
          const btn = b => isNull(b) ? null : {id: field(b, 'Id'), trained: tid(field(b, '<TrainedChara>k__BackingField')),
            style: (() => { try { return enumv(field(b, '<RunningStyleExternal>k__BackingField')); } catch (e) { return '<' + e.message + '>'; } })()};
          const first = (arr) => { try { if (isNull(arr)) return null; if (arr.length !== undefined && arr.get) return arr.length ? tid(arr.get(0)) : 'empty';
            const n = arr.field('_size').value; return n ? tid(arr.field('_items').value.get(0)) : 'empty'; } catch (e) { return '<' + e.message + '>'; } };
          const g = (f) => { try { return f(); } catch (e) { return '<' + e.message + '>'; } };
          if (!isNull(ecs)) out.screen.pick = {
            race_num: g(() => field(ctl, '_raceNum')), member: g(() => field(ctl, '_selectedMemberId')), empty: g(() => field(ctl, '_isEmpty')),
            current_button: g(() => btn(field(ecs, '_currentButtonInfo'))),
            current_select_array: g(() => first(field(ecs, '_currentSelectDataArray'))),
            selected_list: g(() => first(field(ecs, '_selectedDataList'))),
            name_plate: g(() => tid(field(field(ecs, '_namePlate'), '_trainedCharaData'))),
            header_button: g(() => btn(field(field(ecs, '_partsChangeBaseCharaInfoHeader'), '_buttonInfo'))),
            list_selected_button: g(() => btn(field(field(ecs, '_cardList'), '_selectedButtonInfo'))),
            deck: g(() => { const l = field(field(ctl, '_currentDeckInfo'), '_memberList'); const n = l.field('_size').value; const it = l.field('_items').value; const o = [];
              for (let i = 0; i < n; i++) { const m = it.get(i); o.push([field(m, 'RaceNumber'), field(m, 'MemberId'), tid(field(m, '_trainedCharaData'))]); } return o; }),
          };
        }
      } catch (e) { out.screen_error = e.message; }
      scen.forEach((x, i) => send({type: 'scenario', index: i, key: x.key, size: x.size}, x.bytes));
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
        if p.get("type") == "scenario" and _data is not None:
            base = out_dir / f"team_trials_{label}_scenario{p['index']}"
            base.with_suffix(".bin").write_bytes(_data)
            base.with_suffix(".key").write_text(p.get("key") or "", encoding="utf-8")
            print(f"[+] race simulation {p['index']}: {p['size']} bytes")
        elif p.get("type") == "result":
            done["result"] = p["data"]
        elif p.get("type") == "fatal":
            done["error"] = f"{p.get('err')}\n{p.get('stack')}"

    session = frida.attach(pid)
    mode = "history" if label.startswith("history") else "plain"
    script = session.create_script(BRIDGE_JS.read_text(encoding="utf-8") + "\n" + AGENT.replace("%MODE%", mode))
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
    rd = r.get("round") or {}
    res, end = rd.get("result"), rd.get("all_race_end")
    races = (res or {}).get("<RaceResultArray>k__BackingField") or {}
    print(f"[+] round: state {rd.get('state')}, results {'none' if res is None else races.get('count', '?')} races,"
          f" round end {'none' if end is None else 'filled'}, opponent {'none' if rd.get('opponent') is None else 'picked'},"
          f" opponents listed {(rd.get('opponents') or {}).get('count', 0)}")
    print(f"[+] history holders (metadata): {len(r.get('history_holders', []))}")
    for h in r.get("history_holders", [])[:12]:
        print(f"    {h}")
    sc = r.get("screen") or {}
    print(f"[+] screen: {sc.get('hub')} / {sc.get('child')}, {len(sc.get('layout') or [])} fields")
    for f in (sc.get("layout") or [])[:60]:
        if any(w in f.lower() for w in ("select", "chara", "trained", "current", "index", "focus", "member", "deck")):
            print(f"    {f}")
    if sc.get("edit"):
        e = sc["edit"]
        diff = [(a, b) for a, b in zip(e["temp"], e["saved"]) if a != b] if isinstance(e["temp"], list) and isinstance(e["saved"], list) else e
        print(f"[+] edit: changed {e.get('changed')}, temp vs saved differ in {diff}")
    if sc.get("pick"):
        print(f"[+] pick: {json.dumps({k: v for k, v in sc['pick'].items() if k != 'deck'})}")
    if r.get("screen_error"):
        print(f"[!] screen: {r['screen_error']}")
    if r.get("history_scan"):
        print(f"[+] history scan: {r['history_scan']}")
    if r.get("history_error"):
        print(f"[!] {r['history_error']}")
    if r.get("work_error"):
        print(f"[!] {r['work_error']}")
    print(f"[+] full answer: {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
