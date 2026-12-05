# Long-Form footage review - the bar

Every clip in `db/longform/library.json` with status `awaiting_review` has a frame sheet (12 frames, timestamps, and a
cyan box when a streamer camera was detected: the box is what the video keeps). The reviewer looks at the sheet and
writes one verdict per clip, then runs `python -m longform.studio review-apply verdicts.json`.

```json
{"clip_ID": {"verdict": "keep", "shows": "literal description of what is on screen", "tags": ["vehicle", "rain"],
             "window": [start_s, end_s], "strength": 8, "crop": [x, y, w, h]},
 "clip_ID2": {"verdict": "reject", "reason": "why"}}
```

`crop` is optional, as fractions of the frame (w >= 0.66). Give it when an overlay is still inside the cyan box, or
when the detector missed a camera. Only `strength >= 7` is ever used in a video; 1-6 is stored as `kept_weak`.

## Reject, always

- Story cutscenes and mission dialogue: spoilers. (Exception: none. Story is covered only by projects marked SPOILERS.)
- Sexual or intimate scenes, nudity, gore close-ups, real-world slurs on screen.
- Anything that is not GTA VI gameplay (menus only, other games, real-life camera, loading screens).
- Overlays that no 16:9 crop of at least 66 % width can remove (camera in the middle, chat over the action, big
  donation alerts, QR codes inside the action).
- Burned-in subtitles in another language over the action.
- Nothing happens: walking, driving straight, idle menus.

## Strength (be strict: 7 means "I would put this in a video that competes with the top channels")

| Strength | Meaning |
|---|---|
| 9-10 | A moment people would rewatch: a rare behaviour, a spectacular physics event, a beautiful clean shot that shows something specific about Leonida |
| 7-8 | Clean (after crop), clear subject, readable action, good light; shows exactly what its description says |
| 5-6 | Usable only as filler: overlays left, murky, generic action |
| 1-4 | Weak: blurry, chaotic camera, HUD-heavy, unclear subject |

## The description is evidence

`shows` is what a viewer can see, not what the title claims: "an alligator bites a swimming NPC at the edge of a
swamp at night", not "crazy gator moment". Scripts may only claim what a kept clip's description says, labelled
COMMUNITY DISCOVERY and credited to the creator.

## Tags

Only the list in `config/longform.json` -> `footage.tags`. Tag what is visible, not what is implied.
