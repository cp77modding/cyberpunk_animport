"""A ported SexLab pack's menu and furniture, in its own scene files: hub scenes by cast and position, read off an OStim port of
the same pack (which hub each scene hangs from), plus Back and Return on every stage.

SexLab packs have no menu: each scene is its own stages in a row, and nothing leads into them. An OStim port of the
pack (Billyy's for OStim Standalone) hangs every scene from a tree of hubs, "TT FM > Regular > Cowgirl > Billyy". We
keep the cast and the position, "FM > Cowgirl", as our hub scenes under integrations/<pack>/menu/: a cast's hub is a
start (`intro`), its position hubs are reached by moves, and each scene's first stage by a move from its hub.
A hub plays the first stage of a non-sexual scene of its cast where the port has one, else its first scene's.

  python tools/opensex/menu_tree.py <pack> <the OStim port's zip> [--write]     without --write: what it would do
"""
import argparse
import collections
import glob
import json
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "retarget"))
import build_config  # noqa: E402
from cast_roles import write_json  # noqa: E402

SCENES = os.path.join("bin", "x64", "plugins", "cyber_engine_tweaks", "mods", "nightcitynet", "data", "scenes",
                      "integrations")
DROP = {"regular", "billyy", "billlyy"}   # levels that only name the pack or "not a dom scene"


def key(name):
    """one scene's name as both packs spell it: b_b_cowgirl1, BillyyCowgirl1 -> cowgirl1"""
    return re.sub(r"^(b_b_|b_billyy_|billyy)", "", name.lower()).replace("_", "")


FURNITURE = {"bed", "chair", "table", "wall"}   # the port's furniture names that are ours too (SceneGraph FurnitureOf)


def port_furniture(path):
    """{scene key: furniture} off the OStim port's first stages: SexLab's files never say a scene needs a bed"""
    z = zipfile.ZipFile(path)
    out = {}
    for f in z.namelist():
        if f.endswith("-1.json") and "/scenes/" in f:
            kind = json.loads(z.read(f)).get("furniture")
            if kind in FURNITURE:
                out[key(os.path.basename(f)[:-7])] = kind
    return out


def port_tree(path):
    """{scene key: [hub labels from the cast down]} off the OStim port's navigations"""
    z = zipfile.ZipFile(path)
    parent, home = {}, {}
    for f in z.namelist():
        if not (f.endswith(".json") and "/scenes/" in f):
            continue
        name = os.path.basename(f)[:-5]
        d = json.loads(z.read(f))
        up = [(v["origin"], v.get("description") or "") for v in d.get("navigations", []) if v.get("origin")]
        if not up:
            continue
        if re.search(r"-\d+$", name):
            home[key(name.rsplit("-", 1)[0])] = up[0][0]
        else:
            parent[name] = up[0]
    out = {}
    for k, hub in home.items():
        path, seen = [], set()
        while hub in parent and hub not in seen:
            seen.add(hub)
            hub, label = parent[hub]
            path.insert(0, label)
        path = [p.replace("TT ", "").strip() for p in path if p.replace("TT ", "").strip().lower() not in DROP]
        if path and " " in path[0]:   # "FM Bed": the port's root per furniture, a position under the cast for us
            path[:1] = path[0].split(" ", 1)
        out[k] = path
    return out


def hub_id(pack, path):
    return "integrations.%s.menu.%s" % (pack, ".".join(re.sub(r"[^a-z0-9]+", "", p.lower()) for p in path))


