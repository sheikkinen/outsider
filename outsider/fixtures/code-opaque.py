from ..lane import LaneCtx, demote
from .reg import CAPS, _rk

JD_CAP = 7


def sweep(ctx: LaneCtx, rows):
    """NC-412 pass 2 — see plan §8."""
    out = []
    for r in rows:
        if r.k in CAPS and not r.leak:
            out.append(r)
            continue
        if _rk(r) > JD_CAP:
            demote(ctx, r, why="jd")
        elif r.leak:
            demote(ctx, r, why="enum-leak")
    return out
