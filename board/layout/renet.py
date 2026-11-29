"""Put upstream's board on the generated netlist (SPEC.md Phase 3).

Pads take the netlist's nets. Each connected cluster of upstream tracks and
vias takes the net its pads now share. Where a cluster touches pads of more
than one new net, the segments that touch a minority pad are dropped, then
dangling stubs are pruned. Copper on the majority net stays as upstream routed it.
"""

import os
import sys
from collections import Counter

import pcbnew as K

COPPER = {K.F_Cu, K.In1_Cu, K.In2_Cu, K.B_Cu}  # KiCad 9+ layer IDs aren't contiguous

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "checks"))
from netlist import Netlist  # noqa: E402


def net_item(b, name):
    n = b.FindNet(name)
    if n is None:
        n = K.NETINFO_ITEM(b, name)
        b.Add(n)
    return n


def copper_layers(item):
    if item.GetClass() == "PCB_VIA":
        return COPPER  # through vias only on this board
    return {item.GetLayer()}


def touches(a, pt, layer):
    """Does item a carry copper at pt on layer?"""
    if layer not in copper_layers(a) and not (a.GetClass() == "PAD" and a.IsOnLayer(layer)):
        return False
    return a.HitTest(pt, 0)


def endpoints(t):
    if t.GetClass() == "PCB_VIA":
        return [(t.GetPosition(), l) for l in COPPER]
    return [(t.GetStart(), t.GetLayer()), (t.GetEnd(), t.GetLayer())]


def along(t, step=K.FromMM(0.1)):
    """Points every 0.1 mm along a track (with its layer); a via's centre on every layer."""
    if t.GetClass() == "PCB_VIA":
        return endpoints(t)
    a, e = t.GetStart(), t.GetEnd()
    n = max(1, int(((e.x - a.x) ** 2 + (e.y - a.y) ** 2) ** 0.5 / step))
    return [(K.VECTOR2I(a.x + (e.x - a.x) * k // n, a.y + (e.y - a.y) * k // n), t.GetLayer()) for k in range(n + 1)]


def links(b):
    """(tracks, pads, adjacency): which tracks/vias touch which tracks/vias/pads."""
    tracks = list(b.GetTracks())
    pads = [p for fp in b.GetFootprints() for p in fp.Pads()]
    adj = {id(t): set() for t in tracks}
    pad_of = {id(t): {} for t in tracks}  # (ref, pad) -> PAD (SWIG objects aren't hashable)
    for t in tracks:
        for pt, lay in endpoints(t):
            for u in tracks:
                if u is not t and touches(u, pt, lay):
                    adj[id(t)].add(id(u))
                    adj[id(u)].add(id(t))
        # pads the copper touches anywhere along it, not only at its ends (a track
        # can end just outside a pad and still overlap it: that's a short)
        for pt, lay in along(t):
            for p in pads:
                if p.IsOnLayer(lay) and p.HitTest(pt, t.GetWidth() // 2 if t.GetClass() != "PCB_VIA" else 0):
                    pad_of[id(t)][(p.GetParentFootprint().GetReference(), p.GetNumber())] = p
    return tracks, adj, pad_of


def clusters(tracks, adj):
    seen, out = set(), []
    by_id = {id(t): t for t in tracks}
    for t in tracks:
        if id(t) in seen:
            continue
        stack, group = [id(t)], []
        seen.add(id(t))
        while stack:
            i = stack.pop()
            group.append(by_id[i])
            for j in adj[i]:
                if j not in seen:
                    seen.add(j)
                    stack.append(j)
        out.append(group)
    return out


def assign_pads(b, nl):
    """Every pad gets the netlist's net (unconnected pins: no net)."""
    want = {(r, p): name for name, nodes in nl.nets.items() for r, p in nodes}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            name = want.get((fp.GetReference(), p.GetNumber()))
            if p.GetNumber() == "":  # NPTH pegs
                continue
            p.SetNet(net_item(b, name) if name else b.FindNet(""))  # "" is net 0 (unconnected)


def retag(b, log):
    """Retag upstream copper to its pads' new nets; drop what would short."""
    tracks, adj, pad_of = links(b)
    dropped = 0
    for group in clusters(tracks, adj):
        nets = Counter(p.GetNetname() for t in group for p in pad_of[id(t)].values() if p.GetNetCode() > 0)
        if not nets:
            old = group[0].GetNetname().lstrip("/").replace("SBU ", "SBU")
            if old == "GND":  # zone stitching vias: keep
                for t in group:
                    t.SetNet(net_item(b, old))
            else:  # an island left by a dropped branch (it touches no pad): delete
                for t in group:
                    b.Delete(t)
                dropped += len(group)
            continue
        major = nets.most_common(1)[0][0]
        if len(nets) > 1:
            log.append(f"cluster of {len(group)} on {sorted(nets)}: keeps {major}")
        for t in group:
            if any(p.GetNetname() != major for p in pad_of[id(t)].values()):
                b.Delete(t)
                dropped += 1
            else:
                t.SetNet(b.FindNet(major))
    return dropped


def prune(b):
    """Remove track ends that touch nothing; repeat until stable."""
    removed = 0
    while True:
        tracks, adj, pad_of = links(b)
        dead = []
        for t in tracks:
            if t.GetClass() == "PCB_VIA":
                continue
            for pt, lay in endpoints(t):
                net = t.GetNetCode()  # only its own net's copper holds an end up
                ok = any(u.GetNetCode() == net and touches(u, pt, lay) for u in tracks if u is not t) or any(
                    p.GetNetCode() == net and p.IsOnLayer(lay) and p.HitTest(pt, 0) for fp in b.GetFootprints() for p in fp.Pads())
                if not ok:
                    dead.append(t)
                    break
        pads_all = [p for fp in b.GetFootprints() for p in fp.Pads()]
        for v in tracks:
            if v.GetClass() != "PCB_VIA" or not v.GetNetCode():
                continue
            # a via is a dead end when its own net's copper meets it on fewer than two layers
            # (zones aren't tracks: GND stitching vias have none, so GND is skipped below)
            # a track reaches the via anywhere along it, not only at an end (upstream has
            # tracks that pass through a via's pad mid-span)
            layers = {u.GetLayer() for u in tracks
                      if u is not v and u.GetNetCode() == v.GetNetCode() and u.GetClass() != "PCB_VIA"
                      and any(v.HitTest(pt, u.GetWidth() // 2) for pt, _l in along(u))}
            if any(p.GetNetCode() == v.GetNetCode() and p.HitTest(v.GetPosition(), 0) for p in pads_all):
                continue
            if len(layers) < 2:
                dead.append(v)
        dead = [t for t in dead if not (t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND")]
        if not dead:
            return removed
        for t in dead:
            b.Delete(t)
        removed += len(dead)


def dedupe_vias(b):
    """Upstream has four pairs of co-located vias (DRC holes_co_located)."""
    seen, gone = {}, 0
    for v in [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]:
        key = (v.GetPosition().x, v.GetPosition().y)
        if key in seen:
            b.Delete(v)
            gone += 1
        else:
            seen[key] = v
    return gone


def renet(b, net_path):
    nl = Netlist.load(net_path)
    log = []
    gone = dedupe_vias(b)
    assign_pads(b, nl)
    dropped = retag(b, log)
    pruned = prune(b)
    for z in b.Zones():
        z.SetNet(net_item(b, z.GetNetname().lstrip("/")))
    return {"duplicate vias": gone, "dropped (would short)": dropped, "pruned stubs": pruned, "log": log}
