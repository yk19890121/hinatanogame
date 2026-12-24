"""新機能（しんか・クイズ・きょうの もんだい・プレイヤー）の 効果音を A案／B案で 合成する

つかいかた:  SFX_STUDIO=<sfx-studio スキルの scripts フォルダ> python tools/se_design.py <出力先> [key,key,...]
  必要: numpy scipy pedalboard pyloudnorm と ffmpeg
  できた 出力先を tools/add_sounds.py se で ゲームに 取りこむ
"""
import os, sys
sys.path.insert(0, os.environ['SFX_STUDIO'])
from se_engine import *

C4, D4, E4, G4, A4 = 261.63, 293.66, 329.63, 392.0, 440.0
C5, D5, E5, F5, G5, A5, B5 = 523.25, 587.33, 659.26, 698.46, 783.99, 880.0, 987.77
C6, D6, E6, G6, A6, C7 = 1046.5, 1174.7, 1318.5, 1568.0, 1760.0, 2093.0
PENTA = [C5, D5, E5, G5, A5, C6, D6, E6, G6, A6, C7]


def riser(d, lo=600, hi=5000):
    """下から もりあがる 空気の 音"""
    t = T(d)
    return norm(svf(stn(d), lo * (hi / lo) ** (t / d), Q=2.0) * (t / d) ** 2)


def chime(d, notes, step, tau=0.4, idx=1.0):
    """notes を step びょうずつ ずらして 鳴らす 鈴"""
    c = blank(d)
    for i, f in enumerate(notes):
        add(c, pan(bell(f, d - i * step, tau, idx=idx), -0.5 + i / max(1, len(notes) - 1)), i * step, 1)
    return norm(c)


def roar(d, f0, vowel, att=0.05, tau=0.35, hold=0.2, rough=31):
    """長めの ほえ声（se_engine の growl より ながい）"""
    t = T(d)
    f = f0 * (1 + 0.25 * np.exp(-t / 0.12) - 0.12 * c01(t / d)) * drift(d, 45, 22)
    src = saw(f) + 0.7 * saw(f * 0.5 * 1.004) + 0.5 * filt(wn(d), 'bandpass', [200, 3500])
    src *= 1 + 0.55 * np.sin(2 * np.pi * rough * t)
    return norm(sat(norm(formant(src, vowel)), 3.5)) * ad(d, att, tau, hold=hold)


def flame(d, att=0.02, tau=0.4):
    """ボワッと 燃え上がる 音"""
    t = T(d)
    body = svf(wn(d), 350 + 2200 * np.exp(-t / 0.25) * c01(t / 0.05), Q=0.8, mode='low')
    body = body * (1 + 0.55 * norm(filt(wn(d), 'lowpass', 22)))
    air = filt(stn(d), 'bandpass', [1800, 7000])
    return norm(norm(pan(sat(norm(body), 1.8), 0)) + 0.12 * norm(air)) * ad(d, att, tau)


def whistle(d, f=2350, trill=36):
    """スポーツの ふえ"""
    t = T(d)
    env = c01(t / 0.012) * c01((d - t) / 0.03)
    tr = 1 + 0.55 * np.sin(2 * np.pi * trill * t)
    tone = np.sin(ph(arr(f, d) * (1 + 0.012 * np.sin(2 * np.pi * trill * t))))
    air = filt(wn(d), 'bandpass', [f * 0.9, f * 1.1])
    return norm(tone * tr + 1.2 * air + 0.25 * np.sin(ph(arr(f * 2, d)))) * env