def build(pack, port_zip):
    folder = os.path.join(build_config.load()["packs"], pack, SCENES, pack)
    scenes = {}
    for f in glob.glob(os.path.join(folder, "*", "s*.json")):
        s = json.load(open(f, encoding="utf-8"))
        scenes.setdefault(os.path.basename(os.path.dirname(f)), {})[int(os.path.basename(f)[1:-5])] = (f, s)
    tree, furniture = port_tree(port_zip), port_furniture(port_zip)
    report = collections.Counter()
    hubs, kids, members = {}, collections.defaultdict(list), collections.defaultdict(list)
    for name, stages in sorted(scenes.items()):
        first = stages[min(stages)][1]
        cast = "".join(sorted(a["sex"].upper() for a in first["actors"]))   # FM, FFM: women first, as the port's tree
        path = tree.get(key(name))
        report["scenes the port places" if path else "scenes the port does not have: under their cast's hub"] += 1
        if path and path[0].split()[0].upper() != cast:
            report["scenes the port casts otherwise: under their cast's hub"] += 1
            path = None
        path = path or [cast]
        for i in range(1, len(path) + 1):
            hid = hub_id(pack, path[:i])
            hubs.setdefault(hid, path[:i])
            if i > 1 and hid not in kids[hub_id(pack, path[:i - 1])]:
                kids[hub_id(pack, path[:i - 1])].append(hid)
        members[hub_id(pack, path)].append(name)
    writes = []
    for hid, path in sorted(hubs.items()):
        under = [n for h, p in hubs.items() if p[:len(path)] == path for n in members[h]]
        quiet = [n for n in under if "sex" not in scenes[n][min(scenes[n])][1].get("tags", [])]
        face = scenes[(quiet or under)[0]]
        s1 = face[min(face)][1]
        moves = [{"to": k, "label": hubs[k][-1]} for k in kids[hid]] + \
                [{"to": scenes[n][min(scenes[n])][1]["id"],
                  "label": re.sub(r"^Billyy\s+|\s+\d+$", "", scenes[n][min(scenes[n])][1]["name"])}   # the stage number
                 for n in members[hid]]
        if len(path) > 1:
            moves.append({"to": hub_id(pack, path[:-1]), "label": "return", "priority": 1000})
        kinds = {furniture.get(key(n)) for n in under}   # a hub of one piece's scenes is played on that piece too
        hub = {"id": hid, "name": " > ".join(path), "animator": None, "actors": s1["actors"],
               "speeds": s1["speeds"][:1], "transition": False, "next": None, "moves": moves,
               "tags": [pack, "idle"] + (["intro"] if len(path) == 1 else []), "noRandom": True,
               "furniture": kinds.pop() if len(kinds) == 1 else None}
        writes.append((os.path.join(folder, "menu", *hid.split(".")[3:-1], hid.split(".")[-1] + ".json"), hub))
        report["hubs"] += 1
    for h, names in members.items():
        for n in names:
            stages = scenes[n]
            for i, (f, s) in sorted(stages.items()):
                ids = {m["to"] for m in s["moves"]}
                add = [{"to": stages[i - 1][1]["id"], "label": "back", "priority": 500}] if i - 1 in stages else []
                add.append({"to": h, "label": "return", "priority": 1000})
                add = [m for m in add if m["to"] not in ids]
                kind = furniture.get(key(n))
                yaw = 180.0 if kind == "bed" else None   # the clips face into the bed; a bed edge seat faces out
                if add or s.get("furniture") != kind or s.get("yaw_offset") != yaw:
                    s["moves"] += add
                    report["moves added"] += len(add)
                    if s.get("furniture") != kind:
                        s["furniture"] = kind
                        report["stages given their furniture"] += 1
                    if s.get("yaw_offset") != yaw:
                        s["yaw_offset"] = yaw
                        report["bed stages turned to face out"] += 1
                    writes.append((f, s))
    return writes, report, hubs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pack")
    ap.add_argument("port_zip")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    writes, report, hubs = build(a.pack, a.port_zip)
    for hid, path in sorted(hubs.items()):
        print("  " * (len(path) - 1) + path[-1])
    for k, v in sorted(report.items()):
        print("%s: %d" % (k, v))
    if a.write:
        for f, s in writes:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            write_json(f, s)
        print("%d files written" % len(writes))


if __name__ == "__main__":
    main()
