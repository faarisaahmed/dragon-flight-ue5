# Tools/Music: GESTR score pipeline

This folder turns the score, written as Python cue files, into finished game audio: stems, loops, loudness-checked WAV/OGG files, spectrograms and `Data/Audio/music.json`.

No DAW, no plugins and no listening are involved, so everything is deterministic and checked by script. The musical design is in `Docs/Design/MUSIC.md`; sample licences and credits are in `Docs/Design/MUSIC_CREDITS.md`.

## One command

```
Tools/Music/setup.sh          # once: venv + downloads (~11 GB) + generated sample maps (~25 min)
Tools/Music/render_all.sh     # re-render and re-check every cue in Tools/Music/cues/
```

Other forms:

```
Tools/Music/render_all.sh mus_title mus_1_boil   # selected cues
Tools/Music/render_all.sh --demos                # include pipeline demos (cues/_*.py)
Tools/Music/render_all.sh --tests [inst ...]     # chromatic/velocity tests per instrument
Tools/Music/render_all.sh --jobs 4 --keep-float  # parallel renders, also keep 32-bit float masters
```

`render_all.sh` runs `Data/Downloads/MusicTools/venv/bin/python -I Tools/Music/make.py`. The venv is pinned by `requirements.txt`, and `-I` keeps the interpreter isolated from the current directory and user site-packages, because the sample downloads are untrusted data.

## Where things go

| Path | What |
|---|---|
| `Data/Downloads/MusicSamples/<library>/` | Downloaded libraries and IRs (gitignored). Pinned by `fetch_samples.py`; sizes in `MANIFEST.json` |
| `Data/Downloads/MusicSamples/_built/` | Generated SFZ maps (VCSL, VSCO loose percussion), Iowa single-note slices, VocalSet vowel slices |
| `Data/Downloads/MusicRenders/<cue>/deliver/` | 16-bit TPDF-dithered WAV per segment (`intro`, `loop`, `end`, `end_after<bar>`, or `full`) and per stem, plus `mix` (the **default** stem combination, i.e. what the director plays by default). This is the v1 runtime format |
| `Data/Downloads/MusicRenders/<cue>/ogg/` | Ogg Vorbis (mix at q≈0.7, stems at q≈0.6). Frame counts are verified equal to the masters |
| `Data/Downloads/MusicRenders/<cue>/png/` | Spectrogram per segment: log frequency, 0–2 kHz zoom, peak/RMS lane |
| `Data/Downloads/MusicRenders/<cue>/midi/` | One SMF per track, for inspection |
| `Data/Downloads/MusicRenders/<cue>/report.json` | Render metadata and every check result |
| `Data/Downloads/MusicRenders/summary.json` | All cues; includes the delivery SHA-256 used to prove re-renders are bit-identical |
| `Data/Downloads/MusicRenders/tests/` | Instrument tests: WAV and PNG per articulation, plus `summary.json` |
| `Data/Audio/music.json` | Runtime metadata for `UDFMusicDirector` (bars, loop points, stems, combos, files) |

## Writing a cue

Add a file `Tools/Music/cues/<anything>.py` with a `build()` function that returns a `Cue` or a list of them:

```python
from score import Cue

def build():
    c = Cue('mus_title', bpm=72, meter='3/4', bars=52, intro_bars=4, category='explore', act=1)
    f = c.track('fiddle', 'hardanger', 'sus', stem='L2', params={'motifs': ('gestr',)})
    f.abc('''L:1/8
K:Ddor
D2 A2 e2- | e3 f ed | c2 BA G2 | A6 |''', bar=5, slur_all=True)
    f.notes[2].orn = ('liten:77',)              # upper grace from F5
    f.dyn([(c.at(5), 'mp'), (c.at(7), 'mf'), (c.at(9), 'p')])
    d = c.track('drone', 'vc', 'sus', stem='L0')
    d.note(['D2', 'A2'], c.at(1), c.bars_qn(52), dyn='pp')
    c.allow([('L0',), ('L0', 'L2')], default=('L0', 'L2'))
    return c
```

