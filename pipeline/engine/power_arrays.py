"""Gate B: the power via arrays that are short of their vias (the gate B report lists them; the record refuses them).

power_links.py's arrays step lays each array of board.py POWER_LINK_ARRAYS first of all and records its vias in
gateB/power_links.json; every later step goes round them. Nothing checked that they were still there at the end.
cs_probe 2026-11-15 (gate B 50411cd2): the third 0.8 mm via of USB-C OUT's A4/B9 pad was laid 0.219 mm from a ground
pad its net keeps 0.25 mm from, recorded, and taken off again by the pours step's DRC pass (power_pours.clean). The
zones step printed one line about it in the stage log, and every gate B check passed, because the power gate tied the
socket's two VBUS pads as one end and sent the current to the other pad. With each pad as its own end the two vias
left carried 1.95 A of their 2.0 A at an even share and 2.34 A at 60 / 40.

An array is short when it has fewer vias of its net on the board than board.py asks: never placed (the record holds
fewer), or taken off since (a recorded spot with no via of the net on it). A board that cannot fit an array's count
lowers the count in its board.py, where the change shows; there is no accepted list.

    short(board, arrays, record)      the short arrays (pcbnew board; KiCad's python)
    summary(rows, arrays)             one line for the report"""
import json
import os


def load_record(path):
    """The arrays step's record ({array: [[x nm, y nm], ...]}), or {} when the file is missing or not JSON."""
    if not path or not os.path.exists(path):
        return {}
    try:
        j = json.load(open(path, encoding="utf-8"))
    except ValueError:
        return {}
    return {k: [tuple(p) for p in v] for k, v in j.items() if isinstance(v, list)}


def short(b, arrays, rec):
    """[{array, net, asked, placed, on_board, gone: [[x mm, y mm] KiCad frame]}], one row for each array of `arrays`
    (board.py POWER_LINK_ARRAYS: name -> (net, anchor, n, ...)) with fewer than n vias of its net on board `b`."""
    import pcbnew
    import netnames as NN
    at = {}
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            at.setdefault((t.GetPosition().x, t.GetPosition().y), set()).add(NN.bare(t.GetNetname()))
    rows = []
    for name, spec in arrays.items():
        net, asked = NN.bare(spec[0]), int(spec[2])
        pos = rec.get(name, [])
        here = [p for p in pos if net in at.get(tuple(p), ())]
        if len(here) < asked:
            rows.append(dict(array=name, net=net, asked=asked, placed=len(pos), on_board=len(here),
                             gone=[[round(pcbnew.ToMM(x), 4), round(pcbnew.ToMM(y), 4)] for x, y in pos
                                   if (x, y) not in here]))
    return rows


def summary(rows, arrays):
    """One line: every array whole, or how many are short."""
    n, vias = len(arrays), sum(int(s[2]) for s in arrays.values())
    if not rows:
        return f"{n} power via arrays, {vias} vias asked: every one is on the board"
    return (f"{len(rows)} of {n} power via arrays SHORT of their vias: " +
            "; ".join(f"{r['array']} ({r['net']}) {r['on_board']} of {r['asked']}" for r in rows))
