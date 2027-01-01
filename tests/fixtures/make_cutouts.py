"""Makes cutouts.json with exact fractions. It does not use the code of the app, so that the tests find its errors:

    python tests/fixtures/make_cutouts.py > tests/fixtures/cutouts.json
"""
import json
from fractions import Fraction as F
R=F(16,9)
def cen(W,H,cw): return ((W-cw)/2/W,(H-cw/R)/2/H,cw/W)
def fill(W,H): return cen(W,H,min(F(W),H*R))
def whole(W,H): return cen(W,H,max(F(W),H*R))
def border(W,H,p=10):
    b=F(max(W,H)*p,100); return cen(W,H,max(W+2*b,(H+2*b)*R))
c=lambda t:dict(zip("xyw",[round(float(v),9) for v in t]))
sizes={"landscape 3:2":(6000,4000),"landscape 4:3":(4592,3056),"square":(3000,3000),"portrait 2:3":(4000,6000),
 "phone portrait":(3024,4032),"exactly 16:9":(3840,2160),"nearly 16:9":(3000,1688),"slightly higher than 16:9":(1920,1200),"small":(800,600),
 "odd":(1001,777),"one pixel higher than wide":(2999,3000),"wide scroll 10:1":(10000,1000),"tall scroll 1:10":(1000,10000)}
cases=[]
for n,(W,H) in sizes.items():
    cases.append({"name":n,"width":W,"height":H,"start":"fill" if W>=H else "border","fill":c(fill(W,H)),"whole":c(whole(W,H)),
      "border":c(border(W,H)),"min_w":round(float(fill(W,H)[2]/4),9),"max_w":round(float(border(W,H,30)[2]),9)})
def render(n,W,H,t,sent=None):
    x,y,w=t; cw=w*W; ch=cw/R; l,tp=x*W,y*H
    ow=max(16,min(3840,int((cw+F(1,2))//16*16))); oh=ow*9//16
    def axis(a,span,size,o):
        lo,hi=max(F(0),-a/span),min(F(1),(size-a)/span)
        if lo<=F(1,200): lo=F(0)
        if hi>=F(199,200): hi=F(1)
        s0,s1=max(F(0),a),min(F(size),a+span)
        return lo*o,hi*o,s0,s1
    L,Rr,sl,sr=axis(l,cw,W,ow); T,B,st,sb=axis(tp,ch,H,oh)
    f=lambda *v:[round(float(i),3) for i in v]
    d={"name":n,"width":W,"height":H,"cutout":c(sent or t)}
    if sent: d["used"]=c(t)
    d|={"output":[ow,oh],"low_res":cw+F(1,2)<1920,"picture":f(L,T,Rr,B),"source":f(sl,st,sr,sb)}
    return d
r=[]
for n,fn in (("fill",fill),("whole",whole),("border",border)):
    for s in ("landscape 3:2","portrait 2:3","nearly 16:9","small","wide scroll 10:1","tall scroll 1:10"):
        W,H=sizes[s]; r.append(render(f"{s}, {n}",W,H,fn(W,H)))
r+=[render("2000 px wide",6000,4000,(F(1,4),F(1,4),F(1,3))),
 render("1920 px wide is not low",6000,4000,(F(1,4),F(1,4),F(8,25))),
 render("1900 px wide is low, and the output is a multiple of 16",6000,4000,(F(1,4),F(1,4),F(19,60))),
 render("past the left and top edge",6000,4000,(F(-1,10),F(-1,8),F(1,2))),
 render("past the right and bottom edge",6000,4000,(F(3,4),F(4,5),F(1,2))),
 render("only a corner",6000,4000,(F(-9,20),F(-2,5),F(1,2))),
 render("a white line of 0.4% goes away",6000,4000,(F(-1,500),F(1,10),F(1,2))),
 render("a white border of 1% stays",6000,4000,(F(-1,200),F(1,10),F(1,2)))]
def zoomed(t,W,H,w):
    x,y,o=t; return (x+(o-w)/2, y+(o-w)*W/R/H/2, w)
t=(F(2,5),F(2,5),F(1,10)); r.append(render("too small becomes a quarter of fill",6000,4000,zoomed(t,6000,4000,F(1,4)),t))
t=(F(-2),F(-2),F(5)); r.append(render("too large becomes a border of 30%",6000,4000,zoomed(t,6000,4000,border(6000,4000,30)[2]),t))
old=[]
for W,H,ox,oy in ((6000,4000,.5,0),(6000,4000,.5,1),(6000,4000,0,.25),(4000,6000,1,.5),(10000,1000,.25,.5),(3840,2160,.3,.7)):
    w=fill(W,H)[2]; old.append({"width":W,"height":H,"offset":{"x":ox,"y":oy},"cutout":c(((1-w)*F(ox),(1-w*W/R/H)*F(oy),w))})
about=["Cutouts of task 22, for the backend and the frontend tests. The numbers are exact fractions, not output of the app.",
 "cutout: x and w are parts of the picture width, y of the height. start: the mode of a picture without a cutout.",
 "output: the image for the TV. picture: the place of the picture in it (left, top, right, bottom). source: the part of the original picture.",
 "used: the cutout that the server uses, if the sent one is outside the limits (min_w, max_w).",
 "Tolerance: 0.000001 for cutouts, 1 pixel for boxes, 0 for output and low_res."]
def rows(l): return "[\n"+",\n".join("    "+json.dumps(i) for i in l)+"\n  ]"
print('{\n  "about": '+rows(about)+',\n  "pictures": '+rows(cases)+',\n  "renders": '+rows(r)+',\n  "old_offsets": '+rows(old)+"\n}")
