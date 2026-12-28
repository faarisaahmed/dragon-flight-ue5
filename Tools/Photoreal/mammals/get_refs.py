"""Reference photos (looking only) from Wikimedia Commons, with page URL + licence in SOURCES.txt.
  python3 get_refs.py search "query" [n]     lists candidates and writes a contact sheet
  python3 get_refs.py get name "File:..." ... downloads at 1600 px"""
import sys,os,json,io,urllib.request,urllib.parse,time
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
OUT=os.path.join(ROOT,'Data/Photoreal/_refs/mammals'); UA={'User-Agent':'refphoto-fetch/1.0 (generic script)'}
def get(u):
    for k in range(6):
        try: return urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60).read()
        except Exception as e:
            time.sleep(8*(k+1)); err=e
    raise err
def api(**k):
    for t in range(12):
        r=json.loads(get('https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode(dict(k,format='json'))))
        if 'error' not in r: return r
        time.sleep(6)
    raise SystemExit(r['error']['code'])
def info(titles,w): return api(action='query',titles='|'.join(titles),prop='imageinfo',iiprop='url|extmetadata|size',iiurlwidth=w)['query']['pages'].values()
if sys.argv[1]=='search':
    from PIL import Image,ImageDraw
    q=sys.argv[2]; n=int(sys.argv[3]) if len(sys.argv)>3 else 24; sheet=sys.argv[4]
    gen=dict(generator='categorymembers',gcmtitle=q,gcmtype='file',gcmlimit=n) if q.startswith('Category:') else dict(generator='search',gsrsearch=q,gsrnamespace=6,gsrlimit=min(n,24))
    r=api(action='query',**gen,prop='imageinfo',iiprop='url|extmetadata|size',iiurlwidth=330)
    P=sorted([p for p in r['query']['pages'].values() if 'imageinfo' in p],key=lambda p:p.get('index',0)); C=6
    S=Image.new('RGB',(C*330,((len(P)+C-1)//C)*260)); D=ImageDraw.Draw(S)
    for i,p in enumerate(P):
        ii=p['imageinfo'][0]
        if not ii.get('thumburl'): continue
        try: im=Image.open(io.BytesIO(get(ii['thumburl']))).convert('RGB')
        except Exception as e: print('x',e); continue
        im.thumbnail((326,240)); S.paste(im,(i%C*330,i//C*260)); D.text((i%C*330+3,i//C*260+242),str(i),fill='yellow')
        print(i,p['title'],ii['width'],ii['extmetadata'].get('LicenseShortName',{}).get('value')); time.sleep(.4)
    S.save(sheet)
else:
    os.makedirs(OUT,exist_ok=True); src=open(os.path.join(OUT,'SOURCES.txt'),'a')
    for a in sys.argv[2:]:
        name,t=a.split('=',1); dst=os.path.join(OUT,name+'.jpg'); p=list(info([t],1280))[0]; ii=p['imageinfo'][0]
        if not os.path.exists(dst) or not os.path.getsize(dst): b=get(ii.get('thumburl') or ii['url']); open(dst,'wb').write(b)
        src.write(f"{name}.jpg | {ii['descriptionurl']} | {ii['extmetadata'].get('LicenseShortName',{}).get('value')} | looking only\n"); src.flush(); print(name,flush=True); time.sleep(4)