**Time and structure**
- Time is in quarter notes (qn). `c.at(bar, beat)` gives the qn position of a bar and beat. Beats are in the metre's beat unit: dotted quarter in 6/8, half note in 3/2, quarter in 7/8.
- `Cue(...)` rejects a tempo and metre whose bar is not a whole number of samples at 48 kHz.
- A loop cue is `intro_bars` + loop body + `ending_bars`. Notes are placed in score time; the renderer cuts the segments.
- `c.section(name, start_bar, nbars, successors)` exports sections to `music.json` (start bar, offset in the loop file, successors); give each at least two successors. `c.ending_after = [24, 48, ...]` (loop-body bars) renders one ending per exit bar (`end` after the last bar, `end_after<n>` otherwise), each with that bar's own context ringing into it. `music.json` also carries the splice rule (`section_change`: bar line, 40 ms equal-power crossfade, for section jumps and endings).
- `lean=[0.38, 0.34, 0.28]` gives springar-style asymmetric beats inside a bar. Bar lines never move.

**Notes and dynamics**
- `note(pitch|[pitches], start, dur, dyn=…, art=…, slur=…, orn=(…), shape=…, accent=…, pitch_curve=[(qn, cents)…], dt=seconds)`. Also `seq([(pitch, dur)…], start)` and `abc(text, bar=…)`. ABC support: `K:` keys and modes, accidentals, octaves, lengths, ties, slurs, `(3` tuplets, `!>!` accents, `!fermata!`.
- Dynamics: `track.dyn([(qn, 'p'|value), …])`, linear between points. The marks are pp 30, p 45, mp 60, mf 75, f 95, ff 115.
- Long notes are shaped automatically: messa di voce when the curve is flat and the note lasts ≥ 1.5 s, plus slow drift. You can also set `shape='swell'|'fade'|'fp'|'fp_hold'|'flat'` (`fp` dips and climbs back; `fp_hold` dips to −15 and stays there, so a note never ends on a peak).
- By default these shapes move the dynamics curve only, so a `fade` is about −3 dB on a 16 dB instrument. A cue that sets `cue.shape_amp = True` also gets them as amplitude envelopes that do not scale with the instrument's dynamic range: `fade` 0 → −40 dB (`'fade:-18'` stops at −18 dB), `swell` −24 → 0 dB, `messa` ±4 dB (±2.5 dB for the automatic messa).
- Track `params={'copy_detune_scale': 0.4}` narrows the detune between an instrument's unison copies (a ±6 c spread on a low pedal beats audibly).
- Per-track corrective EQ: `params={'eq': [('hpf', 250), ('peak', 350, -2.5, 0.9)]}` (any `dsp.eq_chain` spec), applied after the instrument colour FX.
- Cue `tags=('no_promo',)` marks a cue that contains buried SSO layers: `music.json` then carries `"no_promo": true` (never in trailer or promotional mixes, MUSIC.md §6.1).
- Ornaments: `liten[:pitch]` (upper grace, 45 ms), `mordent[:pitch]`, `slide` (from −100 cents), `cry` (fall-off at the end), `glide` (portamento from the previous slurred note).

**Legato and humanisation**
- Monophonic lines on instruments with `legato=True` connect slurred notes (or every note with `track.legato=True`). The incoming note starts past its sampled attack with a 70–140 ms equal-power crossfade.
- Humanisation per track: `humanize_ms`, `vel_jitter` and `detune_cents`, or `quantized=True` to switch it off. Randomness is seeded by score position, so every loop pass is identical.

**Stems, rules and FX**
- Stems: `stem='L0'…'L4'`. `c.allow(combos, default)` lists the combinations the director may play. The cue gain is set so that the default combination reaches the category loudness target and the worst allowed combination stays ≤ −1.5 dBTP.
- Tags drive the rule checks:
  - `peace`/`landed` allow D–F♯ and bells.
  - `after_ch8` enforces the bell lock.
  - Track `params={'motifs': ('gestr',)}` checks that a Gestr statement never ends on D.
  - `params={'grid_p123': True}` checks that Grið phrases 1–3 contain no third.
