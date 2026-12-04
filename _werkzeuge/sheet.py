import sys,glob,os
from PIL import Image,ImageDraw
ids=list(map(int,sys.argv[2:])); cells=[]
for i in ids:
    c=[]
    for f in glob.glob(f'/home/claude/ex/{i}/img/*'):
        try: im=Image.open(f); w,h=im.size
        except: continue
        if w>=450 and h>=250 and 0.5<w/h<3.2: c.append((w*h,f,w,h))
    for _,f,w,h in sorted(c,reverse=True)[:4]: cells.append((i,f,w,h))
W=6; tw,th=230,150; S=Image.new('RGB',(W*(tw+6),((len(cells)+W-1)//W)*(th+18)),'white'); d=ImageDraw.Draw(S)
for n,(i,f,w,h) in enumerate(cells):
    im=Image.open(f).convert('RGB'); im.thumbnail((tw,th)); x,y=(n%W)*(tw+6),(n//W)*(th+18)
    S.paste(im,(x,y)); d.text((x,y+th+2),f'{i}:{os.path.basename(f)[2:]} {w}x{h}',fill='black')
S.save(sys.argv[1]); print(len(cells))
