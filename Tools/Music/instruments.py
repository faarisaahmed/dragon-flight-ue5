"""The GESTR instrument roster (MUSIC.md section 6).

Each roster entry names the sample sources per articulation, how dynamics
work (continuous layer crossfade or velocity), section building (unison
copies), track-level colour processing, the written range from MUSIC.md
section 6.4 and stage placement for the mixer.

Paths are relative to Data/Downloads/MusicSamples/.
"""
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import pitch as P
import sampler as S

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
LIB = os.path.join(ROOT, 'Data', 'Downloads', 'MusicSamples')

VS = 'VSCO2CE/'
SSO = 'SSO/Sonatina Symphonic Orchestra/'
SSOS = SSO + 'Strings - Performance/'
SSOW = SSO + 'Woodwinds - Performance/'
SSOB = SSO + 'Brass - Performance/'
BV = '_built/VCSL/'
BS = '_built/VSCO/'
BI = '_built/Iowa/'
BVX = '_built/VocalSet/'
KC = 'Karoryfer_BigcatCello/Programs/'
KH = 'Karoryfer_HorsePulse/Programs/'
KT = 'Karoryfer_WarTuba/Programs/'
EW = 'EtherealwindsHarpCE/lib/'


def n(name):
    return P.name_to_midi(name)


@dataclass
class Source:
    sfz: str
    gain_db: float = 0.0
    cc: Optional[Dict[int, int]] = None
    keys: Optional[Tuple[int, int]] = None      # only play this layer within these keys
    region_filter: Optional[object] = None
    tune_cents: float = 0.0
    level_mode: Optional[str] = 'anomaly'   # 'anomaly' | 'full' | None
    octave_shift: Optional[int] = None      # known library-wide octave offset of the key map (None = measure)


@dataclass
class Art:
    sources: List[Source]
    kind: str = 'sustain'          # sustain | short | oneshot | perc
    xfade: bool = True             # continuous layer crossfade from the dynamics curve
    dyn_range_db: Optional[float] = None   # level change over dynamics 0..127 (layers are level-matched);
                                            # default 18 dB for sustains, 24 dB for shorts/one-shots/percussion
    release: Optional[float] = None
    legato: bool = False           # legato transitions allowed
    max_stretch: int = 3           # warn above this distance (semitones) from a root
    decay_t60: Optional[float] = None   # force exponential decay (lyre)
    gain_db: float = 0.0
    latency_comp: bool = True
    pitched: bool = True           # verify/test pitch (False for col legno, unpitched percussion)
    range: Optional[Tuple[int, int]] = None   # articulation sub-range (e.g. one string)

    def __post_init__(self):
        if self.dyn_range_db is None:
            self.dyn_range_db = 18.0 if self.kind == 'sustain' else 24.0


@dataclass
class Instrument:
    name: str
    label: str
    family: str
    range: Tuple[int, int]
    arts: Dict[str, Art]
    stage: str
    copies: List[Tuple[float, float, float, int]] = field(default_factory=lambda: [(0.0, 0.0, 0.0, 0)])
    # (detune cents, delay ms, gain dB, rr offset) per unison player
    fx: List[str] = field(default_factory=list)
    hpf: float = 30.0
    bell: bool = False
    sso: bool = False
    notes: str = ''
    level_db: float = 0.0          # orchestral balance offset after calibration
    brightness: bool = True        # dynamics-driven low-pass blend (pp darker)
    rules: Dict[str, object] = field(default_factory=dict)


def _no_fx(pr):
    return '/fx/' not in pr.sample.replace('\\', '/')


def _chorus_soft(pr):
    # SSO Mixed Chorus has two crossfaded groups; keep the soft ('xfout') one
    return pr.src.get('xfout_locc1') is not None


_SLICE_SHAPE = {}