- Fiddle sympathetic strings: `params={'sympathetic': ['D4','E4','A4','B4'], 'sympathetic_db': -13}`. Add `'F#4'` only in the Peace ending.
- Level and colour per track: `params={'even': True}` (measured per-key trims onto a register line), `'key_gain': {midi: dB}` (explicit per-pitch corrections for cold or hot samples), `'eq': [...]` (`dsp.eq_chain` spec), `'breath_db'` / `'breath_band': (lo, hi)` for the synthetic flute breath.
  - `'sympathetic_cap_db': -9` (opt-in) holds the halo at least 9 dB under the bowed note. The resonator bank's gain on an exact unison with an understring is ~30 dB above its gain between strings, so without the cap a held open D or A can be dominated by its own halo.

**Evenness (opt-in, recommended for exposed lines)**
- `params={'even': True}` trims every note onto a register line: each key of the articulation is rendered once per velocity layer, a straight line is fitted (half its tilt kept) and each key gets `line - level` dB (clipped to ±12). The values are cached in `Data/Downloads/MusicRenders/_cache/evenness.json`; delete an entry to re-measure.
  - Measured note-to-note jumps it removes (rendered at dyn 70): low flute D4-A#4 about 17 dB under B4 and up; violins I / violas A5 5-8 dB under G#5; bowed psaltery 7 dB steps; choir tenors C4 4.5 dB hot.
- `hardanger` articulation `sus_clean`: the Iowa violin map without its mis-cut chromatic-scale slices. 29 of 137 slices differ by more than 4 dB between their first 0.8 s and their sustain (mf E-string C6-G6 drop 10-18 dB after the head; several pp slices start 10-20 dB weak). Slices off by more than 6 dB are dropped and the sampler uses the nearest velocity layer; every key A3-A6 stays covered. Use it with `even`.

**Spaces**: `Cue(space='title')` is the main-title acoustic: snowfield early reflections, the hall and a little of the Patrington church (no York Minster, whose long tail would blur 2.5 s bars).

## Instruments

Defined in `instruments.py`, which follows MUSIC.md §6. `Tools/Music/render_all.sh --tests` renders and checks every articulation; read the verified ranges in `Data/Downloads/MusicRenders/tests/summary.json`. The roster names are:

`hardanger` (sus, sus_clean, sulG/sulD/sulA/sulE, pizz; use `sus_clean` for held notes above C6: `sus` keeps 29 mis-cut Iowa slices that drop 10-15 dB after 0.75 s) · `lyre` (pluck, damped) · `harp` (pluck, concert) · `lowflute` · `altoflute` · `recorder_t` · `framedrum` (keys 36–42) · `horsehair` (pluck, scrape, softscrape, nail) · `psaltery` (bow, spic, pluck) · `glasses` · `chimes` · `oceandrum` · `tagelharpa` · `vln1` `vln2` `vla` `vc` (sus, sus_solo_layer, trem, spic, pizz, harm, legno, legno_v = VSCO spiccato + SSO col legno 9 dB under) · `cb` · `vc_nv` (non-vibrato cello desks) · `vc_solo` · `vla_solo` · `vln_solo` · `hn` (a4; sus, stac, mute) · `hn1` · `tbn` · `btbn` · `btbn_v` (VSCO, CC0) · `tba` · `tpt` · `fl` `cl` `bcl` `ob` `bsn` · `timp` (hit, roll) · `bd` · `snare_rope` · `ratchet` · `tubular` · `glock` · `gong` · `suscym` · `kulning` · `choir_s` `choir_a` `choir_t` `choir_b` (ah, oh, oo) · `malevox` · `chorus_pad` (SSO, buried only).

## How it works (files)

