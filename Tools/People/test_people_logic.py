#!/usr/bin/env python3
"""Checks the skeletal people's rules (people_logic.py, the twin of DragonPeopleLogic) on the real table.
    python3 -I Tools/People/test_people_logic.py
Exit 1 on a failure. The same properties as DragonFlight.People.Logic (Staging/People/.../DragonPeopleTest.cpp)."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import people_logic as L  # noqa: E402

LIB = json.load(open(os.path.join(HERE, "..", "..", "Data", "People", "people_runtime.json")))
fails = []


def check(ok, what):
    if not ok:
        fails.append(what)


W = LIB["clips"]["walk"]
for k in range(12):
    S = 0.37 * k
    check(abs(L.time_to_phase(W, L.phase_to_time(W, S)) - (S % len(W["cycle"]))) < 1e-3, "phase round trip %.2f" % S)
check(abs(L.phase_to_time(W, 0.0) - W["cycle"][0][0]) < 1e-6, "S=0 left plant")
for body in LIB["bodies"]:
    for V in (0.6, 1.25, 1.45, 1.7, 2.0, 3.0, 4.5):
        g = L.pick_gait(LIB, body, V, 0)
        w, r, k = L.blend_for_speed(LIB, body, g, V)
        nat = V if len(w) == 2 else L.clip_speed(LIB, body, w[0][0])
        edge = k <= LIB["warp_window"][0] + 1e-6 or k >= LIB["warp_window"][1] - 1e-6
        check(edge or abs(nat * r * k - V) < 0.02 * V, "stride match %s %.2f" % (body, V))
        for c, _ in w:
            check(len(LIB["clips"][c]["cycle"] or []) % 2 == 0 and LIB["clips"][c]["cycle"], "cycle %s" % c)
        # within one gait every point is one capture actor
        check(len({LIB["clips"][c]["actor"] for c in L.gait_points(LIB, body, g)}) == 1, "one actor per gait %s %d" % (body, g))
B = "tiund_netthrower"
g1 = L.pick_gait(LIB, B, 3.0, 0)
g2 = L.pick_gait(LIB, B, 4.5, g1)
g3 = L.pick_gait(LIB, B, 2.0, g2)
g4 = L.pick_gait(LIB, B, 1.0, g3)
check(g1 >= 1 and g2 >= g1 and g3 <= g2 and g4 == 0, "gait hysteresis %s" % [g1, g2, g3, g4])
for total, spr in ((45, False), (52, False), (60, False), (75, False), (3.0, True), (5.5, True)):
    for seed in (1, 77, 1234, 99991):
        sch = L.knock_schedule(LIB, total, 2.2, seed, spr)
        check(abs(sch[-1][2] - (total + 2.2)) < 1e-6, "knock end %s %s" % (total, seed))
        check(sch[0][0] == "fall_back" and sch[-1][0] == "get_up", "knock ends %s" % total)
        for a, b in zip(sch, sch[1:]):
            check(abs(a[2] - b[1]) < 1e-6, "knock contiguous %s" % total)
            check(not (a[0] == b[0] == "lie_breathe"), "knock merged holds %s" % total)
        check(all(e - s > 0.5 for _, s, e, _, _ in sch), "knock segments > 0.5 s %s %s" % (total, seed))
print("people logic: %d failures" % len(fails))
for f in fails[:40]:
    print("FAIL", f)
sys.exit(1 if fails else 0)
