"""Create <board>.kicad_pro from a KiCad 10 project file (KICAD_PRO_TEMPLATE, else the pipeline's templates/kicad10.kicad_pro:
the same settings schema), with the board's own name, an empty sheet list and no leftover net-class patterns. gen_pcb.write_rules()
then fills the net classes."""
import json
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import toolpaths                                 # noqa: E402  (list 10 item 15: the template from the environment)


def make(prj_dir, name):
    j = json.load(open(toolpaths.kicad_pro_template(), encoding="utf-8"))
    j["meta"]["filename"] = f"{name}.kicad_pro"
    j["sheets"] = []
    j["boards"] = []
    j["net_settings"]["netclass_patterns"] = []
    j["net_settings"]["netclass_assignments"] = None
    j["net_settings"]["classes"] = [c for c in j["net_settings"]["classes"] if c["name"] == "Default"]
    j["text_variables"] = {}
    j["libraries"] = {"pinned_footprint_libs": [], "pinned_symbol_libs": []}
    j.setdefault("schematic", {})["used_designators"] = ""
    if "top_level_sheets" in j["schematic"]:
        j["schematic"]["top_level_sheets"] = [{"filename": f"{name}.kicad_sch", "name": name,
                                               "uuid": "00000000-0000-0000-0000-000000000000"}]
    path = os.path.join(prj_dir, f"{name}.kicad_pro")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(j, indent=2))
    # project library tables (unless the board has its own: new_board.py writes them, with any borrowed libraries)
    if os.path.exists(os.path.join(prj_dir, "sym-lib-table")) and os.path.exists(os.path.join(prj_dir, "fp-lib-table")):
        return path
    with open(os.path.join(prj_dir, "sym-lib-table"), "w", encoding="utf-8", newline="\n") as f:
        f.write(f'(sym_lib_table\n\t(version 7)\n\t(lib (name "{name}") (type "KiCad") (uri "${{KIPRJMOD}}/{name}.kicad_sym") (options "") (descr "generated"))\n)\n')
    with open(os.path.join(prj_dir, "fp-lib-table"), "w", encoding="utf-8", newline="\n") as f:
        f.write(f'(fp_lib_table\n\t(version 7)\n\t(lib (name "{name}") (type "KiCad") (uri "${{KIPRJMOD}}/{name}.pretty") (options "") (descr "generated"))\n)\n')
    return path


if __name__ == "__main__":
    print(make(sys.argv[1], sys.argv[2]))
