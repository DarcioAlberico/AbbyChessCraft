import sys,re,time,json,glob,pickle,tempfile
from pathlib import Path
R=Path(r"C:\Python-Chess2\AbbyChessCraft");sys.path[:0]=[str(R),str(R/"ferramentas")]
import numpy as np,cv2,fitz,torch
torch.set_num_threads(3)
from PIL import Image
from medir_efeitos import degradar,PERFIS
from abbychess import pagina as pg,efeitos as ef,servidor_de_leitura as sl
from abbychess.leitor import LeitorDoLivro
from core.notacao import palavras_da_pagina
S=Path(__file__).parent
nome,padrao,npag=sys.argv[1],sys.argv[2],int(sys.argv[3]);perfis=sys.argv[4].split(",")
pdf=glob.glob(padrao)[0]
I=re.compile(r"(italic|oblique|kursiv|[-_,](bold|semibold|medium)?it(mt)?$)")
def linhas(page):
    out=[]
    for b in page.get_text("rawdict")["blocks"]:
        for l in b.get("lines",[]):
            if tuple(l["dir"])!=(1.0,0.0): continue
            cs=[(c["c"],c["bbox"],c["origin"],s["size"],bool(s["flags"]&2 or I.search(s["font"].lower()))) for s in l["spans"] for c in s["chars"]]
            if cs: out.append(cs)
    return out
def palavras(cs):
    ws=[];cur=[]
    for k,c in enumerate(cs+[(" ",)]):
        if c[0].strip(): cur.append(k)
        elif cur: ws.append(cur);cur=[]
    r=[]
    for w in ws:
        while w and not cs[w[0]][0].isalpha(): w=w[1:]
        while w and not cs[w[-1]][0].isalpha(): w=w[:-1]
        if len(w)>=2 and all(cs[k][0].isalpha() and ord(cs[k][0])<0x250 or cs[k][0] in "ﬁﬂﬀﬃﬄ'’-" for k in w) and len({cs[k][4] for k in w})==1: r.append(w)
    return r
doc=fitz.open(pdf);pont=[]
for i in range(8,len(doc)):
    n=len(re.findall("x",""))
    for b in doc[i].get_text("dict")["blocks"]:
        for l in b.get("lines",[]):
            for s in l["spans"]:
                if s["flags"]&2 or I.search(s["font"].lower()): n+=len(re.findall(r"[^\W\d_]{2,}",s["text"]))
    pont.append((n,i))
pags=[i for _,i in sorted(pont,key=lambda t:-t[0])[:npag]]
leitor=LeitorDoLivro.com_modelos_globais(tempfile.mkdtemp())
fonte=pg.FonteDePaginas(Path(pdf));saida=[];t0=time.time()
def ler(img): return sl.ler_pagina(img,[],[],leitor)
for i in pags:
    R0=fonte.pagina(i);esc=R0.width/doc[i].rect.width;L=linhas(doc[i])
    for pf in perfis:
        img,inv=degradar(R0,PERFIS[pf],i);img=img.convert("L");dir_=cv2.invertAffineTransform(inv)
        t=time.time();lida=ler(img);dt=time.time()-t
        # angulo do italico, medido pelo proprio programa
        g=np.asarray(img);H,W=g.shape;ang=[]
        for ln in palavras_da_pagina(lida.boxes):
            for p in ln:
                ids=[s.indice for s in p.simbolos]
                if lida.italicos and lida.italicos[ids[0]]:
                    m=ef._inclinacao_da_palavra(g,H,W,ef._letras_de_pe(lida.boxes,ids))
                    if m: ang.append(m[0])
        a=float(np.median(ang)) if ang else 14.0
        t_=np.tan(np.radians(a));Mi=np.array([[1,t_,0],[0,1,0]],float)
        de=cv2.warpAffine(g,Mi,(int(W+H*t_)+2,H),flags=cv2.INTER_CUBIC,borderValue=255)
        lida2=ler(Image.fromarray(de))
        inv2=np.vstack([cv2.invertAffineTransform(Mi),[0,0,1]])
        def cent(boxes,extra=None):
            c=np.array([[(b.x1+b.x2)/2,(b.y1+b.y2)/2,1] for b in boxes],float).T
            if extra is not None: c=extra@c
            return (inv@c/esc).T
        C=[(lida,cent(lida.boxes)),(lida2,cent(lida2.boxes,inv2))]
        for cs in L:
            ws=palavras(cs)
            if not ws: continue
            sz=max(c[3] for c in cs);oy=cs[0][2][1]
            x0,x1=cs[0][1][0]-2,cs[-1][1][2]+3
            q=dir_@np.array([[x0*esc,x1*esc],[(oy-.82*sz)*esc,(oy+.3*sz)*esc],[1,1]])
            X0,X1=max(0,int(q[0].min())),int(q[0].max());Y0,Y1=max(0,int(q[1].min())),int(q[1].max())
            if X1-X0<8 or Y1-Y0<8: continue
            y_=(Y0+Y1)/2
            crop=g[Y0:Y1,X0:X1].copy();h=Y1-Y0
            cd=cv2.warpAffine(crop,np.array([[1,t_,0],[0,1,0]],float),(int(crop.shape[1]+h*t_)+1,h),flags=cv2.INTER_CUBIC,borderValue=255)
            info=[]
            for w in ws:
                bx=[cs[k][1] for k in w];wx0,wx1=min(b[0] for b in bx),max(b[2] for b in bx)
                lidos=[]
                for lid,c in C:
                    ii=[k for k in range(len(lid.boxes)) if wx0<=c[k][0]<=wx1 and oy-.95*sz<=c[k][1]<=oy+.35*sz]
                    ii.sort(key=lambda k:c[k][0]);lidos.append(("".join(lid.boxes[k].char or "□" for k in ii),[lid.italicos[k] for k in ii] if lid.italicos else []))
                info.append(dict(k=w,ref="".join(cs[k][0] for k in w),it=cs[w[0]][4],prog=lidos[0][0],marc=lidos[0][1].count(True)*2>len(w),desi=lidos[1][0]))
            saida.append(dict(livro=nome,pag=i,perfil=pf,texto="".join(c[0] for c in cs),ws=info,crop=crop,cd=cd,ang=a))
        print(nome,i,pf,"ang",round(a,1),"n",len(ang),"leit s",round(dt,1),"tot",round(time.time()-t0),flush=True)
        pickle.dump(saida,open(S/f"ital_{nome}.pkl","wb"))