# ---------------------------------------------------------------- しんか（ダンベル10こ）
def evolve(var):
    D = 1.9; L = D + 0.2; H0 = 0.2; d = L - H0; t = T(d)
    mix = blank(L)
    add(mix, riser(H0), 0, 0.5)
    add(mix, shimmer_rise(L, dur=0.2), 0, 0.4)
    hit = blank(d)
    if var == 'A':
        add(mix, verb(harp_gliss(L, PENTA, 0.18), 1.6, 0.4, seed=13), 0, 0.4)
        add(hit, brass_section(d, [130.81, 196.0, C4, E4, G4, C5], sustain=0.7), 0, 0.85)
        add(hit, choir([C5, E5, G5, C6], d, sustain=0.7), 0, 0.25)
        add(hit, timpani(d), 0, 0.6); add(hit, boom(d), 0, 0.6); add(hit, crash(d, 0.4), 0, 0.3)
    else:
        add(mix, comb_sweep(filt(stn(H0), 'highpass', 300) * 0.3, geo(180, 1100, H0), 0.92) * (T(H0) / H0), 0, 0.2)
        st = synth_stab(d, [130.81, C4, E4, G4, C5, E5])
        add(hit, st * (c01(t / 0.004) * np.exp(-np.maximum(t - 0.55, 0) / 0.3)), 0, 0.8)
        add(hit, boom(d, 62, 34, 0.4), 0, 0.75); add(hit, kick(0.3, 160, 50, 0.08), 0, 0.6)
        add(hit, crash(d, 0.5), 0, 0.3); add(hit, chime(d, [C6, E6, G6, C7], 0.07), 0, 0.3)
    add(mix, verb(hit, 2.0, 0.45, pre=0.02, seed=12), H0, 1.0)
    return finalize(mix, D, fade=0.35, kind='jingle')


# ---------------------------------------------------------------- メガシンカ（ダンベル20こ）
def mega_evolve(var):
    D = 2.6; L = D + 0.2; H0 = 0.34; d = L - H0; t = T(d)
    mix = blank(L)
    add(mix, riser(H0, 400, 8000), 0, 0.55)
    add(mix, shimmer_rise(L, dur=0.32, n=220), 0, 0.4)
    add(mix, reverse_swell(crash(0.4), 0.3), H0 - 0.3, 0.3)
    add(mix, ground_shake(), 0, 0.4)
    hit = blank(d)
    if var == 'A':
        add(mix, verb(harp_gliss(L, PENTA, 0.3), 1.8, 0.45, seed=13), 0, 0.4)
        add(hit, brass_section(d, [65.41, 130.81, 196.0, C4, E4, G4, C5, E5], sustain=1.4, release=0.4), 0, 0.85)
        add(hit, strings(d, [C4, G4, C5, E5, G5, C6], sustain=1.4), 0, 0.35)
        add(hit, choir([C5, E5, G5, C6, E6], d, sustain=1.3), 0, 0.32)
        add(hit, timpani(d), 0, 0.7); add(hit, boom(d, 55, 32, 0.6), 0, 0.8); add(hit, crash(d, 0.7), 0, 0.35)
        add(hit, chime(d, [C6, G6, C7], 0.02, tau=0.8), 0, 0.22)
    else:
        for k, (at, chord) in enumerate([(0.0, [130.81, C4, E4, G4]), (0.16, [146.83, D4, 369.99, A4]), (0.34, [164.81, E4, 415.30, 493.88, E5])]):
            ln = d - at; tt = T(ln)
            env = c01(tt / 0.004) * (np.exp(-tt / 0.05) * (tt < 0.12) if k < 2 else np.exp(-np.maximum(tt - 0.9, 0) / 0.35))
            add(hit, synth_stab(ln, chord) * env, at, 0.55 if k < 2 else 0.85)
            add(hit, kick(0.3, 150, 48, 0.07), at, 0.6)
        add(hit, boom(d - 0.34, 62, 30, 0.6), 0.34, 0.85); add(hit, crash(d - 0.34, 0.8), 0.34, 0.4)
        add(hit, choir([E5, 830.61, B5, E6], d - 0.34, att=0.05, sustain=0.9), 0.34, 0.25)
        add(hit, shimmer_rise(d - 0.34, dur=0.06, n=90), 0.34, 0.3)
    add(mix, verb(hit, 2.3, 0.5, pre=0.02, seed=14), H0, 1.0)
    return finalize(mix, D, fade=0.45, kind='jingle')


