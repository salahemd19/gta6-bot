# 170 animals, 11 seconds: what GTA 6's trailers actually show  (lf001)

Pillar B - Experiments & game mechanics | format: investigation | band: short | spoilers: none (official trailer footage only; no story missions)

**Thesis.** Rockstar says Leonida has 170+ species and every guide lists them. We counted what Rockstar's own four videos actually show: six animal shots, about 11 seconds of a little over six minutes. Everything else people repeat about the animals comes from guides and players, and we label it that way.

**Protocol.** Frame count, 5 Dec 2026: Rockstar's four main GTA 6 videos (Trailer 1, Trailer 2, Launch Trailer, Out Now; 376.7 s in total) scanned at 2 frames per second plus every scene cut (ffmpeg scene detection, threshold 0.25). An animal counts only when it is the subject of the shot; birds as dots in a sky do not count. Durations are measured from cut to cut (scene detection, then frame-checked by eye: the airboat and flamingo shots are a hard cut at Trailer 1 20.73 s that the detector missed). No gameplay was captured by us, so no claim is labelled TESTED.

## Hooks (yt-script / hookscore.py)

- **A** [73 STRONG, The Warning] <- chosen: Before you trust another GTA 6 animal guide, ask how many of the game's 170 animals Rockstar's own trailers actually showed you. We counted, frame by frame.
- **B** [69 WORKABLE, The Warning]: Before you trust another GTA 6 animal guide, look at what Rockstar actually showed: eleven seconds, six animal shots, one alligator in a convenience store.
- **C** [68 WORKABLE, The Reveal]: Before you go looking for the GTA 6 black panther, check what Rockstar actually put on screen. We went frame by frame, and the list is short.

## Claims

| id | claim | label | protocol | result |
|---|---|---|---|---|
| C0 | Leonida has more than 170 animal species, including more than 60 birds and over 30 land mammals. | **CONFIRMED** | - | context only |
| F1 | Rockstar's four main GTA 6 videos (6 min 17 s in total) show six animal shots, about 11 seconds: an airboat with a flock of birds overhead (Trailer 1, 0:19, 1.6 s); a wetland with flamingos, white wading birds, smaller water birds and at least two alligators lying in the grass (Trailer 1, 0:20, 1.0 s); an alligator pulled from a pool in an in-game social post (Trailer 1, 0:42, 1.5 s); an alligator walking into a convenience store on CCTV (Trailer 1, 0:47, 1.1 s); two seagulls on a deck (Trailer 2, 2:09, 5.0 s); a green iguana crossing a road (Launch Trailer, 0:20, 1.2 s). The Out Now video shows none. | **CONFIRMED** | - | counted from Rockstar's footage, not from gameplay |
| R1 | Green iguanas, cane toads and rhesus macaques are non-native species living wild in real Florida. | **CONFIRMED** | - | real-world context only |
| C1 | Alligators attack a player who swims next to them. | **UNVERIFIED** | - | NOT FILMED YET |
| C2 | Invasive species - green iguanas, cane toads and rhesus macaques - live in the wild in Leonida. | **COMMUNITY DISCOVERY** | - | NOT FILMED YET |
| C3 | Animals interact with each other - a raccoon was filmed fighting an iguana. | **COMMUNITY DISCOVERY** | - | NOT FILMED YET |
| C4 | A 'Leonida black panther' can be found and hunted. | **UNVERIFIED** | - | NOT FILMED YET |
| C5 | A unique swamp alligator spawns on the islands of Buckskin Swamp. | **UNVERIFIED** | - | NOT FILMED YET |
| C6 | Pristine pelts need a clean kill with the right weapon. | **UNVERIFIED** | - | NOT FILMED YET |
| C7 | The Skunk Ape feeds on a deer, vanishes when chased, and a tree structure nearby triggers a knockout scene. | **UNVERIFIED** | - | NOT FILMED YET |

## Script

### 00:00 - beat 1 (hook) - 170 species, 11 seconds

