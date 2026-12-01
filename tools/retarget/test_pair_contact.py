"""pair_contact.carry_tail: a clip longer than the cast's F keeps the solve's change past F, with no jump at F nor at
the loop seam. Synthetic arrays, no game data.

Run: python tools/retarget/test_pair_contact.py (also from tools/py_test.ps1).
"""
import os
import sys
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pair_contact as pc  # noqa: E402
import retarget_glb as rg  # noqa: E402

fails = []


def axis_angle(axis, deg):
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    h = np.radians(deg) / 2
    return np.r_[axis * np.sin(h), np.cos(h)]


def step_deg(p, q):
    return np.degrees(2 * np.arccos(np.clip(np.abs((p * q).sum(-1)), 0, 1)))


# three bones, 30 frames, the cast's F 20; a raw clip turning smoothly and looping
B, N, F = 3, 30, 20
t = np.arange(N) / N * 2 * np.pi
rot0 = np.stack([np.stack([axis_angle([0, 0, 1], 20 * np.sin(t[f] + b)) for f in range(N)]) for b in range(B)])
tra0 = np.zeros((B, N, 3))
tra0[0, :, 1] = 0.9 + 0.02 * np.sin(t)
act = SimpleNamespace(rot=rot0.copy(), tra=tra0.copy())

# the solve on [:F]: bone 0 turned 30 deg at frame 0 growing to 60 deg at F-1 and its hips lifted 12 cm, bone 1 the
# same turn stored in the other hemisphere at frame 0; bone 2 untouched
deg = np.linspace(30, 60, F)
d = np.stack([axis_angle([1, 0, 0], a) for a in deg])
act.rot[0, :F] = rg.qmul(d, rot0[0, :F])
act.rot[1, :F] = rg.qmul(d, rot0[1, :F])
act.rot[1, 0] *= -1
act.tra[0, :F, 1] += 0.12
pc.carry_tail(act, rot0, tra0, F)

r, tr = act.rot, act.tra
raw_step = step_deg(rot0[:, 1:], rot0[:, :-1]).max()
for b in (0, 1):
    seam_in = step_deg(r[b, F], r[b, F - 1])
    seam_loop = step_deg(r[b, 0], r[b, N - 1])
    inside = step_deg(r[b, F + 1:], r[b, F:-1]).max()     # a sign flip in the ease spins through the middle
    if seam_in > raw_step + 3.5 or seam_loop > raw_step + 3.5 or inside > raw_step + 3.5:
        fails.append("bone %d jumps %.1f deg at F, %.1f deg at the loop, %.1f deg inside the tail (raw step %.1f)" % (
            b, seam_in, seam_loop, inside, raw_step))
if not np.allclose(r[2], rot0[2]) or not np.allclose(tr[1:], tra0[1:]):
    fails.append("a bone the solve did not change was changed in the tail")
if not np.allclose(tr[0, F:, 1] - tra0[0, F:, 1], 0.12):
    fails.append("the hips' 12 cm lift did not carry into the tail: %s" % (tr[0, F:, 1] - tra0[0, F:, 1]))
if not np.allclose(np.linalg.norm(r, axis=-1), 1):
    fails.append("the tail's rotations are not unit quaternions")

# a clip no longer than F is left alone
short = SimpleNamespace(rot=rot0[:, :F].copy(), tra=tra0[:, :F].copy())
pc.carry_tail(short, rot0[:, :F] * 0, tra0[:, :F] * 0, F)
if not np.allclose(short.rot, rot0[:, :F]):
    fails.append("a clip of F frames was changed")

if fails:
    print("FAIL")
    for f in fails:
        print("  " + f)
    sys.exit(1)
print("ok: carry_tail")
