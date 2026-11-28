"""A ported SexLab pack's acts, kisses and act tags, read off the clips: whose head is at whose crotch, whose hand,
which two crotches meet, which two heads.

SexLab names an act in a tag but never who gives it, so the converter (skyrim_scenes_slal.rate) rates only a man and a
woman; two women, a solo and a cast of women stay act-less, which leaves them dressed and their strokes uncounted. And a
pack's tags are loose: "kissing" on scenes nobody kisses in, no "fingering" where a hand is on her. Per stage, from the
clips:
- a stage with no acts gets the acts measured on it (the tag says which act may be there, distance says who to whom),
  and its undress from them (undress_events.strip_of);
- a stage where two heads meet is a mouth kiss (`kiss`);
- each scene's act tags are what its stages do: one no stage shows is dropped, one half its stages show is added;
- every stage's undress is strip_of its acts.
Rerun after make_integration rewrites the stages.

  python tools/opensex/acts_from_reach.py <pack> [--port <OStim port zip>] [--write]     without --write: what it would do
A pack with an OStim port takes --port: the port's scenes are acts_from_port's, and the two would undo each other.
"""
import argparse
import collections
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "retarget"))
import numpy as np  # noqa: E402
import build_config  # noqa: E402
import compare_gif as cg  # noqa: E402
import skyrim_port as sp  # noqa: E402
import undress_events  # noqa: E402
from cast_roles import write_json  # noqa: E402
from menu_tree import SCENES  # noqa: E402

ORAL = {"cunnilingus", "oral", "69", "facesit", "facesitting", "rimjob", "licking", "blowjob", "deepthroat"}
HANDS = {"fingering", "fisting", "masturbation", "groping", "handjob"}
GRIND = {"tribbing", "grinding", "assjob"}
# Median distance to the pelvis bone, by whose crotch it is: his shaft puts a mouth or a hand further out. Measured on
# Billyy: 69 and cunnilingus 0.19-0.20, blowjob 0.27-0.30, fingering 0.12, handjob 0.23; heads kissing 0.27, apart 0.5+.
HEAD_M = {"f": 0.25, "m": 0.35}
HAND_M = {"f": 0.20, "m": 0.30}
GRIND_M, KISS_M = 0.20, 0.30
SIDES = "abcdefgh"
# act tags kept to what the clips show: the fact a stage must have for the scene to carry the tag
TAG_FACT = {"cunnilingus": "lick", "blowjob": "suck", "69": "mutual", "fingering": "finger", "handjob": "hj",
            "kissing": "kiss"}


def joints(row):
    w, _, _ = cg.source(row)
    with np.load(sp.decoded_path(row)) as z:
        names = [str(n) for n in z["names"]]
    at = lambda n: w[names.index(n)]   # noqa: E731
    return {"head": at("NPC Head [Head]"), "pel": at("NPC Pelvis [Pelv]"),
            "hands": [at("NPC L Hand [LHnd]"), at("NPC R Hand [RHnd]")]}


def near(p, q):
    return float(np.median(np.linalg.norm(p - q, axis=-1)))


def measure(sexes, J):
    """-> {fact: [(i, j)]}: lick/suck (i's mouth at j), finger/hj (i's hand at j), self, grind, kiss"""
    n, out = len(J), collections.defaultdict(list)
    for i in range(n):
        hand = lambda j: min(near(h, J[j]["pel"]) for h in J[i]["hands"])   # noqa: E731
        if hand(i) <= HAND_M[sexes[i]]:
            out["self"].append((i, i))
        for j in range(n):
            if i == j:
                continue
            if near(J[i]["head"], J[j]["pel"]) <= HEAD_M[sexes[j]]:
                out["suck" if sexes[j] == "m" else "lick"].append((i, j))
            elif hand(j) <= HAND_M[sexes[j]]:   # a mouth there already is the act, not her hand beside it
                out["hj" if sexes[j] == "m" else "finger"].append((i, j))
            if i < j and near(J[i]["pel"], J[j]["pel"]) <= GRIND_M:
                out["grind"].append((i, j))
            if i < j and near(J[i]["head"], J[j]["head"]) <= KISS_M:
                out["kiss"].append((i, j))
    mouths = set(out["lick"] + out["suck"])
    out["mutual"] = [(i, j) for i, j in mouths if i < j and (j, i) in mouths]
    return out


