# VICECITY INTEL - CEO review (3 Dec 2026)

Scope: Parts 1, 2, 4, 7, 8 of the mission, from the real code and data. Parts 3 (competitors), 5 (20 concepts) and 6 (editing
engine) are sequenced below, not done. The brief was cut off at Part 9.

## What the data says (db/analytics_summary.json, db/metrics.jsonl, TikTok Studio)
- YouTube: 31 subscribers, 145 videos, median 185 views at 24 h, median 366 lifetime, like rate 1.7 %.
- 12 of 17 measured Shorts are 3-clip countdowns; median 286 at 24 h. Sample too small to rank formats (n < 5 elsewhere).
- Best single results: heist/crash titles with one clear event (890, 530, 469 views at 24 h). Worst: vague scenes (22-90).
- TikTok: the English ranked video 35 reached 677 views / 13 likes in ~7 h, about 3x the French ones (~200-230). One data point.
- NOT collected: retention, average watch time, completion, shares, impressions, followers gained. We cannot learn what works.

## Infrastructure: what to keep, fix, drop
- Keep: Kick discovery + review (cloud reviewer), factory render (ffmpeg, branding, Piper voice), Buffer fallback reminders,
  Telegram/issue approval gate, calendar caps, Chrome posting agent.
- Fix: analytics (add retention/shares), source supply, packaging (done today: cloud/packaging.py), review throughput.
- Drop / freeze: French track, "top5" countdowns, generic emoji titles, Piper voice-over on every video (test, do not assume).

## Five biggest mistakes
1. Supply, not demand, is the bottleneck: of 87 candidates only 4 were usable and unused today; 40+ were burned on French videos.
2. We posted volume (3 videos/day, 100+ videos) with 31 subscribers: no recognisable series, no reason to follow.
3. Language and identity switched mid-flight (French to English); history is 96 French/mixed videos the algorithm learned from.
4. Packaging was automatic and generic (clickbait emoji, wrong-subject titles, weak hooks scoring 32-43/100).
5. We measure views only, so every decision is a guess; no retention data, tiny samples, no experiment log in use.

## Ten changes, ranked (impact / difficulty / cost / time / confidence)
| # | Change | Impact | Difficulty | Cost | Time | Confidence |
|---|---|---|---|---|---|---|
| 1 | Collect retention, avg watch, shares via YouTube Analytics API + TikTok Studio export | High | Medium | 0 | 1-2 d | High |
| 2 | Widen supply: 100+ creators/day on Kick, ask 5-10 top creators for standing permission, add own capture later | High | Medium | 0 | 3-5 d | Medium |
| 3 | One recognisable series per pillar with fixed intro/outro and numbering (the 6 existing series), 1 video/day each tested | High | Low | 0 | 1 d | Medium |
| 4 | Single-clip "one event, one payoff" format (12-20 s) tested against the countdown, 10 videos each | High | Low | 0 | 1 wk | Medium |
| 5 | Packaging gate: title/hook lint + score before approval (title done; hook score next) | Medium | Low | 0 | 1 d | High |
| 6 | First-frame/first-second standard: event or text in frame 1, no logo-only opening, hook text <= 6 words | High | Medium | 0 | 2 d | Medium |
| 7 | Audio: keep streamer audio, normalise to -14 LUFS, platform music <= 15 % (rule saved) | Medium | Low | 0 | 1 d | High |
| 8 | Selection score /100 (below) replacing keep/reject only | Medium | Medium | 0 | 2 d | Medium |
| 9 | Competitor tracker (public hashtag/Shorts pages, weekly snapshot into db/competitors.json) | Medium | Medium | 0 | 2 d | Medium |
| 10 | Cap output to 1-2 strong videos/day until 1k subs; stop over-cap posting | Medium | Low | 0 | 0 | Medium |

## Selection score (out of 100; predicted, never a guarantee)
Visible action clarity 20, hook potential in first 2 s 15, source quality (resolution, no overlays) 10, originality/not seen
elsewhere 10, story/payoff inside 6.5 s 10, audience relevance (US/UK, named characters/places) 10, safety/platform risk 10
(blockers stay hard), rights/credit status 5, editing potential 5, pillar need (least-used pillar bonus) 5.
Calibrate weights monthly against measured retention once change 1 exists.

## English format (Part 8)
Test first: original streamer audio + English on-screen subtitles/hook + music <= 15 %, 12-20 s. Second arm: same clip with
short English voice-over. Do not assume voice-over helps; today's Piper voice is the weakest asset. 10 videos per arm,
judge on 3-second hold and average watch time, not views.

## Sequence
1. Week 1: changes 1, 5, 6, 7, 10; start experiments.json with arms A (single) and B (countdown).
2. Week 2: changes 2, 3, 8; competitor tracker snapshot; first 20 concepts drafted from the six pillars, each tagged confirmed /
   community / unverified (no invented GTA 6 facts).
3. Week 3+: editing engine templates per pillar after retention shows where viewers leave.