# ---------------------------------------------------------------- 系統ごとの アクセント（しんかの 音に かさねる）
def evo_fire(var):
    D = 1.3; L = D + 0.2; mix = blank(L)
    add(mix, flame(1.3, tau=0.4 if var == 'A' else 0.55), 0, 1.0)
    add(mix, norm(np.vstack([crackle(1.2, 260, (1500, 9000), 0.45), crackle(1.2, 260, (1500, 9000), 0.45)])), 0.03, 0.35)
    add(mix, whoosh(0.5, 0.1, lo=(200, 700, 250), mid=(500, 2000, 800), panr=(-0.3, 0.3)), 0, 0.3)
    add(mix, kick(0.5, 120, 40, 0.14), 0, 0.5)
    if var == 'B':
        add(mix, crack(0.1, (500, 5000), 0.025), 0, 0.6); add(mix, boom(1.2, 60, 34, 0.35), 0, 0.55)
        add(mix, grains(1.0, 120, ((600, 1500), (2500, 6000)), 0.2), 0.04, 0.25)
    return finalize(verb(mix, 1.4, 0.22, seed=81), D, fade=0.35, kind='attack')


def evo_machine(var):
    D = 1.3; L = D + 0.2; mix = blank(L)
    add(mix, mech_clank(300 if var == 'A' else 190), 0, 0.9)
    add(mix, kick(0.4, 140, 50, 0.08), 0, 0.5)
    add(mix, crack(0.05, (900, 7000), 0.008), 0, 0.5)
    servo = comb_sweep(filt(stn(0.45), 'highpass', 300) * 0.3, geo(130, 420, 0.45), 0.95)
    add(mix, norm(filt(servo, 'lowpass', 4000)) * ad(0.45, 0.04, 0.2, hold=0.2), 0.08, 0.5)
    add(mix, mech_clank(520 if var == 'A' else 330), 0.46, 0.7)
    add(mix, hydraulic_hiss(0.7), 0.48, 0.35)
    if var == 'B':
        add(mix, verb(steel_resonance(92, 1.2), 1.6, 0.3, seed=82), 0, 0.55)
        add(mix, mech_clank(250), 0.24, 0.6); add(mix, kick(0.3, 110, 45, 0.07), 0.46, 0.5)
    return finalize(width(verb(mix, 1.0, 0.22, seed=83), 1.1), D, fade=0.3, kind='attack')


def evo_sun(var):
    D = 1.5; L = D + 0.2; mix = blank(L)
    add(mix, verb(chime(L, [C5, E5, G5, C6, E6], 0.035, tau=0.5), 2.0, 0.5, bright=1.3, seed=84), 0, 0.75)
    add(mix, flame(0.8, att=0.05, tau=0.2), 0, 0.3)
    add(mix, verb(sparkle(1.2, 45, notes=[C6, E6, G6, C7], tdecay=0.25), 2.0, 0.7, seed=85), 0.05, 0.25)
    if var == 'A':
        add(mix, brass_section(L, [C4, G4, C5], sustain=0.5), 0, 0.5)
    else:
        add(mix, verb(choir([C5, E5, G5, C6], L, att=0.02, sustain=0.6), 2.2, 0.6, seed=86), 0, 0.55)
        add(mix, timpani(L, 98.0), 0, 0.5)
    return finalize(width(mix, 1.1), D, fade=0.4, kind='jingle')


def evo_moon(var):
    D = 1.6; L = D + 0.2; mix = blank(L)
    add(mix, verb(harp_gliss(L, [E5, A5, B5, E6, A6, 1975.5], 0.3), 2.4, 0.8, bright=1.3, seed=87), 0, 0.7)
    add(mix, verb(chime(L, [E6, B5 * 2], 0.02, tau=0.7), 2.4, 0.6, seed=88), 0, 0.4)
    add(mix, verb(glass(1.2, 25, 0.25), 2.0, 0.6, bright=1.3, seed=89), 0.05, 0.18)
    add(mix, whoosh(0.6, 0.1, lo=(400, 900, 500), mid=(1500, 4500, 2500), g=(0.3, 0.6, 0.5, 0.2)), 0, 0.3)
    if var == 'B':
        add(mix, verb(choir([E5, 830.61, B5, E6], L, att=0.04, vowel=OH, sustain=0.8, release=0.5), 2.6, 0.8, seed=90), 0, 0.55)
    return finalize(width(mix, 1.2), D, fade=0.5, kind='jingle')


