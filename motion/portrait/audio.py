import numpy as np, wave, json, sys
tl=json.loads(sys.argv[1]); OUT=sys.argv[2] if len(sys.argv)>2 else 'audio.wav'; SR=44100; T=tl['T_END']; n=int(SR*T); out=np.zeros((n,2))
rng=np.random.default_rng(1)
def add(sig,t0,gain=1.0,pan=0.0):
    i=int(t0*SR); j=min(n,i+len(sig)); s=sig[:j-i]*gain
    out[i:j,0]+=s*(1-pan)/1; out[i:j,1]+=s*(1+pan)/1
def env(L,a=.005,r=None):
    t=np.arange(L)/SR; e=np.minimum(1,t/a); 
    return e*np.exp(-t/(r or .2))
THEME=tl.get('THEME','top10')  # 'wincons' : signature sonore de la série win conditions (cuivre), sinon série Top 10 cartes
mt=lambda m:440*2**((m-69)/12)
if THEME=='wincons':
    # Série win conditions : 100 BPM, tom grave + clave boisée, cloches cuivrées en arpège (Ré mineur : Dm Bb F C), basse ronde.
    BPM=100; beat=60/BPM; bar=4*beat
    def tom():
        L=int(.5*SR); t=np.arange(L)/SR; f=70+90*np.exp(-t*18)
        return np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t*6)+rng.standard_normal(L)*np.exp(-t*60)*.15
    def clave():
        L=int(.08*SR); t=np.arange(L)/SR; return np.sin(2*np.pi*2400*t)*np.exp(-t*70)*.35
    def bell(f,dur=1.6):  # partiels inharmoniques (timbre métallique)
        L=int(dur*SR); t=np.arange(L)/SR; y=np.zeros(L)
        for k,(r,a,d) in enumerate(((1,1,2.2),(2.76,.45,4),(5.4,.25,7),(8.9,.12,10))): y+=a*np.sin(2*np.pi*f*r*t)*np.exp(-t*d)
        return y*np.minimum(1,t/.003)
    K=tom(); Cl=clave()
    for b in np.arange(0, T-3, beat):
        if b<6.5: continue
        g=.5 if b>=tl['T_OUTRO'] else 1.0
        k=int(round(b/beat))%4
        add(K,b,.5*g*(1 if k in (0,2) else .55))
        add(Cl,b+beat*.75,.4*g,pan=-.35)
    chords=[[50,53,57],[46,50,53],[41,45,48],[48,52,55]]
    for k,t0 in enumerate(np.arange(0,T,bar)):
        ch=chords[k%4]
        L=int(bar*SR)+SR//2; t=np.arange(L)/SR; s=np.zeros(L)
        for m in ch:
            f=mt(m); s+=np.sin(2*np.pi*f*t)*.5+np.sin(2*np.pi*f*1.005*t)*.5
        e=np.minimum(1,t/.6)*np.minimum(1,(L/SR-t)/.6)
        add(s*e,t0,.05)
        # arpège de cloches (croches), plus discret pendant l'intro
        seq=[ch[0]+12,ch[1]+12,ch[2]+12,ch[1]+24,ch[2]+12,ch[1]+12,ch[0]+24,ch[2]+12]
        for i,m in enumerate(seq):
            ti=t0+i*beat/2
            if ti<T-2: add(bell(mt(m),.9),ti,(.05 if t0<6.5 else .07)*(1.2 if i==0 else 1),pan=.25*(1 if i%2 else -1))
        L2=int(bar*SR); t2=np.arange(L2)/SR; f=mt(ch[0]-24)
        bs=np.sin(2*np.pi*f*t2)*np.minimum(1,t2/.02)*np.exp(-((t2%(beat*2)))*2)
        if t0>=6.5: add(bs,t0,.24)
