import re,json,sys,os,glob
EX='/home/claude/ex'
HDR=re.compile(r'^\d{2}\.\d{2}\.\d{2}, \d{1,2}:\d{2}\b|^https?://\S+\s+\d+/\d+\s*$|^\d+/\d+$')
def paras(t):
    t=t.replace('\f','\n\n').replace('­','')
    out=[]
    for blk in re.split(r'\n\s*\n',t):
        ls=[l.strip() for l in blk.split('\n') if l.strip() and not HDR.match(l.strip())]
        if not ls: continue
        if len(ls)>1 and 8<len(ls[0])<70 and len(ls[0].split())>=2 and not re.search(r'[.,;:!?“"–-]$',ls[0]) and re.match(r'[A-ZÄÖÜ„"]',ls[1]):
            out.append(ls[0]); ls=ls[1:]
        s=ls[0]
        for l in ls[1:]:
            if re.search(r'[‐-]$',s) and re.match(r'[a-zäöüß]',l): s=s[:-1]+l
            elif s.endswith('‐'): s=s[:-1]+l
            else: s+=' '+l
        out.append(re.sub(r'\s+',' ',s))
    return out
for d in sorted(glob.glob(EX+'/*'),key=lambda x:int(os.path.basename(x))):
    P=paras(open(d+'/t.txt',errors='ignore').read())
    json.dump(P,open(d+'/p.json','w'),ensure_ascii=False)
