"""Reading any OStim pack: a scene's clip comes from the set beside it; SexLab's scene tags are lower case."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skyrim_scenes_ostimng as ng  # noqa: E402
import skyrim_scenes_slal as sl  # noqa: E402

fails = []


def want(what, got, exp):
    if got != exp:
        fails.append("%s: %r, want %r" % (what, got, exp))


# another pack: animations/MLC/MLCBed beside scenes/MLCBed
want("pack folder above the scene's", ng.same_place("mlc_mlcbed", ["mlcbed"], "mlc"), True)
want("another folder's set", ng.same_place("mlc_mlcbench", ["mlcbed"], "mlc"), False)
want("a scene loose in scenes/", ng.same_place("mlc_mlcbed", [], "mlc"), False)
# OStimNG: the same three folders on both sides
want("ostimng same folders", ng.same_place("ostim2p_mf_idle", ["ostim2p", "mf", "idle"], "ostimng"), True)
want("ostimng other folders", ng.same_place("ostim2p_ff_idle", ["ostim2p", "mf", "idle"], "ostimng"), False)

with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "x.slsb.json")
    pos = [{"sex": {"female": True}, "race": "Human", "event": ["A"]},
           {"sex": {"male": True}, "race": "Human", "event": ["B"]}]
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"scenes": {"s": {"id": "s", "name": "S", "root": "a", "graph": {"a": {"dest": ["b"]}, "b": {"dest": []}},
                                    "stages": [{"id": "a", "tags": ["Vaginal", "Cowgirl"], "positions": pos},
                                               {"id": "b", "tags": [], "positions": pos}]}}}, f)
    s = sl.slsb_scenes(path, d)[0]
    want("scene tags lower case", s["tags"], ["vaginal", "cowgirl"])
    m = sl.man_first(s)
    want("man first", [a["sex"] for a in m["actors"]], [["m"], ["f"]])
    want("his clip moves with him", m["anims"][0]["events"], ["B", "A"])
    want("a stage with no tags rates from them", [x["type"] for x in sl.rate(s["anims"][1]["tags"] or s["tags"],
                                                                            ["f", "m"])[1]], ["penetrative"])

# Delta of Venus: speeds as named entries, clips in the OSA-era meshes/0SA/mod/0Sex/anim
want("named speeds", ng.speed_list({"medium": {"animation": "A"}, "x": "junk"}), [{"animation": "A"}])
# OStim NG's autoAdvance walk-in plays into its destination (Delta of Venus' goto-b looped and snapped back)
want("autoAdvance is a transition", ng.next_of({"autoAdvance": True, "autoAdvanceDestination": "M3P-01"}), "M3P-01")
want("autoAdvance off is not", ng.next_of({"autoAdvance": False, "autoAdvanceDestination": "M3P-01"}), None)
want("OStim's destination", ng.next_of({"destination": "D"}), "D")
# a walk-in ported without its next scene plays into an end pose of its own, not a loop
walk = {"id": "GoToB", "name": "Walk in", "next": "FG3D/X/M3P-01", "actors": [{"position": 0}, {"position": 1}],
        "anims": [{"animation": "Go_S2", "clips": ["go_s2_0", "go_s2_1"]}]}
work = [{"key": "go_s2_0", "clip": "go_s2_0", "npcSet": "p\\a"}, {"key": "go_s2_1", "clip": "go_s2_1", "npcSet": "p\\b"}]
source = [{"clip": "go_s2_0"}, {"clip": "go_s2_1"}]
ends = ng.end_scenes([walk], {"gotob"}, work, source)
want("an end scene for a lone walk-in", [(e["id"], e["anims"][0]["clips"]) for e in ends],
     [("GoToB-End", ["go_s2-end_0", "go_s2-end_1"])])
want("its clips copy the walk-in's, holding them", [(r["clip"], r.get("holdOf"), r["npcSet"]) for r in work[2:]],
     [("go_s2-end_0", "go_s2_0", "p\\a"), ("go_s2-end_1", "go_s2_1", "p\\b")])
want("and are in the source map", [r["clip"] for r in source[2:]], ["go_s2-end_0", "go_s2-end_1"])
twin = dict(walk, id="GoToB2")
ng.end_scenes([twin], {"gotob2"}, work, source)
want("a second walk-in on the same clip adds no rows", (len(work), len(source)), (4, 4))
want("none when its next scene is ported", ng.end_scenes([walk], {"gotob", "m3p-01"}, [], []), [])
want("listed speeds", ng.speed_list([{"animation": "A"}, "junk"]), [{"animation": "A"}])
want("no speeds", ng.speed_list(None), [])
with tempfile.TemporaryDirectory() as root:
    sd = os.path.join(root, ng.SCENES, "FG3D", "Sx")
    ad = os.path.join(root, ng.OSA, "FG3D", "Sx")
    os.makedirs(sd)
    os.makedirs(ad)
    json.dump({"speeds": {"medium": {"animation": "Kiss_S2"}}, "actors": [{}, {}]},
              open(os.path.join(sd, "Kiss.json"), "w"))
    open(os.path.join(ad, "Kiss_S2_0.hkx"), "wb").close()
    s = ng.read_scene(os.path.join(sd, "Kiss.json"), root)
    want("a named-speeds scene's animation", [a["animation"] for a in s["anims"]], ["Kiss_S2"])
    want("an OSA-folder clip is found", [k for _, k in ng.clip_files(root, "dov")], ["kiss_s2_0"])
    want("OStimNG itself does not read 0SA", list(ng.clip_files(root, "ostimng")), [])
with tempfile.TemporaryDirectory() as root:
    # Bloo's: the animation is named apart from its file, the pack's animlist joins them; two names, one file
    ad = os.path.join(root, ng.ANIMS, "BDG")
    os.makedirs(os.path.join(ad, "Lay"))
    for f in ("L_Idle_0.hkx", "BDG_Own_0.hkx"):
        open(os.path.join(ad, "Lay", f), "wb").close()
    open(os.path.join(ad, "ATT_BDG_animlist.txt"), "w", encoding="utf-8-sig").write(
        "b -Tn BDG_Lay_Idle_0 ..\\BDG\\Lay\\L_Idle_0.hkx\n' a comment\nb -a,Tn BDG_Lay_Again_0 Lay\\L_Idle_0.hkx\n"
        "b BDG_Gone_0 Lay\\Missing.hkx\nb -Tn BDG_Own_0 Lay\\L_Idle_0.hkx\ns -a BDG_Seq_0 Lay\\BDG_Own_0.hkx\n"
        "+ -a BDG_Seq_1 Lay\\L_Idle_0.hkx\n")
    got = ng.clip_files(root, "bdg")
    want("animlist names find their file (first line past the byte-order mark, a + sequence line)",
         sorted(k for _, k in got), ["bdg_lay_again_0", "bdg_lay_idle_0", "bdg_own_0", "bdg_seq_0", "bdg_seq_1",
                                     "l_idle_0"])
    want("both names play the one file", {got[("bdg_lay", k)]["file"] for k in ("bdg_lay_idle_0", "bdg_lay_again_0")},
         {"meshes/actors/character/animations/BDG/Lay/L_Idle_0.hkx"})
    want("a file named for the animation wins", got[("bdg_lay", "bdg_own_0")]["file"].endswith("BDG_Own_0.hkx"), True)

for x in fails:
    print("FAIL " + x)
print("%d checks failed" % len(fails) if fails else "ok")
sys.exit(1 if fails else 0)