def evo_dragon(var):
    D = 1.4 if var == 'A' else 1.6; L = D + 0.2; mix = blank(L)
    add(mix, roar(1.3, 105 if var == 'A' else 72, AH if var == 'A' else OH, tau=0.3, hold=0.25), 0, 1.0)
    add(mix, kick(0.6, 110, 36, 0.2), 0, 0.5)
    add(mix, whoosh(0.5, 0.12, lo=(150, 600, 200), mid=(400, 1400, 500)), 0, 0.5)
    add(mix, whoosh(0.5, 0.1, lo=(150, 500, 200), mid=(350, 1200, 500), panr=(0.7, -0.6)), 0.42, 0.35)
    if var == 'B':
        add(mix, flame(1.2, att=0.1, tau=0.4), 0.15, 0.4)
        add(mix, ground_shake(), 0, 0.3)
    return finalize(width(verb(mix, 2.0, 0.35, pre=0.02, seed=91), 1.15), D, fade=0.4, kind='impact')


def evo_tiger(var):
    D = 1.2; L = D + 0.2; mix = blank(L)
    for k, at in enumerate([0.0] if var == 'A' else [0.0, 0.13]):
        add(mix, verb(sword_shing(0.4, 2600 + 700 * k), 1.0, 0.3, seed=92), at, 0.45)
        add(mix, whoosh(0.3, 0.06, panr=(-0.8, 0.8) if k == 0 else (0.8, -0.8)), at, 0.55)
    add(mix, roar(1.0, 150 if var == 'A' else 128, AH, att=0.03, tau=0.2, hold=0.18, rough=44), 0.03 if var == 'A' else 0.2, 0.9)
    add(mix, kick(0.4, 130, 48, 0.08), 0, 0.5)
    return finalize(width(verb(mix, 1.2, 0.25, seed=93), 1.1), D, fade=0.3, kind='attack')


def evo_space(var):
    D = 1.6; L = D + 0.2; mix = blank(L); t = T(1.2)
    sweep = comb_sweep(filt(stn(1.2), 'highpass', 250) * 0.3, 140 + 900 * c01(t / 0.6) ** 2, 0.95)
    add(mix, norm(svf(sweep, 600 + 6000 * c01(t / 0.6), Q=1.0, mode='low')) * ad(1.2, 0.03, 0.3, hold=0.3), 0, 0.6)
    pings = chime(L, [G5, D6, A6, D6 * 2], 0.09, tau=0.3, idx=2.5)
    add(mix, verb(pings, 2.6, 0.7, seed=94), 0, 0.45)
    add(mix, pingpong(pings, L, delay=0.16), 0, 0.3)
    add(mix, boom(1.4, 58, 34, 0.35), 0, 0.5)
    add(mix, verb(sparkle(1.3, 60, 4000, 11000, 0.35), 2.4, 0.8, seed=95), 0.1, 0.22)
    if var == 'B':
        add(mix, verb(choir([G4, D5, A5], L, att=0.15, vowel=OH, sustain=0.9, release=0.45), 2.8, 0.8, seed=96), 0, 0.5)
        add(mix, shockwave(1.0, 260, 90), 0, 0.45)
    return finalize(width(mix, 1.2), D, fade=0.5, kind='jingle')


# ---------------------------------------------------------------- クイズの 正解・不正解
def pingpon(f, d, tau):
    """クイズ番組の チャイム（鉄琴）の 1音"""
    return norm(modal([f, f * 2, f * 3.01, f * 4.2], [1, 0.32, 0.12, 0.06], [tau, tau * 0.5, tau * 0.25, tau * 0.12], d)
                + 0.35 * pan(bell(f, d, tau * 0.6, idx=0.7), 0))


