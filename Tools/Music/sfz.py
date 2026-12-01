"""Minimal, strict SFZ parser for the GESTR music pipeline.

Handles what the libraries we use actually contain:
  * headers <control> <global> <master> <group> <region> (others ignored)
  * #define $VAR value, #include "file" (relative to the top-level file)
  * // and /* */ comments, values with spaces (sample paths), Windows backslashes
  * note names (c4 = 60, SFZ convention), octave_offset / note_offset
  * default_path

Returns a list of Region objects whose opcodes are the merged inheritance
chain (global < master < group < region).  Sample paths are resolved to
absolute paths.  Interpretation of opcodes is done by sampler.py.

Untrusted input: this only reads text; nothing in a library is executed.
"""
import os
import re

NOTE_RE = re.compile(r'^([a-gA-G])([#b]?)(-?\d+)$')
NOTE_BASE = {'c': 0, 'd': 2, 'e': 4, 'f': 5, 'g': 7, 'a': 9, 'b': 11}
KEY_OPCODES = {'lokey', 'hikey', 'key', 'pitch_keycenter', 'sw_lokey', 'sw_hikey',
               'sw_last', 'sw_default', 'sw_down', 'sw_up', 'sw_previous'}
HEADERS = ('control', 'global', 'master', 'group', 'region', 'curve', 'effect', 'midi', 'sample')


def note_to_midi(v, octave_offset=0, note_offset=0):
    v = v.strip()
    m = NOTE_RE.match(v)
    if m:
        n = NOTE_BASE[m.group(1).lower()] + {'#': 1, 'b': -1, '': 0}[m.group(2)]
        return (int(m.group(3)) + 1) * 12 + n + octave_offset * 12 + note_offset
    return int(float(v)) + octave_offset * 12 + note_offset


class Region:
    __slots__ = ('op', 'sfz_path', 'index')

    def __init__(self, op, sfz_path, index):
        self.op = op
        self.sfz_path = sfz_path
        self.index = index

    def get(self, k, d=None):
        return self.op.get(k, d)

    def f(self, k, d=0.0):
        v = self.op.get(k)
        if v is None:
            return d
        try:
            return float(v)
        except ValueError:
            return d

    def i(self, k, d=0):
        v = self.op.get(k)
        if v is None:
            return d
        try:
            return int(float(v))
        except ValueError:
            return d

    @property
    def sample(self):
        return self.op.get('sample')

    def __repr__(self):
        return f"Region({os.path.basename(self.sample or '?')} k{self.get('lokey')}-{self.get('hikey')} v{self.get('lovel')}-{self.get('hivel')})"


def _strip_comments(text):
    text = re.sub(r'/\*.*?\*/', ' ', text, flags=re.S)
    out = []
    for line in text.splitlines():
        # '//' starts a comment unless inside a path such as http:// (never in sfz)
        idx = line.find('//')
        if idx >= 0:
            line = line[:idx]
        out.append(line)
    return '\n'.join(out)


def _preprocess(path, defines, root_dir, depth=0):
    if depth > 16:
        raise ValueError('include depth exceeded at ' + path)
    with open(path, 'r', encoding='utf-8', errors='replace') as fh:
        text = _strip_comments(fh.read())
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith('#define'):
            parts = s.split(None, 2)
            if len(parts) == 3:
                defines[parts[1]] = parts[2].strip()
            continue
        if s.startswith('#include'):
            m = re.search(r'"([^"]+)"', s)
            if m:
                inc = m.group(1).replace('\\', '/')
                for k in sorted(defines, key=len, reverse=True):
                    inc = inc.replace(k, defines[k])
                inc_path = os.path.normpath(os.path.join(root_dir, inc))
                if not os.path.exists(inc_path):
                    inc_path = os.path.normpath(os.path.join(os.path.dirname(path), inc))
                out.append(_preprocess(inc_path, defines, root_dir, depth + 1))
            continue
        if '$' in line:
            for k in sorted(defines, key=len, reverse=True):
                line = line.replace(k, defines[k])
        out.append(line)
    return '\n'.join(out)


