import numpy as np, wave, json, sys
tl=json.loads(sys.argv[1]); OUT=sys.argv[2] if len(sys.argv)>2 else 'audio.wav'; SR=44100; T=tl['T_END']; n=int(SR*T); out=np.zeros((n,2))
rng=np.random.default_rng(1)
def add(sig,t0,gain=1.0,pan=0.0):
    i=int(t0*SR); j=min(n,i+len(sig)); s=sig[:j-i]*gain
    out[i:j,0]+=s*(1-pan)/1; out[i:j,1]+=s*(1+pan)/1
def env(L,a=.005,r=None):
    t=np.arange(L)/SR; e=np.minimum(1,t/a); 
    return e*np.exp(-t/(r or .2))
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
mt=lambda m:440*2**((m-69)/12)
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
    add((np.sin(2*np.pi*f*t)+.4*np.sin(2*np.pi*f*2.01*t))*np.exp(-t*5),t0+tl['DUR'][str(r)]*0+2.6,.18)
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
