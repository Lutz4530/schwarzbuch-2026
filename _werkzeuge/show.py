import json,sys,collections
m={o['i']:o for o in json.load(open('/home/claude/map.json'))}
for i in map(int,sys.argv[1:]):
    o=m[i];P=json.load(open(f'/home/claude/ex/{i}/p.json'))
    c=collections.Counter(P); last=max([k for k,p in enumerate(P) if len(p.split())>=30]+[0])
    print(f"\n##### {i} {o['date']} {o['medium']} | {o['title']}")
    for k,p in enumerate(P):
        w=len(p.split())
        if c[p]>1 or p.startswith(('http','[http')) or (w<=2 and len(p)<25) or (k>last and w<=8): continue
        print(f"{k}[{w}] {p[:62]+'…' if w>12 else p}")
