"""Static dashboards: ops/longform_studio.html (the Long-Form Studio) and ops/studios.html (the two-entry hub).

The hub links the existing Short-Form control centre (ops/control_center.html, built by `cloud/ops.py build`,
untouched) and the Long-Form Studio. Both pages are plain HTML generated from the JSON state; no server.
"""
import html
import json
import re

from . import analytics as A
from . import common as C
from . import research as R
from . import scoring
from . import skills

CSS = """
:root{--bg:#07060d;--panel:#100e1a;--line:#262238;--ink:#eef0ff;--mute:#9a98b5;--cyan:#00f0ff;--mag:#ff2bd6;--amb:#ffb020;--ok:#3ddc97;--bad:#ff5470}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,Segoe UI,sans-serif}
header{padding:28px 40px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:baseline;gap:20px;flex-wrap:wrap}
h1{margin:0;font-size:26px;letter-spacing:.06em}h1 b{color:var(--cyan)}h1 i{color:var(--mag);font-style:normal}
h2{font-size:15px;letter-spacing:.12em;text-transform:uppercase;color:var(--cyan);margin:0 0 14px}
h3{margin:18px 0 8px;font-size:15px}
main{padding:24px 40px;display:grid;gap:22px;grid-template-columns:repeat(12,1fr)}
section{grid-column:span 12;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:20px 22px;overflow-x:auto}
.half{grid-column:span 6}@media(max-width:1100px){.half{grid-column:span 12}}
table{border-collapse:collapse;width:100%;font-size:13.5px}th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mute);font-weight:600;font-size:12px;letter-spacing:.06em;text-transform:uppercase}
.tag{display:inline-block;padding:1px 8px;border-radius:999px;font-size:11.5px;font-weight:700;letter-spacing:.04em;border:1px solid}
.CONFIRMED{color:var(--cyan);border-color:var(--cyan)}.TESTED{color:#fff;border-color:#fff}.COMMUNITY{color:var(--mag);border-color:var(--mag)}
.UNVERIFIED,.RUMOUR{color:var(--amb);border-color:var(--amb)}.PRIORITY,.ok,.executed,.OPEN{color:var(--ok);border-color:var(--ok)}
.REJECT,.bad,.failed,.SATURATED{color:var(--bad);border-color:var(--bad)}.BACKLOG,.skipped,.CROWDED,.warn{color:var(--amb);border-color:var(--amb)}
.kpis{display:flex;gap:14px;flex-wrap:wrap}.kpi{background:#0b0a14;border:1px solid var(--line);border-radius:10px;padding:12px 16px;min-width:150px}
.kpi b{display:block;font-size:26px;color:var(--ink)}.kpi span{color:var(--mute);font-size:12px;text-transform:uppercase;letter-spacing:.08em}
.mute{color:var(--mute)}a{color:var(--cyan)}img.th{width:100%;max-width:400px;border-radius:8px;border:1px solid var(--line)}
.grid3{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}
.bar{height:8px;background:#1b1830;border-radius:4px;overflow:hidden}.bar i{display:block;height:100%;background:linear-gradient(90deg,var(--cyan),var(--mag))}
video{width:100%;max-width:760px;border-radius:10px;border:1px solid var(--line)}
code{background:#0b0a14;padding:1px 6px;border-radius:5px}
"""


def e(x):
    return html.escape(str(x if x is not None else ""))


def tag(t, cls=None):
    return f'<span class="tag {e(cls or str(t).split()[0])}">{e(t)}</span>'


def page(title, body, sub=""):
    return (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{e(re.sub('<[^>]+>', '', html.unescape(title)))}</title><style>{CSS}</style><body><header><h1>{title}</h1><div class=mute>{sub}</div></header>"
            f"<main>{body}</main></body></html>")


def rel(p):
    return "../" + str(p).replace("\\", "/")