| File | Role |
|---|---|
| `fetch_samples.py` | Pinned downloads (git sparse at fixed commits, checksummed archives, safe extraction) |
| `safe_unzip.py` | Path-checked archive extraction |
| `build_libs.py` | SFZ maps for VCSL/VSCO loose samples; Iowa chromatic-scale slicing by YIN pitch tracking |
| `build_vocalset.py` | VocalSet slicing into straight-tone vowel notes; per-part SFZ with one singer per round robin |
| `sfz.py` | SFZ parser: headers, `#define`, `#include`, `default_path`, note names |
| `sampler.py` | Numpy sampler. It handles: key/velocity zones, round robins (`seq_*`, `lorand`/`hirand`), release triggers, loop points (opcodes and WAV `smpl`), phase-aligned automatic sustain looping, continuous layer crossfades, legato starts and pitch curves. Pitch shifting is soxr VHQ. It also measures each region's pitch and level, so library offsets and hot or cold samples are corrected |
| `pitch.py` | YIN pitch estimation and note-name helpers |
| `instruments.py` | The roster: sources, layering, sections built from unison copies, colour FX, written ranges, stage |
| `score.py` | DSL, ABC parser, MIDI export |
| `perform.py` | Expression: dynamics curves, shaping, humanisation, legato, ornaments, latency compensation, sections, per-articulation level calibration, colour FX (sympathetic strings, breath, rasp, body EQ) |
| `mixer.py` | Virtual stage (balance, width, distance delay and air), OpenAIR rooms per act, reverb returns |
| `dsp.py` | RBJ EQ, resonator banks, convolution, LUFS/LRA/true peak, look-ahead limiter, TPDF dither |
| `render.py` | Cue → intro / steady-state loop / ending → master gain → files. A loop is rendered as a warm-up window (the last bars of the previous pass: longest note + room tail + 15 s one-shot ring), then two passes; the second pass is kept, and the seam check compares it with the first, which also proves the warm-up was long enough. The ending renders only that window of the body plus the ending bars |
| `formcheck.py` | Melody and form: lead range and contour, hook count, phrases, harmonic rhythm, cadences, pulse clarity, lead vs accompaniment level, piano roll |
| `sketch.py` | Renders `cues/sketch_*.py` listening sketches (balance, lead ride, master, m4a) with the form report |
| `arrange.py` | Chord charts, voice-led voicings and bass lines for tune-led cues |
| `check.py` | Loudness, true peak per stem combination, decoded-OGG checks, clipping, DC, stereo, loop seam, stem null test, ranges, motif rules, bell lock, density, originality n-grams |
| `tests.py` | Chromatic and velocity tests for every articulation |
| `make.py` | The one command. A cue module that fails to build is reported and skipped (a full run then exits non-zero), so one broken cue never blocks the others; each worker loads only its own cue file |

## Measured repairs to the libraries (automatic, reported per articulation)

Every region of every SFZ is measured when it loads. Results are cached in `Data/Downloads/MusicRenders/_cache/sample_analysis.json`, and the repairs are reported in `tests/summary.json` under `source_fixes`.

**Pitch.** Two independent estimators are used: subharmonic summation and YIN. A correction is applied only when both agree, as follows:
- **Library-wide octave offsets** move the whole key map. Found and fixed this way:
  - SSO string harmonics are keyed by the fingered note and sound two octaves above their keys. This is now declared (`Source(..., octave_shift=2)`) rather than voted: the vote missed 1st Violins Harmonics (only 57 % of its regions agreed, threshold 60 %), so that patch sounded two octaves high until revision 2 of `mus_x_sea_day`. `tests.py` now fails a note whose strongest partial is at 4x/8x (or, with no odd partials at all, 2x) the written f0;
  - the Karoryfer bigcat cello is mapped one octave low;
  - VCSL names its psaltery, recorders, wine glasses, hand chimes and glockenspiel one octave low (fixed in `build_libs.py`).
- **Single regions wrong by whole semitones** are moved to their true key, or retuned in place if that key is already covered. Example: VSCO cello-section tremolo `trem_B2_v2` sounds an octave below its mapped key.
- **Deviations of 8–60 cents** are fine-tuned.

**Level.** Two adjustments are made:
- Hot or cold single samples (more than 3 dB off their neighbours) are corrected.
- Velocity layers are level-matched, globally and per key. Dynamics then always come from the layer's timbre plus one controlled gain curve (`Art.dyn_range_db`), so pp < mp < f < ff is guaranteed.

**Other.**
- Leading near-silence in a sample (for example, slices with pre-roll) is skipped.
- Releases are never shorter than 120 ms, because libraries that set their release by MIDI CC otherwise cut off abruptly.

