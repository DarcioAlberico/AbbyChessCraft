import sys,pickle,glob,json,math,os,time,random,re
from collections import Counter
from pathlib import Path
import numpy as np,cv2,yaml,onnxruntime as ort
S=Path(__file__).parent;P=Path(os.environ["LOCALAPPDATA"])/"Ruru/ocr/ppocr"
c=yaml.safe_load(open(P/"models/small_rec/inference.yml",encoding="utf-8"));dic=["",*c["PostProcess"]["character_dict"]," "]
o=ort.SessionOptions();o.intra_op_num_threads=4
s=ort.InferenceSession(str(P/"models/small_rec/inference.onnx"),o,providers=["CPUExecutionProvider"]);en=s.get_inputs()[0].name
def pp(g):
    h,w=g.shape;rw=min(3200,max(1,math.ceil(48*w/h)));r=cv2.resize(g,(rw,48),interpolation=cv2.INTER_LINEAR)
    x=np.zeros((1,3,48,max(320,rw)),np.float32);x[0,:,:,:rw]=(r.astype(np.float32)/255-.5)/.5
    b=s.run(None,{en:x})[0][0].argmax(1);out=[];p=0
    for k in b:
        if k and k!=p: out.append(dic[k])
        p=k
    return "".join(out)
T=str.maketrans({"ﬁ":"fi","ﬂ":"fl","ﬀ":"ff","ﬃ":"ffi","ﬄ":"ffl","’":"'","‘":"'","`":"'","–":"-","—":"-","­":"-"})
nz=lambda t:t.translate(T)
def alin(a,b):
    n,m=len(a),len(b);D=np.zeros((n+1,m+1),int);D[:,0]=range(n+1);D[0,:]=range(m+1)
    for i in range(1,n+1):
        for j in range(1,m+1): D[i,j]=min(D[i-1,j]+1,D[i,j-1]+1,D[i-1,j-1]+(a[i-1]!=b[j-1]))
    e=[0]*n;i,j=n,m;ins=[0]*(n+1)
    while i or j:
        if i and j and D[i,j]==D[i-1,j-1]+(a[i-1]!=b[j-1]): e[i-1]+=a[i-1]!=b[j-1];i-=1;j-=1
        elif i and D[i,j]==D[i-1,j]+1: e[i-1]+=1;i-=1
        else: ins[i]+=1;j-=1
    return D[n,m],e,ins
R=[];t0=time.time();nl=0
for f in sorted(glob.glob(str(S/"ital_*.pkl"))):
    for u in pickle.load(open(f,"rb")):
        if not any(w["it"] for w in u["ws"]) and random.Random(u["texto"]).random()>.25: continue
        nl+=1;ref=nz(u["texto"]);mp=[];
        for k,ch in enumerate(u["texto"]): mp+=[k]*len(nz(ch))
        res=[]
        for g in (u["crop"],u["cd"]):
            h=nz(pp(g));_,e,ins=alin(ref,h);res.append((e,ins))
        for w in u["ws"]:
            r=nz(w["ref"]);ks=set(w["k"]);ix=[i for i,k in enumerate(mp) if k in ks]
            d=dict(livro=u["livro"],pag=u["pag"],perfil=u["perfil"],it=w["it"],marc=w["marc"],ref=r,n=len(r),prog=nz(w["prog"]),desi=nz(w["desi"]))
            d["e_prog"]=int(alin(r,nz(w["prog"]).strip(".,;:!?\"'()“”"))[0]);d["e_desi"]=int(alin(r,nz(w["desi"]).strip(".,;:!?\"'()“”"))[0])
            fz=str.maketrans("01I|","olll");x=lambda t:t.translate(fz)
            d["e_prf"]=int(alin(x(r),x(nz(w["prog"]).strip(".,;:!?\"'()“”")))[0]);d["vaz"]=w["prog"].count("□");d["dn"]=len(w["prog"])-len(w["ref"])
            for nm,(e,ins) in zip(("pp","ppd"),res): d["e_"+nm]=int(sum(e[i] for i in ix)+sum(ins[i] for i in ix[1:]))
            R.append(d)
print("linhas",nl,"s/linha 2 leituras",(time.time()-t0)/max(nl,1))
json.dump(R,open(S/"ital_res.json","w",encoding="utf-8"),ensure_ascii=False)
def l(rs,m): 
    n=sum(r["n"] for r in rs);return f"{100*sum(min(r['e_'+m],r['n']) for r in rs)/n:5.2f}% {100*sum(r['e_'+m]>0 for r in rs)/len(rs):5.1f}%"
print("CER | palavras com erro:  prog | prog sem 0/o 1/l | desinclinada | pp | pp desinclinada")
for li in sorted({r["livro"] for r in R})+[None]:
    for pf in sorted({r["perfil"] for r in R}):
        for it in (False,True):
            rs=[r for r in R if (li is None or r["livro"]==li) and r["perfil"]==pf and r["it"]==it]
            if rs: print(f"{li or 'TODOS':8s}{pf:10s}{'ital' if it else 'reto':5s}n={len(rs):5d}", " | ".join(l(rs,m) for m in ("prog","prf","desi","pp","ppd")), f"vazios/letra {100*sum(r['vaz'] for r in rs)/sum(r['n'] for r in rs):.1f}% n.boxes errado {100*sum(r['dn']!=0 for r in rs)/len(rs):.0f}%", f"marcadas ital {100*sum(r['marc'] for r in rs)/len(rs):.1f}%")

for it in (0,1):
    c=Counter()
    for r in R:
        if r["it"]==it and len(r["prog"])==len(r["ref"]):
            for a,b in zip(r["ref"],r["prog"]):
                if a!=b: c[a+">"+b]+=1
    print("trocas", "ital" if it else "reto", c.most_common(25))
print("PP erra em italico:",[(r["livro"],r["ref"],r["e_pp"]) for r in R if r["it"] and r["e_pp"]][:40])
print("PP erra em reto:",[(r["livro"],r["ref"],r["e_pp"]) for r in R if not r["it"] and r["e_pp"]][:15])