def longform_page():
    m = C.manifest()["projects"]
    back = scoring.backlog()
    av = skills.available()
    runs = skills.runs()
    land = R.latest()
    shared = R.shared_short_form()
    sug = C.read(C.DB / "shorts_suggestions.json", {"suggestions": []})["suggestions"]
    comp = A.compare()
    cfg = C.cfg()
    executed = sorted({r["skill"] for r in runs if r["status"] == "executed"})
    body = []
    body.append("<section><div class=kpis>" + "".join(
        f"<div class=kpi><b>{v}</b><span>{k}</span></div>" for k, v in [
            ("projects in production", len(m)), ("ideas scored", len(back)),
            ("priority ideas", sum(i["verdict"] == "PRIORITY" for i in back)),
            ("skills installed", sum(1 for k, v in av.items() if not k.startswith("_") and v["installed"])),
            ("skill tools run by pipeline", len(executed)), ("long-form videos tracked", comp["n_videos"])]) + "</div>"
        f"<p class=mute>Separate queue <code>queue/longform_manifest.json</code>, data <code>db/longform/</code>, settings <code>config/longform.json</code>. "
        f"<a href='studios.html'>&larr; both studios</a></p></section>")
    # production queue
    rows = []
    for p in m:
        f = C.folder(p["id"])
        qc = C.read(f / "r" / "qc.json", {})
        pkg = C.read(f / "package.json", {})
        rows.append(f"<tr><td><b>{e(p['id'])}</b><br>{e(p.get('title'))}</td><td>{tag(p['status'], 'warn')}</td>"
                    f"<td>{e(cfg['pillars'].get(p.get('pillar'), ''))}<br><span class=mute>{e(p.get('format'))}</span></td>"
                    f"<td>QC {tag('pass' if qc.get('pass') else 'n/a', 'ok' if qc.get('pass') else 'warn')} "
                    f"{tag('animatic' if qc.get('animatic') else 'final', 'warn' if qc.get('animatic') else 'ok')}<br>"
                    f"package {tag('ok' if pkg.get('package_ok') else 'open', 'ok' if pkg.get('package_ok') else 'warn')} "
                    f"open results {e(pkg.get('open_results'))}</td>"
                    f"<td class=mute>{e(p['history'][-1]['at'])}<br>{e(p['history'][-1]['note'])}</td></tr>")
    body.append("<section><h2>Production queue</h2><table><tr><th>Project</th><th>Status</th><th>Pillar / format</th><th>Gates</th><th>Last change</th></tr>"
                + "".join(rows) + "</table></section>")
    # prototype detail
    for p in m:
        body.append(project_block(p))
    # backlog
    rows = "".join(
        f"<tr><td>{e(i['score'])}<div class=bar><i style='width:{i['score']}%'></i></div></td><td>{tag(i['verdict'])}</td>"
        f"<td><b>{e(i['title_working'])}</b><br><span class=mute>{e(i['angle'])}</span></td><td>{e(cfg['pillars'][i['pillar']])}</td>"
        f"<td>{tag(i['saturation'])}</td><td class=mute>{e(i.get('new_value'))}{(' / rejected: ' + ', '.join(i['reject_reasons'])) if i['reject_reasons'] else ''}</td></tr>"
        for i in back)
    body.append("<section><h2>Idea backlog (scored /100)</h2><table><tr><th>Score</th><th>Verdict</th><th>Idea</th><th>Pillar</th><th>Saturation</th><th>What is new</th></tr>"
                + rows + "</table></section>")
    # research
    facts = "".join(f"<tr><td>{tag(f['status'])}</td><td>{e(f['claim'])}<br><span class=mute>{e(f.get('note', ''))}</span></td>"
                    f"<td>{'<br>'.join(f'<a href={e(s)}>{e(s[:60])}</a>' if s.startswith('http') else e(s) for s in f['sources'])}</td></tr>"
                    for f in land.get("facts", []))
    sat = "".join(f"<tr><td>{tag(s['level'])}</td><td><b>{e(s['topic'])}</b><br><span class=mute>{e(s['evidence'])}</span></td></tr>"
                  for s in land.get("saturation", []))
    body.append(f"<section class=half><h2>Research - facts ({e(land.get('at'))})</h2><table><tr><th>Status</th><th>Claim</th><th>Sources</th></tr>{facts}</table></section>")
    body.append(f"<section class=half><h2>Competitor saturation</h2><table><tr><th>Level</th><th>Topic and evidence</th></tr>{sat}</table>"
                f"<h3>Shared with the Short-Form Studio (read-only)</h3><p class=mute>{e(json.dumps(shared))}</p></section>")
    out = C.read(C.DB / "skill_runs" / "02_yt-viral_outliers.json")
    if out:
        o = "".join(f"<tr><td>{x['multiple']}x</td><td>{e(x['channel'])}</td><td>{e(x['title'])}</td><td>{x['views']:,}</td></tr>" for x in out.get("outliers", [])[:8])
        body.append(f"<section><h2>Outliers over each channel's own median (yt-viral)</h2><table><tr><th>Multiple</th><th>Channel</th><th>Title</th><th>Views</th></tr>{o}</table></section>")
    # skills
    srows = []
    for k, v in av.items():
        if k.startswith("_"):
            continue
        mine = [r for r in runs if r["skill"] == k]
        last = mine[-1] if mine else None
        srows.append(f"<tr><td><b>{k}</b></td><td>{tag('installed' if v['installed'] else 'missing', 'ok' if v['installed'] else 'bad')}</td>"
                     f"<td>{e(v['kind'])}</td><td>{e(', '.join(v['stages']))}</td><td>{len([r for r in mine if r['status'] == 'executed'])}</td>"
                     f"<td>{tag(last['status']) if last else '<span class=mute>run in a Claude session (see skill_runs/)</span>'}</td><td class=mute>{e(v['needs'])}</td></tr>")
    vp = av["_voice_profile"]
    body.append("<section><h2>Installed YouTube skills</h2><table><tr><th>Skill</th><th>State</th><th>Kind</th><th>Stages</th><th>Pipeline runs</th><th>Last</th><th>Needs</th></tr>"
                + "".join(srows) + f"</table><p class=mute>Voice profile: {tag('present' if vp['present'] else 'missing', 'ok' if vp['present'] else 'bad')} {e(vp['path'])}</p></section>")
    # shorts bridge + analytics + settings
    s = "".join(f"<tr><td>{e(x['from_project'])} {e('b%s' % x['beat'] if 'beat' in x else x.get('rank', ''))}</td><td>{e(x['hook'])}</td><td>{e(x['hook_score'])} {tag(x.get('hook_band') or '-', 'warn')}</td><td>{e(x['on_screen'])}</td><td class=mute>{e(x.get('status', 'suggested'))}</td></tr>" for x in sug)
    body.append(f"<section class=half><h2>Shorts suggested to the Short-Form Studio</h2><table><tr><th>From</th><th>New first line</th><th>Hook</th><th>Text</th><th>State</th></tr>{s}</table></section>")
    g = "".join(f"<h3>{e(k)}</h3><p class=mute>{e(json.dumps(v))}</p>" for k, v in comp["groups"].items() if v)
    body.append(f"<section class=half><h2>Long-form analytics</h2><p>{comp['n_videos']} long-form videos with readings. "
                f"<span class=mute>{e(comp['note'])}</span></p>{g or '<p class=mute>No long-form video published yet. Shorts are excluded by design (they live in the Short-Form analytics).</p>'}"
                f"<h3>Settings</h3><p class=mute>render {e(cfg['render']['width'])}x{e(cfg['render']['height'])} {e(cfg['render']['fps'])} fps, "
                f"{e(cfg['render']['loudness_i'])} LUFS; upload privacy {e(cfg['publishing']['privacy_on_upload'])}; quota per upload "
                f"{sum(v for k, v in cfg['publishing']['quota_units'].items() if k != 'videos.list')} units</p></section>")
    return page("VICECITY <b>INTEL</b> &mdash; <i>LONG-FORM STUDIO</i>", "".join(body), f"generated {C.now()}")


