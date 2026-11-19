"""Parallel Freerouting trials (the owner 2026-10-17: "yes please build that pipeline"): one pass run N times side by side,
each on its own copy of the board with one optimizer thread and its own Freerouting user folder, each with settings
taken from a fixed table by its trial id; the best by a fixed score goes back to the board.

Freerouting routes on one thread, and its optimizer is held to one (FR_THREADS=1) because more threads give a different
board on every run. So a pass used one core of a 16-thread PC (6 % CPU). N one-thread trials use the other cores in the
same wall time, and each stays reproducible: rerunning trial k alone (FR_TRIAL=k) gives the same copper.

    python route_trials.py <pass> [--trials N] [--keep]      (KiCad's python, with the board's environment)

N: --trials, else FR_TRIALS, else cpu_count - 2, capped by memory (FR_TRIAL_MEM_GB per trial, default 2) and by
FR_TRIALS_MAX. N = 1 runs route_fr.py exactly as before. Trial 0 always has the pass's own settings (the single run), so
N trials never score worse than one. A trial still running after FR_TRIAL_TIMEOUT seconds (default 900 + 360 s per
pass) is stopped together with its Freerouting and counts as failed.

Trial k > 0 varies, deterministically from k (trial_settings):
  - net order: the DSN's nets shuffled with seed k (Freerouting follows its input order: list 10, canonical_order);
  - via cost (--router.costs.via_costs), rip-up cost (--router.costs.start_ripup_costs);
  - layer direction cost: every wrong-way cost scaled;
  - pass count: the pass's maximum passes scaled.

FR_TRIAL_FINISH (comma-separated engine scripts, the route stage's "route_finish") runs those steps on every trial's
copy after Freerouting, and the score is taken after them: cs_ptz's four trials picked one with 8 opens out of
Freerouting that the A* finish left at 6, while a 9-open trial finished at 4 (docs/02). The winner's board then already
carries the finish; with one trial the steps run on the board after the plain pass, so the caller never runs them again.

Score, lowest wins: open connections (kicad-cli DRC, unconnected items), DRC errors, wrong-way share of the new copper
on layers with a preferred direction (%, one decimal), new vias, new track length (mm, one decimal), trial id. The
trials, their settings, scores and times go to route/trials/<pass>/trials.json; the winner's board, DSN, SES and
Freerouting log replace the pass's own, and the log line says how to rerun it alone.

Only the pass's board is touched: each trial routes route/trials/<pass>/tNN/<name>.kicad_pcb (a copy), and the winner
is copied over PCB_FILE / the board, which is what the route stage's next step reads."""
import argparse
import concurrent.futures
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time

import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

ENGINE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(ENGINE))

# trial k > 0: one value per axis, mixed-radix from k - 1 so the first trials change one thing each round
VIA_COSTS = (None, 25, 100)            # Freerouting's default is 50
DIR_SCALE = (1.0, 0.6, 1.6)            # wrong-way trace cost x this
PASS_SCALE = (1.0, 1.5)                # the pass's -mp x this
RIPUP = (None, 50, 200)                # start_ripup_costs; Freerouting's default is 100
FINISH = [s for s in os.environ.get("FR_TRIAL_FINISH", "").split(",") if s]   # steps run on each trial before its score
FINISH_TIMEOUT = 600                   # s added to the trial timeout when the finish steps run in it