def _iowa_clean(pr, max_db=6.0):
    """Drop Iowa chromatic-scale slices whose level 0.08-0.8 s in differs from
    the sustain (0.8-2.5 s) by more than max_db.  29 of the 137 violin arco
    slices differ by > 4 dB (mis-cut: a loud head then a 10-18 dB drop, mostly
    the mf E-string slices C6-G6, or a pp slice that starts 10-20 dB weak).
    The level analysis measures the head, so those notes render 4-7 dB off
    their neighbours.  The sampler falls back to the nearest velocity layer
    for a dropped region (every key A3-A6 keeps at least one layer)."""
    import numpy as np
    import soundfile as sf
    path = pr.sample if os.path.isabs(pr.sample) else os.path.join(os.path.dirname(pr.src_file), pr.sample) \
        if getattr(pr, 'src_file', None) else pr.sample
    d = _SLICE_SHAPE.get(path)
    if d is None:
        try:
            x, sr = sf.read(path, always_2d=True, dtype='float32')
        except (OSError, RuntimeError):
            return True
        m = x.mean(axis=1).astype(np.float64)

        def lv(a, b):
            seg = m[int(a * sr):int(b * sr)]
            return 10 * np.log10(np.mean(seg ** 2) + 1e-20) if len(seg) > sr // 10 else None
        h, t = lv(0.08, 0.8), lv(0.8, 2.5)
        d = abs(h - t) if (h is not None and t is not None) else 0.0
        _SLICE_SHAPE[path] = d
    return d <= max_db


STR_COPIES_SMALL = [(0.0, 0.0, 0.0, 0)]
BASS_COPIES = [(0.0, 0.0, 0.0, 0), (-6.0, 14.0, -1.5, 1), (5.0, 23.0, -2.0, 2)]
HORN4 = [(0.0, 0.0, 0.0, 0), (4.0, 12.0, -1.0, 1), (-5.0, 21.0, -1.5, 2), (7.0, 9.0, -2.0, 3)]
HORN2 = [(0.0, 0.0, 0.0, 0), (-5.0, 15.0, -1.0, 1)]
# six different singers per choir part: static detune +-4..11 c, onsets spread 12-37 ms
CHOIR6 = [(0.0, 0.0, 0.0, 0), (-7.0, 18.0, -0.5, 1), (8.0, 31.0, -1.0, 2), (-11.0, 12.0, -1.0, 3),
          (5.0, 37.0, -1.5, 4), (-4.0, 25.0, -1.5, 5)]
DRONE3 = [(0.0, 0.0, 0.0, 0), (-6.0, 22.0, -1.0, 1), (7.0, 35.0, -1.5, 2)]