def project_block(p):
    f = C.folder(p["id"])
    s = C.read(f / "script.json", {})
    pkg = C.read(f / "package.json", {})
    th = C.read(f / "th" / "thumbnails.json", {})
    ri = C.read(f / "r" / "render.json", {})
    qc = C.read(f / "r" / "qc.json", {})
    hooks = "".join(f"<li>{tag(h['band'], 'ok' if h['band'] == 'STRONG' else 'warn')} <b>{h['score']}</b> {e(h['formula'])} &mdash; {e(h['text'])}"
                    f"{' <b>(chosen)</b>' if h['id'] == s.get('chosen_hook') else ''}</li>" for h in s.get("hooks", []))
    titles = "".join(f"<li><b>{t['score']}</b> {e(t['title'])} <span class=mute>{e('; '.join(i[0] for i in t['issues']))}</span></li>" for t in pkg.get("title_options", []))
    claims = "".join(f"<tr><td>{e(c['id'])}</td><td>{e(c['text'])}</td><td>{tag(c['label'])}</td><td class=mute>{e(c.get('result') or 'not filmed yet')}</td></tr>" for c in s.get("claims", []))
    thumbs = "".join(f"<div><img class=th src='{rel(r['file'])}'><p><b>{e(c['id'])}</b> &ldquo;{e(c['words'])}&rdquo; &mdash; pairs with <i>{e(c['pairs_with'])}</i><br>"
                     f"<span class=mute>contrast {e(r['text_contrast'])} {'(mockup)' if r['mockup'] else ''}<br>{e(c['brief'])}</span></p></div>"
                     for c, r in zip(th.get("concepts", []), th.get("renders", [])))
    vid = f"<video controls preload=metadata src='{rel(ri['file'])}'></video>" if ri.get("file") else ""
    checks = "".join(f"{tag(k, 'ok' if v else 'bad')} " for k, v in qc.get("checks", {}).items())
    q = "".join(f"{tag(x['query'], 'ok' if x['covered'] else 'bad')} " for x in pkg.get("queries", []))
    return (f"<section><h2>{e(p['id'])} &mdash; {e(p.get('title'))}</h2>"
            f"<div class=grid3><div><h3>Hooks (hookscore)</h3><ul>{hooks}</ul></div><div><h3>Titles (title.py)</h3><ul>{titles}</ul>"
            f"<p>Search queries: {q}</p></div></div><h3>Claims</h3><table><tr><th>id</th><th>Claim</th><th>Label</th><th>Result</th></tr>{claims}</table>"
            f"<h3>Thumbnail concepts</h3><div class=grid3>{thumbs}</div><h3>Render</h3>{vid}"
            f"<p>{e(ri.get('duration_s'))} s, voice {e(ri.get('voice_sources'))}, captions {e(ri.get('captions'))}, bed {e(ri.get('music_bed'))}. "
            f"QC {qc.get('integrated_lufs')} LUFS / {qc.get('true_peak_dbfs')} dBTP {checks}</p>"
            f"<p class=mute>Script: <code>{e(rel(f / 'script.md'))}</code> &middot; edit plan: <code>edit_plan.json</code> &middot; package: <code>package.json</code></p></section>")


def hub_page():
    m = C.manifest()["projects"]
    body = ("<section class=half><h2>1 &middot; Short-Form Studio</h2><p>TikTok + YouTube Shorts. Production queue, approvals, "
            "publishing slots and analytics are unchanged and run by <code>cloud/ops.py</code>.</p>"
            "<p><a href='control_center.html'>Open the Short-Form control centre &rarr;</a></p></section>"
            "<section class=half><h2>2 &middot; Long-Form Studio</h2><p>Post-launch YouTube investigations, experiments and deep dives. "
            f"{len(m)} project(s) in its own queue.</p><p><a href='longform_studio.html'>Open the Long-Form Studio &rarr;</a></p></section>")
    return page("VICECITY <b>INTEL</b> &mdash; <i>STUDIOS</i>", body, "two independent studios")


def build():
    C.OPS.mkdir(exist_ok=True)
    a = C.OPS / "longform_studio.html"
    b = C.OPS / "studios.html"
    a.write_text(longform_page(), encoding="utf-8")
    b.write_text(hub_page(), encoding="utf-8")
    return [str(a), str(b)]