[ON SCREEN: Cold open on Rockstar's own animal shots, each credited: the alligator walking into the store, the flamingos lifting off, the iguana on the road, the pool alligator. Then the counter card.]
[TEXT: 170 SPECIES. HOW MANY SHOWN?]  [MUSIC: tension-low]

Before you trust another GTA 6 animal guide, ask how many of the game's 170 animals Rockstar's own trailers actually showed you. We counted, frame by frame.

### 00:15 - beat 2 (turn) - 170 species, 11 seconds

[ON SCREEN: Wide Leonida establishing shots from the trailers (credited, marked atmosphere). Overlay: '170+ SPECIES - CONFIRMED (Rockstar via Game Informer)', then four video tiles with their running times adding up to 6:17.]
[TEXT: 170+ SPECIES - CONFIRMED]  [MUSIC: tension-low]

Rockstar's figure is more than one hundred and seventy species. More than sixty birds, over thirty land mammals. That comes from Rockstar, through a Game Informer exclusive in September. Since launch, every guide has turned that number into a list. We asked a smaller question. Rockstar put out four main videos for this game: two trailers, a launch trailer and an Out Now video. A little over six minutes in total. How much of that is animals?

### 00:45 - beat 3 (body) - How we counted

[ON SCREEN: Contact-sheet grid of trailer frames scrolling past; three label cards slide in: CONFIRMED (cyan), COMMUNITY DISCOVERY (magenta), UNVERIFIED (amber).]
[TEXT: 2 FRAMES A SECOND]  [MUSIC: tension-low]

Here's how we counted. Every video at two frames a second, plus every cut. An animal counts only when it's the subject of the shot. A dot in the sky doesn't count. Then every claim gets a label. Confirmed, when it's in Rockstar's own footage or Rockstar's own words. Community discovery, when a player found it and showed it. Unverified, when the only source is a guide.

### 01:13 - beat 4 (body) - Trailer 1: the marsh and the gators

[ON SCREEN: The airboat and flamingo shots (credited Rockstar Games). Then a freeze of the wetland frame with two circles on the alligators in the grass, tag 'TRAILER 1 - 0:20 - 2 ALLIGATORS'.]
[TEXT: DID YOU CATCH IT?]  [MUSIC: swamp-pulse]

Trailer one, nineteen seconds in. An airboat cuts through a golden marsh, with a flock of birds overhead. Then a hard cut to a wetland: flamingos taking off, and white wading birds we can't name from these frames, so we won't. Two shots, two and a half seconds. Now look at the grass under the flamingos. Did you catch it? At least two alligators, lying still.

### 01:43 - beat 5 (body) - Trailer 1: the marsh and the gators

[ON SCREEN: The pool alligator shot (credited Rockstar Games), then a tag 'IN-GAME SOCIAL POST, NOT GAMEPLAY - 0:42 - 1.5 s'.]
[TEXT: 0:42 - 1.5 s - NOT GAMEPLAY]  [MUSIC: swamp-pulse]

Forty-two seconds in, an alligator is pulled out of a backyard pool. Look at the frame. This isn't gameplay. It's a post on the game's own social feed, warning people to check the pool before a party. About a second and a half.

### 02:03 - beat 6 (body) - Trailer 1: the marsh and the gators

[ON SCREEN: The store alligator shot (credited Rockstar Games), then a tag 'TRAILER 1 - 0:47 - 1.1 s'.]
[TEXT: 0:47 - 1.1 s]  [MUSIC: swamp-pulse]

Five seconds later, the shot this video opened on. A security camera, a convenience store, and an alligator walking in. Just over one second. That's alligators in three of Trailer one's four animal shots.

### 02:21 - beat 7 (body) - The iguana

[ON SCREEN: The iguana shot (credited Rockstar Games), tag 'LAUNCH TRAILER - 0:20 - 1.2 s'. Then a three-row checklist: IGUANA (cyan, in official footage) / CANE TOAD (magenta, guide only) / MACAQUE (magenta, guide only). Source line: FWC non-native species list.]
[TEXT: 1 OF 3 ON SCREEN]  [MUSIC: curious-pluck]

The launch trailer adds one more. Twenty seconds in, a green iguana crosses the road. About a second. That one matters. Green iguanas are a real invasive species in Florida, along with cane toads and rhesus macaques. A community guide says Leonida has all three in the wild. The iguana is now in Rockstar's own footage. The cane toads and the macaques are not, in any of the four videos. So that claim stays a community discovery, with one of its three animals on Rockstar's screen.

### 02:59 - beat 8 (body) - Trailer 2: the seagulls

[ON SCREEN: Still of the Trailer 2 frame, cropped past the letterbox, both gulls circled; tag 'TRAILER 2 - 2:09 - 5.0 s - TWO SEAGULLS' (credited Rockstar Games).]
[TEXT: TRAILER 2 - 2:09 - 5.0 s]  [MUSIC: curious-pluck]

Trailer two has one animal shot, two minutes nine seconds in. Two seagulls on a deck, seen past a television. Five seconds, the longest animal shot in all four videos. Black bars cover too much of that shot for our moving-footage rules, so here it is as a still.

### 03:23 - beat 9 (payoff) - The count

[ON SCREEN: Tally still: the four videos on one time scale with each animal shot at its real position; '6 SHOTS - 11.4 s OF 376.7 s - 3 %'.]
[TEXT: 6 SHOTS - 11 s - 3 %]  [MUSIC: resolve]

So here's what the proof actually says. Four videos, six minutes and seventeen seconds. Six animal shots, about eleven seconds. Roughly three percent. Alligators turn up in three of them, and one of those isn't even gameplay. The Out Now video has no animals at all. A hundred and seventy species, and about eleven seconds of them on Rockstar's screen.

### 03:53 - beat 10 (body) - What no trailer shows

[ON SCREEN: Swamp and Keys atmosphere from the trailers, each credited 'atmosphere, not the claim'. Four amber UNVERIFIED tags stack on the right, one per claim, with the source name under each.]
[TEXT: 4 CLAIMS - UNVERIFIED]  [MUSIC: tension-rise]

Which means every other animal claim you've read comes from somewhere else. Four of the most repeated: alligators attack you if you swim next to them. A black panther can be hunted. A unique alligator lives on the islands of Buckskin Swamp. And pristine pelts need a clean kill with the right weapon. None of the four is in Rockstar's videos. Each comes from guides, and one of those guides marks its own entry unconfirmed. Until someone shows it on video, all four stay unverified.

### 04:29 - beat 11 (body) - What no trailer shows

[ON SCREEN: Credit card: 'Original discovery: The Mesocosm - Raccoon Iguana Fight' with the channel name large. No frames from their video.]
[TEXT: COMMUNITY DISCOVERY]  [MUSIC: curious-pluck]

One claim does have video behind it. A player channel, The Mesocosm, filmed a raccoon fighting an iguana. That's a community discovery: real footage, from a player, not from Rockstar. We haven't reused it. The link is in the description.

### 04:49 - beat 12 (body) - What no trailer shows

[ON SCREEN: Three-part checklist: DEER / VANISH / TREE, each stamped UNVERIFIED in amber. Source line: one guide; folklore reference.]
[TEXT: SKUNK APE - UNVERIFIED]  [MUSIC: mystery-drone]

And the strangest one. In real Florida, the skunk ape is folklore, a swamp Bigfoot. One guide says Leonida has it near Cottonmouth Lake. It eats a deer, it vanishes when you chase it, and a structure of trees nearby knocks you out. One source, three claims, and no video we could check. Unverified, all three parts.

### 05:15 - beat 13 (payoff) - The scoreboard

[ON SCREEN: Scoreboard: three colour-coded columns (CONFIRMED / COMMUNITY DISCOVERY / UNVERIFIED), rows appear one by one.]
[TEXT: THE SCOREBOARD]  [MUSIC: resolve]

The scoreboard. Confirmed in Rockstar's own footage: flamingos, white wading birds, alligators in three shots, two seagulls and one iguana. Community discovery: the raccoon fight, and the cane toads and macaques. Unverified: the swimmer attacks, the black panther, the unique alligator, the pelts and the skunk ape. If we missed a frame, tell us.

### 05:43 - beat 14 (close) - The scoreboard

[ON SCREEN: End screen: next video slot (left), subscribe (right). Blank tile labelled 'YOUR CLIP?'.]
[TEXT: YOUR CLIP?]  [MUSIC: resolve]

If you've filmed one of these animals, send us the clip and where you found it. The best ones get checked frame by frame in the next video, with your name on screen.

## Checks

- spoken words: 778 -> 05:11 of narration at 150 wpm; planned cut 05:58
- validation: OK
- open [RESULT] slots: 0 (cannot be approved until filled from capture)