def quiz_correct(var):
    D = 1.3; L = D + 0.2; mix = blank(L)
    if var == 'A':   # ピンポーン！
        add(mix, pingpon(E6, 0.5, 0.22), 0, 0.85)
        add(mix, pingpon(C6, 1.3, 0.5), 0.2, 1.0)
        add(mix, pingpon(C5, 1.3, 0.35), 0.2, 0.35)
        add(mix, crack(0.02, (3000, 9000), 0.002), 0, 0.15); add(mix, crack(0.02, (3000, 9000), 0.002), 0.2, 0.15)
        return finalize(width(verb(mix, 1.2, 0.22, seed=110), 1.1), D, fade=0.4, kind='jingle')
    # ピロリロリン♪（駆け上がって 和音）
    for i, f in enumerate([G5, C6, E6, G6]):
        add(mix, pingpon(f, 0.4, 0.14), 0.065 * i, 0.7)
    for f, p in [(C6, -0.4), (E6, 0.0), (G6, 0.2), (C7, 0.4)]:
        add(mix, pan(bell(f, 1.0, 0.35, idx=0.9), p), 0.27, 0.45)
    add(mix, verb(sparkle(1.0, 35, notes=[C6 * 2, E6 * 2, G6 * 2], tdecay=0.2), 1.6, 0.7, seed=111), 0.27, 0.22)
    add(mix, kick(0.2, 420, 200, 0.04, drive=1.2), 0.27, 0.3)
    return finalize(width(verb(mix, 1.3, 0.25, seed=112), 1.15), D, fade=0.4, kind='jingle')


def buzz(d, f):
    """ブザー（やわらかめ）"""
    t = T(d)
    s = saw(arr(f, d)) + saw(arr(f * 1.012, d)) + 0.6 * np.sign(np.sin(2 * np.pi * f * t))
    return norm(filt(s, 'lowpass', 2200)) * c01(t / 0.008) * c01((d - t) / 0.03)


def quiz_wrong(var):
    if var == 'A':   # ブッブー
        D = 0.85; L = D + 0.2; mix = blank(L)
        add(mix, buzz(0.13, 196.0), 0, 0.9)
        add(mix, buzz(0.48, 196.0), 0.19, 0.9)
        return finalize(verb(mix, 0.5, 0.1, seed=113), D, fade=0.1, kind='jingle')
    # ぽよ〜ん（やさしい「おしい」）
    D = 0.95; L = D + 0.2; mix = blank(L)
    for i, (f, at) in enumerate([(E5, 0.0), (C5 * 0.944, 0.17)]):   # ミ → シ
        add(mix, pingpon(f, 0.6, 0.18), at, 0.75)
        add(mix, pan(norm(pluck(f / 2, 0.6, bright=0.4, decay=0.99)), 0), at, 0.6)
    t = T(0.6)
    boing = np.sin(ph(expto(330, 196, 0.6, 0.18) * (1 + 0.07 * np.sin(2 * np.pi * 11 * t) * np.exp(-t / 0.3))))
    add(mix, pan(norm(boing + 0.25 * boing ** 3) * ad(0.6, 0.012, 0.18), 0), 0.17, 0.55)
    return finalize(verb(mix, 0.8, 0.18, seed=114), D, fade=0.25, kind='jingle')


# ---------------------------------------------------------------- クイズ
def quiz_hint(var):
    D = 0.45; L = D + 0.2; mix = blank(L)
    if var == 'A':   # ピロン
        add(mix, pan(bell(E6, 0.5, 0.09, idx=0.8), -0.2), 0, 0.8)
        add(mix, pan(bell(A6, 0.45, 0.12, idx=0.8), 0.2), 0.08, 1.0)
        add(mix, crack(0.02, (3000, 9000), 0.002), 0, 0.2)
    else:            # ポワン（木の 音）
        add(mix, pan(norm(pluck(G5, 0.45, bright=0.45, decay=0.99)), -0.1), 0, 0.9)
        add(mix, pan(norm(pluck(D6, 0.4, bright=0.45, decay=0.99)), 0.2), 0.07, 0.8)
        add(mix, kick(0.1, 500, 260, 0.03, drive=1.2), 0, 0.4)
    return finalize(verb(mix, 0.5, 0.12, seed=97), D, fade=0.22, kind='ui')


