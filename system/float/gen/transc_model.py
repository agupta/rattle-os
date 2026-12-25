# A model of src/transc.rt in Python (same steps, exact integers), checked against node's
# vectors: python3 gen/transc_model.py prints how many results differ from node's, by function.
import struct, re, sys, os
M128=(1<<128)-1; M64=(1<<64)-1
TOP=1<<63; INF=0x7FF0000000000000; NAN=0x7FF8000000000000
ONE=1<<120
LN2_113=0x162e42fefa39ef35793c7673007e5
LN2_116=0xb17217f7d1cf79abc9e3b39803f2f
INVLN2=0x171547652b82fe1777d0ffda0d23a7d
INVLN10=0x6f2dec549b9438ca9aadd557d699ee
SQRT2=0x16a09e667f3bcc908b2fb1366ea957d
SQRT3=0x1bb67ae8584caa73b25742d7078b83b
TANPI12=0x4498517a7b3558c4da8bd28f8747c5
PI=0x3243f6a8885a308d313198a2e037073
PIO2=0x1921fb54442d18469898cc51701b839
PIO4=0xc90fdaa22168c234c4c6628b80dc1c
PIO6=0x860a91c16b9b2c232dd99707ab3d68
TWO_OVER_PI=[0xA2F9836E4E441529, 0xFC2757D1F534DDC0, 0xDB6295993C439041,0xFE5163ABDEBBC561, 0xB7246E3A424DD2E0, 0x06492EEA09D1921C, 0xFE1DEB1CB129A73E,0xE88235F52EBB4484, 0xE99C7026B45F7E41, 0x3991D639835339F4, 0x9C845F8BBDF9283B,0x1FF897FFDE05980F, 0xEF2F118B5A0A6D1F, 0x6D367ECF27CB09B7, 0x4F463F669E5FEA2D,0x7527BAC7EBE5F17B, 0x3D0739F78A5292EA, 0x6BFB5FB11F8D5D08, 0x56033046FC7B6BAB,0xF0CFBC209AF4361D]
def sh(x,s):
    if s>=0: return 0 if s>=128 else (x<<s)&M128
    return 0 if s<=-128 else x>>(-s)
def mulf(a,b): return ((a*b)>>120)&M128
def divf(a,b):
    if b==0: return 0
    rem=a; q=0
    for i in range(121):
        q=(q<<1)&M128
        if rem>=b: rem=(rem-b)&M128; q|=1
        rem=(rem<<1)&M128
    return q
def bit_len(x): return x.bit_length()
def top126(x):
    s=127-bit_len(x); return sh(x,s),s
def add_s(an,a,bn,b):
    if an==bn: return an,(a+b)&M128
    return (an,a-b) if a>=b else (bn,b-a)
# pack: correctly round v*2^scale
def to_f64(neg,v,scale):
    sg=TOP if neg else 0
    if v==0: return sg
    from fractions import Fraction
    x=Fraction(v)*Fraction(2)**scale
    # round to nearest double, ties even, with overflow/subnormal
    f=float_round(x)
    return sg|f
def float_round(x):
    from fractions import Fraction
    if x==0: return 0
    # find exponent
    e=x.numerator.bit_length()-x.denominator.bit_length()
    while Fraction(2)**e > x: e-=1
    while Fraction(2)**(e+1) <= x: e+=1
    if e>1023: return INF
    q=max(e-52,-1074)
    m=x/Fraction(2)**q
    n=m.numerator//m.denominator; r=m-n
    if r>Fraction(1,2) or (r==Fraction(1,2) and n%2==1): n+=1
    if n>=(1<<53): n//=2; q+=1  # exact since n=2^53
    if q+52>1023 and n>=(1<<52): 
        if q>1023-52: return INF
    if n<(1<<52): return n  # subnormal
    if q>971: return INF
    return ((q+1075)<<52)|(n-(1<<52))
def nan(b): return (b&~TOP&M64)>INF
def inf(b): return (b&~TOP&M64)==INF
def zero(b): return (b&~TOP&M64)==0
def negative(b): return b&TOP!=0
def parts(b):
    field=(b>>52)&0x7FF; frac=b&0xFFFFFFFFFFFFF
    return (frac,-1074) if field==0 else (frac|(1<<52), field-1075)
def normal(m,e):
    l=bit_len(m); return sh(m,121-l), e+l-1
