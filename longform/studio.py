"""VICECITY INTEL Long-Form Studio - command line.

  python -m longform.studio status                       queue, statuses, gates
  python -m longform.studio skills                       the 11 yt-* skills: installed, stage, runs
  python -m longform.studio collect                      weekly YouTube Data API research (needs YT_API_KEY)
  python -m longform.studio harvest [N]                  footage library: fetch, measure, sheet the N best unseen clips
  python -m longform.studio review-queue                 frame sheets waiting for review
  python -m longform.studio review-apply FILE.json       record footage reviews (keep needs description, tags, window, strength)
  python -m longform.studio library                      library totals and usable clips per tag
  python -m longform.studio research                     competitor outliers (yt-viral) + saturation, saved
  python -m longform.studio score                        score the idea backlog (/100) -> db/longform/backlog.json
  python -m longform.studio script <id>                  validate script, re-score hooks (yt-script), write script.md
  python -m longform.studio music <id>                   per-section music plan
  python -m longform.studio render <id>                  edit plan + render (animatic until footage + results exist) + QC
  python -m longform.studio package <id>                 rebuild package.json from package_meta.json (yt-package/yt-seo checks)
  python -m longform.studio approve <id>                 HUMAN step: mark a QC-passed final as approved for upload
  python -m longform.studio upload <id> --i-am-the-owner gated private upload (never scheduled)
  python -m longform.studio sound <id> --track NAME --volume N   record the platform library sound (<= 25%); going public is refused without it
  python -m longform.studio finish <id> --export FILE   conform the CapClip montage export into the final and run QC (required before upload)
  python -m longform.studio import-analytics FILE.csv    Studio export -> long-form readings (Shorts skipped)
  python -m longform.studio dashboard                    ops/longform_studio.html + ops/studios.html

Pipeline: RESEARCH -> OPPORTUNITY -> IDEA SCORING -> SCRIPT -> SEO -> THUMBNAIL -> PRODUCTION -> QC -> PUBLISHING PREP
-> (owner approval) -> ANALYTICS -> OPTIMIZATION. Statuses live in queue/longform_manifest.json.
"""
import argparse
import json

from . import analytics as A
from . import collect as CL
from . import common as C
from . import dashboard as D
from . import footage as FT
from . import montage as MT
from . import music as M
from . import publish as P
from . import render as R
from . import research as RS
from . import scoring
from . import script as S
from . import skills


def show(x):
    print(json.dumps(x, indent=1, ensure_ascii=False, default=str))


