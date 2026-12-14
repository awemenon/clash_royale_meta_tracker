"""Bande-son de « La Compo du jour » (vestiaire du Coach), dérivée de motion/labo/audio.py.

`python motion/deck/audio.py '<TIMELINE json>' sortie.wav [dossier voix]` (TIMELINE = window.TIMELINE de deck.html)
- Groove sportif : piano électrique sur I–V–vi–IV (sol majeur), basse, charleston, claps sur les temps 2 et 4.
- Voix du Coach (D156) : répliques de TIMELINE.VOICE lues dans <dossier voix>/<id>.wav (motion/voix.py) ; la musique baisse dessous.
- Repères : fanfare (ouverture), coup de sifflet (sifflet), tic de carte posée (tick), souffle (whoosh), arpège montant (up), descendant (down).
"""
import json, sys, wave
import numpy as np

tl = json.loads(sys.argv[1]); OUT = sys.argv[2] if len(sys.argv) > 2 else "audio.wav"
VOIX_DIR = sys.argv[3] if len(sys.argv) > 3 else None
SR = 44100; T = tl["T_END"]; n = int(SR * T); out = np.zeros((n, 2)); rng = np.random.default_rng(7)
mt = lambda m: 440 * 2 ** ((m - 69) / 12)

def add(sig, t0, gain=1.0, pan=0.0):
    i = int(t0 * SR); j = min(n, i + len(sig))
    if j <= i: return
    s = sig[: j - i] * gain; out[i:j, 0] += s * (1 - pan); out[i:j, 1] += s * (1 + pan)

def epiano(f, L, vel=1.0):
    t = np.arange(int(L * SR)) / SR
    s = np.sin(2 * np.pi * f * t + 1.2 * np.exp(-t * 4) * np.sin(2 * np.pi * f * 2 * t))  # petite FM : timbre « Rhodes »
    s += .25 * np.sin(2 * np.pi * f * 3 * t) * np.exp(-t * 6)
    env = np.minimum(1, t / .01) * np.exp(-t * 1.6) * (1 + .15 * np.sin(2 * np.pi * 5 * t))
    rel = np.minimum(1, (L - t) / .15); return s * env * rel * vel

def mood_at(t):
    return 1

BPM = 112; beat = 60 / BPM; bar = 4 * beat
MAJ = [[55, 59, 62, 67], [50, 54, 57, 62], [52, 55, 59, 64], [48, 52, 55, 60]]   # I V vi IV (sol majeur, ambiance stade)
MIN = [[57, 60, 64, 67], [62, 65, 69, 72], [52, 56, 59, 62], [57, 60, 64, 67]]   # i7 iv7 V7 i7 (la mineur)
t0 = 0.0; k = 0
while t0 < T - .5:
    chords = MAJ if mood_at(t0 + .1) >= 0 else MIN
    ch = chords[k % 4]
    for hit, dur in ((0, 1.6 * beat), (2.5 * beat, 1.4 * beat)):              # comping syncopé
        for m in ch: add(epiano(mt(m), dur), t0 + hit, .045, pan=(m % 5 - 2) * .12)
    root = mt(ch[0] - 24)
    for b in range(4):                                                         # basse marchée
        f = root * [1, 1.5, 1.335, 1.26][b]; L = int(beat * .9 * SR); t = np.arange(L) / SR
        add(np.sin(2 * np.pi * f * t) * np.exp(-t * 3) * np.minimum(1, t / .01), t0 + b * beat, .16)
    for b in range(8):                                                         # balais (bruit filtré)
        L = int(.09 * SR); x = rng.standard_normal(L); x = np.convolve(x, np.ones(6) / 6, "same")
        add(x * np.exp(-np.arange(L) / SR * 40) * (.6 if b % 2 else 1), t0 + b * beat / 2, .035, pan=.35)
    for b in (1, 3):                                                           # claps (temps 2 et 4)
        L = int(.15 * SR); x = rng.standard_normal(L); env = np.exp(-np.arange(L) / SR * 30)
        add(np.diff(x, prepend=0) * env, t0 + b * beat, .05, pan=-.2)
    t0 += bar; k += 1

def bell():
    L = int(2.5 * SR); t = np.arange(L) / SR; s = np.zeros(L)
    for r, a, d in ((1, 1, 1.2), (2.76, .5, 2.2), (5.4, .25, 3.5), (8.9, .12, 5)):
        s += a * np.sin(2 * np.pi * 880 * r * t) * np.exp(-t * d)
    return s * np.minimum(1, t / .002)