def trial_settings(k):
    """The settings of trial k (k = 0: the pass as it is). Pure function of k: rerunning trial k reproduces it."""
    k = int(k)
    if k <= 0:
        return {"trial": 0, "order_seed": None, "via_costs": None, "dir_scale": 1.0, "pass_scale": 1.0, "ripup": None}
    i = k - 1
    return {"trial": k, "order_seed": k, "via_costs": VIA_COSTS[i % 3], "dir_scale": DIR_SCALE[(i // 3) % 3],
            "pass_scale": PASS_SCALE[(i // 9) % 2], "ripup": RIPUP[(i // 18) % 3]}


def current():
    """This process's trial (FR_TRIAL), or None for a plain pass."""
    v = os.environ.get("FR_TRIAL")
    return trial_settings(v) if v not in (None, "") else None


def router_args(t):
    out = []
    if t and t["via_costs"] is not None:
        out.append(f"--router.costs.via_costs={t['via_costs']}")
    if t and t["ripup"] is not None:
        out.append(f"--router.costs.start_ripup_costs={t['ripup']}")
    return out


def passes(t, n):
    return max(1, round(n * t["pass_scale"])) if t else n


def dir_scale(t):
    return t["dir_scale"] if t else 1.0


def shuffle_nets(txt, seed):
    """The DSN's (net ...) blocks in the network section in a seeded order (classes and everything else as they are)."""
    if seed is None:
        return txt
    ls = txt.split("\n")
    try:
        n0 = next(i for i, ln in enumerate(ls) if ln.startswith("  (network"))
    except StopIteration:
        return txt
    blocks, i = [], n0 + 1
    while i < len(ls) and ls[i].startswith("    (net "):
        j = i + 1
        while j < len(ls) and not ls[j].startswith("    ("):
            if ls[j] == "  )":
                break
            j += 1
        blocks.append(ls[i:j])
        i = j
    if len(blocks) < 2:
        return txt
    random.Random(seed).shuffle(blocks)
    return "\n".join(ls[:n0 + 1] + [ln for b in blocks for ln in b] + ls[i:])


def describe(t):
    parts = []
    if t["order_seed"] is not None:
        parts.append(f"net order seed {t['order_seed']}")
    if t["via_costs"] is not None:
        parts.append(f"via cost {t['via_costs']}")
    if t["ripup"] is not None:
        parts.append(f"rip-up cost {t['ripup']}")
    if t["dir_scale"] != 1.0:
        parts.append(f"wrong-way cost x{t['dir_scale']}")
    if t["pass_scale"] != 1.0:
        parts.append(f"passes x{t['pass_scale']}")
    return ", ".join(parts) or "the pass's own settings"


# ------------------------------------------------------------------------------------------------------------ runner
def auto_n():
    """cpu_count - 2, capped by memory (FR_TRIAL_MEM_GB per trial, default 2) and FR_TRIALS_MAX."""
    n = max(1, (os.cpu_count() or 1) - 2)
    try:
        avail = next(int(ln.split()[1]) for ln in open("/proc/meminfo") if ln.startswith("MemAvailable")) / 2 ** 20
    except (OSError, StopIteration):
        avail = None
        try:                                    # Windows
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + \
                           [(f, ctypes.c_ulonglong) for f in ("tp", "ap", "tpf", "apf", "tv", "av", "aev")]
            m = MS()
            m.dwLength = ctypes.sizeof(MS)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                avail = m.ap / 2 ** 30
        except Exception:
            pass
    if avail is not None:
        n = min(n, max(1, int(avail // float(os.environ.get("FR_TRIAL_MEM_GB", "2")))))
    if os.environ.get("FR_TRIALS_MAX"):
        n = min(n, int(os.environ["FR_TRIALS_MAX"]))
    return n


def trial_count(arg=None):
    if arg:
        return max(1, int(arg))
    if os.environ.get("FR_TRIALS"):
        return max(1, int(os.environ["FR_TRIALS"]))
    return auto_n()


def drc(pcb):
    """kicad-cli DRC of a trial board (its own .kicad_dru beside it) to drc.json; runs in the trial's thread."""
    import toolpaths
    rep = os.path.join(os.path.dirname(pcb), "drc.json")
    subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "-o", rep, pcb],
                   capture_output=True, text=True)
    return rep


def opens_of(rep):
    return len(json.load(open(rep, encoding="utf-8")).get("unconnected_items", []))


def finish(pcb, env, log=None):
    """FR_TRIAL_FINISH's steps on one board (a trial's copy, or the board itself with one trial); returns the exit code."""
    for s in FINISH:
        rc = subprocess.run([sys.executable, "-u", os.path.join(ENGINE, "run.py"), s], env=dict(env, PCB_FILE=pcb),
                            stdout=log, stderr=subprocess.STDOUT if log else None).returncode
        if rc:
            return rc
    return 0


def score(pcb, before_pcb, pref):
    """(open, DRC errors, wrong-way %, new vias, new length mm) of a trial board, and the details."""
    import pcbnew
    from kio import load_board
    j = json.load(open(os.path.join(os.path.dirname(pcb), "drc.json"), encoding="utf-8"))
    opens = len(j.get("unconnected_items", []))
    errors = sum(1 for v in j.get("violations", []) if v.get("severity") == "error")
    key = lambda t: (t.GetClass(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetNetname())
    old = {key(t) for t in load_board(before_pcb).GetTracks()}
    b = load_board(pcb)
    canon = {b.GetLayerName(l): b.GetStandardLayerName(l) for l in b.GetEnabledLayers().CuStack()}
    vias, length, right, wrong = 0, 0.0, 0.0, 0.0
    for t in b.GetTracks():
        if key(t) in old:
            continue
        if t.GetClass() == "PCB_VIA":
            vias += 1
            continue
        L = pcbnew.ToMM(t.GetLength())
        length += L
        d = pref.get(canon.get(b.GetLayerName(t.GetLayer()), ""))
        if not d:
            continue
        dx, dy = abs(t.GetEnd().x - t.GetStart().x), abs(t.GetEnd().y - t.GetStart().y)
        along = (dx > 0 and dy == 0) if d == "horizontal" else (dy > 0 and dx == 0)
        if along:
            right += L
        else:
            wrong += L
    ww = 100.0 * wrong / (right + wrong) if right + wrong else 0.0
    boxed = box_hits(b, old, key)
    return (opens, errors + boxed, round(ww, 1), vias, round(length, 1)), \
        {"open": opens, "drc_errors": errors, "keepout_box_hits": boxed, "wrong_way_pct": round(ww, 1),
         "new_vias": vias, "new_length_mm": round(length, 1)}


def box_hits(b, old, key):
    """New tracks and vias of a net that may not be there inside the board's placement.KEEPOUT_BOXES, counted like DRC
    errors so a trial that leaves one loses (the end check fails it): a box's allowed parts' nets may enter, nothing
    else; a via counts on every box, a track on its box's side. cs_rad 2026-11-03: the winning trial put an LED via
    0.006 mm into the GNSS box (allowed boxes are no router keep-out: the module's own nets route into them)."""
    import pcbnew
    try:
        import placement as PL
        from design import ROLE
        import netnames as NN
    except ImportError:
        return 0
    boxes = getattr(PL, "KEEPOUT_BOXES", [])
    if not boxes:
        return 0
    TO = pcbnew.ToMM
    fps = {fp.GetReference(): fp for fp in b.GetFootprints()}
    side = {"F": pcbnew.F_Cu, "B": pcbnew.B_Cu}
    hits = 0
    for x0, y0, x1, y1, sd, _tag, *allowed in boxes:
        ok = {NN.bare(p.GetNetname()) for r in (allowed[0] if allowed else ()) if ROLE.get(r) in fps
              for p in fps[ROLE[r]].Pads()}
        for t in b.GetTracks():
            if key(t) in old or NN.bare(t.GetNetname()) in ok:
                continue
            if t.GetClass() != "PCB_VIA" and sd in side and t.GetLayer() != side[sd]:
                continue
            bb = t.GetBoundingBox()
            l, r_ = TO(bb.GetLeft()) - 20.0, TO(bb.GetRight()) - 20.0          # board frame (gen_pcb.K)
            top, bot = PL.H + 20.0 - TO(bb.GetTop()), PL.H + 20.0 - TO(bb.GetBottom())
            if l < x1 and r_ > x0 and bot < y1 and top > y0:
                hits += 1
    return hits


def run_trial(k, pas, pcb, tdir, env, timeout):
    """Route trial k on its own copy; returns (k, exit code, seconds)."""
    name = os.path.basename(pcb)
    if os.path.isdir(tdir):
        shutil.rmtree(tdir)
    os.makedirs(tdir)
    copy = os.path.join(tdir, name)
    shutil.copyfile(pcb, copy)
    stem = os.path.splitext(pcb)[0]
    for ext in (".kicad_pro", ".kicad_dru"):
        src = stem + ext
        if not os.path.exists(src):
            src = os.path.join(PRJ, BC.NAME + ext)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.splitext(copy)[0] + ext)
    fr_home = os.path.join(tdir, ".freerouting")
    own = os.path.join(PRJ, ".freerouting", "freerouting", "freerouting.json")
    if os.path.exists(own):
        os.makedirs(os.path.join(fr_home, "freerouting"))
        shutil.copyfile(own, os.path.join(fr_home, "freerouting", "freerouting.json"))
    e = dict(env, PCB_FILE=copy, FR_HOME=fr_home, FR_THREADS="1", FR_TRIAL=str(k), FR_TRIES="1")
    t0 = time.time()
    with open(os.path.join(tdir, "trial.log"), "w", encoding="utf-8") as log:
        # its own process group, so a stopped trial takes its Freerouting JVM with it (a crashed routing job leaves the
        # JVM idle for ever: cs_probe's fanout pass, 2026-10-16)
        grp = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        p = subprocess.Popen([sys.executable, "-u", os.path.join(ENGINE, "run.py"), "route_fr", pas], env=e,
                             stdout=log, stderr=subprocess.STDOUT, **grp)
        try:
            rc = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            else:
                import signal
                os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            log.write(f"\ntrial {k}: stopped after {timeout:.0f} s (FR_TRIAL_TIMEOUT)\n")
            rc = -9
    fr_open = None
    if rc == 0 and FINISH:
        fr_open = opens_of(drc(copy))           # straight out of Freerouting, for the record
        with open(os.path.join(tdir, "trial.log"), "a", encoding="utf-8") as log:
            log.write(f"\ntrial {k}: {fr_open} open out of Freerouting; finish steps {', '.join(FINISH)}\n")
            log.flush()
            rc = finish(copy, e, log)
    sec = time.time() - t0
    if rc == 0:
        drc(copy)
    return k, rc, sec, fr_open


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pass_name")
    ap.add_argument("--trials", help="number of trials (else FR_TRIALS, else cpu_count - 2 capped by memory)")
    ap.add_argument("--keep", action="store_true", help="keep every trial's folder (default: the winner's only)")
    a = ap.parse_args()
    import route_fr as RF
    n = trial_count(a.trials)
    if n <= 1:
        print(f"route trials {a.pass_name}: 1 trial (FR_TRIALS / cpu count): plain route_fr"
              + (f", then {', '.join(FINISH)}" if FINISH else ""), flush=True)
        RF.main(a.pass_name)
        if FINISH and finish(RF.PCB, dict(os.environ)):
            raise SystemExit(f"route trials {a.pass_name}: a finish step failed ({', '.join(FINISH)})")
        return
    pcb = RF.PCB
    base = os.path.join(RF.RT, "trials", a.pass_name)
    os.makedirs(base, exist_ok=True)
    before = os.path.join(base, "before.kicad_pcb")
    shutil.copyfile(pcb, before)
    mp = RF.PASSES[a.pass_name][2]
    timeout = float(os.environ.get("FR_TRIAL_TIMEOUT", 900 + 240 * mp * max(PASS_SCALE) + (FINISH_TIMEOUT if FINISH else 0)))
    pref = {k: v for k, v in RF.DIRECTION.items()}
    pref.update({k: d for k, (d, _p, _w) in RF.layer_costs().items()})
    env = dict(os.environ)
    print(f"route trials {a.pass_name}: {n} trials side by side, one optimizer thread each (cpu {os.cpu_count()})"
          + (f"; each scored after {', '.join(FINISH)}" if FINISH else ""), flush=True)
    t0 = time.time()
    res = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=n) as ex:
        futs = [ex.submit(run_trial, k, a.pass_name, pcb, os.path.join(base, f"t{k:02d}"), env, timeout) for k in range(n)]
        for f in concurrent.futures.as_completed(futs):
            k, rc, sec, fr_open = f.result()
            res[k] = {"exit": rc, "seconds": round(sec, 1)}
            if fr_open is not None:
                res[k]["fr_open"] = fr_open
            print(f"  t{k:02d} done in {sec:.0f} s (exit {rc})", flush=True)
    wall = time.time() - t0
    rows = []
    for k in range(n):
        t = trial_settings(k)
        tdir = os.path.join(base, f"t{k:02d}")
        copy = os.path.join(tdir, os.path.basename(pcb))
        row = dict(t, settings=describe(t), **res[k])
        if res[k]["exit"] == 0:
            s, detail = score(copy, before, pref)
            row.update(detail)
            row["score"] = list(s) + [k]
        else:
            row["score"] = None
        rows.append(row)
    ok = [r for r in rows if r["score"]]
    for r in rows:
        fr = f" (Freerouting {r['fr_open']})" if "fr_open" in r else ""
        print(f"  t{r['trial']:02d}: " + (f"open {r['open']}{fr}, DRC errors {r['drc_errors']}, wrong way {r['wrong_way_pct']} %, "
                                          f"{r['new_vias']} vias, {r['new_length_mm']} mm" if r["score"] else
                                          f"FAILED (exit {r['exit']}, see {os.path.relpath(os.path.join(base, 't%02d' % r['trial'], 'trial.log'))})")
              + f"  [{r['settings']}; {r['seconds']:.0f} s]")
    if not ok:
        raise SystemExit(f"route trials {a.pass_name}: every trial failed")
    win = min(ok, key=lambda r: r["score"])
    k = win["trial"]
    wdir = os.path.join(base, f"t{k:02d}")
    shutil.copyfile(os.path.join(wdir, os.path.basename(pcb)), pcb)
    for f in (f"{a.pass_name}.dsn", f"{a.pass_name}.ses", f"{a.pass_name}.log"):
        src = os.path.join(wdir, "route", f)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(RF.RT, f))
    single = rows[0]
    out = {"pass": a.pass_name, "board": os.path.basename(pcb), "trials": n, "wall_s": round(wall, 1),
           "cpu_count": os.cpu_count(), "finish": FINISH, "winner": k, "winner_settings": win["settings"],
           "rerun": f"FR_TRIAL={k} FR_THREADS=1 python pipeline/pcb.py <board> run --kicad route_fr {a.pass_name}",
           "score_order": ["open", "drc_errors", "wrong_way_pct", "new_vias", "new_length_mm", "trial"], "rows": rows}
    json.dump(out, open(os.path.join(base, "trials.json"), "w", encoding="utf-8"), indent=1)
    if not a.keep:
        for r in rows:
            d = os.path.join(base, f"t{r['trial']:02d}")
            if r["trial"] != k and os.path.isdir(d):
                shutil.rmtree(d, ignore_errors=True)
    print(f"route trials {a.pass_name}: winner t{k:02d} ({win['settings']}): open {win['open']}, DRC errors "
          f"{win['drc_errors']}, wrong way {win['wrong_way_pct']} %, {win['new_vias']} vias, {win['new_length_mm']} mm; "
          f"trial 0 (single run): " + (f"open {single['open']}" if single["score"] else "failed")
          + f"; {n} trials in {wall:.0f} s wall", flush=True)
    print(f"route trials {a.pass_name}: rerun the winner alone with FR_TRIAL={k} FR_THREADS=1 (route_fr {a.pass_name}); "
          f"every trial: {os.path.relpath(os.path.join(base, 'trials.json'))}", flush=True)


if __name__ == "__main__":
    main()