def acts_of(tags, sexes, m):
    t, acts = set(tags), []
    if t & ORAL:
        pairs = set(m["mutual"])
        for i, j in sorted(pairs):
            acts.append({"type": "mutual_oral", "actor": SIDES[i], "target": SIDES[j]})
        for i, j in sorted(m["lick"] + m["suck"]):
            if (min(i, j), max(i, j)) not in pairs:
                acts.append({"type": "oral_penis" if sexes[j] == "m" else "oral_vagina", "actor": SIDES[i],
                             "target": SIDES[j]})
    if t & HANDS:
        for i, j in sorted(m["finger"] + m["hj"]):
            acts.append({"type": "manual", "actor": SIDES[i], "target": SIDES[j]})
        if "masturbation" in t or len(sexes) == 1:   # a hand at her own hip is not one, unless the scene says so
            for i, _ in m["self"]:
                acts.append({"type": "manual", "actor": SIDES[i], "target": SIDES[i]})
    if t & GRIND:
        for i, j in m["grind"]:
            acts.append({"type": "grinding", "actor": SIDES[i], "target": SIDES[j]})
    return acts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pack")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--port", help="the OStim port's zip: its scenes are acts_from_port's, left as they are")
    a = ap.parse_args()
    ported = set()
    if a.port:
        import acts_from_port   # noqa: E402 -- its pack setup, only when asked
        found, _, _ = acts_from_port.match(a.pack, a.port)
        ported = {fam for fam, stages in found.items() if any(m for _, _, m in stages)}
    sp.PORT = build_config.source(a.pack)["run"]
    rows = {r["clip"]: r for r in sp.manifest()}
    folder = os.path.join(build_config.load()["packs"], a.pack, SCENES, a.pack)
    report, scenes = collections.Counter(), collections.defaultdict(list)
    for f in sorted(glob.glob(os.path.join(folder, "*", "s*.json"))):
        if os.path.basename(os.path.dirname(f)) in ported:
            report["stages the port covers: left to acts_from_port"] += 1
            continue
        with open(f, encoding="utf-8") as h:
            s = json.load(h)
        if s.get("transition"):
            continue
        sexes = [x["sex"] for x in s["actors"]]
        m = measure(sexes, [joints(rows[c.split("/", 1)[1]]) for c in s["speeds"][0]["clips"]])
        scenes[os.path.basename(os.path.dirname(f))].append((f, s, m))
    writes = []
    for fam, stages in sorted(scenes.items()):
        seen = {k for _, _, m in stages for k, v in m.items() if v}
        # an add takes the act on half the stages: a hand resting on his hip, a head by hers, passes on one or two
        most = {k for k in seen if 2 * sum(1 for _, _, m in stages if m[k]) >= len(stages)}
        tags0 = set(stages[0][1].get("tags", []))
        rim = "rimjob" in tags0   # a mouth behind her is not cunnilingus, nor behind him a blowjob
        drop = {t for t, k in TAG_FACT.items() if t in tags0 and k not in seen}
        held = bool(tags0 & {"vaginal", "anal", "spanking"})   # a hand there holds a hip, it is not the act
        add = {t for t, k in TAG_FACT.items() if t not in tags0 and k in most and not (rim and k in ("lick", "suck"))
               and not (held and k in ("hj", "finger"))}
        if drop or add:
            print("%-26s tags %s" % (fam, " ".join(["-" + t for t in sorted(drop)] + ["+" + t for t in sorted(add)])))
            report["scenes retagged"] += 1
        for f, s, m in stages:
            changed = False
            tags = [t for t in s.get("tags", []) if t not in drop] + sorted(add)
            if tags != s.get("tags"):
                s["tags"], changed = tags, True
            if m["kiss"] and "kissing" in tags and s.get("kiss") != "mouth":   # heads close in doggy are no kiss
                s["kiss"], changed = "mouth", True
                report["stages given a kiss"] += 1
            if not s.get("acts"):
                acts = acts_of(tags, [x["sex"] for x in s["actors"]], m)
                if acts:
                    s["acts"], changed = acts, True
                    report["act-less stages given acts"] += 1
                    print("%-34s %s" % (s["id"].split(".", 2)[2],
                                        " ".join("%s %s>%s" % (x["type"], x["actor"], x["target"]) for x in acts)))
            strip = undress_events.strip_of(s)
            if strip != s.get("strip"):
                s["strip"], changed = strip, True
                report["stages whose undress changed"] += 1
            if changed:
                writes.append((f, s))
    for k, v in sorted(report.items()):
        print("%s: %d" % (k, v))
    if a.write:
        for f, s in writes:
            write_json(f, s)
        print("%d files written" % len(writes))


if __name__ == "__main__":
    main()