def roster():
    R = {}

    def add(i):
        R[i.name] = i

    # ------------------------------------------------------------ folk identity
    add(Instrument(
        'hardanger', 'Hardanger-style fiddle', 'folk', (n('A3'), n('A6')),
        {'sus': Art([Source(BI + 'Violin_arco.sfz')], legato=True, xfade=False, dyn_range_db=16, max_stretch=1),
         # opt-in: the same map without the mis-cut slices (see _iowa_clean); level-even across keys
         'sus_clean': Art([Source(BI + 'Violin_arco.sfz', region_filter=_iowa_clean)], legato=True, xfade=False,
                          dyn_range_db=16, max_stretch=1),
         'sulG': Art([Source(BI + 'Violin_sulG.sfz')], legato=True, xfade=False, dyn_range_db=16, max_stretch=1,
                     range=(n('A3'), n('D6'))),
         'sulD': Art([Source(BI + 'Violin_sulD.sfz')], legato=True, xfade=False, dyn_range_db=16, max_stretch=1,
                     range=(n('D4'), n('G6'))),
         'sulA': Art([Source(BI + 'Violin_sulA.sfz')], legato=True, xfade=False, dyn_range_db=16, max_stretch=1,
                     range=(n('A4'), n('A6'))),
         'sulE': Art([Source(BI + 'Violin_sulE.sfz')], legato=True, xfade=False, dyn_range_db=16, max_stretch=1,
                     range=(n('E5'), n('A6'))),
         'pizz': Art([Source(VS + 'SViolinPizz.sfz')], kind='short', xfade=False)},
        stage='hardanger', fx=['hardanger_body', 'sympathetic'], hpf=180,
        notes='Iowa MIS violin (non-vibrato, 24/96, anechoic) + modal sympathetic-string bank; '
              'tuning A3-D4-A4-E5 is a score convention (double stops on open strings).',
        rules={'no_vibrato': True}))
    add(Instrument(
        'lyre', 'Lyre (six-string, plucked)', 'folk', (n('C3'), n('D5')),
        {'pluck': Art([Source(EW + 'Harp_Normal.sfz')], kind='oneshot', xfade=False, decay_t60=1.8, max_stretch=1),
         'damped': Art([Source(KH + '05-soft_scrape.sfz', region_filter=_no_fx)], kind='oneshot', xfade=False,
                       pitched=False)},
        stage='lyre', fx=['lyre_body'], hpf=110,
        notes='Etherealwinds Celtic harp with forced exponential decay and lyre body EQ.',
        rules={'max_pitch_classes': 7, 'max_ringing': 3}))
    add(Instrument(
        'harp', 'Clarsach-style harp', 'folk', (n('C2'), n('C6')),
        {'pluck': Art([Source(EW + 'Harp_Normal.sfz'),
                       Source(BV + 'PsalteryPluck.sfz', gain_db=-12, keys=(n('A4'), n('G6')))],
                      kind='oneshot', xfade=False, max_stretch=1),
         'concert': Art([Source(BV + 'ConcertHarp.sfz')], kind='oneshot', xfade=False, max_stretch=2)},
        stage='harp', hpf=40,
        notes='Etherealwinds Harp II CE (CC BY 4.0) with a VCSL plucked-psaltery layer at -12 dB for a wire-like edge.'))
    add(Instrument(
        'lowflute', 'Low wooden flute (flute, low register, non-vib)', 'folk', (n('D4'), n('A6')),
        {'sus': Art([Source(VS + 'FluteSusNV.sfz')], legato=True, dyn_range_db=16),
         'stac': Art([Source(VS + 'FluteStac.sfz')], kind='short', xfade=False, range=(n('F4'), n('A6')))},
        stage='lowflute', fx=['breath'], hpf=200,
        notes='VSCO flute non-vibrato plus a synthesised breath-noise layer. Upgrade: Pianobook Low Whistle (user download).'))
    add(Instrument(
        'altoflute', 'Alto flute', 'woodwind', (n('A3'), n('D6')),
        {'sus': Art([Source(SSOW + 'Alto Flute Solo Sustain (looped).sfz')], legato=True, dyn_range_db=20),
         'stac': Art([Source(SSOW + 'Alto Flute Solo Staccato.sfz')], kind='short', xfade=False)},
        stage='flute', fx=['breath'], hpf=150, sso=True))
    add(Instrument(
        'recorder_t', 'Tenor recorder (bone-flute stand-in)', 'folk', (n('C4') - 2, n('D6')),
        {'sus': Art([Source(BV + 'TenorRecorderSustain.sfz')], legato=True, dyn_range_db=14),
         'stac': Art([Source(BV + 'TenorRecorderStaccato.sfz')], kind='short', xfade=False)},
        stage='lowflute', fx=['breath'], hpf=200))
    add(Instrument(
        'framedrum', 'Frame drum', 'perc', (36, 42),
        {'hit': Art([Source(BV + 'FrameDrum.sfz', level_mode=None)], kind='perc', xfade=False)},
        stage='framedrum', fx=['rr_augment'], hpf=40,
        notes='Keys: 36 large open, 37 large muted, 38 large hand, 40 small open, 41 small muted, 42 small hand.'))
    add(Instrument(
        'horsehair', 'Horsehair plucks (bass tagelharpa)', 'folk', (n('D2'), n('G#5')),
        {'pluck': Art([Source(KH + '03-pluck.sfz', region_filter=_no_fx)], kind='oneshot', xfade=False, pitched=False),
         'scrape': Art([Source(KH + '04-scrape.sfz', region_filter=_no_fx)], kind='oneshot', xfade=False, pitched=False),
         'softscrape': Art([Source(KH + '05-soft_scrape.sfz', region_filter=_no_fx)], kind='oneshot', xfade=False,
                           pitched=False),
         'nail': Art([Source(KH + '06-nail.sfz', region_filter=_no_fx)], kind='oneshot', xfade=False, pitched=False)},
        stage='horsehair', hpf=50))
    add(Instrument(
        'psaltery', 'Bowed psaltery', 'folk', (n('A4'), n('G6')),
        {'bow': Art([Source(BV + 'PsalteryLongBow.sfz')], dyn_range_db=16, max_stretch=1),
         'spic': Art([Source(BV + 'PsalterySpiccato.sfz')], kind='oneshot', xfade=False, max_stretch=1),
         'pluck': Art([Source(BV + 'PsalteryPluck.sfz')], kind='oneshot', xfade=False, max_stretch=1)},
        stage='psaltery', hpf=150, rules={'stretch_cap': 1}))
    add(Instrument(
        'glasses', 'Wine glasses', 'folk', (n('C5'), n('F6')),
        {'slow': Art([Source(BV + 'WineGlassesSlow.sfz')], dyn_range_db=14, max_stretch=3),
         'fast': Art([Source(BV + 'WineGlassesFast.sfz')], dyn_range_db=14, max_stretch=3)},
        stage='glasses', hpf=200, notes='Only D#5, F#5, A#5, D6 are sampled (sounding pitch): stretch up to 3 semitones.'))
    add(Instrument(
        'chimes', 'Hand chimes', 'folk', (n('A#3'), n('D7')),
        {'hit': Art([Source(BV + 'HandChimes.sfz')], kind='oneshot', xfade=False)},
        stage='glasses', hpf=150, bell=True))
    add(Instrument(
        'oceandrum', 'Ocean drum', 'perc', (36, 36),
        {'wash': Art([Source(BV + 'OceanDrum.sfz')], dyn_range_db=18)},
        stage='perc', hpf=60))
    add(Instrument(
        'tagelharpa', 'Bowed lyre colour (tagelharpa)', 'folk', (n('C3'), n('D5')),
        {'sus': Art([Source(BI + 'Viola_sulC.sfz', keys=(n('C3'), n('F#3'))),
                     Source(BI + 'Viola_sulG.sfz', keys=(n('G3'), n('C#4'))),
                     Source(BI + 'Viola_sulD.sfz', keys=(n('D4'), n('G#4'))),
                     Source(BI + 'Viola_sulA.sfz', keys=(n('A4'), n('D5')))], legato=True, xfade=False, dyn_range_db=14,
                    max_stretch=1)},
        stage='tagelharpa', fx=['rasp', 'sul_pont'], hpf=90,
        notes='Iowa viola non-vibrato with horsehair rasp noise and sul-ponticello EQ. Upgrade: Pianobook Jouhikko.'))

    # ------------------------------------------------------------ strings
    for name, lab, stage, sus, trem, spic, pizz, sso_sus, sso_harm, sso_legno, rng in (
        ('vln1', 'Violins I', 'vln1', 'ViolinEnsSusVib', 'ViolinEnsTrem', 'ViolinEnsSpic', 'ViolinEnsPizz',
         '1st Violins Sustain', '1st Violins Harmonics', '1st Violins Col Legno', (n('G3'), n('C7'))),
        ('vln2', 'Violins II', 'vln2', 'ViolinEnsSusVib', 'ViolinEnsTrem', 'ViolinEnsSpic', 'ViolinEnsPizz',
         '2nd Violins Sustain', '2nd Violins Harmonics', '2nd Violins Col Legno', (n('G3'), n('C7'))),
        ('vla', 'Violas', 'vla', 'ViolaEnsSusVib', 'ViolaEnsTrem', 'ViolaEnsSpic', 'ViolaEnsPizz',
         'Violas Sustain', 'Violas Harmonics', 'Violas Col Legno', (n('C3'), n('E6'))),
        ('vc', 'Cellos', 'vc', 'CelloEnsSusVib', 'CelloEnsTrem', 'CelloEnsSpic', 'CelloEnsPizz',
         'Celli Sustain', 'Celli Harmonics', 'Celli Col Legno', (n('C2'), n('A5'))),
    ):
        add(Instrument(
            name, lab, 'strings', rng,
            {'sus': Art([Source(VS + sus + '.sfz'), Source(SSOS + sso_sus + '.sfz', gain_db=-9)], legato=True,
                        dyn_range_db=20),
             'sus_solo_layer': Art([Source(VS + sus + '.sfz')], legato=True, dyn_range_db=20),
             'trem': Art([Source(VS + trem + '.sfz')], dyn_range_db=20),
             'spic': Art([Source(VS + spic + '.sfz')], kind='short', xfade=False),
             'pizz': Art([Source(VS + pizz + '.sfz')], kind='short', xfade=False),
             # SSO harmonics are keyed by the fingered note and sound two octaves up (every sample
             # of all four sections measures 3.97-4.05 x its file name's pitch): shift the map +2 oct
             'harm': Art([Source(SSOS + sso_harm + '.sfz', octave_shift=2)], dyn_range_db=16),
             'legno': Art([Source(SSOS + sso_legno + '.sfz')], kind='short', xfade=False, pitched=False),
             # col legno built on CC0 VSCO soft spiccato (forced short decay; score adds a high-pass),
             # SSO col legno 9 dB under for the wood: SSO stays a buried layer (MUSIC.md 6.1)
             'legno_v': Art([Source(VS + spic + '.sfz'), Source(SSOS + sso_legno + '.sfz', gain_db=-9)],
                            kind='short', xfade=False, pitched=False, decay_t60=0.3)},
            stage=stage, hpf={'vln1': 150, 'vln2': 150, 'vla': 110, 'vc': 45}[name], sso=True,
            notes='VSCO 2 CE chamber section, SSO section layered 9 dB under for size; harmonics and col legno from SSO.'))
    add(Instrument(
        'cb', 'Basses', 'strings', (n('E1'), n('G3')),
        {'sus': Art([Source(VS + 'ContrabassSusNV.sfz'), Source(SSOS + 'Basses Sustain.sfz', gain_db=-8)],
                    legato=True, dyn_range_db=20),
         'susvib': Art([Source(VS + 'ContrabassSusVB.sfz'), Source(SSOS + 'Basses Sustain.sfz', gain_db=-8)],
                       legato=True, dyn_range_db=20),
         'trem': Art([Source(VS + 'ContrabassTrem.sfz')], dyn_range_db=20),
         'spic': Art([Source(VS + 'ContrabassSpic.sfz')], kind='short', xfade=False),
         'pizz': Art([Source(VS + 'ContrabassPizz.sfz')], kind='short', xfade=False),
         'harm': Art([Source(SSOS + 'Bass Solo Harmonics.sfz')], dyn_range_db=16, range=(n('C3'), n('E3'))),
         'legno': Art([Source(SSOS + 'Basses Col Legno.sfz')], kind='short', xfade=False, pitched=False)},
        stage='cb', copies=BASS_COPIES, hpf=28, sso=True,
        notes='VSCO solo contrabass tripled (detune +-6 c, 14/23 ms offsets, rotated round robins) + SSO basses 8 dB under.'))
    add(Instrument(
        'vc_solo', 'Solo cello', 'strings', (n('C2'), n('A5')),
        {'sus': Art([Source(KC + 'vc_arco_sus_map.sfz', cc={107: 0})], legato=True, xfade=False, dyn_range_db=16),
         'stac': Art([Source(KC + 'vc_arco_staccato_map.sfz', cc={107: 70})], kind='short', xfade=False),
         'marc': Art([Source(KC + 'vc_arco_marcato_map.sfz', cc={107: 30})], kind='short', xfade=False),
         'pizz': Art([Source(KC + 'vc_pizz_basic.sfz', cc={107: 0})], kind='short', xfade=False,
                     range=(n('C2'), n('G5')))},
        stage='vc_solo', hpf=45, notes='Karoryfer x bigcat cello (CC0), 4 dynamic layers.'))
    add(Instrument(
        'vla_solo', 'Solo viola (Ylva; non-vibrato)', 'strings', (n('C3'), n('E6')),
        {'sus': Art([Source(BI + 'Viola_arco.sfz')], legato=True, xfade=False, dyn_range_db=16, max_stretch=1)},
        stage='vla_solo', hpf=110, notes='Iowa MIS viola, non-vibrato, close and dry.', rules={'no_vibrato': True}))
    # non-vibrato desks for halos and drones (MUSIC.md 1.3: divided strings in harmonics or sul tasto):
    # the Iowa cellist without the mis-cut slices, three desks built from unison copies; the score
    # darkens them further (track EQ) for sul tasto.  (The Iowa viola slices were tried and rejected:
    # 15-25 dB head/sustain jumps and several near-silent slices.)
    add(Instrument(
        'vc_nv', 'Cellos, non-vibrato (3 desks)', 'strings', (n('C2'), n('A5')),
        {'sus': Art([Source(BI + 'Cello_arco.sfz', region_filter=_iowa_clean)], legato=True, xfade=False,
                    dyn_range_db=16, max_stretch=1)},
        stage='vc', copies=DRONE3, hpf=45, rules={'no_vibrato': True},
        notes='Iowa MIS cello arco non-vibrato (mis-cut slices dropped), tripled with detune/offsets.'))
    add(Instrument(
        'vln_nv', 'Violins, non-vibrato (3 desks)', 'strings', (n('G3'), n('C7')),
        {'sus': Art([Source(BI + 'Violin_arco.sfz', region_filter=_iowa_clean)], legato=True, xfade=False,
                    dyn_range_db=16, max_stretch=1)},
        stage='vln2', copies=DRONE3, hpf=150, rules={'no_vibrato': True},
        notes='Iowa MIS violin arco non-vibrato (mis-cut slices dropped), tripled with detune/offsets: '
              'halos and sul tasto pads (MUSIC.md 1.3), not a section melody.'))
    add(Instrument(
        'vln_solo', 'Solo violin (vibrato)', 'strings', (n('G3'), n('C7')),
        {'sus': Art([Source(VS + 'SViolinVib.sfz')], legato=True, dyn_range_db=16),
         'trem': Art([Source(VS + 'SViolinTrem.sfz')]),
         'spic': Art([Source(VS + 'SViolinSpic.sfz')], kind='short', xfade=False),
         'pizz': Art([Source(VS + 'SViolinPizz.sfz')], kind='short', xfade=False)},
        stage='vln1', hpf=150))

    # ------------------------------------------------------------ brass
    add(Instrument(
        'hn', 'Horns in F (a4)', 'brass', (n('B1'), n('F5')),
        {'sus': Art([Source(VS + 'FHornSus.sfz'), Source(SSOB + 'Horns Sustain.sfz', gain_db=-10)], legato=True,
                    dyn_range_db=22),
         'stac': Art([Source(VS + 'FHornStac.sfz')], kind='short', xfade=False),
         'mute': Art([Source(VS + 'FHornMute.sfz')], legato=True, dyn_range_db=18, range=(n('A#2'), n('F5')))},
        stage='hn', copies=HORN4, hpf=60, sso=True,
        notes='VSCO F horn x4 de-correlated copies (+-4..7 c, 9-21 ms), SSO horns 10 dB under.'))
    add(Instrument(
        'hn1', 'Horn (solo)', 'brass', (n('B1'), n('F5')),
        {'sus': Art([Source(VS + 'FHornSus.sfz')], legato=True, dyn_range_db=22),
         'stac': Art([Source(VS + 'FHornStac.sfz')], kind='short', xfade=False),
         'mute': Art([Source(VS + 'FHornMute.sfz')], legato=True, dyn_range_db=18)},
        stage='hn', hpf=60))
    add(Instrument(
        'tbn', 'Trombones (a2)', 'brass', (n('E2'), n('F4')),
        {'sus': Art([Source(VS + 'TromboneSus.sfz')], legato=True, dyn_range_db=22),
         'stac': Art([Source(VS + 'TromboneStac.sfz')], kind='short', xfade=False)},
        stage='tbn', copies=HORN2, hpf=60))
    add(Instrument(
        'btbn', 'Bass trombone', 'brass', (n('A#1'), n('F4')),
        {'sus': Art([Source(SSOB + 'Bass Trombone Solo Sustain (looped).sfz')], legato=True, dyn_range_db=22),
         'stac': Art([Source(SSOB + 'Bass Trombone Solo Staccato.sfz')], kind='short', xfade=False)},
        stage='tbn', hpf=40, sso=True))
    add(Instrument(
        'btbn_v', 'Bass trombone (VSCO trombone, low register)', 'brass', (n('A#1'), n('F4')),
        {'sus': Art([Source(VS + 'TromboneSus.sfz')], legato=True, dyn_range_db=22),
         'stac': Art([Source(VS + 'TromboneStac.sfz')], kind='short', xfade=False)},
        stage='tbn', hpf=40,
        notes='CC0 alternative to the SSO bass trombone: VSCO TromboneSus is sampled down to Bb1.'))
    add(Instrument(
        'tba', 'Tuba', 'brass', (n('D1'), n('F3')),
        {'sus': Art([Source(VS + 'TubaSus.sfz')], legato=True, dyn_range_db=22),
         'stac': Art([Source(VS + 'TubaStac.sfz')], kind='short', xfade=False)},
        stage='tba', hpf=28))
    add(Instrument(
        'tpt', 'Trumpets (a2; the Levy only)', 'brass', (n('F#3'), n('C6')),
        {'sus': Art([Source(VS + 'TrumpetSus.sfz')], legato=True, dyn_range_db=22),
         'stac': Art([Source(VS + 'TrumpetStac.sfz')], kind='short', xfade=False),
         'mute': Art([Source(VS + 'TrumpetStraightMuteSus.sfz')], legato=True, dyn_range_db=18)},
        stage='tpt', copies=HORN2, hpf=120))

    # ------------------------------------------------------------ woodwinds
    add(Instrument(
        'fl', 'Flute', 'woodwind', (n('C4'), n('C7')),
        {'sus': Art([Source(VS + 'FluteSusNV.sfz')], legato=True, dyn_range_db=18),
         'susvib': Art([Source(VS + 'FluteSusVib.sfz')], legato=True, dyn_range_db=18),
         'stac': Art([Source(VS + 'FluteStac.sfz')], kind='short', xfade=False)},
        stage='flute', hpf=200))
    add(Instrument(
        'cl', 'Clarinet', 'woodwind', (n('D3'), n('A#6')),
        {'sus': Art([Source(VS + 'ClarinetSus.sfz')], legato=True, dyn_range_db=20),
         'stac': Art([Source(VS + 'ClarinetStac.sfz')], kind='short', xfade=False)},
        stage='clarinet', hpf=120))
    add(Instrument(
        'bcl', 'Bass clarinet', 'woodwind', (n('D2'), n('D5')),
        {'sus': Art([Source(SSOW + 'Bass Clarinet Solo Sustain (looped).sfz')], legato=True, dyn_range_db=20),
         'stac': Art([Source(SSOW + 'Bass Clarinet Solo Staccato.sfz')], kind='short', xfade=False)},
        stage='clarinet', hpf=50, sso=True))
    add(Instrument(
        'ob', 'Oboe', 'woodwind', (n('A#3'), n('A6')),
        {'sus': Art([Source(VS + 'OboeSusNV.sfz')], legato=True, dyn_range_db=18),
         'stac': Art([Source(VS + 'OboeStac.sfz')], kind='short', xfade=False)},
        stage='oboe', hpf=180))
    add(Instrument(
        'bsn', 'Bassoon', 'woodwind', (n('A#1'), n('E5')),
        {'sus': Art([Source(VS + 'BassoonSus.sfz')], legato=True, dyn_range_db=18),
         'stac': Art([Source(VS + 'BassoonStac.sfz')], kind='short', xfade=False)},
        stage='bassoon', hpf=50))

    # ------------------------------------------------------------ percussion
    add(Instrument(
        'timp', 'Timpani', 'perc', (n('C2'), n('C4')),
        {'hit': Art([Source(VS + 'Timpani.sfz')], kind='perc', xfade=False, max_stretch=4, pitched=False),
         'roll': Art([Source(VS + 'TimpaniRolls.sfz')], dyn_range_db=22, max_stretch=4, pitched=False)},
        stage='timp', hpf=30))
    add(Instrument(
        'bd', 'Bass drum', 'perc', (36, 41),
        {'hit': Art([Source(BS + 'BassDrum.sfz', keys=(36, 36), level_mode=None),
                     Source(BV + 'BassDrum2.sfz', gain_db=-4, level_mode=None)], kind='perc', xfade=False),
         'roll': Art([Source(BV + 'BassDrum2.sfz', keys=(38, 38), level_mode=None)], kind='sustain', dyn_range_db=22,
                     xfade=False, range=(38, 38))},
        stage='perc', hpf=25,
        notes='36 hit (VSCO 7 layers x2 RR + VCSL), 38 roll (VCSL, with release tail), 39 rubs, 40/41 crescendos.'))
    add(Instrument(
        'snare_rope', 'Rope-tension snare (the Levy only)', 'perc', (37, 41),
        {'hit': Art([Source(BV + 'RopeSnare.sfz', level_mode=None)], kind='perc', xfade=False)},
        stage='perc', hpf=80))
    add(Instrument(
        'ratchet', "Frame crank-ratchet (the Tithe's rope)", 'perc', (36, 38),
        {'hit': Art([Source(BV + 'Ratchet.sfz', level_mode=None)], kind='perc', xfade=False)},
        stage='perc', hpf=150))
    add(Instrument(
        'tubular', 'Tubular bells (Peace ending only)', 'perc', (n('A#3'), n('G5')),
        {'hit': Art([Source(BV + 'TubularBells.sfz')], kind='oneshot', xfade=False, pitched=False)},
        stage='perc', hpf=100, bell=True))
    add(Instrument(
        'glock', 'Glockenspiel', 'perc', (n('E5'), n('D#8')),
        {'hit': Art([Source(BV + 'Glockenspiel.sfz')], kind='oneshot', xfade=False, pitched=False)},
        stage='perc', hpf=300, bell=True))
    add(Instrument(
        'gong', 'Gong', 'perc', (36, 37),
        {'hit': Art([Source(BS + 'Gong.sfz', level_mode=None)], kind='perc', xfade=False)},
        stage='perc', hpf=25))
    add(Instrument(
        'suscym', 'Suspended cymbal', 'perc', (36, 40),
        {'hit': Art([Source(BS + 'SusCymbal.sfz', level_mode=None)], kind='perc', xfade=False)},
        stage='perc', hpf=200, notes='36 hit, 37 bowed, 38-40 crescendo swells (short/medium/long).'))

    # ------------------------------------------------------------ voices (VocalSet-built; see build_vocalset.py)
    for name, lab, part, rng in (('kulning', 'Kulning (far female call; glide above A5 with pitch_curve)', 'female_high', (n('A4'), n('A5'))),
                                 ('choir_s', 'Choir sopranos', 'soprano', (n('C4'), n('A5'))),
                                 ('choir_a', 'Choir altos', 'alto', (n('A#3'), n('D5'))),
                                 ('choir_t', 'Choir tenors', 'tenor', (n('C3'), n('A4'))),
                                 ('choir_b', 'Choir basses', 'bass', (n('E2'), n('D4'))),
                                 ('malevox', 'Low male drone voices', 'bass', (n('E2'), n('A3')))):
        add(Instrument(
            name, lab, 'voice', rng,
            {'ah': Art([Source(BVX + f'{part}_a.sfz', level_mode='full')], legato=True, xfade=False, dyn_range_db=16, max_stretch=2),
             'oh': Art([Source(BVX + f'{part}_o.sfz', level_mode='full')], legato=True, xfade=False, dyn_range_db=16, max_stretch=2),
             'oo': Art([Source(BVX + f'{part}_u.sfz', level_mode='full')], legato=True, xfade=False, dyn_range_db=16, max_stretch=2)},
            stage='kulning' if name == 'kulning' else ('choir' if name != 'malevox' else 'malevox'),
            copies=[(0.0, 0.0, 0.0, 0)] if name == 'kulning' else (DRONE3 if name == 'malevox' else CHOIR6),
            hpf=90, fx=['voice'], brightness=False,
            notes='Built from VocalSet (CC BY 4.0) singer long tones; ensemble parts stack different singers.'))
    add(Instrument(
        'chorus_pad', 'SSO chorus pad (buried only)', 'voice', (n('G2'), n('C6')),
        {'ah': Art([Source(SSO + 'Chorus - Performance/Mixed Chorus.sfz', region_filter=_chorus_soft)],
                   dyn_range_db=16)},
        stage='choir', hpf=90, sso=True))
    return R