def int_odd(y):
    if zero(y): return True,False
    m,e=parts(y)
    if e>=0: return True, e==0 and m&1==1
    if e<=-64: return False,False
    k=-e; low=m&((sh(1,k)-1)&M128)
    if low: return False,False
    return True, sh(m,e)&1==1
def exp_core(neg,x113):
    kk=((x113+(LN2_113>>1))&M128)//LN2_113
    base=(kk*LN2_113)&M128
    if x113>=base: rn0,r=False,x113-base
    else: rn0,r=True,base-x113
    rneg=rn0!=neg
    r120=(r<<7)&M128
    term=ONE;pos=ONE;negs=0;n=1
    for i in range(40):
        term=mulf(term,r120)//n
        if rneg and n%2==1: negs=(negs+term)&M128
        else: pos=(pos+term)&M128
        n+=1
    v=(pos-negs)&M128
    k=4096 if kk>4096 else kk
    return v,(-k if neg else k)
def ln_core(m,e):
    q,d0=normal(m,e)
    mm,d=(q>>1,d0+1) if q>SQRT2 else (q,d0)
    nn,num=(False,mm-ONE) if mm>=ONE else (True,ONE-mm)
    den=(mm+ONE)&M128
    s=divf(num,den); s2=mulf(s,s); t=s; sm=s; k=3
    for i in range(40):
        t=mulf(t,s2); sm=(sm+t//k)&M128; k+=2
    lnm=(sm<<1)&M128
    if d==0: return nn,lnm,120
    if d< -100000 or d>100000: return False,0,116
    dm=-d if d<0 else d
    el=(dm*LN2_116)&M128
    rn,r=add_s(d<0,el,nn,lnm>>4)
    return rn,r,116
def to113(mag,fb):
    x=sh(mag,113-fb)
    if fb<113 and (fb< -200 or bit_len(mag)+(113-fb)>126): return None
    if x>=(746<<113): return None
    return x
def exp_of(sign,neg,mag,fb):
    x=to113(mag,fb)
    if x is not None:
        v,k=exp_core(neg,x); return to_f64(sign,v,k-120)
    if neg: return TOP if sign else 0
    return (TOP|INF) if sign else INF
def exp(b):
    if nan(b): return NAN
    if inf(b): return 0 if negative(b) else INF
    if zero(b): return 0x3FF0000000000000
    m,e=parts(b)
    if e+bit_len(m)<=-60: return 0x3FF0000000000000
    return exp_of(False,negative(b),m,-e)
def log_base(b,base):
    if nan(b): return NAN
    if zero(b): return TOP|INF
    if negative(b): return NAN
    if inf(b): return INF
    m,e=parts(b)
    if base==2:
        q,d0=normal(m,e)
        mm,d=(q>>1,d0+1) if q>SQRT2 else (q,d0)
        nn,l,_=ln_core(mm,-120)
        t=mulf(l,INVLN2)
        if d==0: return to_f64(nn,t,-120)
        dm=-d if d<0 else d
        rn,r=add_s(d<0,(dm<<116)&M128,nn,t>>4)
        return to_f64(rn,r,-116)
    n,l,fb=ln_core(m,e)
    if base==10: return to_f64(n,mulf(l,INVLN10),-fb)
    return to_f64(n,l,-fb)
def mul_full(a,b):
    p=a*b; return (p>>128)&M128, p&M128
def pow_(x,yb):
    one=0x3FF0000000000000
    if nan(yb): return NAN
    if zero(yb): return one
    if nan(x): return NAN
    ypos=not negative(yb)
    if inf(yb):
        ax=x&~TOP&M64
        if ax==one: return NAN
        big=ax>one
        return INF if big==ypos else 0
    yint,yodd=int_odd(yb)
    if inf(x):
        if not negative(x): return INF if ypos else 0
        s=TOP if yodd else 0
        return s|(INF if ypos else 0)
    if zero(x):
        s=TOP if negative(x) and yodd else 0
        return s|(0 if ypos else INF)
    if negative(x) and not yint: return NAN
    sign=negative(x) and yodd
    mx,ex=parts(x)
    ln,lmag,fb=ln_core(mx,ex)
    if lmag==0: return (TOP|one) if sign else one
    my,ey=parts(yb)
    hi,lo=mul_full(my,lmag)
    pneg=ln!=negative(yb)
    s=ey-fb+113
    blen=128+bit_len(hi) if hi else bit_len(lo)
    if blen+s>123:
        if pneg: return TOP if sign else 0
        return (TOP|INF) if sign else INF
    if s>=0: p=sh(lo,s)
    elif s<=-256: p=0
    elif s<=-128: p=sh(hi,s+128)
    else: p=sh(lo,s)|sh(hi,s+128)
    return exp_of(sign,pneg,p,113)
def cbrt(b):
    if nan(b) or inf(b) or zero(b): return b
    m,e=parts(b); n,l,fb=ln_core(m,e)
    return exp_of(negative(b),n,l//3,fb)
def hypot(args):
    any_inf=any_nan=False; top=0
    for b in args:
        if inf(b): any_inf=True
        elif nan(b): any_nan=True
        elif (b&~TOP&M64)>top: top=b&~TOP&M64
    if any_inf: return INF
    if any_nan: return NAN
    if top==0: return 0
    tm,te=parts(top); _,kmax=normal(tm,te)
    sm=0
    for x in args:
        b=x&~TOP&M64
        if b:
            m,e=parts(b); q,k=normal(m,e); r=sh(q,k-kmax)
            sm=min(M128,sm+(mulf(r,r)>>10))
    n,l,fb=ln_core(sm,-110)
    x=to113(l>>1,fb)
    if x is None: return INF
    v,k=exp_core(n,x); return to_f64(False,v,k-120+kmax)
def opi_at(i): return 0 if i<0 or i>=20 else TWO_OVER_PI[i]
def opi_word(j0):
    if j0<=-64 or j0>=1280: return 0
    p=j0+64; wi=p//64-1; off=p%64
    a=opi_at(wi); b=opi_at(wi+1)
    if off==0: return a
    return ((a<<off)&M64)|(b>>(64-off))
def reduce(m,e):
    j0=e-2
    w0=opi_word(j0); w1=opi_word(j0+64); w2=opi_word(j0+128)
    t2=(m*w2)&M128
    t1=(m*w1+(t2>>64))&M128
    t0=(m*w0+(t1>>64))&M128
    p2=t1&M64; p1=t0&M64
    q=(p1>>62)&3
    frac=((p1&0x3FFFFFFFFFFFFFFF)<<58)|(p2>>6)
    if frac>=(1<<119): return (q+1)%4,True,mulf((ONE-frac)&M128,PIO2)
    return q,False,mulf(frac,PIO2)
def sincos(r):
    r2=mulf(r,r); t=r; sp=r; sn=0; k=1
    for i in range(22):
        k2=2*k; t=mulf(t,r2)//(k2*(k2+1))
        if k%2==1: sn+=t
        else: sp+=t
        k+=1
    c=ONE;cp=ONE;cn=0;j=1
    for i in range(22):
        j2=2*j; c=mulf(c,r2)//((j2-1)*j2)
        if j%2==1: cn+=c
        else: cp+=c
        j+=1
    return (sp-sn)&M128,(cp-cn)&M128
def trig(b,which):
    if nan(b) or inf(b): return NAN
    m,e=parts(b&~TOP&M64)
    if zero(b) or e+bit_len(m)<=-27: return 0x3FF0000000000000 if which==1 else b
    xneg=negative(b)
    q,rneg,r=reduce(m,e)
    s,c=sincos(r)
    if q==0: sinn,sinv,cosn,cosv=rneg,s,False,c
    elif q==1: sinn,sinv,cosn,cosv=False,c,not rneg,s
    elif q==2: sinn,sinv,cosn,cosv=not rneg,s,True,c
    else: sinn,sinv,cosn,cosv=True,c,rneg,s
    if which==0: return to_f64(sinn!=xneg,sinv,-120)
    if which==1: return to_f64(cosn,cosv,-120)
    if sinv==0 or cosv==0: return to_f64(sinn!=xneg,0,0)
    sn,ss=top126(sinv); cn2,cs=top126(cosv)
    sa,sh1=(sn>>1,ss-1) if sn>=cn2 else (sn,ss)
    qv=divf(sa,cn2)
    return to_f64((sinn!=cosn)!=xneg,qv,cs-sh1-120)
def atan_q(q,d):
    inverted= d>=1 or (d==0 and q>ONE)
    if inverted:
        qn,s=top126(q); t=sh(divf(1<<126,qn),s-d-6)
    else: t=sh(q,d)
    reduced=t>TANPI12
    if reduced:
        tm=mulf(t,SQRT3)
        nn,num=(False,tm-ONE) if tm>=ONE else (True,ONE-tm)
        un,u=nn,divf(num,(t+SQRT3)&M128)
    else: un,u=False,t
    u2=mulf(u,u); term=u; pos=u; negs=0; k=3; i=1
    for j in range(44):
        term=mulf(term,u2)
        if i%2==1: negs+=term//k
        else: pos+=term//k
        k+=2; i+=1
    series=(pos-negs)&M128
    if reduced: base=(PIO6-series)&M128 if un else (PIO6+series)&M128
    else: base=series
    return (PIO2-base)&M128 if inverted else base
def atan(b):
    if nan(b): return NAN
    neg=negative(b)
    if inf(b): return to_f64(neg,PIO2,-120)
    m,e=parts(b&~TOP&M64)
    if zero(b) or e+bit_len(m)<=-28: return b
    q,d=normal(m,e)
    return to_f64(neg,atan_q(q,d),-120)
def atan2(yb,xb):
    if nan(yb) or nan(xb): return NAN
    yn=negative(yb); xn=negative(xb)
    if zero(yb):
        if xn: return to_f64(yn,PI,-120)
        return TOP if yn else 0
    if zero(xb): return to_f64(yn,PIO2,-120)
    if inf(yb):
        if inf(xb): return to_f64(yn,(PIO2+PIO4) if xn else PIO4,-120)
        return to_f64(yn,PIO2,-120)
    if inf(xb):
        if xn: return to_f64(yn,PI,-120)
        return TOP if yn else 0
    my,ey=parts(yb&~TOP&M64); mx,ex=parts(xb&~TOP&M64)
    qy,dy=normal(my,ey); qx,dx=normal(mx,ex)
    ya,d=(qy,dy-dx) if qy>=qx else (qy<<1,dy-dx-1)
    r=divf(ya>>1,qx>>1)
    if d<=-60:
        if not xn: return to_f64(yn,r,d-120)
        return to_f64(yn,(PI-sh(r,d))&M128,-120)
    a=atan_q(r,d)
    v=(PI-a)&M128 if xn else a
    return to_f64(yn,v,-120)
def compute(k,x,y):
    return {1:lambda:exp(x),2:lambda:log_base(x,0),3:lambda:log_base(x,2),4:lambda:log_base(x,10),5:lambda:trig(x,0),6:lambda:trig(x,1),7:lambda:trig(x,2),8:lambda:atan(x),9:lambda:cbrt(x),10:lambda:pow_(x,y),11:lambda:atan2(x,y),12:lambda:hypot([x,y])}[k]()
def ulps(a,b):
    if nan(a) or nan(b): return 0 if nan(a) and nan(b) else 1<<64
    if a==b: return 0
    if (a>>63)!=(b>>63): return 1<<64
    return abs(a-b)
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'transc_vectors.rt')).read()
vec=[tuple(int(v,16) if v.startswith('0x') else int(v) for v in m) for m in re.findall(r'\((\d+), (0x[0-9a-f]+|0), (0x[0-9a-f]+|0), (0x[0-9a-f]+|0)\)',src)]
from collections import Counter
far=Counter(); off=Counter(); tot=Counter()
bad=[]
for k,x,y,w in vec:
    g=compute(k,x,y); d=ulps(g,w); tot[k]+=1
    if d>1: far[k]+=1; bad.append((k,hex(x),hex(y),hex(w),hex(g)))
    elif d==1: off[k]+=1
print(len(vec),"far",dict(far),"off",dict(off),"tot",dict(tot))
for b in bad[:15]: print(b)

import math
from fractions import Fraction
def f2b(x): return struct.unpack('>Q',struct.pack('>d',x))[0]
def b2f(b): return struct.unpack('>d',struct.pack('>Q',b))[0]
def exact_hypot(x,y):
    X=Fraction(b2f(x)); Y=Fraction(b2f(y))
    S=X*X+Y*Y
    # sqrt to 200 bits
    sc=400
    n=S*Fraction(2)**sc; v=math.isqrt(n.numerator//n.denominator)
    return float_round(Fraction(v)/Fraction(2)**(sc//2))
mine=nodec=0
for k,x,y,w in vec:
    if k!=12: continue
    g=compute(k,x,y)
    if ulps(g,w)==1:
        e=exact_hypot(x,y)
        if e==g: mine+=1
        elif e==w: nodec+=1
print("hypot off: mine correct",mine,"node correct",nodec)
