import re, sys
from fractions import Fraction as F
src = open(sys.argv[1], encoding='utf-8').read()
blocks = re.findall(r"```abc\n(.*?)```", src, re.S)
MODES = {'':0,'maj':0,'ion':0,'dor':1,'phr':2,'lyd':3,'mix':4,'min':5,'m':5,'aeo':5,'loc':6}
ORDER_SH = 'FCGDAEB'; MAJ_SH = {'C':0,'G':1,'D':2,'A':3,'E':4,'B':5,'F':-1,'Bb':-2,'Eb':-3,'Ab':-4}
STEP = {'C':0,'D':2,'E':4,'F':5,'G':7,'A':9,'B':11}
IONIAN_OFF = [0,2,4,5,7,9,11]
def keysig(k):
    m = re.match(r"([A-G][b#]?)(\w*)", k.strip()); root, mode = m.group(1), m.group(2).lower()[:3]
    deg = MODES[mode]
    # find major key whose degree 'deg' is root
    rootpc = (STEP[root[0]] + (1 if '#' in root else -1 if 'b' in root else 0)) % 12
    majpc = (rootpc - IONIAN_OFF[deg]) % 12
    names = {v%12:k for k,v in [(n,(STEP[n[0]]+(1 if '#' in n else -1 if 'b' in n else 0))) for n in MAJ_SH]}
    sh = MAJ_SH[names[majpc]]
    acc = {}
    if sh>0:
        for c in ORDER_SH[:sh]: acc[c]=1
    else:
        for c in ORDER_SH[::-1][:-sh]: acc[c]=-1
    return acc
NOTE = re.compile(r"(\^\^|\^|__|_|=)?([A-Ga-gz])([,']*)(\d*)(/*)(\d*)(-?)")
def parse_voice(body, L, acc):
    bars=[]; cur=[]; baracc={}
    body = re.sub(r'"[^"]*"', '', body); body = re.sub(r'![^!]*!', '', body)
    body = body.replace('(', '').replace(')', '')
    i=0
    toks = re.split(r"(\|\]|\|:|:\||\|)", body)
    for t in toks:
        if t in ('|',']','|]','|:',':|'):
            if cur: bars.append(cur); cur=[]; baracc={}
            continue
        for m in NOTE.finditer(t):
            a, n, octs, num, sl, den, tie = m.groups()
            num = int(num) if num else 1
            if sl: d = F(num, int(den) if den else 2**len(sl))
            else: d = F(num)
            dur = d*L
            if n=='z': cur.append((None,dur)); continue
            letter=n.upper()
            if a: baracc[letter] = {'^':1,'^^':2,'_':-1,'__':-2,'=':0}[a]
            alt = baracc.get(letter, acc.get(letter,0))
            octave = 4 if n.isupper() else 5
            octave += octs.count("'") - octs.count(',')
            midi = 12*(octave+1)+STEP[letter]+alt
            cur.append((midi,dur))
    if cur: bars.append(cur)
    return bars
def bpm_to_bar(Q, M):
    qn, bpm = Q.split('='); qn=F(qn); bpm=F(bpm)
    bar = F(M.split('/')[0])/F(M.split('/')[1])
    secs = bar/qn*60/bpm
    return secs*48000
results=[]
for b in blocks:
    hdr = dict(re.findall(r"^([A-Z]):(.*)$", b, re.M))
    title = hdr.get('T','?'); M=hdr['M'].strip(); L=F(hdr['L'].strip()); acc=keysig(hdr['K'])
    barlen = F(M.split('/')[0])/F(M.split('/')[1])
    lines=[l for l in b.split('\n') if l and not re.match(r"^[A-Z]:",l) and not l.startswith('%')]
    # voices
    voices={}; v='1'
    for l in b.split('\n'):
        mv = re.match(r"^V:(\S+)", l)
        if mv: v=mv.group(1); continue
        if not l or re.match(r"^[A-Z]:",l) or l.startswith('%'): continue
        voices.setdefault(v,'' ); voices[v]+=' '+l
    print(f"== {title}  M:{M} K:{hdr['K'].strip()}  Q:{hdr.get('Q','-').strip()}", end='')
    if 'Q' in hdr:
        s = bpm_to_bar(hdr['Q'].strip(), M); print(f"  bar_samples={s}", end='')
    print()
    parsed={}
    for vk, body in voices.items():
        bars = parse_voice(body, L, acc); parsed[vk]=bars
        bad=[(i+1, sum(d for _,d in bar)) for i,bar in enumerate(bars) if sum(d for _,d in bar)!=barlen]
        notes=[m for bar in bars for m,_ in bar if m is not None]
        nm=lambda m: ['C','C#','D','Eb','E','F','F#','G','Ab','A','Bb','B'][m%12]+str(m//12-1)
        print(f"   voice {vk}: {len(bars)} bars, bad bars={bad or 'none'}, range {nm(min(notes))}-{nm(max(notes))}, last={nm(notes[-1])}, pcs={sorted(set(nm(n)[:-1] for n in notes))}")
    parsed_all = parsed
    if len(parsed)==2 and 'Grið' in title:
        (k1,b1),(k2,b2)=list(parsed.items())
        def timeline(bars):
            t=F(0); ev=[]
            for bar in bars:
                for m,d in bar: ev.append((t,t+d,m)); t+=d
            return ev
        e1,e2=timeline(b1),timeline(b2)
        step=F(1,8); t=F(0); end=e1[-1][1]
        out=[]
        while t<end:
            a=[m for s,e,m in e1 if s<=t<e][0]; c=[m for s,e,m in e2 if s<=t<e][0]
            iv=(a-c)%12; out.append((t, iv))
            t+=step
        names={0:'P8',1:'m2',2:'M2',3:'m3',4:'M3',5:'P4',6:'TT',7:'P5',8:'m6',9:'M6',10:'m7',11:'M7'}
        beats=[(float(t/F(1,4)), names[iv]) for t,iv in out if t % F(1,4)==0]
        print('   quarter-beat intervals (upper over lower):', ' '.join(f"{n}" for _,n in beats))