def flag_break(var):
    D = 0.65; L = D + 0.2; mix = blank(L)
    add(mix, crack(0.04, (1500, 9000), 0.006), 0, 0.9)
    add(mix, kick(0.2, 260, 90, 0.035), 0, 0.5)
    if var == 'A':   # パリーン
        add(mix, glass(0.65, 45, 0.07), 0, 0.85)
        add(mix, norm(filt(stn(0.2), 'highpass', 3000) * ad(0.2, 0.002, 0.04)), 0, 0.35)
    else:            # パカッ・キラキラ（やさしい）
        add(mix, norm(filt(wn(0.15), 'bandpass', [300, 1800]) * np.exp(-T(0.15) / 0.025)), 0, 0.8)
        add(mix, grains(0.5, 60, ((900, 2500), (3500, 8000)), 0.08), 0.01, 0.45)
        add(mix, chime(0.6, [C6, E6, G6, C7], 0.035, tau=0.12), 0.03, 0.55)
    return finalize(width(verb(mix, 0.8, 0.2, seed=98), 1.15), D, fade=0.2, kind='hit')


def otasuke(var):
    D = 1.1; L = D + 0.2; mix = blank(L)
    if var == 'A':   # ハープと 小さな ラッパ「パパーン」
        add(mix, verb(harp_gliss(L, [G4, C5, E5, G5, C6], 0.14), 1.6, 0.4, seed=99), 0, 0.55)
        add(mix, brass_section(0.16, [C4, E4, G4], sustain=0.08, release=0.04), 0.06, 0.6)
        add(mix, brass_section(0.9, [G4, C5, E5], sustain=0.4, release=0.2), 0.24, 0.8)
        add(mix, timpani(0.8), 0.24, 0.35)
    else:            # ポン・ポン・キラーン
        add(mix, norm(punch_kit()['slap']), 0, 0.4)
        add(mix, chime(L, [G5, C6, E6, G6], 0.09, tau=0.35), 0, 0.85)
        add(mix, whoosh(0.5, 0.2), 0, 0.35)
        add(mix, verb(sparkle(0.8, 30, notes=[C6, E6, G6, C7]), 1.6, 0.6, seed=100), 0.3, 0.25)
    return finalize(width(verb(mix, 1.4, 0.3, seed=101), 1.1), D, fade=0.3, kind='jingle')


# ---------------------------------------------------------------- プレイヤー・きょうの もんだい
def player_new(var):
    D = 1.3; L = D + 0.2; mix = blank(L)
    if var == 'A':
        add(mix, verb(harp_gliss(L, [C5, E5, G5, A5, C6, E6], 0.2), 1.8, 0.5, seed=102), 0, 0.65)
        add(mix, chime(L, [C6, G6, C7], 0.02, tau=0.45), 0.22, 0.6)
        add(mix, strings(L, [C4, G4, E5], att=0.08, sustain=0.55, release=0.25), 0.05, 0.3)
    else:
        t = T(0.3)
        add(mix, norm(synth_stab(0.3, [C5, E5, G5]) * np.exp(-t / 0.07)), 0, 0.5)
        add(mix, norm(synth_stab(0.9, [F5, A5, C6]) * ad(0.9, 0.004, 0.22)), 0.16, 0.6)
        add(mix, kick(0.25, 170, 60, 0.06), 0, 0.5); add(mix, kick(0.25, 170, 60, 0.06), 0.16, 0.5)
        add(mix, sparkle(1.0, 30, notes=[C7, E6, G6, A6]), 0.16, 0.3)
    add(mix, kick(0.2, 500, 220, 0.04, drive=1.2), 0, 0.3)
    return finalize(width(verb(mix, 1.6, 0.32, seed=103), 1.15), D, fade=0.35, kind='jingle')


