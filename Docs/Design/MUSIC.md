# GESTR: Music
## Score bible, v1 (composer / music director)

**Status:** this is the canonical music design for the UE5 build. It is derived from `STORY_BIBLE.md` (story, tone, chapters), `SYS_Hunters.md` (encounter stages, horn language), `SYS_OpenWorld.md` (regions, weather, time) and `SYS_Tech.md` §11 (the adaptive stem player). Where this document asks another system to change (for example the pitch of the synthesised horns in `DragonSfx.cpp`), the request is marked **[ask]** and is not yet agreed.

**Companion files:**
- `Docs/Design/MUSIC_CREDITS.md`: every sample library, IR, licence and required credit.
- `Tools/Music/`: the score DSL, sampler, mixer and checks. One command re-renders every cue from source.
- `Data/Audio/music.json`: per-cue runtime metadata (written by the pipeline, read by `UDFMusicDirector`).
- Samples live in `Data/Downloads/MusicSamples/<library>/` and renders in `Data/Downloads/MusicRenders/`. Both are gitignored, and **no sample file is ever committed** (the repo is public).

**Honesty note.** No one on this pipeline can hear audio. Every claim in this document about how something *sounds* is a compositional intention grounded in orchestration craft, not a listening judgement. §9 lists the technical checks that stand in for ears and what they cannot catch.

---

## 1. Sonic identity

### 1.1 The one-line idea
**A score of open fifths that waits for its third.** The islands' oldest sound is two herd-horns answering each other across the water a fifth apart. Gestr's music, the beacon's music and the law of grið are all built on that bare interval. The major third over D, the sound of a settled, *filled-in* chord, is withheld for the whole game. It arrives once, when the people close round him at the Law Rock (§3, §2.4). Every other choice serves that idea.

### 1.2 Principles
1. **The score is a neighbour, not a narrator.** The bible forbids narrating the dragon's thoughts (§2.4). The music does the same: it underscores weather, distance, people and danger, and lets his body language carry his feelings. Understatement, as in the dialogue. No swelling on cue to tell the player what to feel.
2. **Wind and sea are music too.** The score stops often (§5.6). In free roam, silence is the default state and music is a visitor.
3. **Pitch is information.** Diegetic horns are pitch-coded by faction (§2.3, §5.4): islanders' horns sound D and A, the Tithe's sound C, E♭ and F. A player who has never read a manual learns to hear who is calling.
4. **Modes move with the story.** The score has a modal "brightness ladder". Act I lives in Dorian, the hood darkens it to Aeolian and Phrygian, and Act III climbs back (§3).
5. **Folk instruments carry identity; the orchestra supports.** The listener should always be able to name the soloist: a fiddle with ringing sympathetic strings, a lyre, a harp, a low wooden flute, a far female herding call, a frame drum. Strings, low brass and choir give scale underneath and are rarely the melody until Act III.
6. **Space is narrative.** Each act has its own acoustic: Act I is outdoors (early reflections only), Act II is a small stone chamber (claustrophobic, close), and Act III is a great hall and a stone church (§3, §6.3).
7. **No blood, no war.** This is a no-kill game about capture and peace. Nothing in the score marches into battle. Action music is about pursuit, rope and breath, never combat.

### 1.3 Palette

**Identity instruments (the foreground)**

| Instrument | Role | Character |
|---|---|---|
| **Hardanger-style fiddle** (built: §6.2) | Gestr's voice in Acts I and III; free-roam melody | Non-vibrato, drones on open strings, a halo of sympathetic strings that rings after each note. Ornaments: *liten* (upper grace), quick mordent trills, slides from below |
| **Lyre** (six-string, plucked and strummed) | The islanders' everyday music; Varðvík; perch-and-listen source music | Block-and-strum: only 1–3 strings ring, the rest are damped. 5–7 fixed pitches per cue (it cannot retune mid-song) |
| **Clàrsach-style harp** | The Gaelic south-west; Mór; herring shimmer | Bright wire-like attack (harp plus plucked psaltery layer), long ring |
| **Low wooden flute** (low whistle colour) | Mór's beacon, distance, dusk | Breathy, non-vibrato, cuts and slides, never a heroic soaring lead |
| **Kulning** (female herding call) | Distance, the shielings, the west | Always far away (40 m+ in the virtual stage), wordless, wide leaps and falling glides. A call across a valley, not a vocal solo |
| **Frame drum** | Heartbeat, dance, the hunt's footfall | Played lightly with the hand; tipper rolls; pitch bent by hand pressure. Never massed, never pounding |
| **Bowed psaltery, wine glasses, hand chimes** | Ice, cold, the north, the hood's silence | Glassy sustains, no attack |
| **Horsehair plucks** (bass tagelharpa, plucked) | The Tithe's rope; tension | Dry, scraped, low |

**Supporting orchestra (the floor)**
- Low strings (cellos, basses) for the sea and for breath in Act II. Divided high strings mostly in harmonics or sul tasto.
- Horns in F, trombones and tuba for weight in hunts and for the King's levy. Muted horn for the Tithe.
- Flutes (including alto flute), clarinet and bass clarinet for air.
- Timpani and one large bass drum, used rarely.
- **Choir only in Act III** (built from solo singers: §6.2), sung as Hebridean-style *line-out* heterophony: a leader sings a line and the people answer it, each with their own ornaments, slightly apart in time. It is the sound of a people choosing together.

### 1.4 Harmonic language
- **Drones and open fifths.** Most cues sit over a drone (fiddle open strings, low strings, a held voice). Chords are built from fifths and fourths with added seconds and sixths. Triads with a third appear on other roots, but **never a major third over a D root until 11.07** (the checker enforces this: §9).
- **Home centre: D.** It suits the fiddle's open strings (A–D–A–E in the Hardanger-style tuning) and the herd-horns.
- **Modes:**

  | Mode (on D unless stated) | Notes over D | Where it lives |
  |---|---|---|
  | Lydian | D E F♯ G♯ A B C♯ | Only at the very end (the Peace "lift"). Earlier "lift" uses **C Lydian** at Glóðfell's updrafts (§4.5) |
  | Ionian | D E F♯ G A B C♯ | Only Grið in full (Peace ending) |
  | **Dorian** | D E F G A **B** C | **Gestr's mode.** Act I, home waters, Act III |
  | Mixolydian on G | G A B C D E F | **Mór's mode**: the same notes as D Dorian, centred on G. Same sky, a different fire |
  | Aeolian | D E F G A **B♭** C | Act II: the raised sixth is lost |
  | Phrygian | D **E♭** F G A B♭ C | The hood, the Mew. E♭ is the Tithe's horn note pressed onto Gestr's D |

