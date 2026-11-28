"""A ported SexLab pack's acts, kisses and act tags from an OStim port of the same pack: its scene files name every
stage's actions, who to whom, by hand -- what SexLab's tags never say.

The port renames the clips (B_Cowgirl1_A2_S3.hkx -> BillyyCowgirl1_3_0.hkx) and orders the actors its own way, so a
stage is matched by its clips' bytes: each of our actors is the port's actor whose file is the same. Per matched stage:
- its acts are the port's (NG_ACTS, as skyrim_scenes_ostimng reads OStimNG; a mouth both ways is a 69), a hand act
  names its part (scene_files.WITH), and its undress follows them (undress_events.strip_of);
- a kissing action makes it a kiss (scene_files.KISS);
- each scene's act tags are what its stages' actions do: one none does is dropped, one some do is added.
A stage the port does not have is left as it is (acts_from_reach measures those). Rerun after make_integration.

  python tools/opensex/acts_from_port.py <pack> <the OStim port's zip> [--write]     without --write: what it would do
"""
import argparse
import collections
import glob
import hashlib
import json
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "retarget"))
import build_config  # noqa: E402
import scene_files  # noqa: E402
import skyrim_port as sp  # noqa: E402
import undress_events  # noqa: E402
from cast_roles import write_json  # noqa: E402
from menu_tree import SCENES  # noqa: E402
from scene_files import KISS, WITH  # noqa: E402
from skyrim_scenes_ostimng import NG_ACTS, NG_INTO  # noqa: E402

ACTS = dict(NG_ACTS, deepthroat="oral_penis", deepthroating="oral_penis", penilelicking="oral_penis",
            vulvallicking="oral_vagina", tribbing="grinding", vulvalrubbing="grinding", grindingpenis="grinding",
            vaginalfisting="manual", thighjob="manual")
# our act tag -> the port's actions that make it
TAGS = {"vaginal": {"vaginalsex"}, "anal": {"analsex"},
        "blowjob": {"blowjob", "deepthroat", "deepthroating", "lickingpenis", "penilelicking"},
        "cunnilingus": {"cunnilingus", "lickingvagina", "vulvallicking"},
        "fingering": {"vaginalfingering", "rubbingclitoris", "analfingering", "vaginalfisting"},
        "handjob": {"handjob"}, "kissing": {"kissing", "frenchkissing"},
        "masturbation": {"malemasturbation", "femalemasturbation"}}
SIDES = "abcdefgh"


def md5(b):
    return hashlib.md5(b).hexdigest()


def read_port(path):
    """({clip md5: (animation, actor)}, {animation: actions}, {animation: scene}, {scene name: animation})"""
    z = zipfile.ZipFile(path)
    clips, actions, scenes, anim_of = {}, {}, {}, {}
    for f in z.namelist():
        m = re.search(r"([^/]+)_(\d+)\.hkx$", f, re.I)
        if m:
            clips[md5(z.read(f))] = (m.group(1).lower(), int(m.group(2)))
        elif f.endswith(".json") and "/scenes/" in f:
            d = json.loads(z.read(f))
            for sp_ in d.get("speeds") or []:
                actions[sp_["animation"].lower()] = d.get("actions") or []
                scenes[sp_["animation"].lower()] = d
            if d.get("speeds"):
                anim_of[f.rsplit("/", 1)[1][:-5].lower()] = d["speeds"][0]["animation"].lower()
    return clips, actions, scenes, anim_of


def back_to(nxt, ids, climaxes):
    """after a climax: its animation's stage 1, the calm start, where it has one that is no climax; else the port's"""
    first = nxt.rsplit(".s", 1)[0] + ".s1"
    return first if first in ids and first not in climaxes else nxt


def port_shape(s, d, ours, our_id, report, ids, climaxes):
    """The port's actor tags (posture, mods), climaxes, play-once and no-random onto our stage `s`; d: its port scene,
    ours: {port actor: our side}, our_id(port scene name) -> our scene id or None; ids: our stages, climaxes: those
    the port plays once."""
    side = {v: k for k, v in ours.items()}
    for i, a in enumerate(s["actors"]):
        j = side.get(SIDES[i])
        if j is not None and j < len(d.get("actors", [])):
            a["tags"] = list(d["actors"][j].get("tags") or [])
    scene_files.normalise_actors(s, report, [])
    climax = {}
    for j, a in enumerate(d.get("actors", [])):
        to = our_id((a.get("autoTransitions") or {}).get("climax"))
        if to and j in ours:
            climax[ours[j]] = to
    if climax:
        s["climax"] = dict(sorted(climax.items()))
    else:
        s.pop("climax", None)
    nxt = our_id(d.get("destination"))
    if nxt:   # a climax: plays once and goes back, as OStimNG's are written (skyrim_scenes_ostimng.scene_list)
        s.update(transition=True, next=back_to(nxt, ids, climaxes), length=float(d.get("length") or 0) or None, moves=[])
    if d.get("noRandomSelection") is True:
        s["noRandom"] = True