_ROSTER = None
_LOADED = {}


def get_roster():
    global _ROSTER
    if _ROSTER is None:
        _ROSTER = roster()
    return _ROSTER


def get(name):
    return get_roster()[name]


UNPITCHED = {'framedrum', 'bd', 'snare_rope', 'ratchet', 'gong', 'suscym', 'oceandrum'}


def is_pitched(inst, art):
    return art.pitched and inst.name not in UNPITCHED


def load_source(src: Source, pitched=True):
    key = (src.sfz, tuple(sorted((src.cc or {}).items())), id(src.region_filter), src.tune_cents, src.level_mode,
           pitched, src.octave_shift)
    inst = _LOADED.get(key)
    if inst is None:
        inst = S.SFZInstrument(os.path.join(LIB, src.sfz), cc=src.cc, region_filter=src.region_filter,
                               tune_cents=src.tune_cents, level_mode=src.level_mode, verify_pitch=pitched,
                               octave_shift=src.octave_shift)
        _LOADED[key] = inst
    return inst


def available(name):
    """True if every source of every articulation exists on disk."""
    inst = get(name)
    for art in inst.arts.values():
        for s in art.sources:
            if not os.path.exists(os.path.join(LIB, s.sfz)):
                return False
    return True


def coverage(name, art_name):
    """Union of sampled key ranges and the roots for an articulation."""
    art = get(name).arts[art_name]
    lo, hi, roots = 127, 0, set()
    for s in art.sources:
        if s.keys:
            continue
        si = load_source(s, is_pitched(get(name), art))
        a, b = si.key_range()
        lo, hi = min(lo, a), max(hi, b)
        roots |= set(si.roots())
    return lo, hi, sorted(roots)
