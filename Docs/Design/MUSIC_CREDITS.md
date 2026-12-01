# GESTR: Music sample and impulse-response credits

This file lists every sample library and impulse response (IR) the music pipeline (`Tools/Music/`) uses, with its source URL, licence and required credit. It also lists sources that were rejected.

**Rules**
- Only sources whose licence allows rendered audio in a commercial game are used: CC0, CC BY, or an explicit royalty-free licence. **No CC BY-SA samples.**
- The repository is public, so no sample or IR file is ever committed. They are fetched by `Tools/Music/fetch_samples.py` into `Data/Downloads/MusicSamples/<library>/`, which is gitignored. Rendered audio goes to `Data/Downloads/MusicRenders/`, also gitignored; it ships as a release asset.
- The exact commits, archive checksums and sizes are pinned in `Tools/Music/fetch_samples.py`. The per-library byte counts are in `Data/Downloads/MusicSamples/MANIFEST.json`.

Fetched 2026-11-30 / 2026-12-01.

---

## Credits for the game's credits screen

The CC BY 4.0 credits are **required**. The CC Sampling Plus credit is **required while SSO is used**. The rest are courtesy credits, which we give anyway.

> Music samples: VS Chamber Orchestra Community Edition and Versilian Community Sample Library by Versilian Studios (Sam Gossner) and Ivy Audio (Simon Dalzell), CC0. Etherealwinds Harp II: Community Edition by Versilian Studios, CC BY 4.0. VocalSet singing voice dataset by J. Wilkins, P. Seetharaman, A. Wahl and B. Pardo (ISMIR 2018), CC BY 4.0. Uses samples from Sonatina Symphonic Orchestra by Mattias Westlund, maintained by Peter Eastman (CC Sampling Plus 1.0). Karoryfer x bigcat cello (performed by Kamila Borowiak), Horse Pulse and War Tuba by Karoryfer Samples / Karoryfer Lecolds and bigcat instruments, CC0. Musical Instrument Samples courtesy of the University of Iowa Electronic Music Studios. Acoustic impulse responses from the OpenAIR library, Audiolab, University of York (www.openairlib.net), CC BY 4.0.

---

## Sample libraries

