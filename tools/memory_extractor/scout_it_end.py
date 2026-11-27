"""One-shot, read-only probe: does Independent Training hand the client any race replay data?

Question (owner, 2026-11-27): can IT data hold more than the Training Log receipt, e.g. the race simulation
(`race_scenario`, what Hakuraku / uma-ladder's scenario_decode.py read)? The 09-25 scouting lists one IT class with
such a field: Gallop.IdleSingleModeEndInfo (End / Result responses: progress_log_info + end_info). Its race_scenario
and race_start_info were never read.

What this does, with the game open (best: a finished run's Training Log open):
  1. metadata only (no freeze): every class with "idle" in its name, in this game version, that has a field named
     like scenario / simulate / replay / race_start;
  2. ONE heap scan (a short freeze) for Gallop.IdleSingleModeEndInfo: per instance, which fields are filled, the
     race_start_info's shape, and race_scenario's length. A filled race_scenario is saved next to this script.
No hooks, no writes to the game; detaches when done.

    py -3 probe_it_end.py <il2cpp_bridge.js> <out dir>
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

PROCESS_NAME = "UmamusumePrettyDerby.exe"

AGENT = r"""
setTimeout(() => {
  Il2Cpp.perform(() => {
    try {
      send({type: 'init'});
      const out = {replay_fields: {}, instances: []};
      const RX = /scenario|simulat|replay|race_?start/i;
      ['umamusume', 'umamusume.Http'].forEach(asm => {
        let img; try { img = Il2Cpp.domain.assembly(asm).image; } catch (e) { return; }
        img.classes.forEach(k => {
          const n = (k.type && k.type.name) || k.name || '';
          if (!/idle/i.test(n)) return;
          const hits = [];
          try { k.fields.forEach(f => {
            if (f.isStatic || f.isLiteral || f.isThreadStatic) return;
            if (RX.test(f.name)) hits.push(f.name + ':' + ((f.type && f.type.name) || '?'));
          }); } catch (e) {}
          if (hits.length) out.replay_fields['[' + asm + '] ' + n] = hits;
        });
      });

      function isNull(v) {
        if (v === null || v === undefined) return true;
        try { return typeof v.isNull === 'function' && v.isNull(); } catch (e) { return false; }
      }
      function brief(v, t, depth) {
        if (isNull(v)) return null;
        if (typeof v === 'number' || typeof v === 'boolean') return v;
        if (t === 'System.String') { const s = v.content; return s == null ? null : {len: s.length, head: s.slice(0, 8)}; }
        if (t === 'System.Int64' || t === 'System.UInt64') { try { return v.toString(); } catch (e) { return '?'; } }
        if (t && t.endsWith('[]')) {
          let n = 0; try { n = v.length; } catch (e) { return '<arr>'; }
          const o = {array: n};
          if (n > 0 && depth < 2) { try { o.first = brief(v.get(0), t.slice(0, -2), depth + 1); } catch (e) {} }
          return o;
        }
        if (depth < 2 && v.class) {
          const o = {};
          try { v.class.fields.forEach(f => {
            if (f.isStatic || f.isLiteral || f.isThreadStatic) return;
            try { o[f.name] = brief(v.field(f.name).value, f.type.name, depth + 1); } catch (e) { o[f.name] = '<err>'; }
          }); } catch (e) {}
          return o;
        }
        return '<' + t + '>';
      }

      const http = Il2Cpp.domain.assembly('umamusume.Http').image;
      const cls = http.class('Gallop.IdleSingleModeEndInfo');
      const t0 = Date.now();
      const insts = Il2Cpp.gc.choose(cls);
      out.scan_ms = Date.now() - t0;
      insts.forEach((inst, i) => {
        const filled = {};
        cls.fields.forEach(f => {
          if (f.isStatic || f.isLiteral || f.isThreadStatic) return;
          let v; try { v = inst.field(f.name).value; } catch (e) { filled[f.name] = '<err>'; return; }
          if (f.name === 'race_start_info') filled[f.name] = brief(v, f.type.name, 0);
          else if (f.name === 'chara_info') filled[f.name] = isNull(v) ? null : '<SingleModeChara>';
          else filled[f.name] = brief(v, f.type.name, 1);
        });
        out.instances.push(filled);
        try {
          const s = inst.field('race_scenario').value;
          if (!isNull(s) && s.content) send({type: 'scenario', index: i, text: s.content});
        } catch (e) {}
      });
      // Who keeps an end info (metadata), and the game's own obscured copy (one more scan).
      out.holders = [];
      ['umamusume', 'umamusume.Http'].forEach(asm => {
        let img; try { img = Il2Cpp.domain.assembly(asm).image; } catch (e) { return; }
        img.classes.forEach(k => {
          try { k.fields.forEach(f => {
            const t = (f.type && f.type.name) || '';
            if (/IdleSingleModeEndInfo/.test(t)) out.holders.push('[' + asm + '] ' + k.type.name + '.' + f.name + ':' + t + (f.isStatic ? ' (static)' : ''));
          }); } catch (e) {}
        });
      });
      const ocls = Il2Cpp.domain.assembly('umamusume').image.class('Gallop.ObscuredIdleSingleModeEndInfo');
      const t1 = Date.now();
      const oinsts = Il2Cpp.gc.choose(ocls);
      out.obscured_scan_ms = Date.now() - t1;
      out.obscured = oinsts.map(inst => {
        const o = {};
        try { const rs = inst.field('<RaceStartInfo>k__BackingField').value; o.race_start_info = isNull(rs) ? null : brief(rs, 'Gallop.SingleRaceStartInfo', 0); } catch (e) { o.race_start_info = '<err>'; }
        try { const sc = inst.field('<RaceScenario>k__BackingField').value; const h = sc.field('hiddenValue').value; o.race_scenario_chars = isNull(h) ? 0 : h.length; } catch (e) { o.race_scenario_chars = '<err ' + e.message + '>'; }
        return o;
      });
      send({type: 'result', data: out});
    } catch (e) {
      send({type: 'fatal', err: e.message, stack: e.stack});
    }
  });
}, 0);
"""


def main() -> int:
    bridge, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)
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
        if p.get("type") == "scenario":
            f = out_dir / f"race_scenario_{p['index']}.txt"
            f.write_text(p["text"], encoding="ascii", errors="replace")
            print(f"[+] saved {f.name} ({len(p['text'])} chars)")
        elif p.get("type") == "result":
            (out_dir / "probe_it_end.json").write_text(json.dumps(p["data"], indent=1))
            done["result"] = p["data"]
        elif p.get("type") == "fatal":
            done["error"] = f"{p.get('err')}\n{p.get('stack')}"

    session = frida.attach(pid)
    script = session.create_script(bridge.read_text(encoding="utf-8") + "\n" + AGENT)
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
    print(f"[+] IT classes with replay-like fields: {len(r['replay_fields'])}")
    for k, v in r["replay_fields"].items():
        print(f"    {k}: {', '.join(v)}")
    print(f"[+] IdleSingleModeEndInfo instances: {len(r['instances'])} (scan {r['scan_ms']} ms)")
    for i, inst in enumerate(r["instances"]):
        print(f"    #{i} race_scenario={inst.get('race_scenario')} race_start_info="
              f"{'null' if inst.get('race_start_info') is None else 'filled'}")
    print(f"[+] full answer: {out_dir / 'probe_it_end.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