- **Cadences:** modal. ♭VII–I (C–D, or F–G in Mór's mode), IV–I in Dorian (G major to D5), the Phrygian ♭II–I (E♭–D) for capture. No dominant-seventh V–I anywhere before the Peace ending.
- **Gaelic lament contours** (Mór, the south-west, endings): phrases fall at the end by a fourth or fifth, with a "cry" (a short fall-off from the last note) and an upper grace on the penultimate note. Phrase-ends on the fifth or second, not the tonic.
- **Hardanger ornaments** (Gestr, free roam): *liten* grace from the note above (30–60 ms), a three-note mordent in about 90 ms, slides into notes from −100 cents over 60–120 ms, double stops with the adjacent open string.
- **Rhythm:**
  - Free-roam music breathes in slow triple metres (3/4, 3/2, 6/8).
  - Springar-like **asymmetric triple time** (beat lengths about 0.38/0.34/0.28 of the bar) for Varðvík's source music and fiddle-led cues. The bar stays a whole number of samples; only the inner beats lean.
  - The Tithe works in **7/8 (2+2+3)**, a haul with a hitch in it.

### 1.5 What we avoid
This list is binding. A cue that breaks it is rewritten, not mixed down.
- **Any existing score.** Do not imitate or quote any film, game or TV score. In particular:
  - **How to Train Your Dragon** (John Powell): no Celtic-orchestral flying anthem, no bagpipe or tin-whistle heroic lead over full orchestra in a major key, no Scottish-snap jig drive under a soaring melody, no lush rising-sixth string "flight" tune. Our flight music is modal, sparse, non-vibrato and built on fifths, and it never reaches a major key while he flies until the very end.
  - **Skyrim**: no massed male choir chanting in an invented language over drums.
  - **God of War (2018)**: no lead female vocalist singing Old Norse lyrics over a low choir. Our female voice is a far, wordless herding call.
  - **Vikings, Assassin's Creed Valhalla, The Northman, Wardruna/Heilung-style ritual music**: no throat-chant and frame-drum ritual as the identity, no tagelharpa-drone-plus-chant bed as the main colour. We use some of the same instruments, but the identity rests on the fifth-and-third idea, Hardanger halo, line-out heterophony and silence.
- **Epic-trailer clichés:** braams, risers into hits, sub drops, "ticking" string 16ths with a drum hit on every downbeat, wall-of-brass at ff for minutes, "HEY!" shouts, taiko ensembles.
- **Generic "Viking" war drums.** The bible has no war; the hunters are fishermen with nets. Big drums appear in fewer than ten cues, and never as a battle groove.
- **Forge and anvil sounds** for the Tithe. The bible bans an industrial smelter or alloy motif at Ketill (§13). The Tithe's percussion is **wood and rope**: col legno strings, the frame's crank-ratchet, horsehair scrapes, rope creak.
- **Bells after Ch VIII**, except as the healing in the Peace ending. Gestr flinches at bells from Ch VIII (bible §3.6), and the score respects it (§5.7).
- **Music that implies sound controls the dragon.** No "taming tones" (bible §13): no motif ever makes him do anything.
- **Comic orchestration** (bassoon jokes, pizzicato "sneaking"). Gauti is funny in what he says, not in the music.

---

## 2. Leitmotifs

All motifs are given in ABC notation (`L:` is the unit length; uppercase C is middle C; a comma lowers an octave). Text in double quotes is a **harmony suggestion** (chord symbols; `5` means a bare fifth, `sus2` a fifth with an added second). Written pitch is concert pitch at the octave shown; the score DSL may place them in any octave that fits the instrument (§6.4 ranges).

Six principal motifs and two minor ones:

| Motif | Centre | Interval seed | Home instrument |
|---|---|---|---|
| **Gestr** | D Dorian | rising fifths D–A–E | Hardanger-style fiddle |
| **Mór / the beacon** | G (Mixolydian) | rising fourth, recitation on D | low flute; alto voice; harp |
| **The Tithe** | C, with E♭ | the horn calls | horn calls; muted horn; col legno |
| **Grið** | D, third withheld | the bare fifth D–A | grows from two horns to full choir |
| **Sea / Herring** | D Dorian | rocking fifth; flickering arpeggio | low strings; harp and psaltery |
| **Ylva** | C → D | the semitone E♭ → E | solo viola, non-vibrato |
| *Tóki's whistle* (minor) | G pentatonic | — | whistled in the world; low flute |
| *The Levy* (minor) | B♭ | the King's fifth | trumpets and trombones |

### 2.1 Gestr (the guest: wordless, airborne)
A melody built like a pair of wings opening: two stacked fifths (the fiddle's open strings), a hang on the ninth, then a long glide down by step. **It never cadences on its tonic.** The first phrase rests on A, the second on E, the ninth. He is a guest: he does not land, musically, until 11.07.

```abc
X:1
T:Gestr (core statement)
M:3/4
L:1/8
Q:1/4=72
K:Ddor
"D5"D2 A2 e2- | "Em7/D"e3 f ed | "C"c2 BA G2 | "Am(add9)"A6 |
"D5"A2 e2 a2- | "F"a2 ge dc | "G"B2 AG EF | "Dsus2"D2 E4 |]
```

- **Ornaments:** a *liten* from F onto the tied E in bar 2; a mordent on the C in bar 3; a slide from below into the high A in bar 5.
- **Harmony:** drone D–A throughout; G major in bar 7 is the Dorian signature (the raised sixth, B). The last chord is a fifth with an added second, deliberately open.
- **Transformations:**

| Form | Where | How |
|---|---|---|
| **Fragment ("wing")** | Act I free roam, stingers | Bar 1 only (D–A–E), often just the first fifth |
| **Airborne** | above the cloud deck (1,200 m) | Bars 5–6 alone, in harmonics, very slow (×2 augmentation), over a C Lydian or A Aeolian bed |
| **Measured** | Ch III (the measuring camp), the stick-wall | Every note made equal length (all quarters), played pizzicato. The Tithe is measuring him, and the music measures him too |
| **Hunted** | hunts | Bars 1–2 in diminution (eighths become sixteenths) over the Tithe's 7/8 ostinato; never completed |
| **Aeolian** | Act II | B becomes B♭ (bar 7 harmony becomes Gm) |
| **Phrygian / hooded** | Ch VII–VIII | E becomes E♭ throughout; bar 1 becomes D–A–E♭, which sounds clipped. Played low (cellos), slow |
| **Landed** | 11.07 and the Peace ending only | F becomes **F♯**, and bar 8 becomes `D6` over a full D major chord. The only time the motif ends on its tonic |
| **Coffer** | Coffer ending | Dorian, ends on E as always: he is seen but chooses solitude |

### 2.2 Mór / the beacon (fire, old law)
A recitation. It begins with the rising fourth and step of a psalm intonation, recites on one note (D: Gestr's tonic, so they share a centre of gravity), flares to the flat seventh (the fire catching) and closes with a Mixolydian cadence. Mór recites the Hávamál verse; this is the music of words older than the King's.

```abc
X:2
T:Mór / the beacon (recitation)
M:4/4
L:1/8
Q:1/4=60
K:Gmix
"G5"G,2 C2 D4- | D2 DD D2 ED | "F"C2 D2 F4 | "C/E"E2 DC D4 |
"Am7"C2 CC C2 B,A, | "D5"B,2 A,G, A,4 | "F"F,4 "G5"G,4 |]
```

- **Delivery:** free and speech-like. The DSL renders it with rubato: the recitation notes (bars 2 and 5) are placed by speech-rhythm weights, not the grid, inside the bar's whole-sample length.
- **The fire figure:** the jump to F in bar 3 is the fire catching. In beacon cues it is doubled by a harp roll and a soft bass-drum swell.
- **Harmony:** a G–D drone. F major in bar 3 is ♭VII; the end is the old ♭VII–I cadence (F to G).
- **Transformations:**

| Form | Where | How |
|---|---|---|
| **Distant beacon** | 1.07 (Austrvarða seen burning from the lair) | Bars 1–3 only, low flute, very far (depth 40 m), over a sustained D |
| **Hearth** | Mór's cairn, Varðfell, picture-stone tellings | Full, alto voice (wordless "o") or low flute, harp |
| **Beacon for the Tithe** | Act I relay cues, Fearful Austrvarða | Mór's line over the Tithe's C–E♭ pedal: the beacon now serves the hood. The flare in bar 3 goes to F over C (a fourth: hollow, not warm) |
| **Law** | Ch IX (cutting the boð), 11.02 (þinghelgi) | Augmented ×2, in low brass and violas, with the choir answering each line (line-out) |
| **Precentor** | Act III, the Thing | Mór's motif sung by one leader, then the choir answers with Grið (§2.7) |
| **Inheritance** | Peace epilogue (Ylva as beacon-warden) | Mór's motif and Ylva's phrase 2 in counterpoint |

### 2.3 The Tithe (methodical: rope and iron, horn-call language)
The Tithe's motif **is its horn language**. Each call in `SYS_Hunters.md` §3.7 keeps its rhythm exactly (so the calls stay readable as gameplay signals) and gains pitches from a cow-horn with carved stops: **C, E♭, F**, plus the Rise glide to G.

**The horn calls (diegetic, gameplay signals) [ask: pitch them in `DragonSfx` exactly so]:**

| Call | Rhythm (SYS_Hunters, unchanged) | Pitches | Meaning |
|---|---|---|---|
| Sighted | one long (2.5 s) | C4 | alert |
| Converge | two short | C4, E♭4 | to me |
| Down | three short | F4, E♭4, C4 | he is grounded or bound |
| Away | long–short–long | C4, E♭4, C4 | he escaped |
| Rise | rising glide | C4 → G4 (a fifth) | light the beacon |

**The motif** (the calls in sequence, as the score uses them):

```abc
X:3
T:The Tithe (call motif)
M:7/8
L:1/8
Q:1/4=144
K:C
"C5"C6 z | C2 _E2 z3 | "Cm"F2 _E2 C3 | "C5"C3 _E C3 |]
```

**The rope ostinato** (the Tithe's working rhythm: low strings col legno and pizzicato, horsehair plucks, the frame's crank-ratchet on the 3-group). It is additive, like notches cut in a tally: each bar adds one more accent.

```abc
X:4
T:The Tithe (rope ostinato, additive)
M:7/8
L:1/8
Q:1/4=144
K:C
"C5"!>!C,2 C,2 C,2 C, | !>!C,2 !>!C,2 C,2 C, | !>!C,2 !>!C,2 !>!C,2 C, | !>!C,2 !>!C,2 !>!_E,2 !>!F, |]
```

- **Harmony:** quartal and rigid. Stacks of fourths on C (C–F–B♭–E♭), bare fifths C–G, minor colour from E♭. Against Gestr's D drone, the Tithe's C, E♭ and F become ♭7, ♭2 and ♭3: the whole-tone rub of C against D is the sound of pursuit, and E♭ pressed on D is the sound of the hood.
- **Readability rule:** the orchestra may quote the calls' *pitches* and *rhythms*, but **never in a horn or lur timbre, never spatialised, and never at the same tempo as a real call**. The diegetic calls must stay unmistakable (accessibility). In score, the calls appear augmented, in low strings, or as harmony.
- **Transformations:**

| Form | Where | How |
|---|---|---|
| **Tally** | Ch II (the hall), Ch III, the stick-wall glimpse | The rope ostinato alone, pizzicato, pp, no melody |
| **Patience (Ragnfríðr)** | Ch IV mews, Ch VIII, Ch X | The call motif augmented ×4, contrabass harmonics or a muted horn, with long rests: watching, waiting it out |
| **Drive** | Ch VII, Herd stage | Full ostinato plus frame drum on the 3-group and the call motif in trombones (not horns) |
| **Hood** | Ch VII end, Ch VIII | The call motif's pitches as a slow cluster (C–E♭–F held), breath noise, no rhythm |
| **Levy** | Act III | §2.8 |
| **Released** | Ch X (Ragnfríðr hands Ylva the knife) | The Rise glide C→G is answered a whole step higher, D→A: the Tithe's beacon call lifted into Gestr's fifth, which is also Grið's seed. The first time the two worlds share an interval |
| **Burned** | 10.07 (the stick-wall burns) | The rope ostinato loses one accent per bar (the additive process run backwards) until only the drone is left |

### 2.4 Grið (sanctuary: grows across the acts, full only at the Peace ending)
A slow chorale in 3/2. Its seed is the open fifth of the two herd-horns in the Prologue. **Phrases 1–3 contain no third at all** (no F, no F♯), in melody or harmony. Phrase 4 opens on **F♯**, the major third, and exists only in the Peace ending.

```abc
X:5
T:Grið (complete, Peace ending only)
M:3/2
L:1/4
Q:1/2=60
K:D
% phrase 1 (the seed grown)
"D5"D2 A2 "G(no3)"G2 | "A5"A4 "Esus4"E2 |
% phrase 2
"G(no3)"G2 "A5"A2 "Em7(no3)"B2 | "Asus4"A6 |
% phrase 3 (C natural: the old flat seventh)
"Dsus2"d2 =c2 "G(no3)"B2 | "A5"A2 G2 "Esus4"E2 |
% phrase 4 (the third arrives: Peace only)
"D"F2 G2 A2 | "G"B2 A2 G2 | "Bm"F4 "A"E2 | "D"D6 |]
```

**Growth stages** (each is a complete, rendered cue variant; the director picks by story flags):

| Stage | When | What is heard |
|---|---|---|
| **0. Seed** | Prologue (the two herd-horns) | D4, then an answer on A4 from another island. Diegetic only |
| **I. Fragment** | Ch VI, Kolbeinn *saved* | Phrase 1 bar 1 only (D–A–G), two cellos in fifths, once |
| **II. Testimony** | Ch VIII, Ylva refuses the tally | Phrases 1–2, solo viola and harmonics, no harmony below except a D drone |
| **III. The boð** | Ch IX | Phrases 1–3; one phrase is unlocked per answering island (§5.3) and sung line-out by the choir from the fourth island on |
| **III+. The ice** | Ch X, fire-marks | Phrases 1–3 in full strings and choir under the aurora |
| **IV. Grið** | 11.07 Peace | All four phrases, full; bells return (§5.7) |
| **Coffer** | Coffer ending | Phrases 1–3, ending on the open `E` of bar 6 instead of resolving: enough people stood, but he chose solitude |
| **Broken** | King's Hall ending | Phrase 1 with **F natural** added (a minor third), stopping on bar 2. Silence |

### 2.5 Sea / Herring (motion)
Two linked figures. **Sea** is slow: a rocking fifth with a lower neighbour, the swell under everything, written as a four-bar arc of about 6.7 s to match the 6–12 s swell envelopes of the sea ambience. **Herring** is quick: a flickering arpeggio for harp, plucked psaltery and pizzicato, the silver turning of a shoal, in compound time with a hemiola (2+2+2 against 3+3) layer.

```abc
X:6
T:Sea (swell; cellos and basses, ocean drum)
M:6/8
L:1/8
Q:3/8=72
K:Ddor
"D5"A,3 D3 | "Em7/D"E6 | "C(add9)"D3 C3 | "Am"A,6 |]
```

```abc
X:7
T:Síld (herring; harp, plucked psaltery, violins pizz.)
M:6/8
L:1/16
Q:3/8=72
K:Ddor
|: "D5"DAd AdA eAd cAG | "Em7/D"DAd AdA ege dcA :|
% hemiola counter-layer (violas pizz.)
|: D2A2 d2A2 e2c2 | D2A2 d2A2 c2A2 :|
```

- **Transformations:**
  - **The boil** (fishing, Síldargrunn): Herring at full speed, harp and psaltery, with Sea underneath.
  - **The lure (counterfeit)** (Ch V): the same Herring figure, but quantised (no humanisation at all) and over the Tithe's C pedal instead of D. It sounds right and is slightly wrong; the player who listens can hear the trap.
  - **Hunger** (Ch V, drop-nets on every boil): Herring broken off after one group, Sea in Aeolian.
  - **North** (capelin run, Ch VI): Sea in Aeolian, psaltery replaces harp.
  - **Herring drive** (Ch II, Ch IX): Herring plus Gestr's motif plus a frame-drum pulse; in Ch IX the Tithe's ostinato joins underneath.
  - **Trials**: Herring at double density with Gestr's bar 5 on top.

### 2.6 Ylva (the quiet bridge between hunter and hunted)
A watch-song in 3/4, the kind of thing sung to keep awake through a hawk's long night. Phrase 1 is in the Tithe's world: C, E♭, F, closing with a Phrygian E♭→D. Phrase 2 follows the same contour, but **E♭ becomes E natural** and the close lands in Gestr's Dorian. The whole bridge is one semitone.

```abc
X:8
T:Ylva
M:3/4
L:1/8
Q:1/4=60
K:Ddor
"Cm"C2 _E2 F2 | "Gm/Bb"G4 F_E | "Eb/D"D2 C2 _E2 | "D5"D6 |
"Am"C2 E2 F2 | "F"A4 GF | "Em7/D"=E2 D2 E2 | "D5"D6 |]
```
*(Bar 5's E is natural by the key signature; it is the first E natural she has ever sung.)*

- **Timbre:** solo viola, non-vibrato, close and dry. Sometimes a single soft hand chime on E♭ (her falcon bells) before Ch VIII; never after (§5.7).
- **Transformations:**
  - **Rival** (Ch IV, she shouts and sends Fǫnn up): phrase 1 bars 1–2 only, quick, in violas over the Tithe ostinato.
  - **Keeper** (Ch VIII, hood-off windows): phrase 1 only, again and again. She cannot reach phrase 2 yet.
  - **Truth-teller** (8.05, the tally table): the first complete statement, both phrases, followed directly by Grið stage II. The semitone change is the scene.
  - **Prisoner** (Ch IX): phrase 1 in low clarinet under the levy's music, interrupted.
  - **Free** (Ch X, bond split): full, in strings.
  - **Beacon-warden** (Peace epilogue): phrase 2 against Mór's motif.

### 2.7 How the motifs combine

**Gestr over Grið** (the Peace combination, and in Act III without its fourth phrase). Gestr's 8 bars of 3/4 fit exactly over Grið's phrases 1–2 (4 bars of 3/2). Measured beat by beat (by script): the half-note beats are octaves, fifths, sixths and thirds, except two kinds of tension that the harmonic language treats as colour. Bars 3 and 4 open on a ninth over the choir (A over G, B over A), heard as an added second over the bare fifth. Bar 2's middle beat is a seventh (G over A) that moves by step to the octave.

```abc
X:9
T:Gestr over Grið (Act III; Peace with F→F#)
M:3/2
L:1/8
Q:1/2=60
K:Ddor
V:1 name="Fiddle"
D2 A2 e5 f ed | c2 BA G2 A6 | A2 e2 a4 ge dc | B2 AG EF D2 E4 |]
V:2 name="Choir" clef=bass
D,4 A,4 G,4 | A,8 E,4 | G,4 A,4 B,4 | A,12 |]
```

**Gestr against the Tithe** (hunts). Gestr's bars 1–2 in diminution (sixteenths, D Dorian) over the 7/8 rope ostinato on C. The whole-tone rub (D over C) and the E against E♭ when the call motif enters are the point: two worlds that do not fit.

```abc
X:10
T:Gestr hunted, over the rope (Hunt L2 over L1)
M:7/8
L:1/16
Q:1/4=144
K:Ddor
V:1 name="Violins"
D2A2 e4 e2fe d2 | D2A2 e4 dcBA G2 |]
V:2 name="Low strings" clef=bass
C,4 C,4 C,4 C,2 | C,4 C,4 _E,4 F,2 |]
```

| Combination | Where | Rule |
|---|---|---|
| Gestr + Mór | 2.04 (the naming), 2.06 (Austrvarða blazing) | Mór's recitation on D becomes a held pedal under Gestr's phrase 1; her bar 3 flare (F) answers his bar 2 (F). Strictly two voices: fiddle and low flute or alto voice |
| Gestr + Sea/Herring | free roam, fishing, trials | Herring as L1, Sea as L0, Gestr as L2. Gestr enters only after 8 bars of the figures |
| Gestr + Tithe | hunts | X:10 above. Gestr is never completed while the Tithe plays |
| Tithe + Mór | Act I relay cues | Mór's line over a C pedal: the beacons serving the hood |
| Ylva + Tithe | Ch IV, Ch VIII | Ylva phrase 1 *is* the Tithe's pitch set, made legato and slow |
| Ylva + Grið | 8.05 | Ylva complete, then Grið stage II, no gap |
| Mór + Grið | Act III | Precentor and people: Mór's line sung by one voice, the choir answers with Grið phrases, heterophonically |
| Tithe → Grið | Ch X | The Rise call (C→G) answered by D→A |
| Everything | 11.07 Peace; credits | Grið in choir and low strings, Gestr landed (F♯) in fiddle and violins, Mór's motif in low flute, Ylva phrase 2 in violas, Herring in harp |

### 2.8 Minor motifs
**Tóki's whistle.** A tune he actually whistles in the world (diegetic: a recorded whistler or the low flute as stand-in), G major pentatonic, quick and a little too eager, in springar-like triple time.

```abc
X:11
T:Tóki's whistle
M:3/4
L:1/8
Q:1/4=108
K:G
G2 B2 d2 | e2 dB A2 | B2 d2 BA | G4 E2 |
G2 B2 d2 | g2 ed e2 | d2 BA GE | G6 |]
```

- **Betrayal** (7.03, the laced fish): half tempo, breathier, and the last bar falls to `E6`, the relative minor. Diegetic: Tóki whistles it from the boat and doesn't look up.
- **Redeemed** (Ch IX, towed home): Skarfasker's fiddles take it up, in its original form, on the answering scene.

**The Levy.** The King's power arrives as something foreign: dry, regal, continental brass on **B♭**, a key the islands never use. It is the Tithe's call motif made institutional, harmonised in parallel triads.

```abc
X:12
T:The Levy (trumpets and trombones; rope-tension snare)
M:4/4
L:1/8
Q:1/4=96
K:Bb
"Bb"B,6 z2 | "Bb"B,2 "Gm"D2 z4 | "Eb"_E2 "Bb/D"D2 "Bb"B,4 | "F"C3 D "Bb"B,4 |]
```

The levy's signal horns (diegetic) **[ask]** sound B♭ and F: the King's fifth, a major third below the islands' D.

---

## 3. The arc

| | Act I: The Guest | Act II: The Hood | Act III: Grið |
|---|---|---|---|
| **Calendar / light** | June, white nights | August, 2–3 h of dark | September, long nights, aurora |
| **Texture** | Sparse folk and air: one or two soloists over a drone | Claustrophobic and hooded: sound-led, low strings, breath, near-silence | Choral and full: the people sing; orchestra and folk instruments together |
| **Gestr's mode** | Dorian | Aeolian → Phrygian | Dorian → (Landed) Ionian/Lydian |
| **Register** | High and open: fiddle, harp, flute, harmonics | Low and close: cellos, basses, bass clarinet, voice breath | Whole range |
| **Acoustic** | Outdoors: early reflections only (snowfield IR), small hall send | A small stone chamber (chamber-tomb IR): close, dry, unpleasantly near | Great hall plus stone cathedral for choir |
| **Grið** | Seed only (the two horns) | Fragment, then testimony | Grows phrase by phrase; full only at Peace |
| **Choir** | none | none (single breathy voices only) | line-out choir |
| **Percussion** | frame drum, lightly; rarely anything else | rope, wood, breath; one bass drum for the capture | timpani, bass drum and frame drums in the Thing; bells only at Peace |
| **Silence** | music is a visitor | silence is a threat: the hood | silence before the landing |

**Act I: The Guest.** The score is a few instruments in a big sky. Free roam is mostly silent; cues come with discovery, dawn and dusk, and altitude. Gestr's motif is heard in fragments; Mór's beacon appears first from far away. The Tithe is introduced only as a pizzicato tally (Ch II–III) and the horn language (Ch IV–V). By the end of Ch V the hunt has its full musical machinery.

**Act II: The Hood.** The music closes in. High instruments drop out; the low strings play near the bridge and near the fingerboard, with audible bow and breath. The acoustic shrinks. Cues are shorter and more often absent. Ch VIII inside the hood has **no score at all**: the player navigates by sound, and music would lie about where things are. The only lyric moments are Ylva's watch-song and, at the tally table, the first two phrases of Grið.

**Act III: Grið.** The sound opens out into a hall. The boð cue builds Grið phrase by phrase as islands answer, and the choir enters with the fourth island. Ch X under the aurora is the first full-orchestra lyric statement. Ch XI is the biggest cue in the game, then stops dead for Mór's call, "Gestr. Come in. Where will you sit?". What follows depends on the ending: the third arrives, or it doesn't.

---

## 4. Cue list

**Conventions**
- IDs are stable (`mus_*`), like the project's other ids.
- *Tempo* gives bpm and metre, chosen so that one bar is a whole number of samples at 48 kHz (§5.2).
- *Length* is the loop body (bars and seconds) plus the intro or tail where relevant. Linear cues give total length.
- *Behaviour:* `loop` (bar-aligned loop with stems), `linear` (plays once, synced to a scene), `adaptive` (a parameter drives layers or sections), `stinger` (overlay, ≤ 6 s with tail), `diegetic` (sourced in the world, spatialised).
- Stem names: `L0` drone/bed, `L1` motion/ostinato, `L2` melody, `L3` colour or weight, `L4` extra (rope/bind).
- Instrumentation abbreviations: HF Hardanger-style fiddle, Ly lyre, Hp harp (clàrsach colour), LF low wooden flute, Ku kulning, FD frame drum, Ps bowed/plucked psaltery, WG wine glasses, Ch hand chimes, HP horsehair plucks, Str strings (Vn Va Vc Cb), Hn horns, Tbn trombones, Tba tuba, Tpt trumpets, Fl/AFl flute/alto flute, Cl/BCl clarinet/bass clarinet, Tmp timpani, BD bass drum, Vox voice(s), Choir.

### 4.1 Front end

| ID | Cue | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_title` | **Gefendr heilir** (main menu) | 72, 3/4 | D Dorian | HF solo over Vc/Cb drone; Hp; far herd-horns D and A every 32 bars | 48 bars (2:40) + 4-bar intro | loop. **Three variants by the save's latest act** (I: solo fiddle; II: Phrygian, low strings and breath; III: fiddle over line-out choir humming Grið phrase 1). New Saga uses I |
| `mus_saga_select` | Saga / save list | — | — | L0 of `mus_title` only | — | loop (shares stems) |
| `mus_chapter_card` | Chapter card (×12) | per chapter | per chapter | 1–2 soloists | 4–6 s | stinger. Each card plays the motif fragment of its chapter's new relationship (Ch II Mór, Ch III Tithe tally, Ch IV Ylva phrase 1 bar 1, …) |

### 4.2 Prologue: The Coffer (late March)

| ID | Moment | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_p_torpor` | Waking under the overhang, no HUD | 60, 4/4 | D (drone only) | Cb harmonics, WG, breath; Ps very soft | 16 bars (64 s), held | loop, pp, fades out when he reaches the seep. Mostly silence |
| `mus_p_stone` | The fallen picture stone | free (60, 4/4) | D Dorian | Hp harmonics: Gestr's first fifth (D–A) once, then A–E | 12 s | stinger on inspect. The first time any motif is heard, and only its seed |
| — | **The two horns** | — | D, then A | **diegetic** herd-horn on Lyngey (D4), answered from another island (A4) | — | no score. Grið stage 0 |
| `mus_p_drop` | The 260 m fall | — | — | **no music**: wind and the cliff | — | silence rule |
| `mus_p_wings` | **Wings open** 30 m above the water; HUD fades in | 72, 3/4 | D Dorian | full Act I palette: HF, Hp, Fl, Str sul tasto, Vc/Cb drone | 0:58 linear, then hands off to `mus_x_west_dawn` | linear, hard-synced: bar 1 beat 1 lands on the wing-snap event (pre-roll: the cue is armed and its first sample fires on the event, no pickup). The first full statement of Gestr's motif |
| `mus_p_card` | "The herring are coming" (title card to June) | 72, 6/8 | D Dorian | Hp + Ps: the Herring figure, 2 bars | 5 s | stinger |

### 4.3 Act I: The Guest (June)

**Ch I: Herring Year**

| ID | Moment | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_1_iceslot` | The ice slot (Hvítserkr, fog burning off) | 72, 3/4 | A Aeolian | Ps, WG, AFl, Vn harmonics; HF fragments | 24 bars (60 s) | adaptive. **Speed**: L1 (soft harp pulse) only above 40 m/s. **Calving**: music ducks −9 dB for 4 s under each calving thunderclap |
| `mus_1_birds` | Follow the birds (last 10–12 km) | 72, 6/8 | D Dorian | Hp + Ps Herring figure; Vc Sea; LF | 32 bars (53 s) loop + tail | adaptive: starts when the bird stream picks him up; the open crossing before it is silent |
| `mus_1_boil` | The herring boil at Síldargrunn; first fishing dive | 72, 6/8 | D Dorian | Herring full (Hp, Ps, Vn pizz), Sea (Vc, Cb, ocean drum), HF Gestr bar 5 | 32 bars + 8-bar coda | loop; `mus_st_dive` on each successful dive |
| `mus_1_toki` | Tóki stands up in his boat and stares | — | G | **diegetic**: Tóki whistles bars 1–4 of his tune, then stops mid-phrase | 6 s | diegetic, spatialised at the boat |
| `mus_1_drying` | Drying at Kerlingin's foot | 60, 3/2 | D Dorian | Hp, Ly (3 strings), LF; no strings | 16 bars (48 s) | loop, pp; ends when he lifts off (leaves the wing-drag marks in silence) |
| `mus_1_lair_choice` | "Somewhere high, near fish, out of the westerly" | 60, 4/4 | D Dorian | Ly, Hp, Va harmonics | 16 bars (64 s) | adaptive: the warmth hints ("lower… closer…") add one Ly string per hint step |
| `mus_1_claim_<lair>` | Claiming Mávastakkr / Snælda / Steðji | 72, 3/4 | Mávastakkr D Dorian (comic gull-mobbing: no comic music; the Bishop's gulls are the comedy); Snælda A Aeolian (wind); Steðji D Phrygian hint (he sees the Kettle approaches) | Ly, HF | 8 s | stinger, one per lair; becomes that lair's arrival stinger (§4.8) |
| `mus_1_firstsleep` | First sleep (teaches rest and save) | 60, 3/4 | D Dorian | Ly, Hp, Vc drone | 12 bars (36 s) | linear; then `mus_lair_sleep` thereafter |
| `mus_1_austrvarda` | **The hook**: Austrvarða burning on the horizon | 60, 4/4 | G Mixolydian over D | LF very far (Mór's motif bars 1–3), sustained D in Cb harmonics | 0:30 | linear. Silence for 4 s first, then the flute |
| `mus_1_ink` | The chart hand-over: Mór's ink spreads | 60, 4/4 | G Mix | Hp roll + LF (Mór bar 3, the flare) | 5 s | stinger |

**Ch II: The Lit Cairn**

| ID | Moment | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_2_harbour` | The harbour run past Austrvarða into the cove | 96, 4/4 | D Dorian | FD (hand), Vc/Cb pizz, HF; dogs and doors are SFX | 16 bars (40 s) | adaptive: **village Fear** adds L3 (Va tremolo sul pont); the alarm bell (SFX) cuts music to L0 |
| `mus_2_drive` | Herding herring into the cove | 72, 6/8 | D Dorian | Herring + Sea + FD pulse + HF Gestr | 32 bars | adaptive: L2 (Gestr) enters when the shoal starts moving; `mus_st_fullboats` next morning |
| — | Raiding the racks / fishing the Shoal | — | — | no dedicated cue (free roam) | — | — |
| — | **Perch-and-listen** (roofs) | — | — | **no music** (VO clarity; §5.6). Lyre source music from a house may be audible (`mus_src_*`) | — | silence rule |
| `mus_2_approach` | **Meeting Mór**: approach gently to the cairn's heat | 60, 3/4 | D Dorian → G Mix | L0 Vc drone D; L1 Hp; L2 HF Gestr bar 1; L3 LF (Mór) | 24 bars (72 s) loop | adaptive by **distance to Mór**: 120 m L0; 80 m +L1; 40 m +L2; at the heat (sprawled) +L3. A spook (spark, flat-out, sudden move) drops to L0 and holds 8 bars. Reused for every approach-gently encounter (§4.8) with per-target L3 |
| `mus_2_naming` | The guest-verse, Old Norse then Gaelic; "Gestr. That's what you are…" | free, ≈60 | G Mix / D Dorian | LF (Mór) + HF (Gestr): the first combination; Hp | 0:50 | linear, scene-synced. Music rests under each spoken line (recitation pedal only) and answers in the gaps |
| `mus_2_hall` | The hall: Sǫlvi and the elders; the hood-man pressing clay | 144, 7/8 | C (tally) | Vc/Cb pizz rope ostinato (Tally form), pp; HP | 16 bars (23 s) loop | loop under the overheard scene at −12 dB; the first Tithe colour |
| `mus_2_blazing` | **Set piece**: Austrvarða blazing, his silhouette crossing it, the village at the windows | 72, 3/4 | D Dorian / G Mix | HF, LF, Hp, Str (small), Hn (soft), BD swell on Mór's flare | 1:10 | linear (or adaptive loop if the shot is player-driven: 16-bar loop + 8-bar ending on exit) |
| `mus_2_nightboat` | The hook: the boat rowing for Lundr with the tally and casts | 144, 7/8 | C | Tally form, Cb only; the oar rhythm (SFX) on the 3-group | 0:30 | linear |
| `mus_2_deedpost` | First deed-post carving | 60, 4/4 | G Mix | Hp + LF | 5 s | stinger (`mus_st_deed`) |

**Ch III: Straight Lines**

| ID | Moment | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_3_lines` | Wrong from the air: straight lines through the wood | 72, 3/4 | D Dorian | Gestr *Measured* (pizz, equal notes) against HF playing it freely | 16 bars (40 s) | loop |
| `mus_3_camp` | The measuring camp: casts, cord, pole frame; gear-read | 144, 7/8 | C | Tally ostinato, HP, Cb harmonics | 24 bars (35 s) | loop, pp; `mus_st_gear` on each gear-read |
| `mus_3_hounds` | Hounds in the white night (chase on foot) | 120, 4/4 | D Aeolian | FD (tipper rolls), HP, Vc/Cb spiccato, BCl | 16 bars (32 s) + layers | adaptive: L1 rhythm rises with **scent-trail freshness**; breaking the trail (burn, rock, lake) drops to L0 for 4 bars |
| `mus_3_thoka` | **Set piece**: Þoka sees him; Gauti calls her back | — | — | music stops dead when Þoka looks; one Va harmonic resumes when Gauti whistles | 8 s | stinger + silence |
| `mus_3_cast` | Taking (or leaving) the clay cast | — | D | Ly one string | 3 s | stinger (`mus_st_hoard`) |
| `mus_3_end` | The drag-road scar; Reach tier 1 | 144, 7/8 | C | Tithe call motif in Cb, pp | 6 s | stinger |

**Ch IV: The Kettle**

| ID | Moment | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_4_fog` | Recon in the fogged pit; snuffing lights | 72, 4/4 | C Aeolian | L0 Cb + Vc sul tasto C pedal; L1 HP; L2 muted Hn (Patience); L3 Ps | 32 bars (1:47) | adaptive. **Snuffed lights**: each snuffed brazier removes 1 dB of L1 and adds a damped harp note (`mus_st_snuff`, pitched to the cue). **Hood-man "?"** adds L3; **"!"** routes to Tension |
| `mus_4_marks` | Three marks: the Mew / the falcon mews / Bersi | 72, 4/4 | C | the Mew: Tithe call motif, low Tbn pp; the mews: Ylva phrase 1 bar 1 in Va (no bells yet audible as score: the real falcon bells are SFX); Bersi: Cb + Ps low, slow pacing figure | 8 s each | stingers on mark |
| `mus_4_wall` | The stick-wall glimpse | 144, 7/8 | C | Tally ostinato, full additive process, pizz + HP | 12 s | stinger |
| `mus_4_spotter` | Ylva shouts; Fǫnn goes up; lose the falcon | 144, 7/8 | C → D | Hunt stems (§4.6) at Shadow; Ylva *Rival* in Va | loop | adaptive: **above 1,200 m** everything drops but one Vn harmonic on A (`mus_x_above` L0); in the tar-smoke over the rope-walks, L0 only |
| `mus_4_spiral` | **Set piece**: sliding along the spiral road, braziers dying | 72, 4/4 | C Aeolian | as `mus_4_fog` with HF Gestr *Hunted* fragment | — | adaptive (part of `mus_4_fog`, section C) |
| `mus_4_escape` | Out through a gully or up through the fog | 150, 4/4 | D Dorian | Escape stems | 8 bars + 4-bar tail | `mus_escape` variant |

**Ch V: The Lure**

| ID | Moment | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_5_hunger` | Drop-nets glinting on every boil-site | 72, 6/8 | D Aeolian | Herring *Hunger*, Sea Aeolian | 16 bars | loop |
| `mus_5_bait` | The clean boil in a Hagey bay (inside a net-ring) | 72, 6/8 | C (counterfeit) | Herring *counterfeit*: quantised, over C pedal | 16 bars | loop; switches to Hunt the instant the first frame fires |
| `mus_5_nets` | Fleyg-nets blooming from three dunes; Bind goes live | 144, 7/8 | C/D | Hunt stems at Pin/Close | loop | adaptive (§4.6) |
| `mus_5_relay` | The beacon relay Hestr → Steðji → Varpa → Ketill | 144, 7/8 | C | Hunt L0–L1 + **relay layer**: Mór *Beacon for the Tithe*, one more instrument per beacon lit (LF, + Va, + Hn, + Tbn) | loop | adaptive: **beacons lit in the chain** add relay instruments; each doused beacon removes one and plays `mus_st_douse` |
| `mus_5_skerries` | Lose the boats in the skerry fields | 150, 4/4 | D Dorian | Escape stems + Sea | loop | `mus_escape` |
| `mus_5_dusk` | **Set piece**: the line of beacons lit across the sea at dusk | 60, 4/4 | C → G Mix | Mór's motif in Va + LF over the C pedal, pp | 0:40 | linear (on the chapter-end shot) |
| `mus_5_reach2` | Reach tier 2: free-roam hunting begins | — | C | Tithe call motif, Cb | 5 s | stinger |

### 4.4 Act II: The Hood (August)

**Ch VI: Fuglabjarg**

| ID | Moment | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_6_myrey` | Mýrey: the turf-cutters fire the heather round him | 120, 4/4 | D Aeolian | FD struck hard (the people's drum turned on him), Ps tremolo, Vc/Cb, breath | 0:50 + loop | linear into adaptive; no Tithe material (the threat is frightened neighbours) |
| `mus_6_fire` | Heather-fire event (story and systemic) | 96, 4/4 | D Aeolian | Vc/Cb ostinato, Ps, WG | 16 bars (40 s) | adaptive by **fire extent**; `mus_st_fireout` when out |
| `mus_6_capelin` | North with the capelin run | 72, 6/8 | B Phrygian | Sea *North*, Ps, AFl | 32 bars | loop |
| `mus_6_fowlers` | The fowlers on ropes down the cliff | 144, 7/8 | C | Hunt stems (rope ostinato prominent), Tóki's whistle (one bar, in Va) when he won't swing his net | loop | adaptive |
| `mus_6_storm` | **Set piece**: surf-height chase in lightning; 100,000 seabirds | 144, 7/8 | C/D Aeolian | Hunt full + **storm layer** (Str tremolo, Hp gliss, Tmp rolls); seabird bursts = Vn/Va bowed tremolo swells (`mus_st_birds`) | loop | adaptive. The one storm in which music plays (§5.6 exception) |
| `mus_6_rope` | Kolbeinn's rope parts; he goes into the surf | — | — | music cuts to a held cluster (C–D–E♭ in Vc div., ppp) | 0.2 s cut | stinger |
| `mus_6_choice` | The timed rescue: hover / pluck / leave | none (no pulse) | cluster | Vc/Cb held, breath, surf | holds until outcome (max 60 s) | adaptive: no metre, a held texture that thickens as the surf timer runs |
| `mus_6_saved` | Saved: he lies on the ledge coughing | 60, 3/2 | D | **Grið stage I**: two Vc in fifths, D–A–G, once | 9 s | linear |
| `mus_6_left` | Left: his crew hauls him out | 144, 7/8 | C | Tithe call motif, Cb | 6 s | linear |
| `mus_6_sinker` | The net-sinker on the ledge | — | — | Ly one string (`mus_st_hoard`) | 3 s | stinger |

**Ch VII: The Hood**

| ID | Moment | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_7_drive` | The map-wide drive: beacons from three directions, hounds, falcons, boats | 144, 7/8 | C, Gestr Aeolian | Hunt at Herd: Tithe *Drive* (Tbn), FD on the 3-group, rope ostinato; Gestr *Hunted* in Aeolian | loop | adaptive (§4.6), relay layer active |
| `mus_7_glodfell` | Glóðfell smoke trap: henbane in the updrafts | 72, 4/4 | C Lydian → C Phrygian | **two parallel stem sets** with identical harmony: *clear* (Fl, Vn harmonics, Hp: C Lydian, the old lift) and *smoke* (same notes slurred, slow attacks, 20–35 cents flat, low-passed, wetter; F♯ → F, then E → E♭, D → D♭) | 32 bars (1:47) | adaptive: crossfade clear ↔ smoke by **Weariness** and by **air quality** at his position (clean upwind vent, rain band or summit ice = clear) |
| `mus_7_home` | Home: Tóki's færing below the lair; the basket | — | G | **diegetic**: Tóki's whistle *Betrayal* form from the boat; no score | 12 s | diegetic |
| `mus_7_sleep` | The laced fish; the unbreakable sleep | 60, 3/4 | D Phrygian | Gestr *hooded*, Vc low, slowing (written ritardando inside whole-sample bars), dissolving into a D drone, then nothing | 0:45 | linear |
| `mus_7_net` | **Set piece**: the pegged net at first light | 66⅔, 4/4 (beat = 0.9 s) | D Phrygian | L0 low cluster (C–E♭–F held), breath, Cb col legno on the haul beat; diegetic horn "Down" (three short) at the end | 0:40–1:30 | adaptive: the struggle; each failed drag adds weight; ends on black |
| — | Taken: black screen, the sound of oars | — | — | **no music** | — | silence rule |

**Ch VIII: Three Nights**

| ID | Moment | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| — | **Hooded** play | — | — | **no score.** The player navigates by bells, voices, surf, ropes and Ylva's breathing | — | silence rule (§5.6) |
| `mus_8_window` | Hood-off windows: the pit under the stars | 60, 3/4 | D Phrygian | L0 Vn/Va harmonics on A and D (ppp); L1 Ylva *Keeper* (Va solo) when she is at the bars; L2 Tithe *Patience* (contrabass harmonics) when Ragnfríðr is in view | 24 bars (72 s) | adaptive by who is near; fades 2 bars before the hood goes back on |
| `mus_8_fist_take` / `_refuse` | The glove at the bars: take / refuse | — | — | take: Va E♭ held then released; refuse: silence and one Cb pizz | 3 s | stingers |
| `mus_8_night2` | Night 2 montage: the bell, the glove, the watch changing | 60, 3/4 | D Phrygian | Va (Ylva), Cb harmonics, breath | 3:00 | linear |
| `mus_8_tally` | **The tally table**: Ylva refuses | 60, 3/4 → 3/2 | Phrygian → Dorian | Ylva *Truth-teller* (Va solo, complete) then **Grið stage II** (Va + harmonics) | 0:55 | linear, scene-synced: the E♭→E change lands on "I won't swear a lie to the King" |
| `mus_8_breakout` | **Set piece**: the breakout through the pit floor to Sundit | 150, 4/4 | D Aeolian | Escape full: Vc/Cb ostinato, FD, Hn, Gestr *Hunted* fighting upward; Tithe calls (diegetic) all around | loop + sections | adaptive: section A yard, B gully, C pit floor under frame fire, D Sundit |
| `mus_8_hobble` | Biting the hobble through in the surf | — | D Dorian | Gestr bar 1 (D–A–E) in Hn + Str, ff, once | 4 s | stinger, then `mus_escape` until 3 km clear |
| `mus_8_clear` | 3 km clear; the new lair; the falcon bell in the Hoard | 72, 3/4 | D Dorian | HF alone, Gestr phrase 1 | 0:25 | linear. **No bell sound** in the music (§5.7) |

### 4.5 Act III: Grið (September)

**Ch IX: The Boð**

| ID | Moment | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_9_levy` | The levy: three warships; Þrándr overrules Ragnfríðr; blockade | 96, 4/4 | B♭ | The Levy (Tpt, Tbn, rope-tension snare), dry; Ylva *Prisoner* in BCl | 0:50 | linear; levy's diegetic horns on B♭–F thereafter |
| `mus_9_bod` | Mór's answer: "There's older law…"; cutting the boð | 60, 4/4 | G Mix | Mór *Law*: Va + low brass, choir answers (first choir entry, 4 voices only) | 1:00 | linear |
| `mus_9_carry` | **Carrying the boð** island to island | 60, 3/2 | D (third withheld) | L0 drone + Sea; per answered island one **Grið phrase layer** and one **island colour layer** (below) | per island: 8-bar loop (24 s) | adaptive: islands answered N → Grið phrases min(N,3), choir from N ≥ 4 |
| `mus_9_answer_<isle>` | Each island's answer: doors, faces, boats down the shingle | 60, 3/2 | D | island colour: Hjallnes (Hn pair), Hagey (Ly + LF), Inis Ghiuthais and Inis Chaorainn (Hp + Gaelic lament contour in LF), Sætrey (**Ku**, the shieling call), Kaupangr (FD + HF dance figure), Skarfasker (fiddles: Tóki's tune *Redeemed* if he was towed home), Grasey (Va), Lyngey (herd-horns D–A, diegetic) | 8–12 s | stinger, then adds its colour layer to `mus_9_carry` |
| `mus_9_hrimey` | Hrímey with Mór in the creel, through a blizzard | 72, 3/4 | B Aeolian | Ps, WG, Vn harmonics, Vox (alto, wordless "o", Mór's motif) | 32 bars (80 s) | adaptive by **passenger comfort**: high = steady; low = L2 (her voice) drops out and harmony slips a semitone (rendered alternate stem); zero = music stops |
| `mus_9_summons` | Mór speaks the summons herself at Hrímey's cairn | free | G Mix | Mór's motif, LF + choir (8 voices) | 0:40 | linear |
| `mus_9_falsesignal` | Optional false signal at a levy-held beacon | 60, 4/4 | G Mix | Mór *Hearth* reclaimed over the C pedal resolving to G | 8 s | stinger |
| `mus_9_blockade` | The herring drive at night past the warships' lanterns | 144, 7/8 → 72, 6/8 | D Dorian over C | Herring + Gestr + FD (Ch II material) over Hunt L0–L1 (Tithe) + Levy colour; harder if Tóki was let pass | loop | adaptive (Hunt intensity + drive progress) |
| `mus_9_toki` | Tóki's sail: tow home or let pass | 108, 3/4 | G | towed: Tóki's tune *Redeemed* (HF); let pass: Tithe call motif | 10 s | stingers |
| `mus_9_sails` | **Set piece**: first light, answering sails on every horizon | 60, 3/2 | D | Grið stage III: choir line-out, Str, Hp, Sea; one more voice part per island fleet visible | 1:30 | linear; the voice count is chosen from N answered (pre-rendered variants N = 5…9) |

**Ch X: Drift Ice**

| ID | Moment | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_10_northabout` | North past Rostungsey and Jaðarey | 72, 6/8 | B Phrygian | Sea *North*, Ps, AFl, Cb | 32 bars | loop |
| `mus_10_beset` | *Byrðr* beset; floes grinding | 60, 4/4 | B Phrygian | WG, Ps, Cb harmonics, low drone (Vox male, very low) | 16 bars | loop |
| `mus_10_marks` | **Fire-marks**: breaking the lane and lighting fires on the floes | 60, 4/4 | D Dorian | a **chain cue**: each fire lit advances one bar-pair of a 16-step harmonic sequence (Mór's motif, then Gestr's phrase 1, then Grið phrase 1) | 16 steps × 2 bars (8 s each) | adaptive (horizontal): waits on the current step's 2-bar loop until the next mark is lit, then moves on at the bar line |
| `mus_10_bear` | The white-bear mother on the floe edge | 60, 3/4 | B Aeolian | `mus_2_approach` system with L3 = Cb + Ps | loop | adaptive |
| `mus_10_knife` | Ragnfríðr: "Cut the tribute loose." Bersi and the calves go onto the ice; "You're square with me." | 60, 3/4 | C → D | Tithe *Released* (Rise C→G answered D→A), Ylva *Free*, Str | 1:10 | linear |
| `mus_10_aurora` | **Set piece**: a line of fires across black ice; a knarr steering through; the first aurora | 60, 3/2 | D Dorian | Grið stage III+ (choir, Str), Gestr over it (X:9 without phrase 4), Hp, Herring in Ps | 1:40 or loop | linear / 16-bar loop if player-driven |
| `mus_10_wall` | Ragnfríðr burns the stick-wall sticks on his last fire; the Thing's place named | 144, 7/8 → 60, 4/4 | C → G Mix | Tithe *Burned*, then Mór *Law* (2 bars) | 0:45 | linear |

**Ch XI: The Thing at the Kettle**

| ID | Moment | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_11_sails` | Dawn from 1,000 m: sails from every compass point | 60, 3/2 | D | Grið stage III, full; Sea; FD | 1:20 | linear; voice count by islands present |
| `mus_11_thinghelgi` | Þinghelgi declared | 60, 4/4 | G Mix | Mór *Law*: precentor (alto) and choir line-out | 0:40 | linear |
| `mus_11_witness_<who>` | Witnesses stand: herring boats, towed crew, Gormlaith, Kolbeinn, Tóki, Gauti, Ragnfríðr, Ylva | 60, 3/2 | D | per witness 4–8 bars: Kolbeinn (Tithe call motif softened in Vc), Tóki (his tune), Gormlaith (Hp Gaelic air), Gauti (FD + HP, "let it be a hunt"), Ragnfríðr (Patience), Ylva (phrase 2) | 10–20 s each | linear, chained by who is present |
| `mus_11_deedpost` | Mór reads her deed-post | — | G Mix | Hp under VO, one note per carving read | — | adaptive |
| `mus_11_ambush` | **Nets on the crowd**: shield and scatter, Lost: 0 | 144, 7/8 | C vs D | Hunt full (Levy brass + Tithe rope) **against** Grið fragments in Hn and choir (protecting); L4 rope | loop + sections | adaptive by tasks remaining (nets, smoke, engines, crane); **near-miss pause**: music freezes on a held chord (pre-rendered sustain) during the retry, resumes at the next bar |
| `mus_11_warrant` | The warrant: Law Rock / loch / at his feet | 60, 4/4 | G Mix / D / C | Law Rock: Mór *Law* ff; loch: Herring figure, light and mocking-free (Hp, Ps); at his feet: Ylva phrase 2 + Tithe *Patience* | 8 s each | stingers |
| `mus_11_law` | Ragnfríðr answers Þrándr; Mór climbs the Law Rock | 60, 4/4 | G Mix | Mór *Law* in low strings only, under VO | 0:45 | linear |
| `mus_11_call` | "Gestr. Come in. Where will you sit?" | — | — | **silence**. Wind, the loch, the crowd breathing. No music until the player acts | — | silence rule |
| `mus_11_land` | **He lands among the people** | 60, 3/2 | D (Peace) or D Dorian (Coffer) or broken (King's Hall) | routes to the ending cue | — | linear |
| `mus_11_refuse` | He refuses (lifts away) | 72, 3/4 | D Dorian | HF Gestr phrase 2, ends on E | 0:30 | linear → Coffer or Hunted |

### 4.6 Hunt states, Taken and escape (systemic, all acts)
One **hunt stem set** per act (Act I/II/III differ in palette and mode), shared by every free-roam encounter. 144 bpm, 7/8 (2+2+3), centre C against D. Five stems:

| Stem | Content |
|---|---|
| `L0` bed | Vc/Cb C pedal sul tasto, breath; Act III adds a low choir hum |
| `L1` pulse | the rope ostinato (pizz/col legno), HP, frame-drum on the 3-group |
| `L2` melody | Gestr *Hunted* (violins / HF) and Tithe call motif fragments (Tbn, Va) |
| `L3` weight | Hn, Tbn, Tba, Tmp; Act III adds Levy brass |
| `L4` rope | tightening col legno and ratchet figure (16ths), only at Close/Bind |

| Encounter stage (SYS_Hunters §5.2) | Music state | Stems | Notes |
|---|---|---|---|
| (none; a site Suspicious within 1 km) | **Tension** | L0 (−6 dB) | Tension has its own 4/4 at 72 bpm (160,000-sample bar) on the same C-against-D material, so it can hand over to Hunt at any bar |
| **Shadow** (high or fast; nobody throws) | Hunt-1 | L0 + L1 | "Sighted" heard (diegetic) |
| **Herd** (the boat crescent) | Hunt-2 | L0 + L1 + L3 (Tbn only) | the Drive form |
| **Pin** (low and slow within range) | Hunt-3 | L0 + L1 + L2 | Gestr enters, never completed |
| **Close** (grounded, or Bind ≥ 40 airborne) | Hunt-4 | L0–L3 + L4 (−6 dB) | |
| **Bind** (tether, or Bind ≥ 70; horn "Down") | Hunt-5 | all, L4 full; L2 drops out | the melody is choked off |
| **Secure** (the last struggle, 6 s) | `mus_struggle` | dedicated cue at **66⅔ bpm, beat = 0.9 s**, locked to the men's haul chant (§7.2 of SYS_Hunters): each "heave" beat is a low hit; the three pulses are bars 2–4 | throw-off: `mus_st_throwoff` → Hunt-2; captured: hard cut to silence, then the diegetic horn's three shorts |
| **Fallback** ("Away" horn) | Release | L0 + L1 for 2 bars, then `mus_st_away` and a 4-bar tail (bar-aligned) | then 30–90 s of silence before Explore may return |
| Gauti's Hunt (the recurring duel) | `mus_gauti` | 120, 6/8 variant of the hunt set: FD and HP running, less brass; "let it be a hunt" | losing the dogs in steam: `mus_st_lostdogs` |

**Taken and escape**

| ID | Moment | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_taken` | Taken card (any capture) | — | D Phrygian | Va E♭ → D, ppp | 4 s | stinger after silence |
| `mus_captive_pen` | Net-pen on a knarr (before Ch VII) | 72, 6/8 | D Phrygian | Sea in Vc/Cb, slowed; breath; wood creak is SFX | 16 bars | loop, pp; stops for the "third big wave" telegraph so the swell SFX can be read |
| `mus_captive_cart` | Cage cart at a camp | 60, 4/4 | C | Tithe *Patience*, HP | 16 bars | loop, pp; stops near guards (stealth readability) |
| `mus_captive_mew` | Great Mew, one-night compressed (after Ch VIII) | 60, 3/4 | D Phrygian | `mus_8_window` stems without Ylva | 24 bars | loop |
| `mus_escape` | Escape (all destinations) | 150, 4/4 | D Aeolian (Act I–II) / Dorian (Act III) | Vc/Cb ostinato, FD, Hn, Gestr fragments | 16-bar loop + 8-bar "clear" ending | adaptive: ends with `mus_st_clear` at 3 km clear or Fallback |

### 4.7 Free roam: exploration by region, time and weather
Free-roam music is a **visit**, not a loop that runs forever (§5.6). Each region has one theme family with **time-of-day variants**; each variant is 2–3 minutes of material in A/B/C sections (the director picks sections at bar lines so no visit is identical) and ends with its own tail. The act sets the mode ladder (Act II variants are darker and thinner).

| Region (islands) | Family ID | Tempo | Mode | Identity |
|---|---|---|---|---|
| **Home waters** (Varðey's fjords, Lundr, Mávastakkr, Steðji, Kerlingin, Karlinn, Síldargrunn, Hagey, Varpa, Hestr, Urðey) | `mus_x_home` | 72, 3/4 | D Dorian | HF, Ly, Hp; Sea/Herring material; Gestr fragments |
| **Varðvík** (village, Varðfell) | `mus_x_vardvik` | 72, 3/4 | D Dorian + G Mix | Ly, LF; Mór's motif colour at Kin; at Fear just a Vc drone; **source music** (§ below) from houses at night |
| **The west** (Hvítserkr, Hellisey, Sætrey, Lyngey, Kistan, Drangr) | `mus_x_west` | 60, 3/2 | A Aeolian ↔ A Dorian | wind-led: AFl, Vn harmonics, Hp; **kulning** from Sætrey's shielings (far, 1 call per visit) |
| **The Gaelic south-west** (Inis Chaorainn, Inis Ghiuthais, Eilean nan Eas, Selvær, Skógey) | `mus_x_south` | 60, 4/4 | G Mixolydian | Hp (clàrsach), LF, lament contours, heterophony of two LFs |
| **The south needles** (Nálin, Hamarsey) | `mus_x_needles` | 72, 6/8 | D Dorian | Herring figure in Ps, Hn pair (eagles), wide spacing |
| **The east coast** (Kaupangr, Hjallnes, Langeyrr, Skarfasker, Snælda) | `mus_x_east` | 90, 3/4 (springar lean) | E Dorian | HF dance figures, FD (light), Ly; brighter, busier |
| **Glóðfell and Brennisteinsey** (vents, updrafts) | `mus_x_vents` | 72, 4/4 | **C Lydian** (Act I, III); C Phrygian smoke variant during Act II's drive only | his favourite place: Fl, Vn harmonics, Hp; the lift. Brennisteinsey adds a low steam drone (Cb + filtered VCSL didgeridoo, kept from reading Australian) |
| **The arctic north** (Hrímey, Fuglabjarg, Ísasandr, Kópey, Rostungsey, Jaðarey, Mýrey's north) | `mus_x_north` | 60, 4/4 | B Phrygian / B Aeolian | Ps, WG, Ch (Act I only), AFl, Cb harmonics; very slow |
| **Ketill** | `mus_x_ketill` | 72, 4/4 | C Aeolian (until Ch X) → D (Thing-field, after Ch XI) | Tithe *Patience* / Grið phrase 1 after the Thing |
| **Open sea** (more than 2 km from land) | `mus_x_sea` | 72, 6/8 | D Dorian | Sea figure only, Vc/Cb + ocean drum; rarely triggered |

**Time-of-day variants** (each family has them; the variant is chosen when the visit starts):

| Variant | When (sky) | Treatment |
|---|---|---|
| `dawn` | 04:30–07:00 game time, or the first flight after sleep | thinnest: 1–2 soloists, fog-friendly; starts after the fog lifts |
| `day` | — | the family's full material |
| `dusk` | sunset ± 40 min | LF and Hp; Mór colour; slower sections |
| `whitenight` | Act I nights (no real dark) | harmonics, muted strings, the light that doesn't go |
| `night` | Act II–III dark hours | Vc/Cb, BCl, Ps; Act III nights may add a soft choir hum |
| `aurora` | aurora nights (Act III) | `mus_x_aurora`: a dedicated 3-minute cue in D Dorian (Hp, Ps, Str harmonics, distant choir), triggered once per aurora night, at altitude or on a perch |

**Weather and altitude overrides**

| Condition | Music |
|---|---|
| Clear / Fair | normal |
| Overcast | L2 (melody) muted; drones and motion only |
| Rain | only `dusk`/`night`-style variants; L1 off above Rain 0.6 |
| **Storm** | **no music.** The storm is the music. Exceptions: story set pieces (`mus_6_storm`) and Storm Fleet rescue stingers |
| **Fog** | **no music.** The harbour horns (D, every 40 s) are the music. Optional: one LF note answering a harbour horn, once per fog |
| **Above the cloud deck (1,200 m)** | `mus_x_above`: a single sustained Vn harmonic on A plus Gestr *Airborne* in Act I and III; in Act II, nothing. Triggered on crossing upward, at most once per 10 minutes |
| **Silent glide** (wings set) | sustain layers only: L1 (motion) fades over 1 beat. Wingbeats bring L1 back at the next bar. The music listens when he glides |
| **Flat out** (pressure-thump) | music ducks −6 dB for 3 s on the thump, then continues; no "big cue" (the web build's flat-out cue is retired: speed is loud, so it already costs stealth) |
| Cold soaking / wet wings | none (no music for meters) |

**Diegetic source music** (heard in the world, spatialised, never "score")

| ID | Where | What |
|---|---|---|
| `mus_src_lyre_house` | Varðvík and other settlements at night | Ly (and sometimes a voice humming) from inside a turf house; 6 short tunes, 30–60 s each, island modes |
| `mus_src_feast` | Feast or bonfire night (any town at Wary+; audible 800 m) | HF + FD + Ly: 3 dance tunes (springar-like 3/4, a halling-like 2/4, a slow air); then a skald line (VO) |
| `mus_src_market` | Market day (Kaupangr) | HF + FD, busy |
| `mus_src_shieling` | Lyngey midsummer fair; Sætrey | kulning calls and herd-horns (D, A) |
| `mus_src_waulking` | Gaelic households (Inis Chaorainn, Inis Ghiuthais) | a call-and-response work tune for women's voices: **needs real singers** (§10); stand-in: two LFs in call and response |
| `mus_src_toki` | wherever Tóki's færing is (Act I) | his whistle, in fragments |

### 4.8 Systemic and side-content cues, stingers

| ID | Use | Content | Length |
|---|---|---|---|
| `mus_lair_arrive_<lair>` | landing at the lair (first time each day) | Ly, the lair's colour; evolves with the bed (§3.6 of the bible): bare → Hoard shelf (+ Hp) → scorched patch (Act II: Va only) → Varðfell lee wall (Peace: Grið phrase 1) | 6–8 s |
| `mus_lair_sleep` | sleeping / saving | Ly + Vc drone, Gestr bar 1 slowed; Act II: Phrygian, Va; Act III: Dorian, with a choir hum | 10 s, then silence through the night skip |
| `mus_st_wake` | waking at the lair | one HF double stop (D–A) | 3 s |
| `mus_st_discovery` | new place, landmark | Hp + Ps, region mode | 4 s |
| `mus_st_stone` | picture stone found | Hp: D–A (Grið seed) | 3 s |
| `mus_stone_telling_<n>` | Mór tells a stone's story (20 stones) | 4 musical variants under her VO (herring years, first cairns, the child who swore grið, the tribute ship), Mór *Hearth* | 30 s |
| `mus_st_hoard` | Hoard item taken | Ly, one string, pitched to the current cue | 3 s |
| `mus_st_deed` | deed-post carving | Hp + LF, Mór bar 3 | 5 s |
| `mus_st_kin` / `mus_st_fear` | Regard tier change | Kin: Ly + HF, D–A–G; Fear: Va sul pont E♭ | 4 s |
| `mus_st_rescue` | person rescued / boat towed home | HF + Hp, Gestr bar 5 | 5 s |
| `mus_st_fullboats` | boats come in full after a herring drive | Herring figure 2 bars + Ly | 5 s |
| `mus_st_douse` | beacon doused | damped Hp chord, the Tithe C–E♭ cut off | 3 s |
| `mus_st_seize` | Tithe beacon post seized | Mór bar 1 | 4 s |
| `mus_st_snuff` | light snuffed (stealth) | damped harp note, pitched to the cue | 1.5 s |
| `mus_st_gear` | gear-read | Cb pizz + HP, one tally notch | 2 s |
| `mus_st_snare` / `mus_st_shed` | net hits / net shed | snare: Va col legno cluster; shed: Vn pizz D–A | 1–2 s |
| `mus_st_throwoff` | last struggle won | Hn + Str, Gestr bar 1 ff | 3 s |
| `mus_st_away` | "Away": the hunt falls back | Vc/Cb D5, sustained, release | 4 s + tail |
| `mus_st_clear` | escape complete (3 km) | HF, D–A–E | 4 s |
| `mus_st_dive` | successful fishing dive | Ps + Hp, 1 bar of Herring | 2 s |
| `mus_st_birds` | seabird colony bursts | Vn/Va bowed tremolo swell | 3 s |
| `mus_st_fireout` | heather fire out | Ly + Hp, D–A | 4 s |
| `mus_st_lostdogs` | Gauti loses the dogs | FD roll stopped short + HF D–A | 3 s |
| `mus_trust_<animal>` | approach-gently with Bjǫrnunginn, the sea eagles, the seals, the Bishop, the ice bear | `mus_2_approach` system, per-animal L3 (cub: Ps; eagles: Hn pair; seals: Vc; the Bishop: Ly (dry, no comedy)) | loop |
| `mus_carry` | carrying a person in the creel (Gormlaith in a storm; others) | 72, 3/4 D Dorian: Ly, Hp, LF; **passenger comfort** drives stability as in `mus_9_hrimey`. In a storm, only this cue plays (the storm exception for carries) | 24 bars |
| `mus_icebear` | the ice bear on Hagey; the 25 km carry back to the ice | `mus_carry` with Cb + Ps, B Aeolian | loop |
| `mus_trial` | flight trials (Snælda dive, calving fronts, Glóðfell falls, skerry reefs, Nálin, Eilean nan Eas, Fuglabjarg skim) | 6/8 at dotted quarter = 144 (the Herring figure at double speed), Gestr bar 5, FD | 16-bar loop + finish stinger (gold / silver / none) |
| `mus_wordboat` | intercepting a rumour boat | Ly + Vc pizz, light | 8 bars |
| `mus_sabotage` | burning an empty net-camp, sinking a cargo | Hunt L0 + `mus_st_douse` | — |

### 4.9 Endings, epilogues and credits

| ID | Ending | Tempo | Key / mode | Instrumentation | Length | Behaviour |
|---|---|---|---|---|---|---|
| `mus_end_peace` | **10.1 The Peace**: the people close round him; Kolbeinn sets his net down; Gauti whistles his dogs off; Sǫlvi snaps the tally; Ragnfríðr throws Fǫnn into the sky; grið proclaimed | 60, 3/2 | **D Ionian, then D Lydian in the last 4 bars** | Everything (§2.7 last row): choir, full Str, Hn, HF, LF, Hp, Ly, FD, Tmp; **tubular bells and hand chimes return** on Grið phrase 4 | 3:30 linear, beat-synced to the scene's actions (one action per Grið phrase) | linear. The F♯ of phrase 4 lands as the people close round him. Fǫnn's release: Ylva phrase 2 rising an octave in Vn |
| `mus_epi_peace` | Peace epilogue: Ylva the beacon-warden with Mór; nets on herring boats; fish at Kerlingin's foot; Gest asleep in the lee of the cairn hut | 72, 3/4 | D Dorian ↔ Ionian | Ylva phrase 2 + Mór (§2.2 *Inheritance*), Ly, Hp | 2:00 | linear |
| `mus_end_coffer` | **10.2 The Coffer**: the reeve leaves without him; he flies back to Kistan | 72, 3/4 | D Dorian | HF alone, then Grið *Coffer* (phrases 1–3, ends on the open E) in Str | 2:30 | linear |
| `mus_epi_coffer` | The skerry at dawn; a child sees him diving the Shoal | 60, 3/2 | D Dorian | LF very far: Gestr bar 1, once; the Herring figure in Ps fading | 0:45 | linear; the very-low-Witness variant uses only the LF |
| `mus_end_hunted` | **10.3 Hunted**: the reeve leaves for the ice; the Tithe stays | 144, 7/8 → 72, 4/4 | C / D Aeolian | Tithe rope ostinato returns under `mus_x_home` material in Aeolian; the cairns dark (no Mór motif) | 1:30 | linear → free roam with Act II-palette Explore and Reach tier 2 hunts |
| `mus_end_kingshall` | **10.4 The King's Hall**: the crate hoisted onto *Hlekkr*; Austrvarða unlit astern; "Not every saga ends where it should." | 60, 3/2 | D Phrygian | Grið *Broken* (minor third, stops mid-phrase), Va + Cb; then silence on the card | 1:15 | linear; then the eve of Ch XI resumes with `mus_x_*` in Act III palette |
| `mus_credits` | **Credits: "The Summer-guest" (concert suite)** | sections | D | 1. Kistan (HF solo, Gestr) → 2. Herring Year (Sea/Herring, Ly) → 3. The Hood (Tithe, Ylva; low strings) → 4. The Boð (Grið growing, choir line-out) → 5. Grið (full, the third arrives) → coda: the two herd-horns, D then A | 9:00 (soundtrack-release mix) | linear. On a non-Peace ending, section 5 is replaced by that ending's music and the coda is the same: the horns still answer each other |

**Estimated content:** about 105 minutes of unique music (about 40 min linear, 50 min of loop material, 15 min of stingers and source music), about 330 stem-minutes in all.

---

## 5. Adaptive specification (for `UDFMusicDirector`)

### 5.1 Model
- **One procedural voice.** The director mixes all stems itself into a single `USoundWaveProcedural` (as SYS_Tech §11 and the renderer research recommend), with per-sample gain ramps. Every layer change and section change is therefore sample-accurate.
- **State inputs** (polled at 10 Hz, acted on at bar lines):

| Input | Source | Drives |
|---|---|---|
| `StoryCue` | story runner action `music` (SYS_Tech `FDFAction`) | linear cues; overrides everything below except silence-for-VO |
| `HuntStage` | `UDragonHuntSubsystem` encounter stage (max over the 3 encounters) | Tension / Hunt-1…5 / Secure / Fallback |
| `Captivity` | `ADragonHoldSite` state | Captive / Escape |
| `Region`, `TimeOfDay`, `Weather`, `Aurora` | world subsystem, `ADragonSky` | Explore family and variant; weather overrides |
| `AltitudeAGL`, `AboveCloud` | pawn | `mus_x_above` |
| `Glide`, `FlatOutThump` | pawn (wing glide factor, turbo) | L1 thinning; ducking |
| `Weariness`, `AirQuality` | needs / smoke | clear ↔ smoke crossfade (`mus_7_glodfell` and Act II hunts) |
| `ApproachDistance`, `Spooked` | approach-gently target | `mus_2_approach` layers |
| `PassengerComfort` | carry system | `mus_carry`, `mus_9_hrimey` |
| `BeaconsLitInChain` | beacon relay | relay layer |
| `IslandsAnswered` | story flags (Ch IX) | Grið phrases and choir |
| `Act`, `Chapter`, `Ending` | world state | palette and mode ladder, bell lock, Grið stage |
| `VOActive` | dialogue system | ducking / silence (§5.6) |
| `Regard` (local community) | Regard | Varðvík layer, Kin/Fear stingers |

- **Priority** (highest first): VO silence rule → `StoryCue` linear → Secure/Taken → Hunt / Escape / Captive → Story adaptive loops → Wonder stingers → Explore → Silence.

### 5.2 Timing: bars are whole samples
- 48 kHz throughout. A bar is `beats × 2,880,000 / bpm` samples, and every cue's tempo is chosen so that this is an integer:

| Tempo, metre | Bar (samples) | Used by |
|---|---|---|
| 60, 4/4 | 192,000 | Mór, Tension (alt), ice, aurora chain |
| 60, 3/4 | 144,000 | Ylva, Mew |
| 60 (half note), 3/2 | 144,000 | Grið, west, carrying the boð |
| 66⅔, 4/4 (beat 0.9 s) | 172,800 | the last struggle (haul chant) |
| 72, 3/4 | 120,000 | Gestr, home waters, carries |
| 72, 4/4 | 160,000 | Ketill, vents, Tension |
| 72 (dotted quarter), 6/8 | 80,000 | Sea / Herring, open sea |
| 90, 3/4 | 96,000 | east coast |
| 96, 4/4 | 120,000 | harbour run, Levy |
| 108, 3/4 | 80,000 | Tóki |
| 120, 4/4 | 96,000 | hounds, heather fire |
| 144 (quarter), 7/8 | 70,000 | **all hunt material** |
| 144 (dotted quarter), 6/8 | 40,000 | trials |
| 150, 4/4 | 76,800 | escape |

- **Springar lean** and written ritardandi happen *inside* a bar (beat positions move), never across the bar length. Loop bodies keep a constant tempo.
- **Do not sync to wingbeats.** The flight rig's wingbeat runs at 0.6–0.95 Hz (`DragonWebRigComponent.cpp:124`: cruise 0.72, hover 0.95, fast 0.6) and stops in a glide; locking music to it would make the tempo wander. Glide/flap is used only to thin and restore L1 at bar lines.

### 5.3 Stems and layers
- **2–5 stems per cue**, each the same length, starting on the same sample, whole bars, **with its own reverb baked in**, and **sum(stems) = full mix** (null-tested by the pipeline to < −60 dB).
- **Layer in** at the next bar line with a 1-beat ramp. **Layer out** starting at a bar line over 1–2 beats (the baked tail stays natural).
- **Explore:** `L0` drone/pad, `L1` motion, `L2` melody, `L3` colour. A visit starts with L0 (or L0+L1), adds L2 after 8 bars, and may drop to L0 for a section before the tail.
- **Hunt:** §4.6 table.
- **Count layers** (Grið, relay, island colours): each unit is a separate stem rendered against the same bed, so the director can switch them on independently.
- **Alternate stems with identical harmony** (clear/smoke, steady/unsettled, Act palettes) are crossfaded with equal-power curves over 1 bar, or continuously for Weariness (smoothed, 0.25 Hz max rate).
- **Headroom:** each cue's gain is set so that the worst-case combination of its stems the director allows peaks ≤ −1.5 dBTP before encoding (the pipeline sums every allowed combination).

### 5.4 Transitions
| From → to | Method | Max latency |
|---|---|---|
| Silence → Explore | the visit's intro (2–4 bars), on any sample | — |
| Explore → Tension | Explore drops to L0 at the next bar, Tension L0 fades in over 2 bars | 1 bar |
| Explore / Tension → Hunt | **alarm transition**: a pre-rendered 1-bar 7/8 pickup (Cb + Tbn on C) at the next Explore beat; Hunt bar 1 follows. If the diegetic "Sighted" horn is sounding, the pickup leaves its pitch (C4) clear | ≤ 1 Explore beat + 1 Hunt bar (≤ 2.5 s) |
| Hunt stage up / down | layers at the next bar (Hunt bars are 1.46 s) | 1 bar |
| Hunt → Secure | **immediate** (no wait): the struggle cue starts on the struggle event; the hunt stems are cut with a 30 ms fade under its first hit | 0 |
| Secure → captured | hard cut to silence | 0 |
| Hunt → Fallback → silence | 2 bars of L0+L1, `mus_st_away`, 4-bar tail, then 30–90 s silence | — |
| Any → linear story cue | at the next bar if the scene allows; else a 0.5–1 s fade and the cue's own start | scene |
| Linear → systemic | the linear cue's last bar hands to a named target (e.g. `mus_p_wings` → `mus_x_west_dawn`) | 0 |
| Section changes within a cue (A/B/C) | at a bar line, chosen at random from allowed successors (seeded) | — |
| Act palette change | only at a cue boundary, never mid-cue | — |

- **Intro then loop:** each loop cue ships an intro file (intro + first loop pass, rendered together so reverb tails are correct) and a steady-state loop file (the tail folded back onto the loop start: a linear fold for the reverb, a multi-pass render for stateful voices). **Endings** are separate files (final bar + full tail to −60 dB), queued on a bar line.
- **`music.json` per cue:** `id`, `bpm`, `meter`, `bar_samples`, `intro_samples`, `loop_start`, `loop_samples`, `sections` (start bars and allowed successors), `stems` (file, role, default gain, condition), `endings`, `stingers` (with `sync_offset_samples`, the pickup before the downbeat), `horn_root` (for diegetic horn tuning, §5.4b), `loudness` (integrated LUFS, true peak per allowed combination).

### 5.4b Horn calls that are also music
- **Faction pitches [ask: `DragonSfx` lur synthesis to use them]:**
  - islanders (herd-horns, fog horns, "all's well" in Friendship): **D4 and A4**. "All's well" = D–A–D.
  - the Tithe: **C4, E♭4, F4, G4** (calls in §2.3).
  - the levy: **B♭3 and F4**.
- **Fixed, never retuned.** The score is anchored on D and C, so these pitches always belong: islanders' horns are consonant with the score; the Tithe's horns sit on the Tithe's own pedal in hunt music and rub against D in Explore music, which is exactly the warning the player should feel.
- **Timing stays gameplay-true.** A horn call is never delayed to fit the music. Instead the hunt stems are written with **call windows**: the brass rests on the last 3 eighths of every second bar, so a call that lands there sits in a hole.
- **Ducking:** music −4 dB for the duration of any diegetic horn call within 400 m, 150 ms attack, 600 ms release.
- **The score never imitates a call** in a horn timbre (§2.3 readability rule).
- **Captions** stay as specified in SYS_UI / SYS_Hunters ("Horn — north-west, close: SIGHTED"). The music adds no caption.

### 5.5 Stingers
- 1–6 s with a full tail, rendered in the key of every cue they can play over, or **tonally neutral** (open fifth D–A, a single damped note, percussion, a cluster).
- A stinger declares `sync_offset_samples` (pickup length) and a `quantise` of `none`, `beat` or `bar`. Default: `beat`. Story stingers on a hit point (wings open, hobble parts, Þoka's look) use `none`.
- The bed ducks 3–6 dB under a stinger (per stinger), 50 ms attack, release over the stinger's tail.
- **At most one stinger per 4 s**, and never two in a row of the same id within 60 s (so repeating actions, like snuffing lights, don't become a slot machine). Hoard and discovery stingers are suppressed during hunts.

### 5.6 Silence rules (the score should often stop)
1. **Free roam is silent by default.** After an Explore visit's tail, silence lasts **90–300 s** (seeded per game day) before another visit may start. Across any 20 minutes of free roam, music plays at most **40 %** of the time.
2. **Visits start only on a reason:** entering a new region; dawn or dusk; the first flight after sleep; crossing the cloud deck upward; a discovery; landing at a lit cairn; an aurora. Never within 30 s of loading.
3. **Perch-and-listen and all VO:** no score under dialogue unless the scene is a scored story cue; free-roam music fades out over 2 beats when overheard VO starts and does not return for 20 s after it ends.
4. **Fog and storm:** no music (storm exceptions: story set pieces, the carry cue, rescue stingers). In fog, harbour horns are the music.
5. **Inside the hood (Ch VIII):** no score. Sound is the map.
6. **Before big moments:** at least 4 s of silence before `mus_1_austrvarda`, after Þoka sees him, after the rope parts, and before and after Mór's call at the Law Rock.
7. **Stealth readability:** in stealth (Tension, captive cart and net-pen near guards, Ch IV recon), music never masks footsteps, voices or horns: it stays below −24 LUFS short-term and high-passed above 120 Hz when a hunter is within 60 m.
8. **Wind and sea as music [ask: ambience system]:** when the score is silent, the ambience's resonant wind (cliff and rigging whistle) is tuned to sit on D or A, so even silence is in key.
9. **The night skip:** sleep plays `mus_lair_sleep` (10 s) and then silence until waking.

### 5.7 The bell lock
- Before Ch VIII: bell timbres (hand chimes, glockenspiel) may appear sparingly (the north, Ylva's E♭ chime).
- **From the Ch VIII breakout until the Peace ending: no bell timbres in any score cue** (Gestr flinches at bells; the music does not make the player flinch). Diegetic bells (falcon jesses, the alarm bell, bell-lines) are SFX and stay.
- **Peace ending:** tubular bells and hand chimes return on Grið phrase 4, tuned to D and E. The flinch fading is heard.
- The pipeline's checker fails any cue tagged Act II-after-Ch VIII or Act III (non-Peace) that uses a bell instrument.

### 5.8 Loudness and delivery
- **File-level targets** (integrated, measured per cue on its default stem combination): Explore −20 LUFS, Wonder/Tension −18, Hunt/Escape −16, Captive −20, ambient beds and source music −22, linear story cues −18 ± 2. True peak ≤ −1.0 dBTP on the **decoded** delivery file. Explore LRA ≤ 10 LU; linear orchestral cues may run 8–15 LU.
- **Soundtrack release** (credits suite and an album cut): −14 to −16 LUFS-I, −1 dBTP.
- **Format:** 48 kHz. The runtime parser (`ParseWav` in `DragonDialogueCore.cpp`) reads 16-bit PCM WAV only, so v1 ships **16-bit TPDF-dithered WAV** (seeded dither, bit-exact re-renders). Recommended later: Ogg Vorbis decoded by `stb_vorbis` on a worker thread (about 8× smaller; Vorbis preserves exact frame counts). Roughly 330 stem-minutes is about 3.8 GB as 16-bit WAV, about 0.5 GB as Ogg.
- **Night / Wide** dynamic range (SYS_UI audio settings): applied at runtime by the director (an RMS compressor on the music bus), not as a second render.

---

## 6. Instrument roster and samples

### 6.1 Principles
- **Licences:** only CC0, CC BY, or explicit royalty-free terms that allow rendered audio in a commercial game. **No CC BY-SA samples** (share-alike could reach the game's music), which rules out Virtual Playing Orchestra and the Salamander drum kit. Sonatina Symphonic Orchestra (CC Sampling Plus 1.0) is used only as a buried layer, and **never in trailer or promotional mixes** (its licence excludes advertising uses). Every source is recorded in `MUSIC_CREDITS.md`.
- **No free library matches a commercial one.** "Super high quality" is approached by (a) using the cleanest 24-bit CC0 sources as the core, (b) scripting what they lack (legato, dynamic crossfades, round-robin augmentation, humanisation), (c) one shared acoustic per act so mixed sources read as one ensemble, and (d) orchestrating to the libraries' strengths (sustains, harmonics, plucks, soft dynamics) and away from their weaknesses (fast legato, exposed choir diction, loud tutti string runs).
- **Read `pitch_keycenter` from each SFZ, never from file names** (VSCO's names do not follow the C4 = middle C convention).

### 6.2 Roster

**Folk identity instruments**

| Instrument | Primary source (licence) | How it is built | Fallback / upgrade |
|---|---|---|---|
| **Hardanger-style fiddle** | University of Iowa MIS violin, non-vibrato, per string ("without restrictions") | Non-vibrato sustains in tuning A3–D4–A4–E5; open-string double stops; a **sympathetic resonance bank** (modal resonators on d4, e4, a4 and b4 before the Peace ending, adding f♯4 only there, T60 1.5–3 s, wet −16 to −10 dB, decorrelated L/R); thin bright body EQ (−2 dB at 250–300 Hz, +2–3 dB at 2.5–3.5 kHz); scripted ornaments | VSCO 2 CE solo violin (CC0); SSO solo violin non-vib (buried). Upgrade: none free; paid Hardanger libraries need user approval |
| **Lyre (plucked)** | Etherealwinds Harp II CE (CC BY 4.0) | Forced exponential decay (T60 1.2–2.5 s), body EQ (HPF 110 Hz, resonance 220–300 Hz, roll-off above 6 kHz), block-and-strum script (8–25 ms strum offsets, damped strings as thuds), 5–7 pitches per cue | Karoryfer Horse Pulse scrapes for damped strings (CC0). Upgrade (user download): Pianobook Kantele (pohjan), Lyre Lyre |
| **Clàrsach-style harp** | Etherealwinds Harp II CE (CC BY 4.0: chromatic, 2 layers × 2 RR) | Layered with VCSL plucked psaltery attacks (CC0) at −12 dB for a wire-like edge; longer ring | VCSL Folk Harp (CC0, whole-tone sampled: ±1 semitone stretch cap); VCSL Concert Harp for the bass and glissandi |
| **Low wooden flute** | VSCO 2 CE flute non-vibrato (CC0), lower register; SSO alto flute (buried) | Breath-noise layer, cuts (upper graces) and slides scripted, non-vibrato | VCSL tenor/bass recorders (CC0). **Upgrade (user download): Pianobook "Low Whistle" (Plug-in Play)**, which would be the single biggest quality gain for this voice |
| **Kulning** | VocalSet (CC BY 4.0), female straight/belt long tones F5–C6 | Sliced by YIN pitch; pitch-shift ≤ ±2 semitones; 150–400 ms portamento glides; falling slides at phrase ends; placed at 40 m+ with a long outdoor reflection (300–700 ms) | none free; a real kulning singer would be better (§10) |
| **Frame drum** | VCSL Frame Drum (CC0) | Round-robin augmentation (±25 cents, ±1.5 dB, 0–3 ms jitter, alternating tilt EQ); hand-pressure pitch bends; tipper-roll script | Upgrade (user download): Pianobook Bodhran |
| **Horsehair plucks** | Karoryfer Horse Pulse (CC0) | Pluck, scrape, nail; the Tithe's rope colour | — |
| **Bowed psaltery** | VCSL Psaltery (CC0), long bow | Ice and cold; whole-tone sampled: ±1 semitone cap | VCSL wine glasses |
| **Wine glasses, hand chimes, ocean drum** | VCSL (CC0) | Ice shimmer; Ylva's chime; sea wash | — |
| **Bowed lyre (tagelharpa colour), used sparingly** | Iowa cello/viola non-vib, sul pont | Horsehair rasp (band noise 2–6 kHz at −20 dB), open-fifth drone, ±8 cents raw intonation | Upgrade (user download): Pianobook Jouhikko (G2–G3 only) |
| **Low male drone (Act II breath)** | VocalSet male long tones | Stacked singers; optional formant-synthesised overtone drone for the north | — |
| **Herd-horns (diegetic, score-adjacent)** | `DragonSfx` lur synthesis (code) | Pitched per faction (§5.4b) | Upgrade (user download): BOOM Library Nordic War Horns (free, commercial use allowed; account needed). Note: its recordings carry quarry ambience |

**Orchestra**

| Section | Primary (licence) | Notes |
|---|---|---|
| Violins I/II, violas, cellos | VSCO 2 CE sections (CC0): sustain vib, tremolo, spiccato, pizz | Scripted legato (overlap 60–120 ms equal-power, new note started past its attack, optional glide); CC-style layer crossfades with a dynamic low-pass; SSO sections layered 6–10 dB under for size (buried) |
| Solo cello | Karoryfer Bigcat Cello (CC0) | Sea melody, Act II |
| Basses | VSCO 2 CE solo contrabass doubled (detune ±3–8 cents, 10–25 ms offsets) + SSO basses (buried) | No free bass section exists |
| Harmonics | SSO harmonics (buried) / VSCO high sustains at pp | Above-cloud, Mew windows |
| Horns in F | VSCO 2 CE F horn (CC0: 4-layer sustain, staccato, muted) | 4-horn section from de-correlated copies; muted horn = Tithe *Patience* |
| Trombones, tuba | VSCO tenor trombone, old trombone (5 layers), tuba (CC0); Karoryfer War Tuba (CC0) | The Drive, the Levy |
| Trumpets | VSCO 2 CE trumpet (CC0) | The Levy only |
| Flute, alto flute, clarinet, bass clarinet | VSCO 2 CE (CC0); SSO alto flute, bass clarinet (buried) | |
| Timpani | VCSL Timpani 2 (CC0, 3 layers × 2 RR) + VSCO rolls | rarely |
| Bass drum | VSCO 2 CE bass drum (7 layers × 2 RR) + VCSL Bass Drum 2 (CC0) | < 10 cues |
| Rope-tension snare | VCSL (CC0) | The Levy only |
| Tubular bells | VCSL (CC0) | **Peace ending only** |
| **Choir (Act III)** | **Built from VocalSet** (CC BY 4.0): 4–9 different singers per part on each note, ±5–12 cents static detune, 10–40 ms onset spread, slow independent drift, straight tone, vowel crossfades a↔o↔u | Weakest area. Kept soft and sustained (line-out heterophony suits it: lines are long, diction-free). SSO chorus "aah" as a buried pad. **Upgrade (user approval): Spitfire LABS Choir** (plugin; free; needs the user's account and plugin hosting) |

### 6.3 Acoustics (IRs)
| Role | IR (OpenAIR, credited "Audiolab, University of York", CC BY 4.0 per entry) |
|---|---|
| Act I: outdoors | Koli National Park (winter snowfield), early reflections only; plus a low send to the concert hall |
| Act II: the chamber | **Maes Howe** (Orkney chamber tomb, T30 about 0.5 s): close, dense, claustrophobic |
| Main hall (orchestra, all acts) | Usina del Arte symphony hall (T30 about 2 s), pseudo-stereo from two mono positions |
| Act III: choir and Grið | St Patrick's, Patrington (intimate stone church) and York Minster (T30 about 8 s) at low send |
| Distance (kulning, far horns) | Creswell Crags cave mouth or a long early-reflection delay (300–700 ms) |

Each IR's licence is confirmed on its OpenAIR page before shipping (the pages could not be read directly during research; see `MUSIC_CREDITS.md`).

### 6.4 Written ranges (compositional limits)
The DSL rejects notes outside these ranges; the build additionally checks each note against the **sampled range parsed from the SFZ** (and warns when a note is more than 3 semitones from its nearest sampled root).

| Instrument | Written range | Rules |
|---|---|---|
| Hardanger-style fiddle | A3–A6 | non-vibrato only; double stops only with an adjacent open string (A3, D4, A4, E5) |
| Lyre | C3–D5 | ≤ 7 distinct pitch classes per cue; ≤ 3 strings ringing |
| Harp (clàrsach) | C2–C6 | |
| Low wooden flute | D4–A6 (flute) / A3–D6 (alto flute) | |
| Kulning | F5–C6 (sustained), glides to A4 | no vibrato; always distant |
| Frame drum | — | |
| Bowed psaltery | A♯3–F♯5 (sampled range) | stretch ≤ ±1 semitone |
| Violins | G3–C7 | harmonics up to E7 |
| Violas | C3–E6 | |
| Cellos | C2–A5 | |
| Basses | E1–G3 | |
| Horns | B1–F5 | |
| Trombones | E2–F4 (bass trombone to B♭1) | |
| Tuba | D1–F3 | |
| Trumpets | F♯3–C6 | Levy only |
| Choir | S C4–A5, A G3–D5, T C3–A4, B E2–D4 | sustained vowels only; no words |

---

## 7. Production plan (summary; the pipeline lives in `Tools/Music/`)
1. **Source:** every cue is a text file in the score DSL (motifs defined once and transformed by named operations: augment, diminish, mode-shift, re-voice, measured, hooded, landed). ABC in this document is the human-readable form of the same material.
2. **Render:** a numpy SFZ sampler (scripted legato, layer crossfades, round robins, humanisation seeded by cue, track and note index so loop passes render identically), per instrument and articulation, at 48 kHz float.
3. **Mix:** virtual stage (seating per section, distance → dry gain, delay and air loss), RBJ EQ, convolution on per-act sends, stems with reverb baked in.
4. **Bake:** intro + steady-state loop + endings; stems null-tested against the full mix; worst-case peak over allowed combinations.
5. **Master and deliver:** loudness to category target, true peak ≤ −1 dBTP decoded, 16-bit TPDF WAV for v1; `music.json` written from the same source.
6. **One command** re-renders and re-checks everything from source.

---

## 8. Workflow for composition by craft (no ears)
Because nobody can listen, the composition itself must be correct on paper:
- **Counterpoint and voicing** are checked by script: parallel fifths/octaves between outer voices (allowed only in drones and deliberate organum-style doubling, which is tagged), voice crossing, spacing (no more than an octave between adjacent upper voices), unresolved dissonances on strong beats (a dissonance must be a passing tone, neighbour, suspension or tagged "cluster").
- **Melodic shape:** range, leap recovery (a leap larger than a fifth is followed by stepwise motion the other way), the motif-specific rules (Gestr never ends on D before 11.07; Grið phrases 1–3 contain no F or F♯; no D–F♯ simultaneity before 11.07).
- **Density:** notes per second per stem and overall, so Explore stays sparse (target ≤ 4 onsets/s across all layers in Act I Explore) and Act II stays thin.
- **Originality:** motifs are built from the constraints in §1–2, not from memory of any score. A guard compares interval n-grams (length 6+) of every melody against a reference list of well-known theme incipits that the user may populate; the pipeline cannot verify similarity by ear, and that limit is stated in every report.

---

## 9. Technical checks that stand in for listening
Run by `Tools/Music/check.py` on every render:
- Integrated loudness, short-term max, LRA and true peak per cue, per allowed stem combination, on the decoded delivery file.
- Clipped-sample count, DC offset, silence at head and tail (loops must not start or end with silence).
- **Spectrograms** of every cue as PNG, reviewed as images: hiss, aliasing, harsh bands, missing octaves, the sympathetic-string halo (sustained lines after note-offs on the fiddle), the smoke stems' low-pass.
- Stereo correlation and mono-sum loss.
- **Loop seams:** steady-state difference between the last two passes ≈ 0; spectral flux at the seam vs the median; loop length = whole bars.
- **Stem null test** against the full mix (< −60 dB).
- **Range and coverage:** every note within §6.4 and within each SFZ's sampled range; velocity layers present; distance to nearest root.
- **Motif rules** (§8), **bell lock** (§5.7), **no D–F♯ before 11.07**.
- Peak polyphony per track; onset-latency table per articulation; IR T30 manifest.
- **Deterministic re-render:** identical hashes on two runs.

**What these checks cannot catch:** whether a sample sounds thin or synthetic, whether scripted legato sounds like a player, whether the built choir sounds like people, whether the mix is emotionally right, whether a melody is memorable. Those need a human listener, and every report says so.

---

## 10. Open decisions for the user
1. **Optional free upgrades that need your account** (each would raise quality in its area): Pianobook Low Whistle, Jouhikko, Kantele and Bodhran; BOOM Library Nordic War Horns; Spitfire LABS Choir or BBC Symphony Orchestra Discover (plugins; headless rendering unproven).
2. **Paid SFZ upgrades** (only with your approval): Karoryfer *Three Tagelharpas* ($39) for a real bowed tagelharpa.
3. **Real voices:** Mór singing in Gaelic, the waulking song and kulning would be far better recorded by real singers. VocalSet can supply wordless vowels only; it cannot sing words.
4. **[ask] `DragonSfx` horn pitches** (§5.4b) and the tuned resonant wind (§5.6 rule 8).
5. **Ogg Vorbis in the runtime** (`stb_vorbis`) to cut music size about 8×.
6. **Retiring the web build's flat-out "big cue"** (§4.7).

---

## 11. Revision after the first listening: tunes first

**The verdict.** The user listened to the first renders. The title cues (`mus_title`, `mus_title_act2`) were "super boring, like no melody". The hunt (`mus_hunt`) "felt super not together and mostly random, not really a path". The long cues disappointed; the short stingers (`mus_st_spotted`, `mus_st_netloosed`, `mus_st_bound`, `mus_st_escaped`) were liked. Every technical check in §9 had passed, so those checks were measuring the wrong things. The new analyser `Tools/Music/formcheck.py` measures the right ones, and these are its numbers for the old cues.

### 11.1 Why the old long cues failed

**`mus_title`** (melody tracks: fiddle, low flute, bowed psaltery):
- **No tune to hum.**
  - Gestr is a 4-bar "wing" of stacked fifths (D–A–E). It is grown by sequence and fragmentation, never restated as a whole song.
  - A third of its intervals are leaps of a fourth or more, and only 49 % are steps.
  - By design it never cadences on its tonic (§2.1). The ear waits for an arrival that never comes.
  - The most repeated 4-note cell is just three falling eighths (12 times). No hook stands out.
- **The melody was passed around.** It moves between fiddle, flute, psaltery (and kulning) over D4–A6, a 31-semitone span across three timbres. The analyser's phrase lengths are 1.5, 2.5, 5.5, 2.5, 4, 9.5, 6.5, 1, 8.5 … bars: no regular 4- or 8-bar shape.
- **The melody was buried.** Lead minus accompaniment is a median of only +0.8 dB, and below −5 dB for 10 % of the time.
- **Harmony never moved.** The bass sits on pedals longer than 4 bars for 97 % of the cue, and one D bass lasts 55 bars. The upper chords change, but over a drone they read as colour, not progression.
- **No pulse.**
  - 72 bpm 3/4 with a springar lean (asymmetric beats) and long notes.
  - Onset autocorrelation at the beat (pulse clarity) is 0.09, against 0.4 for anything with a groove.
  - Only 22 % of 8-second windows find a tempo on the score grid.

**`mus_hunt`** (melody tracks: the fiddle's Gestr fragments, violins, violas with the call motif):
- **Fragments only.** Gestr is "never allowed to finish a phrase" by design, and the Tithe's motif appears only augmented, at fp, in the violas and trombones.
  - The melody carriers are a median 6.3 dB under the accompaniment (p10 −12.7 dB) and sound only 40 % of the time.
  - Their range is C3–A6 (45 semitones) across five tracks; 47 % of intervals are leaps; only 32 % of onsets fall on a beat.
- **A tally, not a path.** The 7/8 (2+2+3) ostinato adds one accent per bar in 4-bar cycles, and the rope adds sixteenths across sections. The pulse is clear (0.44), but the accent pattern never settles, so the ear hears change without direction.
  - The arc (seven sections, two climaxes in 84 bars) is too long to hear in a minute.
  - 88 % of the cue sits on bass pedals.
- **What the stingers do right.** Each is one gesture in 2–3 bars: a single rhythm, a clear start and stop, and a resolved shape. `st_escaped`, for example, falls a third and holds a bare fifth. Nothing has to be followed over time.

**The root cause.** The design (§1) asked for withheld cadences, drones, wordless fragments, irregular metres and "silence as default". Every rule was obeyed and checked; no rule asked for a tune.

### 11.2 Rules for melodic writing (binding for title, theme and hunt cues)
1. **Write the tune first, as a song.**
   - An 8- or 16-bar theme in 4-bar phrases (a a′ b a″).
   - The antecedent ends on a half cadence; the consequent ends on the tonic.
   - The peak note falls in the b phrase or at the return, 60–85 % of the way through.
   - Range at most an octave and a fifth (19 semitones; a climactic restatement may add a fourth).
   - At least 55 % stepwise motion, with a few characterful leaps (fourth, fifth, sixth), each followed by a step back.
2. **A hook of 3–5 notes with its own rhythm, heard at least 4 times per statement**, exact or in sequence. The analyser counts it.
3. **One lead voice at a time.** Hand-offs only at phrase or statement boundaries. Doubling only in unison or octaves by a section under the soloist.
4. **The lead is clearly on top.** Its momentary loudness while playing is at least 3 dB over the rest of the music (median), and at least −3 dB at the 10th percentile. The lead sits in the register above the accompaniment.
5. **Harmony moves.**
   - A chord chart with about one change per bar (two per bar at cadences).
   - Cadences at phrase ends: half, authentic, plagal or modal (bVII–I, bVI–bVII–I).
   - Pedals only as a deliberate intro or tension section (at most about 15 % of a cue).
6. **A steady tempo and metre** (3/4, 4/4 or 6/8), with no lean or rubato in titles and hunts. Something always marks the beat: a harp or arpeggio figure, an ostinato or a drum.
7. **The form builds.**
   - Titles: statement, then a fuller restatement (counter-melody, brass, percussion; a key lift is allowed), the climax at the return, then a short resolved ending.
   - Hunts: SPOTTED (sparse and tense; the motif heard 2–3 times, nearer each time), CHASE (full pulse; the motif in call and answer between brass groups over a moving progression), CLOSING IN (the motif in sequence, one step higher every bar or two, over a rising bass, denser), ESCAPE (the drums stop; the motif transformed into major and resolved).
   - Every section uses the motif, and the ostinato is cut from the motif.
8. **Choose leads by measured sample quality**, not by name. See the trap table in `Tools/Music/README.md`: the VSCO violin-ensemble hole above D6, the horn samples gapped above C4, the weak low flute register. The Karoryfer cello and the Iowa violin are the most even soloists.
9. **Mix to a balance spec, then check it.**
   - Each track's level while it plays is set relative to the lead: counter-melody −7, pads −11, ostinato −5 to −6, drums −5 to −10 dB.
   - A gentle lead ride follows, then mastering to −15 LUFS-I and −1.2 dBTP for listening files.
   - `Tools/Music/sketch.py` does all of this and writes `form.json` and a piano roll with a level lane. The melody must be visible there as an orange line above the accompaniment, with repeated boxed hooks.

**What the analyser still cannot tell.** Whether the tune is beautiful, whether it resembles an existing melody, and whether a sample sounds real. A human must listen.

### 11.3 Candidate sketches (December 2026)
Five short pieces in `Tools/Music/cues/sketch_*.py`, rendered by `Tools/Music/sketch.py` and given to the user to choose from. They depart from §1–§2 where those rules caused the failure: major keys, an F♯ over D in Title A, cadences on the tonic, no drones, 4/4 and 6/8 instead of 7/8. If one is chosen, §1–§2 and the leitmotif table will be rewritten around its tune. Every tune is original and composed from the rules above. None quotes or imitates a film or game score, and none uses the forbidden §1.5 gestures: no tin-whistle heroic lead, no Scottish-snap jig drive, no rising-sixth string "flight" tune, no braams, no chanting.

| Sketch | Tempo, metre, key | Lead | Melody | Checks (lead range; hook count; phrases; harmony; lead over accompaniment median/p10; pulse clarity) |
|---|---|---|---|---|
| **Title A, Soaring** (`sk_title_a`) | 96 bpm 3/4, D major, Mixolydian close (C–G–D) | Solo cello (Karoryfer) for the statement; violins I with a solo violin leading for the restatement an octave up; the cello again for the coda | Hook D. E F♯ (long-short-long, rising by step). a: half close on V; a′: full close; b: the hook in sequence up to the peak E; a″: the hook turned downward into G–A–D | A3–E6 (each statement 19 st); hook ×17; 4-bar phrases; 1.14 chord changes per bar, no pedal; 4 half and 4 authentic cadences, plagal close; +3.5/+1.3 dB; pulse 0.10 (legato, harp eighths) |
| **Title B, Ballad** (`sk_title_b`) | dotted quarter = 60, 6/8, E minor | Low flute for the statement; solo violin (vibrato) for the restatement; the flute again for the 3–2–1 coda | Hook E. G A (dotted quarter, quarter, eighth). The b phrase climbs on D (the ♭VII) to the peak B5; the restatement adds E6 | E4–E6 (theme 19 st); hook ×8; 4-bar phrases; 1.11 changes per bar; 3 half and 5 authentic cadences; +3.3/+0.6 dB; pulse 0.13 |
| **Title C, Adventure** (`sk_title_c`) | 128 bpm 4/4, D Dorian, lifted to E Dorian | Hardanger-style fiddle (Iowa); the restatement adds violins I in unison | Hook D D A (two eighths and a fifth up). A march-reel over a 3+3+2 spiccato ostinato. Peak A5/B5 in the b phrase. The ending is a ♭VI–♭VII fanfare to E major | C4–B5; hook ×16; 4-bar phrases; 1.53 changes per bar; half, plagal, authentic and modal cadences; +3.3/−1.1 dB; pulse 0.38, tempo on grid 100 % |
| **Hunt A, The Net Closes** (`sk_hunt_a`) | 144 bpm 4/4, C minor, escape in C major | The motif carriers: muted horn, cellos, horns and trombones in call and answer, then the violins | Motif G C~ D♭ C (up a fourth, the semitone above and back) with answer E♭ D C. The ostinato C C C D♭ C C G C. SPOTTED 1–8, CHASE 9–24 (C–A♭–F–C, then E♭, G), CLOSING 25–34 (the motif one step higher every bar, then G–A♭ hammered), ESCAPE 35–42 (G C D E in C major) | hook ×18 (all exact); 2-bar call and answer, then 1-bar stretto; 1.02 changes per bar; +3.2/−1.6 dB; pulse 0.21, tempo on grid 94 % |
| **Hunt B, Riders on the Fell** (`sk_hunt_b`) | dotted quarter = 96, 6/8 gallop, D minor, escape in D major | Solo cello, clarinet and muted horn (SPOTTED); horns and trombones (CHASE); violins (CLOSING) | Motif A F D E♭ D (a falling minor triad catching on the ♭2), in the gallop's long-short rhythm. CHASE i–VI–iv–♭II–V; CLOSING the bass climbs D→G by semitones, then B♭–A hammered; ESCAPE D F♯ A B A in D major, then G–A–D | hook ×19 (all exact); 2-bar phrases; +3.1/−2.3 dB; pulse 0.55 |

All five: −15.0 LUFS-I, true peak at most −1.25 dBTP after AAC decoding, no clipped samples, 71–76 s including the reverb tail. The section strings and the horns carry SSO layers 8–10 dB under VSCO (CC Sampling Plus 1.0), as does the col legno tick in Hunt A. The sketches are therefore tagged `no_promo`: fine for listening and for the game, never for a trailer.
