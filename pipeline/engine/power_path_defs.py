"""Path helpers for power_gate.py and a board's own power_paths.py (scripts/ of the board folder), which lists the
board's high-current paths as PATHS = [S(...) / P(...), ...] and, optionally, ACCEPTED_VIAS = [(board, net, drill, (x, y),
max amps, reason), ...] for vias over the gate's rule that the owner accepted."""


def S(name, net, src, sinks, limit_mv, cite, extra=(), h=None):
    """A path: `src` and each sink's terminals are [(role, pad)] ('*' = every pad of that role on the net); sinks are
    [(label, [(role, pad)], amps)]; `extra` = board-frame points the raster must also cover; `h` = a raster floor (mm)
    for a path whose copper is planes and pours (the GND paths: the plane's raster at track size would be millions of
    cells)."""
    return dict(name=name, net=net, src=src, sinks=sinks, limit_mv=limit_mv, cite=cite, extra=list(extra), h=h)


def P(name, net, src, snk, amps, limit_mv, cite, extra=(), h=None):
    """A path with one sink."""
    return S(name, net, src, [("sink", snk, amps)], limit_mv, cite, extra, h)