def daily_start(var):
    D = 0.9; L = D + 0.2; mix = blank(L)
    if var == 'A':   # ピッ・ピーッ（ふえ）
        add(mix, pan(whistle(0.11), 0), 0, 0.8)
        add(mix, pan(whistle(0.42), 0), 0.17, 0.85)
        add(mix, kick(0.3, 140, 55, 0.07), 0.17, 0.35)
    else:            # ドン・ドン・シャン
        add(mix, timpani(0.5, 98.0), 0, 0.7); add(mix, kick(0.3, 170, 70, 0.07), 0, 0.6)
        add(mix, timpani(0.6, 130.81), 0.18, 0.85); add(mix, kick(0.3, 180, 70, 0.07), 0.18, 0.7)
        add(mix, crash(0.7, 0.2), 0.36, 0.4); add(mix, chime(0.7, [C6, G6], 0.01, tau=0.2), 0.36, 0.45)
    return finalize(width(verb(mix, 0.9, 0.18, seed=104), 1.1), D, fade=0.25, kind='jingle')


def stamp_get(var):
    D = 2.4; L = D + 0.2; H0 = 0.34; d = L - H0; t = T(d)
    mix = blank(L)
    # スタンプを「ドン！」
    add(mix, kick(0.4, 170, 60, 0.07), 0, 0.9)
    add(mix, norm(filt(wn(0.2), 'bandpass', [150, 1400]) * np.exp(-T(0.2) / 0.035)), 0, 0.9)
    add(mix, crack(0.03, (1500, 7000), 0.004), 0, 0.5)
    hit = blank(d)
    if var == 'A':
        for at, chord, ln in [(0.0, [C4, E4, G4], 0.14), (0.15, [C4, E4, G4], 0.14), (0.30, [E4, G4, C5], 0.14)]:
            add(hit, brass_section(ln, chord, sustain=0.07, release=0.03), at, 0.6)
        add(hit, brass_section(d - 0.45, [130.81, C4, G4, C5, E5], sustain=0.9), 0.45, 0.9)
        add(hit, choir([C5, E5, G5, C6], d - 0.45, sustain=0.9), 0.45, 0.25)
        add(hit, timpani(d - 0.45), 0.45, 0.6); add(hit, crash(d - 0.45, 0.6), 0.45, 0.3)
    else:
        add(hit, coin_chime(), 0, 0.6)
        add(hit, chime(d, PENTA, 0.045, tau=0.3), 0.05, 0.6)
        add(hit, norm(synth_stab(d - 0.55, [C4, E4, G4, C5, E5]) * ad(d - 0.55, 0.004, 0.35, hold=0.3)), 0.55, 0.75)
        add(hit, boom(d - 0.55, 62, 34, 0.4), 0.55, 0.6); add(hit, crash(d - 0.55, 0.5), 0.55, 0.3)
    add(hit, verb(sparkle(1.4, 50, notes=[C6, E6, G6, C7], tdecay=0.35), 2.0, 0.7, seed=105), 0.45, 0.2)
    add(mix, verb(hit, 2.0, 0.42, pre=0.02, seed=106), H0, 1.0)
    return finalize(width(mix, 1.05), D, fade=0.4, kind='jingle')


def S(key, short, name, ono, use, kind, fn, a, b, swell=False):
    return dict(key=key, short=short, file=key + '.mp3', name=name, ono=ono, use=use, kind=kind, swell=swell,
                A=(fn, a), B=(fn, b))