else:
    BPM=120; beat=60/BPM
    # kick
    def kick():
        L=int(.45*SR); t=np.arange(L)/SR; f=45+110*np.exp(-t*30); ph=2*np.pi*np.cumsum(f)/SR
        return np.sin(ph)*np.exp(-t*7)
    def hat():
        L=int(.06*SR); x=rng.standard_normal(L); x=np.diff(np.concatenate([[0],x])); return x*np.exp(-np.arange(L)/SR*60)*.25
    K=kick(); Hh=hat()
    start_beats=tl['starts']['10']-0.0
    for b in np.arange(T_ := 0, T-3, beat):
        if b<6: continue  # intro: pas de kick
        g=1.0 if b>=tl['T_RECAP']-0 or b>=12 else .6
        if b>=tl['T_OUTRO']: g=.5
        add(K,b,.55*g)
        add(Hh,b+beat/2,.5*g,pan=.3)
    # pad (accords mineurs) Am F C G
    chords=[[57,60,64],[53,57,60],[48,52,55],[55,59,62]]
    bar=4*beat
    for k,t0 in enumerate(np.arange(0,T,bar)):
        L=int(bar*SR)+SR//2; t=np.arange(L)/SR; s=np.zeros(L)
        for m in chords[k%4]:
            for det in (-0.08,0.08):
                f=mt(m)*(1+det/100); s+=np.sign(np.sin(2*np.pi*f*t))*.25+np.sin(2*np.pi*f*2*t)*.2
        # lowpass simple
        a=.04; y=np.zeros(L); acc=0
        for i in range(0,L): acc+=a*(s[i]-acc); y[i]=acc
        e=np.minimum(1,t/.4)*np.minimum(1,(L/SR-t)/.5)
        add(y*e,t0,.09)
        # basse
        L2=int(bar*SR); t2=np.arange(L2)/SR; f=mt(chords[k%4][0]-24)
        bs=np.sin(2*np.pi*f*t2)*np.minimum(1,t2/.02)*np.exp(-((t2%beat))*3)
        if t0>=7: add(bs,t0,.22)
# whoosh + impact à chaque carte
def whoosh(L=.7):
    L=int(L*SR); x=rng.standard_normal(L); t=np.arange(L)/SR; y=np.zeros(L); acc=0
    c=np.linspace(.01,.35,L)
    for i in range(L): acc+=c[i]*(x[i]-acc); y[i]=acc
    return y*np.sin(np.pi*t/t[-1])**2*.9
def impact():
    L=int(1.2*SR); t=np.arange(L)/SR; f=70*np.exp(-t*2)+30
    return (np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t*3.5)+rng.standard_normal(L)*np.exp(-t*25)*.3)
W=whoosh(); I=impact()
for r,t0 in tl['starts'].items():
    r=int(r); add(W,t0-.6,.6 if r>3 else .8, pan=.2); add(I,t0,.45 if r>3 else .75)
    # "ding" sur le compteur
    L=int(.8*SR); t=np.arange(L)/SR; f=mt(81 if r>3 else 84)
    if THEME=='wincons': add(bell(mt(74 if r>3 else 79),1.4),t0+2.2,.16); add(bell(mt(62),2.0),t0,.10 if r>3 else .16)
    else: add((np.sin(2*np.pi*f*t)+.4*np.sin(2*np.pi*f*2.01*t))*np.exp(-t*5),t0+tl['DUR'][str(r)]*0+2.6,.18)
C=tl['T_CTX']  # accents de la scène parties -> decks : entrée, decks joués, explication
for t0 in (0.2, C, C+2.4, C+4.2, tl['T_RECAP'], tl['T_OUTRO']):
    add(W,t0-.5 if t0>1 else t0,.6); add(I,t0+.1 if t0<1 else t0,.4)
# riser avant #1
L=int(3*SR); t=np.arange(L)/SR; x=rng.standard_normal(L)*(t/3)**2*.25+np.sin(2*np.pi*(200+600*(t/3)**2)*t)*(t/3)**2*.15
add(x,tl['starts']['1']-3,.8)
# variations vs veille (CUES, vidéos datées) : petit « blip » montant (hausse) ou descendant (baisse)
for cue in tl.get('CUES',[]):
    L=int(.22*SR); t=np.arange(L)/SR; f0,f1=(mt(76),mt(83)) if cue['dir']=='up' else (mt(83),mt(76))
    f=f0+(f1-f0)*np.minimum(1,t/.12); add(np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t*14),cue['t'],.12,pan=.15)
# fondu fin
fe=int(4*SR); out[-fe:]*=np.linspace(1,0,fe)[:,None]
out/=np.max(np.abs(out))*1.12
w=wave.open(OUT,'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((out*32767).astype('<i2').tobytes()); w.close(); print('ok',T)
