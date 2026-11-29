"""The generated netlist equals upstream's Final schematic plus SPEC.md's
accepted changes (P1, P4-P8, P11-P14), and nothing else (SPEC.md "Automated checks").

    python3 equivalence.py harness_box.net [upstream_netlist.txt]

Nets are compared as sets of (ref, pin), ignoring names. Single-pin nets
(unconnected pins) are dropped on both sides. CHANGES is written from SPEC.md
"Proposed changes", not from the schematic code.
"""

import os
import re
import sys

from netlist import Netlist

HERE = os.path.dirname(os.path.abspath(__file__))
UPSTREAM = os.path.join(HERE, "..", "..", "port", "facts", "netlist.txt")

NEW_PARTS = {"R1", "R5", "D6", "D7", "C1", "C2", "D10", "Q2", "Q3", "Q4", "R9", "R10", "R11", "R12", "R13"}

# (tag, op, args): "join" puts pins onto the net of an anchor pin; "merge"
# joins two nets; "new" makes a net from pins (moving them off their old net).
CHANGES = [
    ("P1", "join", (("J1", "B11"), [("J2", "2")])),
    ("P1", "join", (("J1", "B10"), [("J2", "1")])),
    ("P4", "join", (("Q1", "1"), [("D7", "1")])),
    ("P4", "join", (("J2", "3"), [("D7", "2")])),
    ("P5", "new", [("U1", "4"), ("U1", "5"), ("U2", "4"), ("U2", "5"), ("R1", "2"), ("D6", "1"), ("C1", "1"), ("C2", "1")]),
    ("P5", "join", (("J2", "4"), [("R1", "1")])),
    ("P5", "join", (("J2", "3"), [("D6", "2")])),
    ("P6", "join", (("J2", "3"), [("C1", "2"), ("C2", "2")])),
    ("P7", "new", [("U2", "8"), ("R5", "1")]),
    ("P7", "join", (("J1", "A2"), [("R5", "2")])),
    ("P8", "join", (("J2", "3"), [("J1", "S2"), ("J1", "S3"), ("J1", "S4")])),
    # P11 + P12: coil+ from +15 through D10; coil- through Q2, gated by VIN/2
    ("P12", "new", [("K1", "16"), ("CR1", "1"), ("D10", "1")]),
    ("P12", "join", (("J3", "25"), [("D10", "2")])),
    ("P12", "new", [("K1", "1"), ("CR1", "2"), ("Q2", "3")]),
    ("P12", "join", (("J2", "3"), [("Q2", "2"), ("R10", "2")])),
    ("P12", "new", [("Q2", "1"), ("R9", "2"), ("R10", "1")]),
    ("P12", "join", (("J2", "4"), [("R9", "1")])),
    # P14: U1/U2 IN = SBU1 through R11, held low by Q3 unless +15 turns Q4 on
    ("P14", "new", [("U1", "6"), ("U2", "6"), ("R11", "2"), ("Q3", "3")]),
    ("P14", "join", (("J1", "A8"), [("R11", "1")])),
    ("P14", "new", [("Q3", "1"), ("Q4", "3"), ("R12", "2"), ("R13", "1")]),
    ("P14", "join", (("J2", "4"), [("R12", "1")])),
    ("P14", "join", (("J2", "3"), [("Q3", "2"), ("Q4", "2"), ("R13", "2")])),
    ("P14", "join", (("Q1", "1"), [("Q4", "1")])),
]


def load_upstream(path):
    nets = []
    with open(path) as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            toks = line.split()
            # the net name may contain spaces ("/SBU 1"): nodes are the REF.PIN tokens
            nodes = {tuple(re.sub(r"\[.*\]$", "", t).split(".", 1)) for t in toks[1:] if re.match(r"[A-Z]+\d+\.", t)}
            nets.append(nodes)
    return nets


def apply(nets, changes):
    nets = [set(n) for n in nets]

    def holder(pin):
        return next((n for n in nets if pin in n), None)

    def take(pin):
        h = holder(pin)
        if h is not None:
            h.discard(pin)

    for _tag, op, args in changes:
        if op == "join":
            anchor, pins = args
            for p in pins:
                take(p)
            holder(anchor).update(pins)
        elif op == "merge":
            a, b = holder(args[0]), holder(args[1])
            if a is not b:
                a.update(b)
                nets.remove(b)
        elif op == "new":
            for p in args:
                take(p)
            nets.append(set(args))
    return nets


def canon(nets):
    return {frozenset(n) for n in nets if len(n) > 1}


def check_equivalence(nl, upstream=None, changes=CHANGES):
    want = canon(apply(upstream or load_upstream(UPSTREAM), changes))
    got = canon(nl.nets.values())
    f = []
    for n in sorted(got - want, key=sorted):
        f.append(f"generated net not expected: {sorted(n)}")
    for n in sorted(want - got, key=sorted):
        f.append(f"expected net missing: {sorted(n)}")
    up_refs = {r for n in (upstream or load_upstream(UPSTREAM)) for r, _ in n}
    extra = set(nl.comps) - up_refs - NEW_PARTS
    missing = (up_refs | NEW_PARTS) - set(nl.comps)
    if extra or missing:
        f.append(f"parts: unexpected {sorted(extra)}, missing {sorted(missing)}")
    return f


def main(net, upstream=UPSTREAM):
    fails = check_equivalence(Netlist.load(net), load_upstream(upstream))
    print(("FAIL " if fails else "ok   ") + "check_equivalence (upstream + P1, P4-P8, P11-P14)")
    for m in fails:
        print("     " + m)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
