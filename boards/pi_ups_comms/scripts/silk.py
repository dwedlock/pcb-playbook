"""Reference-designator placement: first clear spot around each part, else hide (stays on F.Fab)."""
import pcbnew

MM, TO = pcbnew.FromMM, pcbnew.ToMM
GAP = 0.15


def _box(bb, grow=0.0):
    return (TO(bb.GetLeft()) - grow, TO(bb.GetTop()) - grow, TO(bb.GetRight()) + grow, TO(bb.GetBottom()) + grow)


def _hit(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def place_refs(b, fixed_text_boxes=(), keep_out=()):
    edge = _box(b.GetBoardEdgesBoundingBox(), -0.3)
    obstacles = [_box(p.GetBoundingBox(), GAP) for fp in b.GetFootprints() for p in fp.Pads()]
    obstacles += list(keep_out)
    for d in b.GetDrawings():   # board-level silk text and the internal slot cut-out
        if d.GetLayer() == pcbnew.F_SilkS or (d.GetLayer() == pcbnew.Edge_Cuts and d.GetShape() == pcbnew.SHAPE_T_POLY):
            obstacles.append(_box(d.GetBoundingBox(), GAP))
    for fp in b.GetFootprints():   # other footprints' silk artwork
        for g in fp.GraphicalItems():
            if g.GetLayer() == pcbnew.F_SilkS and g.GetClass() != "PCB_TEXT":
                obstacles.append(_box(g.GetBoundingBox(), 0.05))
    placed = list(fixed_text_boxes)
    hidden = []
    # big parts first so small ones fill the gaps
    def area(f):
        bb = f.GetCourtyard(pcbnew.F_CrtYd).BBox()
        return TO(bb.GetWidth()) * TO(bb.GetHeight())
    fps = sorted(b.GetFootprints(), key=lambda f: -area(f))
    for fp in fps:
        ref = fp.Reference()
        if not ref.IsVisible():
            continue
        cy = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
        cx0, cy0, cx1, cy1 = _box(cy)
        ref.SetTextAngle(pcbnew.EDA_ANGLE(0, pcbnew.DEGREES_T))
        tb = _box(ref.GetBoundingBox())
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        mx, my = (cx0 + cx1) / 2, (cy0 + cy1) / 2
        cands = [(mx, cy0 - th / 2 - 0.1), (mx, cy1 + th / 2 + 0.1),
                 (cx0 - tw / 2 - 0.1, my), (cx1 + tw / 2 + 0.1, my),
                 (cx0 - tw / 2 - 0.1, cy0 - th / 2), (cx1 + tw / 2 + 0.1, cy0 - th / 2),
                 (cx0 - tw / 2 - 0.1, cy1 + th / 2), (cx1 + tw / 2 + 0.1, cy1 + th / 2)]
        for step in (0.0, 0.6, 1.2):
            for x, y in cands:
                for dx, dy in ((0, 0), (step, 0), (-step, 0), (0, step), (0, -step)):
                    box = (x + dx - tw / 2, y + dy - th / 2, x + dx + tw / 2, y + dy + th / 2)
                    if box[0] < edge[0] or box[1] < edge[1] or box[2] > edge[2] or box[3] > edge[3]:
                        continue
                    if any(_hit(box, o) for o in obstacles) or any(_hit(box, o) for o in placed):
                        continue
                    ref.SetPosition(pcbnew.VECTOR2I(MM(x + dx), MM(y + dy)))
                    placed.append(box)
                    break
                else:
                    continue
                break
            else:
                continue
            break
        else:
            ref.SetVisible(False)
            hidden.append(fp.GetReference())
    print("refs placed:", len(placed) - len(fixed_text_boxes), "hidden:", hidden)
