"""Download every sample library and impulse response the score uses.

    python3 -I Tools/Music/fetch_samples.py            # everything missing
    python3 -I Tools/Music/fetch_samples.py --list     # what would be fetched

Everything lands in Data/Downloads/MusicSamples/<library>/ (gitignored; the
repo is public and sample files are never committed).  Licences and credits:
Docs/Design/MUSIC_CREDITS.md.  Downloads are untrusted data: archives are
extracted by safe_unzip.py (no absolute paths, no '..', no symlinks) and
nothing inside them is ever executed.  Git clones are sparse, pinned to the
commits recorded below, and run with hooks disabled.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
LIB = os.path.join(ROOT, 'Data', 'Downloads', 'MusicSamples')
sys.path.insert(0, HERE)
from safe_unzip import safe_extract  # noqa: E402

GIT = [
    # dir, url, ref (branch), pinned commit, sparse patterns (non-cone)
    ('VSCO2CE', 'https://github.com/sgossner/VSCO-2-CE.git', 'SFZ', '6dd651d55dde97fd4028699be9d4481f26917891',
     ['/*', '!/Keys/', '!/Miscellania Raw/']),
    ('VCSL', 'https://github.com/sgossner/VCSL.git', 'master', 'c1ea7bcc3c7309650ab0da9d15c9cd1fbc4a4c7e',
     ['/LICENSE', '/README.md',
      '/Chordophones/Composite Chordophones/Concert Harp/', '/Chordophones/Composite Chordophones/Folk Harp/',
      '/Chordophones/Zithers/Psaltery, Bowed and Plucked/',
      '/Aerophones/Edge-blown Aerophones/Baroque Alto Recorder/',
      '/Aerophones/Edge-blown Aerophones/Baroque Bass Recorder/',
      '/Aerophones/Edge-blown Aerophones/Baroque Soprano Recorder/',
      '/Aerophones/Edge-blown Aerophones/Baroque Tenor Recorder/',
      '/Aerophones/Edge-blown Aerophones/Ocarina, Typical/',
      '/Idiophones/Friction Idiophones/Wine Glasses/', '/Idiophones/Struck Idiophones/Hand Chimes/',
      '/Idiophones/Struck Idiophones/Tubular Bells 1/', '/Idiophones/Struck Idiophones/Tubular Bells 2/',
      '/Idiophones/Struck Idiophones/Suspended Cymbal 1/', '/Idiophones/Struck Idiophones/Gong 1/',
      '/Idiophones/Struck Idiophones/Ratchet/', '/Idiophones/Struck Idiophones/Glockenspiel/',
      '/Membranophones/Other Membranophones/Ocean Drum/',
      '/Membranophones/Struck Membranophones/Bass Drum 2/', '/Membranophones/Struck Membranophones/Frame Drum/',
      '/Membranophones/Struck Membranophones/Snare Drum, Rope Tension/',
      '/Membranophones/Struck Membranophones/Timpani 2/']),
    ('SSO', 'https://github.com/peastman/sso.git', 'master', '32bbdb169aef636b8216029a2e056424ba7c2abb',
     ['/*', '!/Sonatina Symphonic Orchestra/Samples/Grand Piano/', '!/Sonatina Symphonic Orchestra/Samples/Organ/',
      '!/Sonatina Symphonic Orchestra/Samples/Harpsichord/', '!/Sonatina Symphonic Orchestra/Samples/Marimba/']),
    ('Karoryfer_BigcatCello', 'https://github.com/sfzinstruments/karoryfer-bigcat.cello.git', 'master',
     '6fd75fbfc1dbb3109bf26220ba1adea46188a18b', None),
    ('Karoryfer_WarTuba', 'https://github.com/sfzinstruments/karoryfer.war-tuba.git', 'master',
     '5b62dd6ef6b00281bb734769e44a63f5e013018a', None),
    ('Karoryfer_HorsePulse', 'https://github.com/sfzinstruments/Karoryfer.HorsePulse.git', 'master',
     '6f4749d54512d762098ca726a3cbd13444562904', None),
]

ARCHIVES = [
    # dir, url, file name, md5 or sha256 (None = record on first fetch), extract-to, member filter
    ('EtherealwindsHarpCE', 'https://versilian-studios.com/Distro/EWHarp2CE_SFZ-Raw.zip', 'EWHarp2CE_SFZ-Raw.zip',
     'sha256:18b78e3c309f5fb6097e1af04482f61a86bab5d9c4d2403f4adfa8bc684af578', 'lib', None),
    ('VocalSet', 'https://zenodo.org/api/records/1442513/files/VocalSet11.zip/content', 'VocalSet11.zip',
     'md5:0c09396242f946e7111ad7d8fc649b81', 'raw', ('FULL/', ('long_tones', 'scales'))),
    ('Voxengo', 'https://www.voxengo.com/files/impulses/IMreverbs.zip', 'voxengo_IMreverbs.zip',
     'sha256:712e6baeca7a0ed04934d84a1a2cdbb6501c63bd851c33588ad0d3de22390588', 'lib', None),
]

IOWA = 'https://theremin.music.uiowa.edu/sound%20files/MIS/Strings/'
IOWA_FILES = ['violin2012/Violin.arco.stereo.2496.zip', 'viola2012/Viola.arco.stereo.2496.zip',
              'cello2012/Cello.arco.stereo.1644.1.zip']
IOWA_SHA256 = {
    'Violin.arco.stereo.2496.zip': '9391be1a06fc4f0e0ff62113d0bd5d30b1fb7e3356ee019321edc35b4178c15a',
    'Viola.arco.stereo.2496.zip': 'c1e7da4061b5afe45e2e3017767ee79deee37059aa086d33a3e86bbeea84a546',
    'Cello.arco.stereo.1644.1.zip': 'c57715dab03a9e031566d5aa340fa8286683f34b8b69065d9ff045f5a1cce71b',
}
# theremin.music.uiowa.edu serves a chain ending at "Sectigo Public Server
# Authentication Root R46", which macOS 13's /etc/ssl/cert.pem lacks; the
# cross-signed R46 certificate (issued by trusted USERTrust/AAA roots) is
# fetched from Sectigo's own AIA URL so normal chain verification succeeds.
SECTIGO_R46_P7C = 'http://crt.sectigo.com/SectigoPublicServerAuthenticationRootR46.p7c'

OPENAIR = 'https://webfiles.york.ac.uk/OPENAIR/IRs/'
OPENAIR_FILES = [
    ('usina-del-arte-symphony-hall', 'mono/ir_posic2-pb_-_sfdc.wav', 'ir_posic2-pb_-_sfdc.wav'),
    ('usina-del-arte-symphony-hall', 'mono/ir_posic4-1erpiso_-_sfdc.wav', 'ir_posic4-1erpiso_-_sfdc.wav'),
    ('usina-del-arte-symphony-hall', 'mono/ir_stage_-_sfdc.wav', 'mono_ir_stage_-_sfdc.wav'),
    ('usina-del-arte-symphony-hall', 'b-format/ir_w_m5.s1.wav', 'b-format_ir_w_m5.s1.wav'),
    ('usina-del-arte-symphony-hall', 'b-format/ir_x_m5.s1.wav', 'b-format_ir_x_m5.s1.wav'),
    ('usina-del-arte-symphony-hall', 'b-format/ir_y_m5.s1.wav', 'b-format_ir_y_m5.s1.wav'),
    ('maes-howe', 'stereo/mh3_000_ortf_48k.wav', 'stereo_mh3_000_ortf_48k.wav'),
    ('st-patricks-church-patrington', 'stereo/ortf_s1r1.wav', 'stereo_ortf_s1r1.wav'),
    ('lady-chapel-st-albans-cathedral', 'stereo/stalbans_a_ortf.wav', 'stereo_stalbans_a_ortf.wav'),
    ('york-minster', 'stereo/minster1_000_ortf_48k.wav', 'stereo_minster1_000_ortf_48k.wav'),
    ('hamilton-mausoleum', 'stereo/hm2_000_ortf_48k.wav', 'stereo_hm2_000_ortf_48k.wav'),
    ('koli-national-park-winter', 'b-format/koli_snow_site1_1way_bformat.wav', 'b-format_koli_snow_site1_1way_bformat.wav'),
    ('creswell-crags', 'b-format/3_s_mainlevel_r_furtherin.wav', 'b-format_3_s_mainlevel_r_furtherin.wav'),
    ('creswell-crags', 'b-format/4_r_cragent_s_boathouse2.wav', 'b-format_4_r_cragent_s_boathouse2.wav'),
    ('jack-lyons-concert-hall-university-york', 'b-format/rir_jack_lyons_lp2_96k.wav',
     'b-format_rir_jack_lyons_lp2_96k.wav'),
]


def run(cmd, cwd=None):
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
    subprocess.run(cmd, cwd=cwd, check=True, env=env)


def git_fetch(d, url, ref, commit, sparse):
    dest = os.path.join(LIB, d)
    if os.path.exists(os.path.join(dest, '.source_commit')):
        return 'present'
    g = ['git', '-c', 'core.hooksPath=/dev/null', '-c', 'advice.detachedHead=false']
    run(g + ['clone', '--filter=blob:none', '--no-checkout', '--branch', ref, url, dest])
    if sparse:
        run(g + ['sparse-checkout', 'init', '--no-cone'], cwd=dest)
        with open(os.path.join(dest, '.git', 'info', 'sparse-checkout'), 'w') as fh:
            fh.write('\n'.join(sparse) + '\n')
    run(g + ['checkout', commit], cwd=dest)
    with open(os.path.join(dest, '.source_commit'), 'w') as fh:
        fh.write(commit + '\n')
    shutil.rmtree(os.path.join(dest, '.git'))   # keep only the files (saves ~half the space)
    return 'fetched'


def download(url, path, cafile=None):
    import ssl
    ctx = ssl.create_default_context(cafile=cafile) if cafile else None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.part'
    req = urllib.request.Request(url, headers={'User-Agent': 'music-pipeline-fetch'})
    with urllib.request.urlopen(req, context=ctx) as r, open(tmp, 'wb') as fh:
        shutil.copyfileobj(r, fh, 1 << 20)
    os.replace(tmp, path)


def digest(path, algo):
    h = hashlib.new(algo)
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def archive_fetch(d, url, name, check, sub, member_filter):
    dest = os.path.join(LIB, d)
    if os.path.isdir(os.path.join(dest, sub)):
        return 'present'
    arc = os.path.join(dest, '_archive', name)
    if not os.path.exists(arc):
        download(url, arc)
    if check:
        algo, want = check.split(':')
        got = digest(arc, algo)
        if got != want:
            raise RuntimeError(f'{name}: {algo} mismatch {got} != {want}')
    if member_filter:
        import zipfile
        prefix, folders = member_filter
        out = os.path.realpath(os.path.join(dest, sub))
        with zipfile.ZipFile(arc) as z:
            for info in z.infolist():
                nm = info.filename
                parts = nm.split('/')
                if not nm.startswith(prefix) or not nm.endswith('.wav') or '..' in parts or len(parts) < 3 \
                        or parts[2] not in folders:
                    continue
                t = os.path.realpath(os.path.join(out, nm))
                if not t.startswith(out + os.sep):
                    continue
                os.makedirs(os.path.dirname(t), exist_ok=True)
                with z.open(info) as s, open(t, 'wb') as o:
                    shutil.copyfileobj(s, o, 1 << 20)
    else:
        safe_extract(arc, os.path.join(dest, sub))
    return 'fetched'


def iowa_ca():
    """CA bundle = system roots + Sectigo R46 cross-certificates (see above)."""
    import ssl
    cad = os.path.join(LIB, 'IowaMIS', '_ca')
    os.makedirs(cad, exist_ok=True)
    pem = os.path.join(cad, 'bundle.pem')
    if os.path.exists(pem):
        return pem
    p7c = os.path.join(cad, 'r46.p7c')
    download(SECTIGO_R46_P7C, p7c)
    out = subprocess.run(['openssl', 'pkcs7', '-inform', 'DER', '-in', p7c, '-print_certs'], check=True,
                         capture_output=True, text=True).stdout
    sysca = ssl.get_default_verify_paths().cafile or '/etc/ssl/cert.pem'
    with open(sysca) as fh, open(pem, 'w') as o:
        o.write(fh.read())
        o.write('\n' + out)
    return pem


def iowa_fetch():
    dest = os.path.join(LIB, 'IowaMIS')
    if os.path.isdir(os.path.join(dest, 'raw')):
        return 'present'
    ca = iowa_ca()
    for f in IOWA_FILES:
        arc = os.path.join(dest, '_archive', os.path.basename(f))
        if not os.path.exists(arc):
            download(IOWA + f, arc, cafile=ca)
        if digest(arc, 'sha256') != IOWA_SHA256[os.path.basename(f)]:
            raise RuntimeError(f'{f}: sha256 mismatch')
        safe_extract(arc, os.path.join(dest, 'raw', os.path.basename(f)[:-4]))
    return 'fetched'


def openair_fetch():
    dest = os.path.join(LIB, 'OpenAIR')
    n = 0
    for space, src, name in OPENAIR_FILES:
        p = os.path.join(dest, space, name)
        if os.path.exists(p):
            continue
        download(OPENAIR + space + '/' + src, p)
        n += 1
    return f'{n} fetched'


def manifest():
    out = {}
    for d in sorted(os.listdir(LIB)):
        p = os.path.join(LIB, d)
        if not os.path.isdir(p) or d.startswith('_') or d == 'logs':
            continue
        size = 0
        files = 0
        for r, _, fs in os.walk(p):
            for f in fs:
                size += os.path.getsize(os.path.join(r, f))
                files += 1
        c = os.path.join(p, '.source_commit')
        out[d] = {'bytes': size, 'files': files,
                  'commit': open(c).read().strip() if os.path.exists(c) else None}
    with open(os.path.join(LIB, 'MANIFEST.json'), 'w') as fh:
        json.dump(out, fh, indent=1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--list', action='store_true')
    a = ap.parse_args()
    if a.list:
        for g in GIT:
            print('git    ', g[0], g[1], g[3])
        for ar in ARCHIVES:
            print('archive', ar[0], ar[1])
        for f in IOWA_FILES:
            print('iowa   ', IOWA + f)
        for s, src, _ in OPENAIR_FILES:
            print('openair', OPENAIR + s + '/' + src)
        return
    os.makedirs(LIB, exist_ok=True)
    for g in GIT:
        print(g[0], git_fetch(*g))
    for ar in ARCHIVES:
        print(ar[0], archive_fetch(*ar))
    print('IowaMIS', iowa_fetch())
    # archives are only needed until extracted (checksums above); free the space
    for d in ('EtherealwindsHarpCE', 'VocalSet', 'IowaMIS', 'Voxengo'):
        p = os.path.join(LIB, d, '_archive')
        if os.path.isdir(p):
            shutil.rmtree(p)
    print('OpenAIR', openair_fetch())
    m = manifest()
    print(json.dumps({k: round(v['bytes'] / 1e9, 3) for k, v in m.items()}, indent=1))


if __name__ == '__main__':
    main()