def after_finish(pid, res):
    """The CapClip montage is a new render: the project leaves QC_FAILED (or an older QC_PASSED) with its own QC result."""
    st = C.project(pid)["status"]
    if st == "QC_PASSED":
        C.move(pid, "EDITING", "new CapClip export")
    if st in ("QC_PASSED", "QC_FAILED", "EDITING"):
        C.move(pid, "RENDERED", res["file"])
        C.move(pid, "QC_PASSED" if res["qc"]["pass"] else "QC_FAILED", json.dumps(res["qc"]["checks"]))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="longform.studio", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd")
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--i-am-the-owner", action="store_true")
    ap.add_argument("--track")
    ap.add_argument("--export", help="CapClip export file for `finish`")
    ap.add_argument("--volume", type=float)
    ap.add_argument("--platform", default="youtube")
    a = ap.parse_args(argv)
    if a.cmd == "status":
        show([{k: p.get(k) for k in ("id", "title", "status", "pillar", "format")} | {"last": p["history"][-1]} for p in C.manifest()["projects"]])
    elif a.cmd == "skills":
        show({"available": skills.available(), "stage_plan": skills.stage_plan(),
              "runs": {k: sum(1 for r in skills.runs() if r["skill"] == k and r["status"] == "executed") for k in skills.REGISTRY}})
    elif a.cmd == "harvest":
        show(FT.harvest(int(a.arg or 20)))
    elif a.cmd == "review-queue":
        show(FT.pending())
    elif a.cmd == "review-apply":
        show(FT.apply(json.loads(open(a.arg, encoding="utf-8").read()), by="frame-sheet review (CLI)"))
    elif a.cmd == "library":
        show(FT.report())
    elif a.cmd == "collect":
        try:
            show(CL.collect())
        except RuntimeError as e:  # a refusal is reported; the rest of the weekly run still scores and rebuilds
            show({"collected": False, "why": str(e)})
    elif a.cmd == "research":
        out = RS.competitor_outliers()
        if out:
            C.save(C.DB / "skill_runs" / "02_yt-viral_outliers.json", out)
        show({"outliers": (out or {}).get("outliers", [])[:5], "saturation": RS.latest().get("saturation")})
    elif a.cmd == "score":
        show([{k: i[k] for k in ("id", "score", "verdict", "saturation", "reject_reasons")} for i in scoring.save_scored()])
    elif a.cmd == "script":
        s = S.rescore_hooks(S.load(a.arg), a.arg)
        C.save(S.path(a.arg), s)
        rep = S.validate(s)
        (C.folder(a.arg) / "script.md").write_text(S.markdown(s, rep), encoding="utf-8")
        show(rep)
    elif a.cmd == "music":
        show(M.plan(S.load(a.arg)))
    elif a.cmd == "render":
        p = C.project(a.arg)
        info = (MT if S.load(a.arg).get("montage") else R).render(a.arg)
        q = R.qc(a.arg)
        if p["status"] in ("PACKAGED", "FOOTAGE_NEEDED", "EDITING", "QC_FAILED"):
            if p["status"] == "PACKAGED":
                C.move(a.arg, "FOOTAGE_NEEDED" if info["animatic"] else "EDITING", "render requested")
            if not info["animatic"]:
                C.move(a.arg, "EDITING", "footage present") if C.project(a.arg)["status"] == "FOOTAGE_NEEDED" else None
                C.move(a.arg, "RENDERED", info["file"])
                C.move(a.arg, "QC_PASSED" if q["pass"] else "QC_FAILED", json.dumps(q["checks"]))
        show({"render": {k: info[k] for k in ("file", "animatic", "duration_s", "voice_sources", "captions")}, "qc": q})
    elif a.cmd == "package":
        meta = C.read(C.folder(a.arg) / "package_meta.json")
        ri = C.read(C.folder(a.arg) / "r" / "render.json", {})
        pkg = P.prepare(a.arg, meta, ri.get("chapters"))
        if C.project(a.arg)["status"] == "SCRIPTED" and pkg["package_ok"]:
            C.move(a.arg, "PACKAGED", "package.json checks passed")
        show({k: pkg[k] for k in ("title", "queries", "quota", "problems", "package_ok", "script_ready", "open_results")})
    elif a.cmd == "approve":
        p = C.project(a.arg)
        qc = C.read(C.folder(a.arg) / "r" / "qc.json", {})
        pkg = C.read(C.folder(a.arg) / "package.json", {})
        if p["status"] != "QC_PASSED" or not qc.get("uploadable") or not pkg.get("script_ready"):
            raise SystemExit(f"cannot approve {a.arg}: status {p['status']}, uploadable {qc.get('uploadable')}, "
                             f"script ready {pkg.get('script_ready')}")
        C.move(a.arg, "AWAITING_APPROVAL", "owner reviewing")
        C.move(a.arg, "APPROVED", "approved by the owner on the command line")
        show(C.project(a.arg))
    elif a.cmd == "upload":
        ri = C.read(C.folder(a.arg) / "r" / "render.json", {})
        show(P.upload(a.arg, C.ROOT / ri.get("file", "missing.mp4"), a.i_am_the_owner))
    elif a.cmd == "finish":
        res = R.finish_capclip(a.arg, a.export)
        if res["finished"]:
            after_finish(a.arg, res)
        show(res)
    elif a.cmd == "sound":
        show(P.record_sound(a.arg, a.track, a.volume, a.platform))
    elif a.cmd == "import-analytics":
        show(A.import_studio(a.arg))
    elif a.cmd == "dashboard":
        show(D.build())
    else:
        ap.error(f"unknown command {a.cmd}")


if __name__ == "__main__":
    main()
