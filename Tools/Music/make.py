"""One command to re-render and re-check every GESTR cue from source.

    Tools/Music/render_all.sh                 # every cue in Tools/Music/cues/
    Tools/Music/render_all.sh mus_title ...   # selected cue ids
    Tools/Music/render_all.sh --tests         # instrument chromatic/velocity tests
    Tools/Music/render_all.sh --jobs 3        # parallel cue renders (default 3)

Cue modules live in Tools/Music/cues/*.py and define build() returning a
Cue or a list of Cues.  Files starting with '_' are pipeline demos and are
rendered only when named explicitly or with --demos.
Outputs: Data/Downloads/MusicRenders/<cue>/ (deliver/ ogg/ png/ midi/),
Data/Downloads/MusicRenders/summary.json and Data/Audio/music.json.
"""
import argparse
import concurrent.futures as cf
import importlib.util
import json
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
RENDERS = os.path.join(ROOT, 'Data', 'Downloads', 'MusicRenders')
MUSIC_JSON = os.path.join(ROOT, 'Data', 'Audio', 'music.json')


BUILD_ERRORS = {}


def discover(demos=False, only=None):
    """Build every cue module (or only the file `only`).  A module that fails
    to build is reported in BUILD_ERRORS and skipped, so one broken cue never
    blocks the others."""
    cues = []
    d = os.path.join(HERE, 'cues')
    for fn in sorted(os.listdir(d)):
        if not fn.endswith('.py') or (fn.startswith('_') and not demos and fn != only):
            continue
        if fn.startswith('sketch_') and fn != only:
            continue                     # candidate sketches: rendered by sketch.py, never shipped
        if only is not None and fn != only:
            continue
        path = os.path.join(d, fn)
        try:
            spec = importlib.util.spec_from_file_location('cue_' + fn[:-3], path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            built = mod.build()
        except Exception:
            BUILD_ERRORS[fn] = traceback.format_exc()
            continue
        for c in (built if isinstance(built, (list, tuple)) else [built]):
            cues.append((fn, c))
    return cues


def _render_one(fn, cue_id, keep_float):
    import sampler as S
    S.STORE.max_bytes = 1_500_000_000
    import render as R
    import check as C
    import score as SC
    cues = dict((c.id, c) for f, c in discover(demos=True, only=fn))
    cue = cues[cue_id]
    t0 = time.time()
    meta = R.render_cue(cue, keep_float=keep_float)
    chk = C.check_cue(cue, meta)
    SC.export_midi(cue, os.path.join(RENDERS, cue.id, 'midi', cue.id))
    meta.pop('_segs', None)
    meta['check'] = chk
    with open(os.path.join(RENDERS, cue.id, 'report.json'), 'w') as fh:
        json.dump(meta, fh, indent=1, default=str)
    return cue_id, meta, time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cues', nargs='*')
    ap.add_argument('--tests', action='store_true')
    ap.add_argument('--demos', action='store_true')
    ap.add_argument('--jobs', type=int, default=3)
    ap.add_argument('--keep-float', action='store_true')
    a = ap.parse_args()
    if a.tests:
        import tests
        sys.exit(tests.main(a.cues))
    allc = discover(demos=True)
    for fn, tb in sorted(BUILD_ERRORS.items()):
        print(f'[FAIL] cues/{fn} does not build (skipped):\n{tb}')
    sel = [(f, c) for f, c in allc if (c.id in a.cues if a.cues else (a.demos or not f.startswith('_')))]
    if not sel:
        print('no cues selected')
        return 1
    prev = {}
    sp = os.path.join(RENDERS, 'summary.json')
    try:
        with open(sp) as fh:
            prev = json.load(fh).get('cues', {})
    except (OSError, ValueError):
        pass
    results = {}
    failures = 0 if a.cues else len(BUILD_ERRORS)   # an unbuildable cue fails a full run
    # warm the shared caches (sample analysis, calibration) serially per instrument first
    import perform as PF
    for f, c in sel:
        for tr in c.tracks:
            for art in {tr.art} | {n.art for n in tr.notes if n.art}:
                PF.get_calibration(tr.inst, art)
    with cf.ProcessPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        futs = {ex.submit(_render_one, f, c.id, a.keep_float): c.id for f, c in sel}
        for fu in cf.as_completed(futs):
            cid = futs[fu]
            try:
                cid, meta, dt = fu.result()
            except Exception:
                failures += 1
                print(f'[FAIL] {cid}\n{traceback.format_exc()}')
                results[cid] = {'error': traceback.format_exc()}
                continue
            chk = meta['check']
            same = prev.get(cid, {}).get('delivery_sha256') == chk['delivery_sha256']
            chk['identical_to_previous_render'] = same
            ne, nw = len(chk['errors']), len(chk['warnings'])
            failures += 1 if ne else 0
            print(f"[{'OK' if not ne else 'ERR'}] {cid}: {chk['lufs_i']} LUFS (target {chk['lufs_target']}), "
                  f"TP worst {max(chk['true_peak_combos'].values()):.2f} dBTP, {ne} errors, {nw} warnings, "
                  f"{dt:.0f} s{' (bit-identical to previous)' if same else ''}")
            for e in chk['errors'][:8]:
                print('    error:', e)
            for w in chk['warnings'][:5]:
                print('    warn: ', w)
            results[cid] = {k: chk[k] for k in ('lufs_i', 'lufs_target', 'true_peak_combos', 'errors', 'warnings',
                                                'delivery_sha256', 'identical_to_previous_render')}
            results[cid]['meta'] = {k: v for k, v in meta.items() if k not in ('check', 'tracks')}
    prev.update(results)
    os.makedirs(RENDERS, exist_ok=True)
    with open(sp, 'w') as fh:
        json.dump({'cues': prev, 'generated': time.strftime('%Y-%m-%d %H:%M:%S')}, fh, indent=1, default=str)
    write_music_json(prev)
    print(f'{len(sel)} cues, {failures} with errors. Summary: {os.path.relpath(sp, ROOT)}')
    return 1 if failures else 0


def write_music_json(results):
    """Runtime metadata for UDFMusicDirector (MUSIC.md 5.4)."""
    out = {'version': 1, 'sample_rate': 48000, 'cues': {}}
    for cid, r in sorted(results.items()):
        m = r.get('meta')
        if not m or 'test' in m.get('tags', []) or 'sketch' in m.get('tags', []):
            continue
        e = {k: m.get(k) for k in ('bpm', 'meter', 'bar_samples', 'category', 'act', 'loop_samples',
                                   'intro_samples', 'loop_bars', 'intro_bars', 'ending_bars', 'length_samples',
                                   'default_combo', 'combos', 'stems', 'gain_db', 'sections', 'endings',
                                   'section_change', 'variant')
             if m.get(k) is not None}
        e['files'] = {seg: {k: v['wav16'] for k, v in d.items() if k != 'png'} for seg, d in m.get('files', {}).items()}
        e['loudness'] = {'lufs_i': r.get('lufs_i'), 'true_peak': r.get('true_peak_combos')}
        if 'no_promo' in m.get('tags', []):
            # contains Sonatina (CC Sampling Plus) layers: never in trailers or promotional mixes (MUSIC.md 6.1)
            e['no_promo'] = True
        out['cues'][cid] = e
    os.makedirs(os.path.dirname(MUSIC_JSON), exist_ok=True)
    with open(MUSIC_JSON, 'w') as fh:
        json.dump(out, fh, indent=1, sort_keys=True)


if __name__ == '__main__':
    sys.exit(main())