def whoosh():
    L = int(.45 * SR); x = rng.standard_normal(L); t = np.arange(L) / SR
    y = np.zeros(L); acc = 0; a = .02
    for i in range(L): a = .02 + .25 * (i / L); acc += a * (x[i] - acc); y[i] = acc
    return y * np.sin(np.pi * t / t[-1]) * 1.8
def arp(up=True, big=False):
    notes = [72, 76, 79, 84] + ([88] if big else []); notes = notes if up else [79, 75, 72, 67] + ([63] if big else [])
    L = int(1.2 * SR); s = np.zeros(L)
    for i, m in enumerate(notes):
        e = epiano(mt(m), .5, 1.0); j = int(i * .07 * SR); s[j:j + len(e)] += e[: L - j]
    return s
def gliss():
    L = int(.6 * SR); t = np.arange(L) / SR; f = 520 * np.exp(-t * 1.6)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3) * .8

def sifflet():
    """Coup de sifflet d'arbitre : deux brefs, sifflement aigu modulé (roulement de la bille) + souffle."""
    L = int(.75 * SR); t = np.arange(L) / SR; s = np.zeros(L)
    for a, b in ((0, .16), (.24, .7)):
        m = (t >= a) & (t < b); tt = t[m] - a
        f = 2900 + 180 * np.sign(np.sin(2 * np.pi * 34 * tt))
        ph = 2 * np.pi * np.cumsum(f) / SR
        env = np.minimum(1, tt / .01) * np.minimum(1, (b - a - tt) / .03)
        s[m] = (np.sin(ph) + .3 * np.sin(2 * ph)) * env + rng.standard_normal(m.sum()) * .15 * env
    return s
def tick():
    L = int(.08 * SR); t = np.arange(L) / SR
    return np.sin(2 * np.pi * 1800 * t) * np.exp(-t * 70) + rng.standard_normal(L) * np.exp(-t * 120) * .3

for c in tl["CUES"]:
    k = c["k"]
    if k == "bell": add(bell(), c["t"], .22)
    elif k == "sifflet": add(sifflet(), c["t"], .16)
    elif k == "tick": add(tick(), c["t"], .10, pan=.1)
    elif k == "whoosh": add(whoosh(), max(0, c["t"] - .15), .12)
    elif k == "up": add(arp(True, c.get("big")), c["t"], .22 if c.get("big") else .16, pan=.15)
    elif k == "down": add(arp(False, c.get("big")), c["t"], .16); add(gliss(), c["t"] + .1, .10)
    elif k == "boom":                                                       # impact de la boule de démolition
        L_ = int(1.2 * SR); t_ = np.arange(L_) / SR; f_ = 40 + 90 * np.exp(-t_ * 25)
        sig = np.sin(2 * np.pi * np.cumsum(f_) / SR) * np.exp(-t_ * 3.5) + rng.standard_normal(L_) * np.exp(-t_ * 9) * .5
        add(sig, c["t"], .45)
    elif k == "fanfare": add(arp(True, True), c["t"], .22); add(arp(True, True), c["t"] + .35, .16, pan=-.2); add(bell(), c["t"] + .7, .10)

# Voix : mixée au centre, musique et effets baissés à 30 % pendant qu'elle parle (fondus de 0,2 s)
if VOIX_DIR and tl.get("VOICE"):
    out /= max(1e-9, np.abs(out).max() / .89)
    voice = np.zeros(n); duck = np.ones(n)
    for v in tl["VOICE"]:
        w = wave.open(f"{VOIX_DIR}/{v['id']}.wav"); sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(float) / 32768
        a = np.interp(np.arange(int(len(a) * SR / sr)) * sr / SR, np.arange(len(a)), a)   # rééchantillonnage à 44,1 kHz
        a /= max(1e-9, np.abs(a).max()); i = int(v["t"] * SR); j = min(n, i + len(a))
        voice[i:j] += a[: j - i]; duck[max(0, i - int(.15 * SR)):min(n, j + int(.25 * SR))] = .3
    k = int(.2 * SR); duck = np.convolve(np.pad(duck, k, mode="edge"), np.ones(k) / k, "same")[k:-k]
    out = out * duck[:, None] * .8 + voice[:, None] * .9
fade_in = int(.5 * SR); out[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
fo = int(1.2 * SR); out[-fo:] *= np.linspace(1, 0, fo)[:, None]
out /= max(1e-9, np.abs(out).max() / .89)
w = wave.open(OUT, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((out * 32767).astype(np.int16).tobytes()); w.close(); print("ok", round(T, 2))