| Library | Source | Licence | Credit | What we use | Size on disk |
|---|---|---|---|---|---|
| **VS Chamber Orchestra 2: Community Edition (VSCO 2 CE)** | https://github.com/sgossner/VSCO-2-CE, branch `SFZ`, commit `6dd651d55dde97fd4028699be9d4481f26917891`. Info: https://versilian-studios.com/vsco-community/ | CC0 1.0 (repo `LICENSE`). The readme asks that the samples not be sold as samples | Courtesy: "Versilian Studios / Sam Gossner; Ivy Audio / Simon Dalzell" | String sections (violins, violas, cellos: sustain, tremolo, spiccato, pizzicato), solo violin, solo contrabass, F horn (sustain, staccato, muted), trombone, tuba, trumpet, flute, oboe, clarinet, bassoon, timpani, bass drum, gong, suspended cymbal. Keys/organ/misc are not downloaded | 2.56 GB |
| **Versilian Community Sample Library (VCSL)** | https://github.com/sgossner/VCSL, commit `c1ea7bcc3c7309650ab0da9d15c9cd1fbc4a4c7e` (sparse: only the folders listed in `fetch_samples.py`) | CC0 1.0 (repo `LICENSE`) | Courtesy: Versilian Studios | Folk harp, concert harp, bowed and plucked psaltery, recorders, wine glasses, hand chimes, tubular bells, glockenspiel, frame drum, bass drum 2, ocean drum, rope-tension snare, ratchet, gong, suspended cymbal, timpani 2 | 1.12 GB |
| **Etherealwinds Harp II: Community Edition** | https://versilian-studios.com/etherealwinds-harp/ (`EWHarp2CE_SFZ-Raw.zip`, sha256 `18b78e3c…af578`) | **CC BY 4.0** per the developer page. sfzinstruments lists it as CC0; we follow the developer and treat it as CC BY | **Required:** "Etherealwinds Harp II: Community Edition by Versilian Studios, CC BY 4.0" | Lyre and clàrsach-style harp (34-string Celtic harp, chromatic, 2 layers × 2 round robins). Its vocal phrases are not used | 0.60 GB |
| **Sonatina Symphonic Orchestra 4.0 (SSO)** | https://github.com/peastman/sso, commit `32bbdb169aef636b8216029a2e056424ba7c2abb` (piano, organ, harpsichord and marimba not downloaded) | **CC Sampling Plus 1.0** (https://creativecommons.org/licenses/sampling+/1.0/). Commercial use is allowed in a derivative work such as a composed score. §3.4 excludes advertising and promotional uses | **Required:** "Uses samples from Sonatina Symphonic Orchestra by Mattias Westlund, maintained by Peter Eastman (CC Sampling Plus 1.0)" | Buried layers only: section sustains 8–10 dB under VSCO, string harmonics and col legno, basses, bass trombone, alto flute, bass clarinet, chorus pad. **Never use it in trailer or promotional mixes**: `check.py` reports `sso_used` per cue. **Provenance caveat:** Westlund's own statement says SSO was built partly from older sources (Iowa MIS, Philharmonia, OLPC, K2000 and some unknown soundfonts) | 1.27 GB |
| **Karoryfer x bigcat cello** | https://github.com/sfzinstruments/karoryfer-bigcat.cello, commit `6fd75fbfc1dbb3109bf26220ba1adea46188a18b` | CC0 1.0 (repo). The readme says "royalty-free for all commercial and non-commercial use" | Courtesy: "Karoryfer Lecolds and bigcat instruments; cello performed by Kamila Borowiak" | Solo cello: sustain (4 layers), staccato, marcato, pizzicato | 0.15 GB |
| **Karoryfer Horse Pulse** | https://github.com/sfzinstruments/Karoryfer.HorsePulse, commit `6f4749d54512d762098ca726a3cbd13444562904` | CC0 1.0 (repo). Readme: royalty-free for commercial use | Courtesy: Karoryfer Samples | Bass tagelharpa (horsehair) plucks, scrapes and nail: the Tithe's rope | 0.19 GB |
| **Karoryfer War Tuba** | https://github.com/sfzinstruments/karoryfer.war-tuba, commit `5b62dd6ef6b00281bb734769e44a63f5e013018a` | CC0 1.0 | Courtesy: Karoryfer Samples | Downloaded as a low-brass reserve. Not in the roster yet | 0.14 GB |
| **University of Iowa Musical Instrument Samples (MIS)** | https://theremin.music.uiowa.edu/MIS.html. Violin 2012 and Viola 2012 arco (stereo, 24-bit/96 kHz zips); Cello 2012 arco (stereo, 16-bit/44.1 kHz) | The site says the samples "may be downloaded and used for any projects, without restrictions" (read 2026-11-30). There is no formal licence document | Courtesy: "University of Iowa Electronic Music Studios" | Hardanger-style fiddle (violin), Ylva's solo viola and the tagelharpa colour (viola), non-vibrato cello desks (`vc_nv`: drones and sul-tasto halos, e.g. `mus_x_sea_day`, `mus_title`), non-vibrato violin desks (`vln_nv`: Act III halos in `mus_title`). The pipeline slices the chromatic-scale files into single notes (`build_libs.py`) | 4.69 GB extracted (raw scales); 1.9 GB of slices |
| **VocalSet** | https://zenodo.org/records/1442513 (doi:10.5281/zenodo.1193957), `VocalSet11.zip`, md5 `0c09396242f946e7111ad7d8fc649b81` | **CC BY 4.0** (Zenodo licence field) | **Required:** J. Wilkins, P. Seetharaman, A. Wahl, B. Pardo, "VocalSet: A Singing Voice Dataset", ISMIR 2018, CC BY 4.0 | Long tones and slow scales from 20 singers, sliced into straight-tone vowel notes (`build_vocalset.py`). Used for kulning, the four choir parts and the low male drone | 3.8 GB extracted (arpeggios and excerpts not kept) |