def acts_of(actions, ours):
    """the port's actions as our acts; `ours` = {port actor: our side}"""
    out, kinds = [], set()
    for x in actions:
        t, a = x.get("type", ""), x.get("actor")
        g = a if t.endswith("masturbation") else x.get("target")
        if t not in ACTS or a not in ours or g not in ours:
            continue
        kinds.add(t)
        act = {"type": ACTS[t], "actor": ours[a], "target": ours[g]}
        if t in NG_INTO:
            act["into"] = NG_INTO[t]
        if t in WITH and act["type"] == "manual":
            act["with"] = WITH[t]
        if act not in out:
            out.append(act)
    for i, x in enumerate(out):   # a mouth both ways is one 69
        back = next((y for y in out if y is not x and y["type"].startswith("oral") and x["type"].startswith("oral")
                     and y["actor"] == x["target"] and y["target"] == x["actor"]), None)
        if back:
            out[i] = {"type": "mutual_oral", "actor": min(x["actor"], x["target"]), "target": max(x["actor"], x["target"])}
            out.remove(back)
    uniq = []
    for x in out:
        if x not in uniq:
            uniq.append(x)
    return uniq, kinds


def match(pack, port_zip):
    """(scenes {family: [(file, stage, (port anim, {port actor: our side}) | None)]}, report, the port's read):
    each of our stages matched to the port's by its clips' bytes, else by its stage number"""
    src = build_config.source(pack)
    sp.PORT = src["run"]
    rows = {r["clip"]: r for r in sp.manifest()}
    port = read_port(port_zip)
    clips, actions = port[0], port[1]
    folder = os.path.join(build_config.load()["packs"], pack, SCENES, pack)
    report, scenes = collections.Counter(), collections.defaultdict(list)
    for f in sorted(glob.glob(os.path.join(folder, "*", "s*.json"))):
        s = json.load(open(f, encoding="utf-8"))
        if ".gen." in s["id"]:   # ours, MotionBricks'; a climax the port plays once is a transition and stays in
            continue
        hits = [clips.get(md5(open(os.path.join(src["input"], rows[c.split("/", 1)[1]]["file"]), "rb").read()))
                for c in s["speeds"][0]["clips"]]
        anims = {h[0] for h in hits if h}
        if None in hits or len(anims) != 1 or len({h[1] for h in hits}) != len(hits):
            report["stages the port does not have: left as they are"] += 1
            scenes[os.path.basename(os.path.dirname(f))].append((f, s, None))
            continue
        ours = {h[1]: SIDES[i] for i, h in enumerate(hits)}
        scenes[os.path.basename(os.path.dirname(f))].append((f, s, (anims.pop(), ours)))
    for fam, stages in scenes.items():
        # a stage whose clips the port edited (its climax, mostly): the same scene's stage by number, in the actor
        # order its matched stages agree on
        known = {(m[0].rsplit("_", 1)[0], json.dumps(m[1], sort_keys=True)) for _, s, m in stages
                 if m and m[0].rsplit("_", 1)[1] == s["id"].rsplit(".s", 1)[1]}
        if len(known) != 1:
            continue
        base, ours = known.pop()
        for k, (f, s, m) in enumerate(stages):
            anim = "%s_%s" % (base, s["id"].rsplit(".s", 1)[1])
            if m is None and anim in actions:
                stages[k] = (f, s, (anim, {int(i): v for i, v in json.loads(ours).items()}))
                report["stages the port does not have: left as they are"] -= 1
                report["stages from the port by name"] += 1
    return scenes, report, port


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pack")
    ap.add_argument("port_zip")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    scenes, report, (clips, actions, port_scenes, anim_of) = match(a.pack, a.port_zip)
    our_of_anim = {m[0]: s["id"] for stages in scenes.values() for _, s, m in stages if m}
    our_id = lambda name: our_of_anim.get(anim_of.get((name or "").lower()))   # noqa: E731
    ids = {s["id"] for stages in scenes.values() for _, s, _ in stages}
    climaxes = {our_of_anim[a] for a, d in port_scenes.items() if d.get("destination") and a in our_of_anim}
    writes = []
    for fam, stages in sorted(scenes.items()):
        did = set()
        for _, _, m in stages:
            if m:
                did |= {x.get("type") for x in actions.get(m[0], [])}
        if not any(m for _, _, m in stages):
            continue
        tags0 = set(stages[0][1].get("tags", []))
        drop = {t for t, k in TAGS.items() if t in tags0 and not did & k}
        add = {t for t, k in TAGS.items() if t not in tags0 and did & k}
        if drop or add:
            report["scenes retagged"] += 1
            print("%-26s tags %s" % (fam, " ".join(["-" + t for t in sorted(drop)] + ["+" + t for t in sorted(add)])))
        for f, s, m in stages:
            before = json.dumps(s, sort_keys=True)
            s["tags"] = [t for t in s.get("tags", []) if t not in drop] + sorted(add)
            if m:
                acts, kinds = acts_of(actions.get(m[0], []), m[1])
                s["acts"] = acts
                kiss = {KISS[t] for t in (x.get("type") for x in actions.get(m[0], [])) if t in KISS}
                s["kiss"] = "mouth" if "mouth" in kiss else "skin" if kiss else None
                report["stages from the port"] += 1
                if m[0] in port_scenes:
                    port_shape(s, port_scenes[m[0]], m[1], our_id, report, ids, climaxes)
            s["strip"] = undress_events.strip_of(s)
            if json.dumps(s, sort_keys=True) != before:
                writes.append((f, s))
    for k, v in sorted(report.items()):
        print("%s: %d" % (k, v))
    print("%d stages change" % len(writes))
    if a.write:
        for f, s in writes:
            write_json(f, s)
        print("%d files written" % len(writes))


if __name__ == "__main__":
    main()
