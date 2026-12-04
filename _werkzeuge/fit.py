import re,glob,sys
from pypdf import PdfReader
sys.path.insert(0,'/home/claude/sb'); import build as B
r=PdfReader('/home/claude/sb/Schwarzbuch_2026.pdf')
starts={}
for n,p in enumerate(r.pages,1):
    t=p.extract_text() or ''
    for m in re.findall(r'@@A(\d+)@@',t): starts.setdefault(int(m),n)
inv=sorted((v,k) for k,v in starts.items())
files={}
for f in glob.glob('/home/claude/sb/content/2026-*/*.md'):
    a=B.parse(f); files[f]=a
seq=B.sequence(list(files.values()))
byi={a['i']:a for a in seq}
f_of={id(a):f for f,a in files.items()}
hit=[]
for n,p in enumerate(r.pages,1):
    t=p.extract_text() or ''
    if n<5 or n==len(r.pages) or '@@A' in t or 'K A P I T E L' in t: continue
    if len([w for w in t.split() if 'http' not in w and '/' not in w and 3<=len(w)<40])<70:
        i=max([k for v,k in inv if v<=n],default=None)
        if i is None: continue
        hit.append((n,i))
for n,i in hit:
    a=byi[i]; f=f_of.get(id(a))
    if not f or not a.get('nr'): continue
    s=open(f).read(); fit=a['fit']+1
    if fit>4 or (fit>3 and a['layout']!='standard'): print('max',n,f); continue
    s=re.sub(r'\nfit: \d+','',s).replace('\nlayout:',f'\nfit: {fit}\nlayout:',1)
    open(f,'w').write(s); print(n,i,'fit',fit,f.split('/')[-1])