SPECS = [
    S('quiz_correct', '正解', 'クイズの 正解', 'ピンポーン！', 'クイズで こたえて 正解だった瞬間', 'jingle', quiz_correct,
      'クイズ番組の王道「ピンポーン！」', '駆け上がって和音がきらめく「ピロリロリン♪」'),
    S('quiz_wrong', '不正解', 'クイズの 不正解', 'ブッブー', 'クイズで こたえて まちがえた瞬間', 'jingle', quiz_wrong,
      'クイズ番組の「ブッブー」。耳に痛くないやわらかめ', '下がる2音と「ぽよ〜ん」。叱られた感じのしないやさしい音'),
    S('evolve', '進化', 'しんか', 'シュワッ、ジャーン！', 'ダンベル10こで しんかした瞬間', 'jingle', evolve,
      'ハープが駆け上がって、ブラス・合唱・ティンパニのファンファーレ', 'アニメ型。チャージ音からシンセの和音と低音の一撃', True),
    S('mega_evolve', 'メガ', 'メガシンカ', 'ゴゴゴ、ジャジャーン！！', 'ダンベル20こで メガシンカした瞬間', 'jingle', mega_evolve,
      '地鳴りから大編成オーケストラが長く鳴る', '地鳴りからシンセの3段上がり', True),
    S('evo_fire', '炎', '系統アクセント：ほのお', 'ボワァッ', 'しんかの音に重ねる（ほのお・マグマ）', 'attack', evo_fire,
      '燃え上がる炎とはぜる音', '爆発ぎみ。重い一撃と火の粉'),
    S('evo_machine', '機械', '系統アクセント：パワーアーム', 'ガシャン、ウィーン、プシュー', 'しんかの音に重ねる（パワーアーム・ショベルロボ）', 'attack', evo_machine,
      '金具がはまり、モーターが上がって排気', '鉄骨の響きを足した重い合体'),
    S('evo_sun', '太陽', '系統アクセント：たいよう', 'パァァッ', 'しんかの音に重ねる（たいよう・たいようおう）', 'jingle', evo_sun,
      '明るい鈴と短いラッパ', '合唱とティンパニの神々しい光'),
    S('evo_moon', '月', '系統アクセント：つき', 'キラララ…', 'しんかの音に重ねる（つきの きし・てんし）', 'jingle', evo_moon,
      'ハープとガラスの静かなきらめき', '天使の合唱を足した柔らかい光'),
    S('evo_dragon', '竜', '系統アクセント：ドラゴン', 'ガオォォッ、バサッ', 'しんかの音に重ねる（ドラゴン・ドラゴンキング）', 'impact', evo_dragon,
      '竜の咆哮と羽ばたき', 'より低く太い咆哮に炎と地鳴り'),
    S('evo_tiger', '虎', '系統アクセント：タイガー', 'シャッ、ガルルッ', 'しんかの音に重ねる（タイガー・ホワイトタイガー）', 'attack', evo_tiger,
      '爪の一振りと短い唸り', '爪の二連撃のあとに唸り'),
    S('evo_space', '宇宙', '系統アクセント：うちゅう', 'ヒュワーン', 'しんかの音に重ねる（うちゅう・ぎんが）', 'jingle', evo_space,
      '上昇するうねりと、こだまする電子の鈴', '低い合唱と衝撃波を足した壮大な宇宙'),
    S('quiz_hint', 'ヒント', 'ヒントを みる', 'ピロン', 'クイズの「ヒントを みる」を押した瞬間', 'ui', quiz_hint,
      '澄んだ鈴の2音', '木の音の「ポワン」'),
    S('flag_break', '旗', 'こっきが はじける', 'パリーン', 'せかいいさんで正解し、旗が4つに割れる瞬間', 'hit', flag_break,
      'ガラスが割れる「パリーン」', '軽く弾けて鈴がきらめく、やさしい音'),
    S('otasuke', 'おたすけ', 'おたすけの一撃', 'パパーン！', 'まちがえたあと「いっしょに いこう！」が出る瞬間', 'jingle', otasuke,
      'ハープと小さなラッパ', 'ポンと上がる鈴と風'),
    S('player_new', '登録', 'プレイヤー登録', 'ポロロン♪', 'あたらしいプレイヤーを作った瞬間', 'jingle', player_new,
      'ハープと鈴と弦の「ようこそ」', 'ポップなシンセの2段'),
    S('daily_start', '開始', 'きょうの もんだい開始', 'ピッピーッ！', '「はじめる」「つづきから」を押した瞬間', 'jingle', daily_start,
      '運動会の笛', '太鼓2発とシンバル'),
    S('stamp_get', 'スタンプ', 'スタンプ ゲット', 'ドン！ パパパパーン', 'きょうの もんだいを全部クリアした結果画面', 'jingle', stamp_get,
      'スタンプの音のあとに金管ファンファーレ', 'スタンプの音のあとにコインと鈴の駆け上がり'),
]

if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else 'se_out'
    only = sys.argv[2].split(',') if len(sys.argv) > 2 else None
    render(SPECS, out, title='マッチョRUN 新機能SE 聴き比べ', only=only)
