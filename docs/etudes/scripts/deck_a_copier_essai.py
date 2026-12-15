# Essai de la règle D154 (choix du « Deck à copier ») sur les archives brutes téléchargées dans le dossier courant (releases archive-AAAA-MM).
import json,gzip,glob,collections,math
fam=json.load(open('/home/user/clash_royale_meta_tracker/data/cards/win_conditions.json'))['families']
WC={n for f in fam for n in f['card_names']}
cost={}
B={}
for f in glob.glob('run-*.gz'):
    for l in gzip.open(f,'rt'):
        r=json.loads(l)
        if r['kind']=='battle' and r['body'].get('type')=='pathOfLegend':
            B[r['battle_id']]=r['body']
def wilson_lo(w,n,z=1.96):
    p=w/n; d=1+z*z/n; return (p+z*z/(2*n)-z*math.sqrt(p*(1-p)/n+z*z/(4*n*n)))/d
byday=collections.defaultdict(lambda:collections.defaultdict(lambda:[0,0,set()]))
for b in B.values():
    a,o=b['team'][0],b['opponent'][0]
    if a['crowns']==o['crowns']: continue
    d=b['battleTime'][:8]
    for s,x in ((a,o),(o,a)):
        k=frozenset(c['name'] for c in s['cards'])
        for c in s['cards']: cost[c['name']]=c.get('elixirCost',0)
        if len(k)!=8: continue
        e=byday[d][k]; e[0]+=s['crowns']>x['crowns']; e[1]+=1; e[2].add(s['tag'])
MIN_N,MIN_P,MIN_WR=40,5,0.55
chosen=[]
def wincon(k):
    w=[c for c in k if c in WC]
    return max(w,key=lambda c:(cost[c],c)) if w else None
for d in sorted(byday):
    if not '20261208'<=d<='20261213': continue
    recent=[k for dd,k in chosen if int(d)-int(dd)<=7]
    cands=[(n,w/n,len(p),k) for k,(w,n,p) in byday[d].items() if n>=MIN_N and len(p)>=MIN_P and w/n>=MIN_WR and wilson_lo(w,n)>0.5]
    cands.sort(key=lambda c:-c[0])
    excl=0
    for n,wr,p,k in cands:
        if any(len(k&r)>=7 or (wincon(k) and wincon(k)==wincon(r)) for r in recent): excl+=1; continue
        chosen.append((d,k)); print(f"{d}: [{wincon(k)}] {n} parties, {wr:.0%}, {p} joueurs | candidats {len(cands)}, écartés car déjà vus {excl}\n   {', '.join(sorted(k))}"); break
    else: print(d,'aucun deck')