TOKEN_RE = re.compile(r'<(\w+)>|([A-Za-z0-9_]+)=')


def parse(path, extra_defines=None):
    """Parse an SFZ file.  Returns (regions, control_opcodes)."""
    path = os.path.abspath(path)
    root_dir = os.path.dirname(path)
    defines = dict(extra_defines or {})
    text = _preprocess(path, defines, root_dir)

    # tokenise: headers and opcode=value where value runs until the next token
    tokens = []
    matches = list(TOKEN_RE.finditer(text))
    for mi, m in enumerate(matches):
        if m.group(1):
            tokens.append(('h', m.group(1).lower(), None))
        else:
            start = m.end()
            end = matches[mi + 1].start() if mi + 1 < len(matches) else len(text)
            val = text[start:end]
            key = m.group(2)
            if key in ('sample', 'default_path') or key.endswith('_label'):
                # sample values may contain spaces; trim trailing whitespace only
                val = val.strip()
            else:
                val = val.strip().split()[0] if val.strip() else ''
            tokens.append(('o', key, val))

    control, glob, master, group = {}, {}, {}, {}
    cur = None
    cur_name = None
    regions = []
    octave_offset = 0
    note_offset = 0

    def close():
        nonlocal cur
        if cur_name == 'region' and cur is not None:
            op = {}
            op.update(glob)
            op.update(master)
            op.update(group)
            op.update(cur)
            op['__default_path'] = control.get('default_path', '')
            regions.append(op)

    for kind, k, v in tokens:
        if kind == 'h':
            close()
            cur_name = k
            if k == 'control':
                cur = control
            elif k == 'global':
                glob = {}
                master = {}
                group = {}
                cur = glob
            elif k == 'master':
                master = {}
                group = {}
                cur = master
            elif k == 'group':
                group = {}
                cur = group
            elif k == 'region':
                cur = {}
            else:
                cur = {}  # curve/effect/etc: ignored
            continue
        if cur is None:
            continue
        cur[k] = v
        if cur is control:
            if k == 'octave_offset':
                octave_offset = int(v)
            elif k == 'note_offset':
                note_offset = int(v)
    close()

    out = []
    for idx, op in enumerate(regions):
        default_path = op.pop('__default_path', '').replace('\\', '/')
        for k in list(op.keys()):
            if k in KEY_OPCODES:
                try:
                    op[k] = str(note_to_midi(op[k], octave_offset, note_offset))
                except ValueError:
                    pass
        if 'key' in op:
            op.setdefault('lokey', op['key'])
            op.setdefault('hikey', op['key'])
            op.setdefault('pitch_keycenter', op['key'])
        s = op.get('sample')
        if s:
            s = s.replace('\\', '/')
            if s.startswith('*'):
                op['sample'] = s  # generator (*sine etc.)
            else:
                p = os.path.normpath(os.path.join(root_dir, default_path, s))
                if not os.path.exists(p):
                    # case-insensitive fallback (libraries authored on Windows)
                    p2 = _ci_find(p)
                    if p2:
                        p = p2
                op['sample'] = p
        out.append(Region(op, path, idx))
    return out, control


_ci_cache = {}


def _ci_find(p):
    d, base = os.path.split(p)
    if not os.path.isdir(d):
        d2 = _ci_find(d)
        if not d2:
            return None
        d = d2
    key = d
    if key not in _ci_cache:
        try:
            _ci_cache[key] = {n.lower(): n for n in os.listdir(d)}
        except OSError:
            return None
    n = _ci_cache[key].get(base.lower())
    return os.path.join(d, n) if n else None


if __name__ == '__main__':
    import sys
    regs, ctl = parse(sys.argv[1])
    print(len(regs), 'regions; control', ctl)
    for r in regs[:10]:
        print(r, r.op)
    missing = [r.sample for r in regs if r.sample and not r.sample.startswith('*') and not os.path.exists(r.sample)]
    print('missing samples:', len(missing), missing[:5])
