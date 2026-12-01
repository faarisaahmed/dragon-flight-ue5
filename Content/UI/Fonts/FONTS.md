# Fonts in Content/UI/Fonts

Every face here is under the **SIL Open Font License 1.1** (OFL). The licence texts sit beside the
files (`OFL-*.txt`) and must ship with the game. The OFL lets us bundle and embed the fonts. It does
not let us sell them on their own. A modified font may not use a Reserved Font Name ("Marcellus").
We do not modify any of these files.

The game loads them by path (`FDragonUIStyle::FacePath`). The SHA-256 sums below let a packaging
step or a reviewer check that the shipped files are the ones that were checked.

| File | Family / style | Version | Designer | Source | SHA-256 |
|---|---|---|---|---|---|
| `MarcellusSC-Regular.ttf` | Marcellus SC Regular | 1.001 | Brian J. Bonislawsky (Astigmatic) | Google Fonts family Marcellus SC (https://github.com/google/fonts/tree/main/ofl/marcellussc); added before M1C, download not recorded | `03044ab65228b0554c9a5c1e63df29d4e58a71857e212801aaf768dfd106bdf0` |
| `Barlow-Regular.ttf` | Barlow Regular | 1.408 | Jeremy Tribby | The Barlow Project (https://github.com/jpt/barlow); added before M1C, download not recorded | `95aa02c7c43096e0dd44d787ba6216864a67157e402adab59b35572e0c1577ea` |
| `Barlow-Medium.ttf` | Barlow Medium | 1.408 | Jeremy Tribby | same | `f8906f762cb73dca441da034bc363b2d8e2e68bc10d5c05e58717646c20cc4b4` |
| `Barlow-SemiBold.ttf` | Barlow SemiBold | 1.408 | Jeremy Tribby | same | `86577cb32f8abe3673db53ca0f4221e6856751a4f6730c867e00f720f8bb1fc5` |
| `BarlowCondensed-Medium.ttf` | Barlow Condensed Medium | 1.408 | Jeremy Tribby | same, `ofl/barlowcondensed` | `262bd143292ce479ee0cd09a42b47ab173fca8e9c6eb5ed0b5c8a845bc371d17` |
| `BarlowCondensed-SemiBold.ttf` | Barlow Condensed SemiBold | 1.408 | Jeremy Tribby | same | `7b619d14bc2327509a9ef32b0890f709626f7ecc9ff61191c2a4314c5499d2d9` |
| `EBGaramond-Regular.ttf` | EB Garamond Regular (static) | 1.002 | Georg Duffner, Octavio Pardo | The EB Garamond Project, https://github.com/octaviopardo/EBGaramond12, `fonts/ttf/` at commit `106a4a6d377987459ae5e68673a4570f13b957fb` | `2028dc06d3c130b4761693481436a32a8e35ed500bf58c25c53de004106125b8` |
| `EBGaramond-Italic.ttf` | EB Garamond Italic (static) | 1.001 | Georg Duffner, Octavio Pardo | same | `d4ad1d0a9390d26d6d3f176117a1d121441edb8c8632bfca52cfad084b9059cb` |
| `EBGaramond-Medium.ttf` | EB Garamond Medium (static, weight 500) | 1.002 | Georg Duffner, Octavio Pardo | same | `57f9e2a5881ac1a3a7bf02935ceb604ba0ca21961fb161d7a535bae4f74a52b1` |
| `NotoSansRunic-Regular.ttf` | Noto Sans Runic Regular | 2.002 | Monotype Design Team (Noto) | Google Fonts `ofl/notosansrunic` at commit `cc75b7d0ac3515f034d1b9740edff62942ac7cf9`; upstream https://github.com/notofonts/runic (release NotoSansRunic-v2.002) | `615b6c1166a8c51816dc1536784acbf486547e3bed03dbfdd70910e10066793b` |

Licence files: `OFL-Marcellus.txt` (Marcellus SC), `OFL-Barlow.txt` (Barlow and Barlow
Condensed), `OFL-EBGaramond.txt` (EB Garamond), `OFL-NotoSansRunic.txt` (Noto Sans Runic).

## Why these files (M1C)

- **EB Garamond** sets the prose: subtitles, saga text, loading proverbs (SYS_UI §1.4). The faces are
  the upstream project's **static** TrueType instances, not the variable font Google Fonts now
  serves, because UE's font loader picks one face per file. Medium (500) is the subtitle weight.
  It covers the Old Norse letters the story uses: ð Ð þ Þ ǫ Ǫ æ Æ ø Ø á é í ó ú ý (checked).
- **Noto Sans Runic** is used only on runestone lore entries, for real Younger Futhark
  transliterations (SYS_UI §1.2 rule 1: runes are never fake). It covers U+16A0 to U+16F0 in full
  (81 of 81 code points checked). It has no ǫ, which it never needs.
- Every composite font falls back to EB Garamond for Latin Extended and to Noto Sans Runic for
  U+16A0 to U+16FF (IMPL_M1C §4.2). A missing EB Garamond falls back to Barlow and is logged once.

## How the new files were checked (2026-11-30)

Downloaded into a new, empty scratch directory, then for each TTF: the first four bytes are
`00 01 00 00` (TrueType), PIL `ImageFont.truetype` opens it, fontTools reads it, it is static (no
`fvar` table) with `glyf` outlines, and its `cmap` covers the characters listed above. Only then
were the files copied here. The Barlow and Marcellus files predate this record: their hashes
were taken from the files already in the repository.

## Credits line (also in Content/UI/Credits.json)

- Marcellus SC by Brian J. Bonislawsky (Astigmatic), SIL Open Font License 1.1
- Barlow and Barlow Condensed by Jeremy Tribby, SIL Open Font License 1.1
- EB Garamond by Georg Duffner and Octavio Pardo, SIL Open Font License 1.1
- Noto Sans Runic by the Noto Project Authors, SIL Open Font License 1.1
