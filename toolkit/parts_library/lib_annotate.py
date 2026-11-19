"""Merge hand-written (or agent-researched, then verified) facts into part records.

    python tools/lib_annotate.py patch.json [--source "what produced this patch"]

patch.json: {"patches": [{"id": "<part id>", "<field>": value, ...}, ...]}. Only the descriptive fields below can be set;
symbol / footprint / board usage come from lib_sync and are never touched here. An empty value ("" or []) leaves the field
as it is. Datasheet entries must name files that exist in datasheets/. Every change is logged and added to the part's
history, so a wrong fact can be traced back to the patch that brought it in.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib_common import DATASHEETS, all_parts, part_path, save_json, today, log, part_status
import lib_catalog

FIELDS = ("name", "category", "mpn", "manufacturer", "description", "datasheet", "datasheet_url", "kb", "verification",
          "stock", "alternates", "notes", "keep", "evidence")
CATEGORIES = ("IC: power", "IC: logic/interface", "IC: sensor", "IC: memory", "Module: RF/MCU", "Transistor", "Diode",
              "LED", "Passive: resistor", "Passive: capacitor", "Passive: inductor", "Passive: ferrite", "Protection: fuse",
              "Connector", "Test point", "Mechanical")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("patch")
    ap.add_argument("--source", default="")
    a = ap.parse_args()
    patches = json.load(open(a.patch, encoding="utf-8"))
    patches = patches.get("patches", patches) if isinstance(patches, dict) else patches
    parts = all_parts()
    changed, problems = [], []
    for pt in patches:
        pid = pt.get("id")
        if pid not in parts:
            problems.append(f"unknown part {pid}")
            continue
        p = parts[pid]
        fields = []
        for k, v in pt.items():
            if k == "id" or v in ("", [], {}, None):
                continue
            if k not in FIELDS:
                problems.append(f"{pid}: field {k} is not hand-editable; ignored")
                continue
            if k == "category" and v not in CATEGORIES:
                problems.append(f"{pid}: category '{v}' not in {CATEGORIES}; ignored")
                continue
            if k == "datasheet":
                v = [d if isinstance(d, dict) else dict(file=d) for d in v]
                bad = [d["file"] for d in v if not os.path.exists(os.path.join(DATASHEETS, d["file"]))]
                if bad:
                    problems.append(f"{pid}: datasheet files not in datasheets/: {bad}; ignored")
                    continue
            if k == "verification":
                v = {kk: vv for kk, vv in v.items() if vv}
                if not v:
                    continue
            if p.get(k) != v:
                p[k] = v
                fields.append(k)
        if fields:
            p.setdefault("history", []).append(dict(date=today(), event=f"annotated {', '.join(fields)}" +
                                                    (f" ({a.source})" if a.source else "")))
            p["status"] = part_status(p)
            save_json(part_path(pid), p)
            changed.append(f"{pid}: {', '.join(fields)}")
    log([f"annotate from {os.path.basename(a.patch)}" + (f" ({a.source})" if a.source else ""),
         f"{len(changed)} parts changed", *[f"  {c}" for c in changed], *[f"  problem: {x}" for x in problems]])
    lib_catalog.build()
    print(f"annotated {len(changed)} parts, {len(problems)} problems")
    for x in problems:
        print("  ", x)


if __name__ == "__main__":
    main()
