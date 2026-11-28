"""bed_edge_offsets.py -- where a pack's invisible-bed scene puts its bed's front edge, read from its own clips.

Billy's bed scenes are InvisFurn: made on open ground with the bed only imagined, so no Skyrim rule says where the
edge is. Each stage's clips say it: everything of the bodies below the bed's top must stand in front of the edge, and
whoever is on the bed must rest behind it. NightCityNet puts the host on the bed's edge on the floor (rtti/SeatEdge),
so a stage's place_offset y is that edge's depth from the clip's origin: the origin goes that far out of the bed.

  python tools/opensex/bed_edge_offsets.py billyy                  print the table
  python tools/opensex/bed_edge_offsets.py billyy --write [--copy <mod dir>]
"""
import argparse
import glob
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "retarget"))
import build_config  # noqa: E402
import retarget_glb as R  # noqa: E402
from cast_roles import write_json  # noqa: E402
from menu_tree import SCENES  # noqa: E402

SKIN_M = 0.06       # a bone's centre to the skin around it: a knee, an ankle
TOP_BELOW_M = 0.08  # the bed's top under the lowest bone that rests on it
SEAT_HIPS_M = 0.175 # a sitter's hips behind the seat's front edge (furniture-spot-api.md §5d)
REST_BAND_M = 0.10  # a bed body's bones this near its lowest rest on the bed; the rest are in the air
SEAT_TOP_M = 0.12   # a sitter's seat under the hips
FLOOR_FOOT_M = 0.20 # an ankle this low is on the floor
SEAT_HIPS_UP_M = 0.45  # ...and with the hips this high and the thighs level, its body sits on the edge
SEAT_THIGH_M = 0.25
NO_BED_TOP_M = 0.50 # nobody on the bed (both stand): the legs below this stay out of it
LOW = ["Hips", "LeftUpLeg", "RightUpLeg", "LeftLeg", "RightLeg", "LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase"]
REST = ["Hips", "LeftLeg", "RightLeg", "LeftFoot", "RightFoot"]
_glb = {}


def bones(run, clip, sex):
    """{bone: (heights[], depths[])} over the clip; depth + = into the bed (glb -z)"""
    name = clip.split("/")[-1]
    path = os.path.join(run, "glb", clip.split("/")[0], "anims", "npc",
                        "%s_%s.anims.glb" % (name.rsplit("_a", 1)[0], "ma" if sex == "m" else "wa"))
    if path not in _glb:
        _glb[path] = R.read_glb(path)
    doc, buf = _glb[path]
    sk = R.Skeleton(doc)
    anim = next(a for a in doc["animations"] if a["name"] == name)
    t = R.clip_times(doc, buf, anim)
    rot, tra = R.sample_clip(doc, buf, anim, sk, t)
    _, wt = sk.world_pose(rot, tra)
    return {b: (wt[sk.index[b]][:, 1], -wt[sk.index[b]][:, 2]) for b in LOW if b in sk.index}


def role(b):
    """floor | seat | bed, from the bones: the scene files' postures are the pack's tags (a woman lying is "sitting")"""
    feet = min(b[k][0].min() for k in ("LeftFoot", "RightFoot"))
    hips = b["Hips"][0].mean()
    knee = min(b[k][0].mean() for k in ("LeftLeg", "RightLeg"))
    if feet < FLOOR_FOOT_M:
        return "seat" if hips > SEAT_HIPS_UP_M and hips - knee < SEAT_THIGH_M else "floor"
    return "bed"


def stage_of(scene, run):
    """(need, can, top): the edge at least `need` deep for the legs below the bed's top, at most `can` for the bodies
    resting on it; None = no such body"""
    bodies = [bones(run, c, a["sex"]) for a, c in zip(scene["actors"], scene["speeds"][0]["clips"])]
    roles = [role(b) for b in bodies]
    seats = [i for i, r in enumerate(roles) if r == "seat"]
    for i in seats:   # one sits on the bed, the deepest; one on that sitter's lap is a body in front of it
        if bodies[i]["Hips"][1].mean() < max(bodies[j]["Hips"][1].mean() for j in seats):
            roles[i] = "floor"
    tops, room = [], []
    for r, b in zip(roles, bodies):
        if r == "seat":
            tops.append(b["Hips"][0].min() - SEAT_TOP_M)
            room.append(b["Hips"][1].min() - SEAT_HIPS_M)
        elif r == "bed":
            lowest = min(b[k][0].min() for k in REST)
            tops.append(lowest - TOP_BELOW_M)
            room += [b[k][1].min() for k in REST if b[k][0].min() <= lowest + REST_BAND_M]
    top = min(tops) if tops else NO_BED_TOP_M
    # a body on the bed rests its own low bones on it; the sitter's legs hang in front of it
    low = [d[h < top].max() for r, b in zip(roles, bodies) if r != "bed" for h, d in b.values() if (h < top).any()]
    return (max(low) + SKIN_M if low else None), (min(room) if room else None), top


def edge_of(stages):
    """(edge depth or None, note) for a scene: one host for all its stages, so one edge fits every one"""
    needs = [n for n, _, _ in stages if n is not None]
    cans = [c for _, c, _ in stages if c is not None]
    need, can = (max(needs) if needs else None), (min(cans) if cans else None)
    if need is None:
        return (can - SKIN_M if can is not None else None), "everybody on the bed"
    if can is None or need <= can:
        return need, ""
    return can, "a floor body's legs %.2f m under the bed" % (need - can)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pack")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--copy", help="the installed mod folder to copy each written file to")
    a = ap.parse_args()
    src = build_config.source(a.pack)
    root = src["pack"]
    for d in sorted(glob.glob(os.path.join(root, SCENES, "*", "*"))):
        files = sorted(glob.glob(os.path.join(d, "s*.json")))
        scenes = []
        for f in files:
            with open(f, encoding="utf-8") as h:
                scenes.append((f, json.load(h)))
        scenes = [(f, s) for f, s in scenes
                  if s.get("furniture") == "bed" and s.get("yaw_offset") == 180.0 and not s.get("transition")]
        if not scenes:
            continue
        stages = [stage_of(s, src["run"]) for _, s in scenes]
        e, note = edge_of(stages)
        print("%-34s edge %s  bed top %.2f-%.2f  %s" % (os.path.basename(d), "%.2f" % e if e is not None else "  - ",
                                                       min(t for *_, t in stages), max(t for *_, t in stages), note))
        if not a.write or e is None:
            continue
        for f, s in scenes:
            old = s.get("place_offset") or {}   # only the depth is this tool's; a sideways or height one stays
            s["place_offset"] = {"x": old.get("x", 0.0), "y": round(e, 3), "z": old.get("z", 0.0)}
            write_json(f, s)
            if a.copy:
                to = os.path.join(a.copy, os.path.relpath(f, root))
                os.makedirs(os.path.dirname(to), exist_ok=True)
                shutil.copy2(f, to)


if __name__ == "__main__":
    main()
