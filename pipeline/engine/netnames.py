"""Net-name helpers for the gate B scripts (list 4 item 6).

Eeschema names a local net '/NAME' and a power-symbol net 'NAME'. The scripts list rails by bare name ('BAT_F'), so
every comparison goes through bare(), every lookup through find(), and require() stops a script whose list names a
rail that is not on the board (it used to skip /BAT_CONN, /BAT_F, /SOLAR_F, /SOLAR_D and /LED_A silently).
"""


def bare(name):
    """'NAME' for '/NAME' or 'NAME' (hierarchical paths keep their last element)."""
    return (name or "").rsplit("/", 1)[-1]


def path(name):
    """A raw name or sheet path without its outer slashes: '/sub/SDA' -> 'sub/SDA', '/power/' -> 'power'. For
    import_board.py, which keeps the page in a name it carries over from someone else's project."""
    return (name or "").strip("/")


def find(board, name):
    """The board's NETINFO_ITEM for a bare or full net name; SystemExit if it is not on the board."""
    for cand in (name, "/" + bare(name), bare(name)):
        ni = board.FindNet(cand)
        if ni is not None and ni.GetNetCode() > 0:
            return ni
    hits = [n for k, n in board.GetNetsByName().items() if bare(str(k)) == bare(name) and n.GetNetCode() > 0]
    if len(hits) == 1:                                            # a paged schematic's '/<page>/NAME'
        return hits[0]
    raise SystemExit(f"net '{name}' is not on the board (checked '{name}', '/{bare(name)}', '{bare(name)}')")


def board_nets(board):
    return {bare(str(n)) for n in board.GetNetsByName().keys() if str(n)}


def require(board, names, what="rail"):
    """Fail when any listed name is missing from the board."""
    require_names(names, board_nets(board), what)


def require_names(names, have, what="rail"):
    """Fail when any listed name is missing from `have` (any mix of bare and '/NAME' names)."""
    have = {bare(n) for n in have}
    missing = sorted({bare(n) for n in names} - have)
    if missing:
        raise SystemExit(f"listed {what}(s) not on the board: {missing}")
    print(f"netnames: {len(set(names))} listed {what}s all on the board")