## Sketches and the melody/form check

Candidate pieces for the user to choose from live in `cues/sketch_*.py`. They are linear listening pieces, not game cues: `make.py` skips them and they never reach `Data/Audio/music.json`.

```
Data/Downloads/MusicTools/venv/bin/python -I Tools/Music/sketch.py                    # render every sketch
Data/Downloads/MusicTools/venv/bin/python -I Tools/Music/sketch.py sk_title_a --score-only
Data/Downloads/MusicTools/venv/bin/python -I Tools/Music/sketch.py --deliver ~/Desktop/Some_Folder   # + .m4a copies
```

Output goes to `Data/Downloads/MusicRenders/sketches/<id>/`: `mix.wav` (24-bit), `mix.m4a` (AAC 192 kb/s by `afconvert`), `stem_lead.wav`, `stem_accomp.wav`, `pianoroll.png` (lead line in orange over the accompaniment, hook boxes, phrase starts, chords per bar, sections, and a lane with the lead's and the accompaniment's momentary loudness), `spectrogram.png` and `form.json`.

A sketch cue sets `cue.analysis`:
- `lead`: the tracks that carry the tune;
- `hook`: the motif as `[(semitones, qn), ...]`;
- `key`: `(tonic, mode)`, or `[(bar, tonic, mode), ...]` for a cue that modulates;
- `balance`: `{track: dB}`, each accompanying track's level while it plays, relative to the lead's. The renderer gives every track its own stem, so this is a static fader move;
- `ride`: `(target_db, max_boost_db)`, a smoothed fader ride that keeps the lead about `target_db` over the accompaniment.

The mix is then mastered to −15 LUFS-I with a true-peak limiter at −1.2 dBTP.

`formcheck.py` is the melody and form analyser. It reports:
- the lead's range, peak and contour (steps and leaps);
- hook occurrences (exact, sequenced or inverted) and the most repeated 4-note cell;
- phrase lengths and repeated bar patterns;
- harmonic rhythm: chord changes per bar, the longest unchanged bass, and the share of time on pedals longer than 4 bars;
- the cadence at every phrase end;
- pulse clarity and tempo stability, measured from the audio by onset autocorrelation;
- the lead's level against the accompaniment, loudness, LRA, true peak and clipping.

It runs on any cue. The MUSIC.md §11 diagnosis of the first title and hunt cues was made with it.

`arrange.py` holds the arranging helpers: chord symbols, chord charts per bar, voice-led voicings (`Voicer`), bass lines (`Bass`) and chord tones.

**Measured sample traps (use these numbers when choosing a lead):**

| Instrument | Trap | What to do |
|---|---|---|
| VSCO violins ensemble (`vln1`/`vln2` `sus`) | D#6 and above sound at about −38 LUFS-M against −9 below (a 30 dB hole) | Keep section lines at or below D6; let `vln_solo` or `hardanger` take higher notes |
| VSCO violins ensemble with `even` | The hole drags the fitted line, so `even` trims C5–D6 by −7 to −12 dB | Do not use `even` on `vln1`/`vln2` |
| VSCO F horn sustain | Samples only at A3, C4, D5 and F5 above A2, so E4–B4 stretch 4–6 semitones | Keep horn lines at or below D4. The SSO layer in `hn` fills the gaps only 10 dB down |
| VSCO flute (`lowflute`/`fl`) | E4–F#4 are about 15 dB under B4 | Use `even` plus `key_gain` (+6 dB on D4–F#4), or keep the tune above A4 |
| Karoryfer cello (`vc_solo`) | Within ±3 dB from G3 to F5, with roots every 3 semitones | A safe solo lead |
| Iowa violin (`hardanger` `sus_clean`) | Chromatic roots from A3 to A6 | A safe solo lead (non-vibrato) |

## What the checks cannot tell you

Nobody listening means some things go unchecked:
- whether a sample sounds thin or synthetic;
- whether scripted legato sounds like a player;
- whether the built choir sounds like people;
- whether the mix is emotionally right;
- whether a melody is memorable or too close to an existing one.

The originality guard only compares interval n-grams against `data/reference_incipits.json`, which the user must fill in.
