# Analyse du premier « Deck à copier » (jour 2026-12-13, historique vide) : choix D154/D155, variantes, forces et faiblesses sur 7 jours, joueurs. Lit les archives brutes du dossier courant.
import json,gzip,glob,collections,math,statistics as st
R='/home/user/clash_royale_meta_tracker/'
fam=json.load(open(R+'data/cards/win_conditions.json'))['families']
famof={cid:f['label'] for f in fam for cid in f['card_ids']}
FR={int(k):v['fr'] for k,v in json.load(open(R+'motion/cartes.json')).items() if v.get('fr')}
cost={}; name2id={}
B={}; rank={}
for f in sorted(glob.glob('run-*.gz'), key=lambda f:int(f.split('-')[1])):
    for l in gzip.open(f,'rt'):
        r=json.loads(l)
        if r['kind']=='battle' and r['body'].get('type')=='pathOfLegend' and '20261208'<=r['body']['battleTime'][:8]<='20261213':
            B[r['battle_id']]=r['body']
def wil(w,n,z=1.96):
    p=w/n; d=1+z*z/n; c=p+z*z/(2*n); h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n)); return (c-h)/d,(c+h)/d
def wincon(cards):
    w=[c for c in cards if c['id'] in famof]
    return max(w,key=lambda c:(c.get('elixirCost',0),c['id']))['id'] if w else None
sides=[]
for b in B.values():
    a,o=b['team'][0],b['opponent'][0]
    if a['crowns']==o['crowns']: continue
    for s,x in ((a,o),(o,a)):
        for c in s['cards']: cost[c['id']]=c.get('elixirCost'); name2id[c['name']]=c['id']
        sides.append((b['battleTime'][:8],s,x,s['crowns']>x['crowns'],b['battleTime']))
# ---- choix sur le 13, historique vide
day=collections.defaultdict(lambda:[0,0,set()])
for d,s,x,win,_ in sides:
    if d!='20261213': continue
    k=frozenset(c['id'] for c in s['cards']); e=day[k]; e[0]+=win; e[1]+=1; e[2].add(s['tag'])
c=[(n,w/n,len(p),k) for k,(w,n,p) in day.items() if n>=40 and len(p)>=5 and w/n>=.55 and wil(w,n)[0]>.5]
c.sort(key=lambda t:-t[0])
print('candidats:',len(c))
for n,wr,p,k in c[:5]: print(f'  {n} parties {wr:.0%} {p} joueurs  wc={FR.get(wincon([{"id":i,"elixirCost":cost[i]} for i in k]))}:',', '.join(FR.get(i,str(i)) for i in k))
n,wr,p,K=c[0]
cards=sorted(K,key=lambda i:(cost[i],FR.get(i,'')))
print('\nDECK:',[ (FR.get(i,i),cost[i]) for i in cards],' coût moyen %.1f'%(sum(cost[i] for i in K)/8), ' cycle 4 %d'%sum(sorted(cost[i] for i in K)[:4]))
print('veille: %d parties, %.0f%%, %d joueurs'%(n,100*wr,p))
# variants on 13 and 7 days
S7=[t for t in sides if len({c['id'] for c in t[1]['cards']}&K)>=7]
S13=[t for t in S7 if t[0]=='20261213']
w=sum(t[3] for t in S7); print('7 jours (8→13), variantes à 1 carte: %d parties, %.0f%%, %d joueurs'%(len(S7),100*w/len(S7),len({t[1]['tag'] for t in S7})))
perday=collections.Counter(t[0] for t in S7); print(' par jour:',sorted(perday.items()))
base=w/len(S7)
# evo/hero usage
ev=collections.Counter(); he=collections.Counter()
for t in S13:
    for c in t[1]['cards']:
        if c.get('evolutionLevel')==1: ev[c['id']]+=1
        if c.get('evolutionLevel')==2: he[c['id']]+=1
print('évolutions (13):',[(FR.get(i,i),f'{v/len(S13):.0%}') for i,v in ev.most_common(4)])
print('héros (13):',[(FR.get(i,i),f'{v/len(S13):.0%}') for i,v in he.most_common(3)])
# variant swaps
sw=collections.Counter()
for t in S7:
    ids={c['id'] for c in t[1]['cards']}
    if ids!=set(K): sw[(tuple(K-ids),tuple(ids-K))]+=1
print('variantes fréquentes:',[([FR.get(i,i) for i in a],'→',[FR.get(i,i) for i in b],v) for (a,b),v in sw.most_common(3)])
# matchups
fm=collections.defaultdict(lambda:[0,0]); cm=collections.defaultdict(lambda:[0,0])
for t in S7:
    wc=wincon(t[2]['cards']); f=famof.get(wc,'Sans win condition')
    fm[f][0]+=t[3]; fm[f][1]+=1; cm[wc][0]+=t[3]; cm[wc][1]+=1
print('\nmoyenne du deck %.0f%%'%(100*base))
for k,(w,n) in sorted(fm.items(),key=lambda x:-x[1][1]):
    lo,hi=wil(w,n); flag='FORCE' if lo>base else 'FAIBLESSE' if hi<base else ''
    print(f'  {k:20s} {w/n:4.0%} sur {n:4d} [{lo:.0%}–{hi:.0%}] {flag}')
print(' par win condition adverse (>=20):')
for k,(w,n) in sorted(cm.items(),key=lambda x:-x[1][0]/x[1][1]):
    if n>=20:
        lo,hi=wil(w,n); flag='FORCE' if lo>base else 'FAIBLESSE' if hi<base else ''
        print(f'  {FR.get(k,"aucune") if k else "aucune":22s} {w/n:4.0%} sur {n:4d} [{lo:.0%}–{hi:.0%}] {flag}')
# players
pl=collections.defaultdict(lambda:[0,0,None,99999])
for t in S13:
    s=t[1]; e=pl[s['tag']]; e[0]+=t[3]; e[1]+=1; e[2]=s['name']; gr=s.get('globalRank')
    if gr: e[3]=min(e[3],gr)
top=sorted(pl.values(),key=lambda e:e[3])[:5]
print('\nmeilleurs classés qui le jouent (13):',[(e[2],e[3],f'{e[0]}-{e[1]-e[0]}') for e in top])
most=sorted(pl.values(),key=lambda e:-e[1])[:3]; print('plus assidus:',[(e[2],e[1],f'{e[0]/e[1]:.0%}',e[3]) for e in most])
print('part du joueur le plus assidu: %.0f%%'%(100*most[0][1]/len(S13)))
print('\nvariantes:')
for sub,repl in (("Elixir Collector","Magic Archer"),("Arrows","Rage")):
    a,b=name2id[sub],name2id[repl]; T=(K-{a})|{b}
    v=[t for t in sides if {c['id'] for c in t[1]['cards']}==T]
    w=sum(t[3] for t in v); lo,hi=wil(w,len(v)); print(f'  {FR.get(a)} → {FR.get(b)}: {w/len(v):.0%} sur {len(v)} [{lo:.0%}–{hi:.0%}]')
ex=[t for t in sides if {c['id'] for c in t[1]['cards']}==K]; w=sum(t[3] for t in ex); print('  deck exact 7 j: %.0f%% sur %d'%(100*w/len(ex),len(ex)))
