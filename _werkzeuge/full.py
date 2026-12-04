import json,sys
for a in sys.argv[1:]:
    i,ks=a.split(':'); P=json.load(open(f'/home/claude/ex/{i}/p.json'))
    for k in ks.split(','):
        if '-' in k: r=range(int(k.split('-')[0]),int(k.split('-')[1])+1)
        else: r=[int(k)]
        for j in r: print(f'{i}.{j}: {P[j][:230]}')