## Impulse responses

| IR | Source | Licence | Credit | Role |
|---|---|---|---|---|
| Usina del Arte Symphony Hall (mono positions 2 and 4 as a pseudo-stereo pair; stage IR) | https://webfiles.york.ac.uk/OPENAIR/IRs/usina-del-arte-symphony-hall/ | CC BY 4.0 per OpenAIR (see the note below) | "OpenAIR, Audiolab, University of York" | Main hall (`hall`) |
| Maes Howe, Orkney | …/maes-howe/stereo/mh3_000_ortf_48k.wav | CC BY 4.0 (note below) | as above | Act II chamber |
| St Patrick's Church, Patrington | …/st-patricks-church-patrington/stereo/ortf_s1r1.wav | CC BY 4.0 (note below) | as above | Act III church |
| York Minster | …/york-minster/stereo/minster1_000_ortf_48k.wav | CC BY 4.0 (note below) | as above | Act III cathedral (low send) |
| Koli National Park, winter | …/koli-national-park-winter/b-format/koli_snow_site1_1way_bformat.wav | CC BY 4.0 (note below) | as above | Act I outdoors (early reflections) |
| Creswell Crags (cave and cave mouth) | …/creswell-crags/b-format/… | CC BY 4.0 (note below) | as above | Distance (kulning, far horns) |
| Jack Lyons Concert Hall | …/jack-lyons-concert-hall-university-york/b-format/rir_jack_lyons_lp2_96k.wav | CC BY 4.0 (note below) | as above | Small hall (Act II low send) |
| Lady Chapel, St Albans; Hamilton Mausoleum | …/stereo/… | CC BY 4.0 (note below) | as above | Spares |
| Voxengo IM Reverbs | https://www.voxengo.com/files/impulses/IMreverbs.zip | `license.txt` (read): "royalty-free for any purpose, including commercial usage". Files may not be sold or redistributed for profit | Courtesy: Voxengo / Aleksey Vaneev | Spares only, not used by the default spaces |

**OpenAIR licence status: unverified per entry.** The OpenAIR site serves an expired TLS certificate. We did not bypass it, so the per-entry Attribution tabs could not be read. The CC BY 4.0 status comes from a third-party list (axion.cab) and search snippets, and the OpenAIR project describes its data as Creative Commons. St Mary's Abbey's page asks for attribution to www.openairlib.net. **Before shipping, the user should confirm each space's licence on its OpenAIR page:** Usina `?p=770`, Maes Howe `?page_id=602`, Patrington `?p=722`, York Minster `?p=797`, Jack Lyons `?p=571`, Hamilton `?page_id=502`. If any entry turns out to be non-commercial, swap it in `mixer.SPACES` and re-render.

## Software (not shipped in the game)
Python packages pinned in `Tools/Music/requirements.txt` (numpy, scipy, soundfile/libsndfile, soxr, mido, pyloudnorm, matplotlib). None of them ships with the game. Only their output (rendered audio) does.

## Rejected sources (and why)
- **Virtual Playing Orchestra**: bundles CC BY-SA samples (No Budget Orchestra, Westlund extras), so share-alike risk.
- **Salamander drum kit**: CC BY-SA.
- **Philharmonia Orchestra samples**: MP3 source.
- **EchoThief IRs**: no licence stated.
- **MF Tin Whistle; BBC Sound Effects**: non-commercial.
- **Sonokinetic Hurdy Gurdy; Sonuscore Warhorns**: encrypted Kontakt Player, cannot be rendered headless.
- **Spitfire LABS / BBC SO Discover / Berlin Free Orchestra**: plugin-only, need the user's account and a GUI install. Optional upgrades only, with the user's approval.
- **Pianobook packs (Low Whistle, Jouhikko, Kantele, Bodhran …), BOOM Nordic War Horns, Decent Samples Dave Choir**: need the user's account to download. Listed in `MUSIC.md` §10 as optional upgrades.
