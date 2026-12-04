import json,re,os,sys
from PIL import Image
SB='/home/claude/sb'; EX='/home/claude/ex'
M={o['i']:o for o in json.load(open('/home/claude/map.json'))}
def rng(s):
    out=[]
    for part in str(s).split(','):
        part=part.strip()
        if not part: continue
        if '-' in part: a,b=map(int,part.split('-')); out+=range(a,b+1)
        else: out.append(int(part))
    return out
def split_long(p):
    w=p.split()
    if len(w)<150: return [p]
    sents=re.split(r'(?<=[.!?“])\s+(?=[A-ZÄÖÜ„])',p); out=[];cur=''
    for s in sents:
        if cur and len((cur+' '+s).split())>len(w)/max(2,round(len(w)/110))+15: out.append(cur);cur=s
        else: cur=(cur+' '+s).strip()
    if cur: out.append(cur)
    return out
def q(s): return '"'+s+'"'
def build(i,S):
    o=M[i]; P=json.load(open(f'{EX}/{i}/p.json'))
    for a,b in S.get('gsub',[]): P=[x.replace(a,b) for x in P]
    for k,a,b in S.get('sub',[]): P[k]=re.sub(a,b,P[k])
    if 'fix' in S:
        for k,v in S['fix'].items(): P[int(k)]=v
    d=o['date']; dd=d[8:]+d[5:7]
    url=S.get('url') or (o['url'] if str(o['url']).startswith('http') else '')
    if not url:
        mm=re.search(r'https?://[^\s]+',open(f'{EX}/{i}/t.txt',errors='ignore').read()); url=mm.group(0) if mm else ''
    th=f'thumb_{i:03d}.jpg'; Image.open(f'{EX}/{i}/thumb.jpg').convert('RGB').save(f'{SB}/assets/{th}',quality=88)
    fm=['---',f'date: {d}',f'nr: {i}',f'medium: {o["medium"]}',f'title: {q(S.get("t",o["title"]))}']
    if S.get('k'): fm.append(f'kicker: {q(S["k"])}')
    te=S.get('te'); te=P[te] if isinstance(te,int) else ' '.join(P[x] for x in te) if isinstance(te,list) else te
    if not te:
        b0=next(P[k] for k in rng(S['b']) if k not in S.get('h',[]) and len(P[k].split())>12)
        ss=re.split(r'(?<=[.!?])\s+(?=[A-ZÄÖÜ„])',b0); te=ss[0]
        if len(te.split())<14 and len(ss)>1: te+=' '+ss[1]
    te=re.sub(r'\s+von [A-ZÄÖÜ][\w-]+(?: [A-ZÄÖÜ][\w-]+)+\s*$','',te.strip())
    fm.append(f'teaser: {q(te)}')
    fm.append(f'author: {q(S.get("au","–"))}'); fm.append(f'url: {url}'); fm.append(f'thumb: {th}')
    if S.get('img'):
        import glob as G; im=Image.open(G.glob(f'{EX}/{i}/img/i-{S["img"].rsplit(".",1)[0]}.*')[0]).convert('RGB'); n=f'img_{i:03d}.jpg'; im.save(f'{SB}/assets/bilder/{n}',quality=92)
        fm.append(('hero: ' if S.get('lay')=='bild' else 'image: ')+n)
        if isinstance(S.get('cap'),int):
            c=P[S['cap']]; mm=re.search(r'\s*(?:\(?Fotos?|Bild|Quelle)\s*:\s*([^)]+)\)?\s*$|\s*©\s*(.+)$',c)
            if mm: S.setdefault('cr',(mm.group(1) or mm.group(2)).strip()); c=c[:mm.start()].strip()
            S['cap']=c.rstrip('.')
        if S.get('cap'): fm.append(f'image_caption: {q(S["cap"])}')
        if S.get('cr'): fm.append(f'image_credit: {q(S["cr"])}')
    fm.append(f'layout: {S.get("lay","standard")}')
    if S.get('q'): fm+= [f'quote: {q(S["q"])}', f'quote_by: {q(S.get("qb",""))}']
    fm.append('---')
    H=set(S.get('h',[])); QQ=set(S.get('qq',[])); body=[]
    import collections; CNT=collections.Counter(x.strip() for x in P)
    for k in rng(S['b']):
        p=re.sub(r'[\ue000-\uf8ff■]','',P[k]).strip()
        if CNT[P[k].strip()]>1 and k not in H: continue
        if k in H: body.append('## '+p.rstrip('.')); continue
        if k in QQ: body.append('?? '+p); continue
        if body and not body[-1].startswith(('## ','?? ')) and (k in S.get('join',[]) or (not re.search(r'[.!?“"):]$',body[-1]) and re.match(r'[a-zäöüß,]',p))):
            body[-1]+=' '+p; continue
        body.append(p)
    body='\n\n'.join(body).split('\n\n')
    body=[re.sub(r'\s*\[?https?://\S+','',b).replace(' ,',',').strip() for b in body]
    JUNK=re.compile(r'^Seite \d+ von \d+$|Persönlicher Ausdruck|bei Google bevorzugen|Inspired by|^MEHR ZUM THEMA$|^Anzeige$|^ANZEIGE$|Haben Sie Fehler entdeckt|Newsletter|abonnieren|Artikel anhören|Zur App$|Schon gelesen|Kommentar verfassen|Kommentare vorhanden|STIMME\.de$|\| FAZ$|BILD\.de$')
    body=[b for b in body if b and not JUNK.search(b)]
    if S.get('iv'):
        R=S['iv']; nb=[]
        for b in body:
            if b.startswith(('## ','?? ')): nb.append(b); continue
            segs=re.split(r'(?<=[.!?“"…])(?<!\s[A-Z]\.)\s+(?=(?:'+R+r'):\s)',b)
            for sg in segs:
                m=re.match(r'('+R+r'):\s*(.*)',sg,re.S)
                if m: nb.append(f'**{m.group(1)}:** {m.group(2)}')
                else: nb.append(sg)
            # Frage = letzter Satz mit ? vor einer Sprecherzeile
        out=[]
        for n,b in enumerate(nb):
            if n+1<len(nb) and nb[n+1].startswith('**') and not b.startswith('**') and len(b.split())<70:
                out.append('?? '+b.strip()); continue
            if n+1<len(nb) and nb[n+1].startswith('**') and b.rstrip().endswith('?'):
                ss=re.split(r'(?<=[.!?“])\s+(?=[A-ZÄÖÜ„])',b.strip()); qi=len(ss)-1
                while qi>0 and ss[qi-1].endswith('?'): qi-=1
                if qi>0: out.append(' '.join(ss[:qi]))
                out.append('?? '+' '.join(ss[qi:]))
            else: out.append(b)
        body=[x for x in out if x.strip()]
    if S.get('ivq'):
        body=['?? '+b.split(':**',1)[1].strip() if b.startswith('**'+S['ivq']+':**') else b for b in body]
    if S.get('qi'):
        out=[]
        for b in body:
            if b.startswith(('## ','?? ')): out.append(b); continue
            cur=[]; qq=[]
            for sn in re.split(r'(?<=[.!?“"])\s+(?=[A-ZÄÖÜ„"])',b):
                if sn.endswith('?'):
                    if cur: out.append(' '.join(cur)); cur=[]
                    qq.append(sn)
                else:
                    if qq: out.append('?? '+' '.join(qq)); qq=[]
                    cur.append(sn)
            if qq: out.append('?? '+' '.join(qq))
            if cur: out.append(' '.join(cur))
        body=out
    if S.get('qs'):
        out=[]
        for b in body:
            ss=re.split(r'(?<=[.!?“])\s+(?=[A-ZÄÖÜ„])',b); n=0
            for j in range(min(3,len(ss)-1)):
                if ss[j].endswith('?'): n=j+1
            if n and not b.startswith(('## ','?? ')): out+=['?? '+' '.join(ss[:n]),' '.join(ss[n:])]
            else: out.append(b)
        body=out
    body=[re.sub(r'^\?\? \*\*[^*]+:\*\* ','?? ',b) for b in body]
    out=[]
    for b in body:
        if out and out[-1].startswith('?? ') and not out[-1].rstrip().endswith(('?','“','"')) and not b.startswith(('**','## ')):
            out[-1]+=' '+(b[3:] if b.startswith('?? ') else b); continue
        if out and b.startswith('?? ') and not out[-1].startswith(('?? ','**','## ')) and len(out[-1].split())<12 and not re.search(r'[.!?“":]$',out[-1]):
            out[-1]='?? '+out[-1]+' '+b[3:]; continue
        out.append(b)
    body=out
    body=[x for b in body for x in ([b] if b.startswith(('## ','?? ','**')) else split_long(b))]
    os.makedirs(f'{SB}/content/2026-{d[5:7]}',exist_ok=True)
    fn=f'{SB}/content/2026-{d[5:7]}/{d}_{i:03d}.md'
    open(fn,'w').write('\n'.join(fm)+'\n'+'\n\n'.join(body)+'\n')
    return fn
if __name__=='__main__':
    SPEC=json.load(open(sys.argv[1]))
    for i,S in SPEC.items(): print(build(int(i),S))
