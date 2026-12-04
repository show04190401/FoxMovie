# -*- coding: utf-8 -*-
"""
推理ミステリー ショート動画ジェネレーター
「洋館の宝石盗難事件 ― 犯人は誰？」

映像(PIL) / ナレーション(Open JTalk) / BGM・効果音(numpy合成) をすべて生成し、
ffmpeg で 1080x1920 / 30fps の縦型 MP4 にまとめる。

必要: python3 (Pillow, numpy), ffmpeg, open_jtalk + naist-jdic + nitech_jp_atr503_m001
実行: python3 make_video.py   ->  mystery_short.mp4
"""
import math
import os
import random
import re
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build")
OUT = os.path.join(HERE, "mystery_short.mp4")
os.makedirs(BUILD, exist_ok=True)

W, H, FPS = 1080, 1920, 30
SR = 48000
FONT = "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"
DIC = "/var/lib/mecab/dic/open-jtalk/naist-jdic"
VOICE = "/usr/share/hts-voice/nitech-jp-atr503-m001/nitech_jp_atr503_m001.htsvoice"

RED = (230, 40, 60)
GOLD = (255, 205, 70)
WHITE = (255, 255, 255)
CYAN = (120, 220, 255)

random.seed(7)
np.random.seed(7)

# ---------------------------------------------------------------------------
# 脚本
#   speaker: narr / det / A / B / C   (声色と名札に使う)
#   sub: 字幕。{r:...} 赤, {y:...} 金 でハイライト。\n で改行
#   tts: 読み上げ文 (人名はかなで正確に読ませる)
#   vis: 画面の種類
# ---------------------------------------------------------------------------
SUSPECTS = {
    "A": dict(name="執事・黒田", kind="butler", rim=(150, 120, 255)),
    "B": dict(name="メイド・白石", kind="maid", rim=(255, 140, 200)),
    "C": dict(name="運転手・赤井", kind="driver", rim=(255, 170, 80)),
}

BEATS = [
    dict(vis="hook", speaker="narr", thunder=True,
         sub="この中に ひとりだけ\n{r:ウソ}をついている人がいる",
         tts="この中に、ひとりだけ、ウソをついている人がいる。"),
    dict(vis="title", speaker="narr",
         sub="あなたは {y:見抜けるか？}",
         tts="あなたは、見抜けるか。"),
    dict(vis="mansion", speaker="narr", thunder=True,
         sub="嵐の夜――\n資産家・西園寺家の屋敷で\n事件は起きた",
         tts="嵐の夜。資産家、さいおんじ家の屋敷で、事件は起きた。"),
    dict(vis="jewel", speaker="narr",
         sub="夫人の部屋から\n大切な{y:宝石}が盗まれた",
         tts="夫人の部屋から、大切な宝石が、盗まれたのだ。"),
    dict(vis="lineup", speaker="narr",
         sub="部屋の鍵を持つのは\n使用人の{y:3人}だけ",
         tts="部屋の鍵を持っていたのは、使用人の三人だけ。"),
    dict(vis="detective", speaker="det",
         sub="「奥様の{y:宝石}が盗まれました。\n午後9時、皆さんは\nどこで何をしていましたか？」",
         tts="奥様の宝石が、盗まれました。午後九時、皆さんは、どこで、何をしていましたか？"),
    dict(vis="suspect", who="A", speaker="A",
         sub="「書斎で旦那様の\n手紙を整理しておりました。\n宝石が盗まれたなど…」",
         tts="わたくしは、書斎で、旦那様の手紙を整理しておりました。宝石が盗まれたなど、信じられません。"),
    dict(vis="suspect", who="B", speaker="B",
         sub="「キッチンで仕込みを\nしていました。奥様の\nお部屋には入っていません」",
         tts="わたしは、キッチンで、料理の仕込みをしていました。奥様のお部屋には、一度も入っていません。"),
    dict(vis="suspect", who="C", speaker="C",
         sub="「ガレージで車を\n磨いてました。まさか、あの\n真珠のネックレスが…」",
         tts="おれは、ガレージで、車を磨いてました。まさか、あの、真珠のネックレスが、盗まれるなんて。"),
    dict(vis="question", speaker="narr", ding=True,
         sub="{r:犯人は誰？}",
         tts="さて。犯人は、誰だろうか。"),
    dict(vis="question", speaker="narr", hint=True,
         sub="ヒント：{y:探偵のセリフ}を\nよく思い出してほしい",
         tts="ヒント。探偵の言葉を、よく思い出してほしい。"),
    dict(vis="countdown", speaker=None, dur=5.0, pre=0.2,
         sub="考える時間", tts=None),
    dict(vis="reveal", speaker="narr", hit=True, thunder=True, pre=0.4,
         sub="犯人は――\n{r:運転手・赤井}",
         tts="答えは、運転手の、あかい。"),
    dict(vis="quote_det", speaker="narr",
         sub="探偵は「{y:宝石}が盗まれた」\nとしか言っていない",
         tts="探偵は、宝石が盗まれた、としか、言っていない。"),
    dict(vis="quote_c", speaker="narr",
         sub="なのに赤井は\n「{r:真珠のネックレス}」\nと口にした",
         tts="それなのに、あかいは、真珠のネックレス、と、口にした。"),
    dict(vis="logic", speaker="narr",
         sub="盗まれた物が何かを\n知っているのは――\n{r:犯人だけ}",
         tts="盗まれた物が、何かを知っているのは、犯人だけなのだ。"),
    dict(vis="end", speaker="narr", ding=True,
         sub="見抜けた人は\nコメントで「{y:名探偵}」\nと書いてね",
         tts="見抜けた人は、コメントで、名探偵、と書いてね。"),
]

VOICES = {  # open_jtalk: -fm 半音シフト, -r 話速, -jf 抑揚
    "narr": dict(fm=-1.0, r=1.28, jf=1.1),
    "det": dict(fm=-3.0, r=1.25, jf=1.2),
    "A": dict(fm=-6.0, r=1.2, jf=1.0),
    "B": dict(fm=6.5, r=1.3, jf=1.3),
    "C": dict(fm=1.0, r=1.32, jf=1.3),
}

SPEAKER_TAG = {
    "det": ("探偵", CYAN),
    "A": (SUSPECTS["A"]["name"], SUSPECTS["A"]["rim"]),
    "B": (SUSPECTS["B"]["name"], SUSPECTS["B"]["rim"]),
    "C": (SUSPECTS["C"]["name"], SUSPECTS["C"]["rim"]),
}


# ---------------------------------------------------------------------------
# 音声
# ---------------------------------------------------------------------------
def tts(text, speaker, path):
    v = VOICES[speaker]
    subprocess.run(
        ["open_jtalk", "-x", DIC, "-m", VOICE, "-ow", path,
         "-fm", str(v["fm"]), "-r", str(v["r"]), "-jf", str(v["jf"])],
        input=text.encode("utf-8"), check=True)
    with wave.open(path) as w:
        assert w.getframerate() == SR
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    a = data.astype(np.float32) / 32768.0
    # 先頭・末尾の無音を削り、読点の間 (無音区間) を最大 0.14 秒に詰める
    blk = 480
    nb = len(a) // blk
    loud = np.abs(a[: nb * blk]).reshape(nb, blk).max(axis=1) > 0.01
    keep = []
    run = 0
    started = False
    for i, l in enumerate(loud):
        if l:
            started = True
            run = 0
            keep.append(i)
        elif started:
            run += 1
            if run <= 14:
                keep.append(i)
    while keep and not loud[keep[-1]]:
        keep.pop()
    out = np.concatenate([a[i * blk:(i + 1) * blk] for i in keep] + [np.zeros(int(0.06 * SR), np.float32)])
    return out


def build_timeline():
    t = 0.6  # 冒頭の間
    for i, b in enumerate(BEATS):
        t += b.get("pre", 0.0)
        if b["tts"]:
            b["audio"] = tts(b["tts"], b["speaker"], os.path.join(BUILD, f"v{i:02d}.wav"))
            b["dur"] = len(b["audio"]) / SR + 0.28
        b["start"] = t
        t += b["dur"]
    return t + 1.2


def env_exp(n, tau):
    return np.exp(-np.arange(n) / (tau * SR))


def lowpass(x, alpha):
    # 1次IIR (ベクトル化のため簡易に scipy なしで実装)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(0, len(x), 4096):
        seg = x[i:i + 4096]
        out = np.empty_like(seg)
        for j, s in enumerate(seg):
            acc += alpha * (s - acc)
            out[j] = acc
        y[i:i + 4096] = out
    return y


def smooth_noise(n, k):
    """移動平均で低域だけにしたノイズ (高速)"""
    x = np.random.randn(n + k).astype(np.float32)
    c = np.cumsum(x)
    y = (c[k:] - c[:-k]) / k
    return y[:n] / (np.std(y) + 1e-9)


def make_audio(total):
    n = int(total * SR)
    t = np.arange(n) / SR
    mix = np.zeros(n, np.float32)

    # --- ドローン (Aマイナー: A1, E2, C3 を薄く)
    lfo = 0.6 + 0.4 * np.sin(2 * np.pi * 0.08 * t)
    drone = (np.sin(2 * np.pi * 55 * t) * 0.5 + np.sin(2 * np.pi * 82.4 * t) * 0.3
             + np.sin(2 * np.pi * 130.8 * t + np.sin(2 * np.pi * 0.3 * t)) * 0.12)
    mix += (drone * lfo * 0.10).astype(np.float32)

    # --- 雨音 (帯域を絞ったノイズ)
    rain = np.random.randn(n).astype(np.float32)
    rain = rain - np.concatenate([[0], rain[:-1]]) * 0.6
    mix += rain * 0.012

    # --- 不穏なピアノ (A minor のフレーズを繰り返し)
    notes = [220.0, 261.6, 329.6, 311.1, 220.0, 207.7, 246.9, 196.0]
    step = 1.5
    k = 0
    tt = 1.0
    while tt < total - 1:
        f = notes[k % len(notes)]
        ln = int(2.5 * SR)
        s = int(tt * SR)
        e = min(n, s + ln)
        seg_t = np.arange(e - s) / SR
        tone = (np.sin(2 * np.pi * f * seg_t) + 0.4 * np.sin(2 * np.pi * 2 * f * seg_t)
                + 0.15 * np.sin(2 * np.pi * 3 * f * seg_t)) * np.exp(-seg_t * 2.2)
        mix[s:e] += (tone * 0.05).astype(np.float32)
        k += 1
        tt += step

    def add(sig, at, gain=1.0):
        s = int(at * SR)
        e = min(n, s + len(sig))
        if s < n:
            mix[s:e] += sig[: e - s] * gain

    # --- 雷
    def thunder():
        ln = int(3.0 * SR)
        crack = np.random.randn(int(0.15 * SR)).astype(np.float32) * env_exp(int(0.15 * SR), 0.03)
        rumble = smooth_noise(ln, 40) * env_exp(ln, 0.9) * (1 - np.exp(-np.arange(ln) / (0.05 * SR)))
        sig = rumble * 0.5
        sig[: len(crack)] += crack * 0.5
        return sig.astype(np.float32)

    # --- ドン (正解発表)
    def hit():
        ln = int(2.0 * SR)
        st = np.arange(ln) / SR
        f = 90 * np.exp(-st * 3) + 38
        ph = 2 * np.pi * np.cumsum(f) / SR
        sig = np.sin(ph) * np.exp(-st * 2.0)
        sig += smooth_noise(ln, 8) * np.exp(-st * 12) * 0.3
        return (sig * 0.8).astype(np.float32)

    def ding():
        ln = int(1.6 * SR)
        st = np.arange(ln) / SR
        sig = (np.sin(2 * np.pi * 1318.5 * st) + 0.5 * np.sin(2 * np.pi * 1975.5 * st)) * np.exp(-st * 3)
        return (sig * 0.18).astype(np.float32)

    def tick(hi):
        ln = int(0.06 * SR)
        st = np.arange(ln) / SR
        f = 2200 if hi else 1600
        return (np.sin(2 * np.pi * f * st) * np.exp(-st * 90) * 0.35).astype(np.float32)

    def heartbeat():
        ln = int(0.5 * SR)
        st = np.arange(ln) / SR
        one = np.sin(2 * np.pi * 55 * st) * np.exp(-st * 18)
        sig = one.copy()
        d = int(0.18 * SR)
        sig[d:] += one[: ln - d] * 0.7
        return (sig * 0.6).astype(np.float32)

    for b in BEATS:
        if b.get("thunder"):
            add(thunder(), b["start"] - 0.05, 0.9)
        if b.get("hit"):
            add(hit(), b["start"], 1.0)
        if b.get("ding"):
            add(ding(), b["start"], 1.0)
        if b["vis"] == "countdown":
            for s in range(5):
                add(tick(s % 2 == 0), b["start"] + s * 1.0)
                add(tick(False), b["start"] + s * 1.0 + 0.5, 0.6)
                add(heartbeat(), b["start"] + s * 1.0 + 0.1, 0.8 + s * 0.1)

    # --- BGM をナレーション中は少し下げる (ダッキング)
    duck = np.ones(n, np.float32)
    for b in BEATS:
        if "audio" in b:
            s = int(b["start"] * SR)
            e = min(n, s + len(b["audio"]))
            duck[s:e] = 0.55
    # なめらかに
    kern = int(0.15 * SR)
    c = np.cumsum(np.concatenate([np.ones(kern, np.float32), duck]))
    duck = (c[kern:] - c[:-kern]) / kern
    mix *= duck[:n]

    # --- ナレーション
    for b in BEATS:
        if "audio" in b:
            add(b["audio"] * 1.15, b["start"])

    # フェードアウト
    fo = int(1.0 * SR)
    mix[-fo:] *= np.linspace(1, 0, fo)
    peak = np.max(np.abs(mix))
    mix = mix / peak * 0.92
    path = os.path.join(BUILD, "audio.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    return path


# ---------------------------------------------------------------------------
# 描画ユーティリティ
# ---------------------------------------------------------------------------
_font_cache = {}


def font(size):
    if size not in _font_cache:
        _font_cache[size] = ImageFont.truetype(FONT, size)
    return _font_cache[size]


def parse_markup(line):
    """'{r:赤}普通{y:金}' -> [(text, color)]"""
    out = []
    pos = 0
    for m in re.finditer(r"\{([ry]):(.*?)\}", line):
        if m.start() > pos:
            out.append((line[pos:m.start()], WHITE))
        out.append((m.group(2), RED if m.group(1) == "r" else GOLD))
        pos = m.end()
    if pos < len(line):
        out.append((line[pos:], WHITE))
    return out


def text_layer(text, size, max_w=980, stroke=8, line_gap=1.28, base_color=None):
    """マークアップ付き複数行テキストを中央揃えで描いた RGBA 画像を返す"""
    lines = text.split("\n")
    f = font(size)
    # 幅が入りきらない場合は縮小
    while True:
        widths = [sum(f.getlength(s) for s, _ in parse_markup(l)) for l in lines]
        if max(widths) <= max_w or size < 30:
            break
        size -= 4
        f = font(size)
    lh = int(size * line_gap)
    img = Image.new("RGBA", (max_w + 2 * stroke + 40, lh * len(lines) + 2 * stroke + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        segs = parse_markup(l)
        x = (img.width - widths[i]) / 2
        y = stroke + 10 + i * lh
        for s, col in segs:
            if base_color and col == WHITE:
                col = base_color
            d.text((x, y), s, font=f, fill=col, stroke_width=stroke, stroke_fill=(10, 6, 14))
            x += f.getlength(s)
    return img


def paste_center(base, layer, cx, cy, alpha=1.0, scale=1.0):
    if scale != 1.0:
        layer = layer.resize((max(1, int(layer.width * scale)), max(1, int(layer.height * scale))),
                             Image.BILINEAR)
    if alpha < 1.0:
        a = layer.getchannel("A").point(lambda v: int(v * alpha))
        layer = layer.copy()
        layer.putalpha(a)
    base.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))


def ease_out_back(x):
    x = min(max(x, 0), 1)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def ease_out(x):
    x = min(max(x, 0), 1)
    return 1 - (1 - x) ** 3


def vgrad(w, h, top, bottom):
    a = np.linspace(0, 1, h)[:, None, None]
    arr = (np.array(top)[None, None, :] * (1 - a) + np.array(bottom)[None, None, :] * a)
    arr = np.repeat(arr, w, axis=1).astype(np.uint8)
    return Image.fromarray(arr, "RGB").convert("RGBA")


# ---------------------------------------------------------------------------
# 背景
# ---------------------------------------------------------------------------
def make_mansion_bg():
    bw, bh = 1240, 2200
    img = vgrad(bw, bh, (8, 8, 28), (40, 20, 50))
    d = ImageDraw.Draw(img)
    # 月
    moon = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    md = ImageDraw.Draw(moon)
    md.ellipse((800, 260, 1040, 500), fill=(235, 230, 210, 255))
    glow = moon.filter(ImageFilter.GaussianBlur(60))
    img.alpha_composite(glow)
    img.alpha_composite(glow)
    img.alpha_composite(moon)
    # 雲
    clouds = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    cd = ImageDraw.Draw(clouds)
    for _ in range(40):
        x = random.randint(-200, bw)
        y = random.randint(150, 800)
        r = random.randint(80, 220)
        cd.ellipse((x, y, x + r * 2.5, y + r), fill=(25, 22, 40, 170))
    img.alpha_composite(clouds.filter(ImageFilter.GaussianBlur(25)))

    # 屋敷のシルエット
    base_y = 1500
    sil = (6, 5, 12, 255)
    d = ImageDraw.Draw(img)
    d.rectangle((180, 980, 1060, base_y), fill=sil)                    # 本館
    d.polygon([(150, 990), (620, 760), (1090, 990)], fill=sil)          # 屋根
    d.rectangle((240, 760, 400, base_y), fill=sil)                     # 左塔
    d.polygon([(220, 770), (320, 540), (420, 770)], fill=sil)
    d.rectangle((860, 820, 990, base_y), fill=sil)                     # 右塔
    d.polygon([(845, 830), (925, 640), (1005, 830)], fill=sil)
    d.rectangle((560, 700, 600, 800), fill=sil)                        # 煙突
    d.line((320, 540, 320, 480), fill=sil, width=6)                    # 避雷針
    # 窓 (いくつか点灯)
    win_layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    wd = ImageDraw.Draw(win_layer)
    lit = [(0, 1), (2, 0), (3, 2), (5, 1), (1, 3), (6, 3), (4, 0)]
    for cx in range(7):
        for cy in range(4):
            x = 450 + cx * 60
            y = 1030 + cy * 110
            on = (cx, cy) in lit
            col = (255, 196, 90, 255) if on else (24, 22, 36, 255)
            wd.rectangle((x, y, x + 34, y + 60), fill=col)
    for (x, y) in [(290, 830), (290, 960), (900, 900), (900, 1040)]:
        wd.rectangle((x, y, x + 40, y + 70), fill=(255, 196, 90, 255))
    # 一部屋だけ赤い窓 (事件の部屋)
    wd.rectangle((900, 1180, 940, 1250), fill=(255, 70, 80, 255))
    img.alpha_composite(win_layer.filter(ImageFilter.GaussianBlur(14)))
    img.alpha_composite(win_layer)
    # 地面と木
    d = ImageDraw.Draw(img)
    d.rectangle((0, base_y, bw, bh), fill=(4, 4, 8, 255))
    for x0, hgt in [(40, 520), (1120, 600), (-40, 380), (1180, 420)]:
        d.polygon([(x0 - 120, base_y + 20), (x0, base_y - hgt), (x0 + 120, base_y + 20)], fill=(3, 3, 6, 255))
    # 霧
    fog = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fog)
    fd.rectangle((0, base_y - 120, bw, base_y + 160), fill=(120, 110, 150, 60))
    img.alpha_composite(fog.filter(ImageFilter.GaussianBlur(60)))
    return img


def make_room_bg(tint=(40, 22, 30)):
    img = vgrad(W, H, (10, 8, 16), tint)
    d = ImageDraw.Draw(img)
    # 壁の羽目板
    for x in range(0, W, 180):
        d.rectangle((x + 20, 1100, x + 160, 1560), outline=(60, 40, 45, 255), width=4)
    # 窓 (雨)
    d.rectangle((300, 380, 780, 980), fill=(18, 22, 44, 255), outline=(70, 50, 50, 255), width=16)
    d.line((540, 380, 540, 980), fill=(70, 50, 50, 255), width=12)
    d.line((300, 680, 780, 680), fill=(70, 50, 50, 255), width=12)
    # スポットライト
    spot = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(spot)
    sd.ellipse((140, 700, 940, 1900), fill=(255, 230, 190, 60))
    img.alpha_composite(spot.filter(ImageFilter.GaussianBlur(120)))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 1560, W, H), fill=(14, 9, 12, 255))
    return img


def make_vignette():
    yy, xx = np.mgrid[0:H, 0:W]
    dx = (xx - W / 2) / (W / 2)
    dy = (yy - H / 2) / (H / 2)
    r = np.sqrt(dx ** 2 * 0.9 + dy ** 2 * 0.7)
    a = np.clip((r - 0.55) / 0.7, 0, 1) ** 1.5 * 230
    arr = np.zeros((H, W, 4), np.uint8)
    arr[..., 3] = a.astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def make_rain_frames(nf=24):
    frames = []
    drops = [(random.uniform(0, W), random.uniform(0, H), random.uniform(30, 70), random.uniform(0.3, 1))
             for _ in range(170)]
    for i in range(nf):
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for x, y, ln, z in drops:
            yy = (y + i / nf * H) % H
            xx = (x - i / nf * 120) % W
            d.line((xx, yy, xx - ln * 0.18, yy + ln), fill=(170, 180, 220, int(70 * z)), width=2)
        frames.append(im)
    return frames


# ---------------------------------------------------------------------------
# キャラクター (シルエット + リムライト)
# ---------------------------------------------------------------------------
def person_shape(kind, s=1.0):
    """シルエットを 'L' マスクで返す (幅 600*s, 高さ 900*s)"""
    w, h = int(600 * s), int(900 * s)
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    cx = w / 2

    def S(v):
        return v * s

    # 胴体
    d.rounded_rectangle((cx - S(230), S(470), cx + S(230), h + S(80)), radius=int(S(160)), fill=255)
    # 首
    d.rectangle((cx - S(55), S(380), cx + S(55), S(500)), fill=255)
    # 頭
    d.ellipse((cx - S(125), S(150), cx + S(125), S(430)), fill=255)
    if kind == "butler":
        d.chord((cx - S(130), S(140), cx + S(130), S(330)), 180, 360, fill=255)  # 撫でつけ髪
    elif kind == "maid":
        d.ellipse((cx - S(150), S(150), cx + S(150), S(460)), fill=255)          # ボブヘア
        d.ellipse((cx - S(60), S(90), cx + S(60), S(190)), fill=255)             # お団子
    elif kind == "driver":
        d.chord((cx - S(135), S(120), cx + S(135), S(330)), 180, 360, fill=255)  # 帽子
        d.rectangle((cx - S(135), S(220), cx + S(200), S(250)), fill=255)        # つば
    elif kind == "detective":
        d.rectangle((cx - S(120), S(60), cx + S(120), S(230)), fill=255)         # 中折れ帽
        d.ellipse((cx - S(230), S(200), cx + S(230), S(270)), fill=255)          # つば
        d.polygon([(cx - S(240), S(520)), (cx - S(60), S(420)), (cx - S(20), S(640))], fill=255)  # 襟
        d.polygon([(cx + S(240), S(520)), (cx + S(60), S(420)), (cx + S(20), S(640))], fill=255)
    return m


def make_person(kind, rim, s=1.0, accent=True):
    m = person_shape(kind, s)
    pad = int(60 * s)
    W2, H2 = m.width + pad * 2, m.height + pad * 2
    mask = Image.new("L", (W2, H2), 0)
    mask.paste(m, (pad, pad))
    glow = mask.filter(ImageFilter.GaussianBlur(int(26 * s)))
    img = Image.new("RGBA", (W2, H2), rim + (0,))
    img.putalpha(glow.point(lambda v: min(255, int(v * 1.6))))
    body = Image.new("RGBA", (W2, H2), (8, 6, 14, 255))
    body.putalpha(mask)
    # 左上からの縁取り光
    inner = Image.new("RGBA", (W2, H2), rim + (255,))
    off = mask.transform(mask.size, Image.AFFINE, (1, 0, int(10 * s), 0, 1, int(8 * s)))
    edge = Image.fromarray(np.clip(np.array(mask, np.int16) - np.array(off, np.int16), 0, 255).astype(np.uint8))
    inner.putalpha(edge.filter(ImageFilter.GaussianBlur(2)))
    img.alpha_composite(body)
    img.alpha_composite(inner)
    d = ImageDraw.Draw(img)
    cx = W2 / 2

    def S(v):
        return v * s

    if accent:
        oy = pad
        if kind == "butler":   # 白い蝶ネクタイ
            d.polygon([(cx, oy + S(520)), (cx - S(60), oy + S(490)), (cx - S(60), oy + S(550))], fill=(235, 235, 245))
            d.polygon([(cx, oy + S(520)), (cx + S(60), oy + S(490)), (cx + S(60), oy + S(550))], fill=(235, 235, 245))
        elif kind == "maid":   # カチューシャとエプロン
            d.arc((cx - S(140), oy + S(150), cx + S(140), oy + S(380)), 200, 340, fill=(245, 245, 250), width=int(S(18)))
            d.rounded_rectangle((cx - S(130), oy + S(560), cx + S(130), oy + S(900)), radius=int(S(30)),
                                fill=(225, 225, 235))
        elif kind == "driver":  # 帽章
            d.ellipse((cx - S(22), oy + S(170), cx + S(22), oy + S(214)), fill=GOLD)
        elif kind == "detective":  # 帽子のリボン
            d.rectangle((cx - S(120), oy + S(170), cx + S(120), oy + S(200)), fill=(120, 30, 40))
        # 光る目
        for ex in (-45, 45):
            d.ellipse((cx + S(ex) - S(12), oy + S(285), cx + S(ex) + S(12), oy + S(300)), fill=(255, 255, 255, 230))
    return img


def make_jewel_box():
    w, h = 700, 640
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # 開いたフタ
    d.polygon([(110, 300), (590, 300), (540, 60), (160, 60)], fill=(110, 20, 40), outline=GOLD, width=8)
    # 箱
    d.rounded_rectangle((80, 300, 620, 560), radius=24, fill=(140, 28, 52), outline=GOLD, width=8)
    d.rounded_rectangle((130, 320, 570, 420), radius=16, fill=(40, 6, 16))  # 空っぽのクッション
    d.ellipse((300, 335, 400, 405), outline=(90, 30, 40), width=6)
    # 鍵穴
    d.ellipse((330, 450, 370, 490), fill=GOLD)
    d.polygon([(340, 480), (360, 480), (365, 530), (335, 530)], fill=GOLD)
    glow = img.filter(ImageFilter.GaussianBlur(30))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.alpha_composite(glow)
    out.alpha_composite(img)
    q = text_layer("{r:？}", 200, max_w=300, stroke=10)
    out.alpha_composite(q, (int(w / 2 - q.width / 2), 40))
    return out


def make_stamp(text):
    f = font(150)
    tw = f.getlength(text)
    w, h = int(tw + 120), 260
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((10, 10, w - 10, h - 10), radius=30, outline=RED, width=16)
    d.text((60, 40), text, font=f, fill=RED)
    return img.rotate(-12, expand=True, resample=Image.BICUBIC)


def name_tag(text, color):
    f = font(46)
    tw = f.getlength(text)
    img = Image.new("RGBA", (int(tw + 70), 80), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, img.width - 1, 79), radius=40, fill=(12, 10, 20, 230), outline=color, width=4)
    d.text((35, 14), text, font=f, fill=color)
    return img


def header_band():
    img = Image.new("RGBA", (W, 170), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 170), fill=(0, 0, 0, 150))
    d.rectangle((0, 164, W, 170), fill=RED)
    t = text_layer("【推理ミステリー】{y:犯人は誰？}", 64, stroke=6)
    img.alpha_composite(t, (int(W / 2 - t.width / 2), int(85 - t.height / 2)))
    return img


def quote_card(lines_text, who_label, color):
    """吹き出し風のセリフカード"""
    t = text_layer(lines_text, 58, max_w=860, stroke=0, line_gap=1.4)
    w, h = 960, t.height + 150
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 40, w, h), radius=40, fill=(245, 240, 230, 245), outline=color, width=8)
    tag = name_tag(who_label, color)
    img.alpha_composite(tag, (40, 0))
    # 黒文字に変換して描き直す
    t2 = text_layer(lines_text, 58, max_w=860, stroke=0, line_gap=1.4, base_color=(30, 24, 30))
    img.alpha_composite(t2, (int(w / 2 - t2.width / 2), 95))
    return img


# ---------------------------------------------------------------------------
# アセット準備
# ---------------------------------------------------------------------------
print("assets...")
MANSION = make_mansion_bg()
ROOM = make_room_bg()
ROOM_RED = make_room_bg((70, 10, 20))
VIGNETTE = make_vignette()
RAIN = make_rain_frames()
HEADER = header_band()
PEOPLE_BIG = {k: make_person(v["kind"], v["rim"], 1.15) for k, v in SUSPECTS.items()}
PEOPLE_SMALL = {k: make_person(v["kind"], v["rim"], 0.52) for k, v in SUSPECTS.items()}
DETECTIVE = make_person("detective", CYAN, 1.2)
DETECTIVE_SMALL = make_person("detective", CYAN, 0.55)
JEWEL = make_jewel_box()
STAMP = make_stamp("犯人")
TAGS = {k: name_tag(v["name"], v["rim"]) for k, v in SUSPECTS.items()}
QMARK = text_layer("？", 150, max_w=200, stroke=10, base_color=GOLD)
TITLE1 = text_layer("洋館の", 120, stroke=10)
TITLE2 = text_layer("{r:宝石盗難事件}", 140, stroke=12)
QUOTE_DET = quote_card("奥様の{y:宝石}が\n盗まれました", "探偵", CYAN)
QUOTE_C = quote_card("あの{r:真珠のネックレス}が\n盗まれるなんて…", "運転手・赤井", SUSPECTS["C"]["rim"])
for b in BEATS:
    b["sub_img"] = text_layer(b["sub"], 74 if b["vis"] not in ("question", "reveal") else 92)
    if b["speaker"] in SPEAKER_TAG:
        b["tag_img"] = name_tag(*SPEAKER_TAG[b["speaker"]])
def make_sub_panel():
    arr = np.zeros((H, W, 4), np.uint8)
    top = 1420
    ramp = np.clip((np.arange(H) - top) / 110.0, 0, 1) * 200
    arr[..., 3] = ramp[:, None].astype(np.uint8)
    arr[..., 0:3] = (6, 4, 10)
    return Image.fromarray(arr, "RGBA")


SUB_PANEL = make_sub_panel()
COUNT = {i: text_layer(f"{{r:{i}}}", 420, max_w=500, stroke=16) for i in range(1, 6)}


def bg_zoom(bg, t, z0=1.0, z1=1.08, dur=8.0, pan=(0, 0)):
    p = min(t / dur, 1.0)
    z = z0 + (z1 - z0) * ease_out(p)
    cw, ch = W / z, H / z
    cx = bg.width / 2 + pan[0] * p
    cy = bg.height / 2 + pan[1] * p
    box = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
    return bg.resize((W, H), Image.BILINEAR, box=box)


# ---------------------------------------------------------------------------
# フレーム描画
# ---------------------------------------------------------------------------
def lightning_alpha(gt):
    a = 0.0
    for b in BEATS:
        if b.get("thunder"):
            dt = gt - b["start"]
            if 0 <= dt < 0.6:
                a = max(a, 0.85 * math.exp(-dt * 9) + (0.5 if 0.12 < dt < 0.18 else 0))
    return min(a, 1.0)


def render(gt, bi, lt):
    b = BEATS[bi]
    vis = b["vis"]
    dur = b["dur"]

    # --- 背景
    if vis in ("hook", "title", "mansion", "jewel", "end"):
        frame = bg_zoom(MANSION, gt, 1.0, 1.12, dur=20.0, pan=(0, -60))
    elif vis in ("reveal", "logic"):
        frame = ROOM_RED.copy()
    else:
        frame = ROOM.copy()
    frame.alpha_composite(RAIN[int(gt * FPS) % len(RAIN)])

    p = ease_out(lt / 0.5)
    pb = ease_out_back(lt / 0.45)

    # --- 画面ごとの演出
    if vis == "hook":
        xs = [220, 540, 860]
        for i, k in enumerate("ABC"):
            delay = i * 0.25
            q = ease_out((lt - delay) / 0.5)
            spr = PEOPLE_SMALL[k]
            paste_center(frame, spr, xs[i], 1060 + (1 - q) * 120, alpha=q)
            paste_center(frame, QMARK, xs[i], 640 + math.sin(gt * 3 + i) * 12, alpha=q,
                         scale=0.5 + 0.5 * ease_out_back((lt - delay) / 0.5))
    elif vis == "title":
        paste_center(frame, TITLE1, W / 2, 720, alpha=p, scale=0.7 + 0.3 * pb)
        paste_center(frame, TITLE2, W / 2, 900, alpha=p, scale=0.6 + 0.4 * ease_out_back((lt - 0.15) / 0.45))
    elif vis == "jewel":
        paste_center(frame, JEWEL, W / 2, 900 + math.sin(gt * 2) * 8, alpha=p, scale=0.8 + 0.2 * pb)
    elif vis == "lineup":
        xs = [220, 540, 860]
        for i, k in enumerate("ABC"):
            q = ease_out((lt - i * 0.3) / 0.45)
            paste_center(frame, PEOPLE_SMALL[k], xs[i], 980 + (1 - q) * 200, alpha=q)
            paste_center(frame, TAGS[k], xs[i], 1290, alpha=q, scale=0.72)
    elif vis == "detective":
        paste_center(frame, DETECTIVE, W / 2 + (1 - p) * 300, 940 + math.sin(gt * 1.5) * 6, alpha=p)
    elif vis == "suspect":
        k = b["who"]
        spr = PEOPLE_BIG[k]
        paste_center(frame, spr, W / 2 + (1 - p) * (-320 if k == "B" else 320), 960, alpha=p)
        # 隅に探偵
        paste_center(frame, DETECTIVE_SMALL, 140, 1340, alpha=0.5 * p)
        # 証言 No.
        no = text_layer(f"証言 {{y:{ 'ABC'.index(k) + 1 }}}", 64, stroke=6)
        paste_center(frame, no, W / 2, 300, alpha=p)
    elif vis == "question":
        xs = [220, 540, 860]
        for i, k in enumerate("ABC"):
            bob = math.sin(gt * 2.5 + i * 1.3) * 10
            paste_center(frame, PEOPLE_SMALL[k], xs[i], 760 + bob)
            paste_center(frame, TAGS[k], xs[i], 1060, scale=0.72)
        if b.get("hint"):
            paste_center(frame, DETECTIVE_SMALL, W / 2, 1270, alpha=p * 0.9, scale=0.6)
    elif vis == "countdown":
        xs = [220, 540, 860]
        for i, k in enumerate("ABC"):
            paste_center(frame, PEOPLE_SMALL[k], xs[i], 1250, alpha=0.6, scale=0.8)
        n = 5 - int(lt)
        n = max(1, min(5, n))
        f = lt - int(lt)
        paste_center(frame, COUNT[n], W / 2, 760, scale=1.4 - 0.4 * ease_out(f / 0.3), alpha=1 - max(0, f - 0.75) * 4)
        # 円形プログレス
        ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ring)
        r = 300
        rd.arc((W / 2 - r, 760 - r, W / 2 + r, 760 + r), -90, -90 + 360 * (lt / dur), fill=GOLD, width=18)
        frame.alpha_composite(ring)
    elif vis == "reveal":
        xs = [220, 540, 860]
        for i, k in enumerate("AB"):
            paste_center(frame, PEOPLE_SMALL[k], xs[i] - 40, 1120, alpha=0.25, scale=0.8)
        shake = (random.uniform(-14, 14) if lt < 0.35 else 0)
        paste_center(frame, PEOPLE_BIG["C"], W / 2 + 160 + shake, 960, scale=0.6 + 0.4 * pb)
        if lt > 0.6:
            q = ease_out_back((lt - 0.6) / 0.35)
            paste_center(frame, STAMP, W / 2 + 230, 520, scale=2.2 - 1.2 * q, alpha=min(1, (lt - 0.6) * 5))
    elif vis == "quote_det":
        paste_center(frame, DETECTIVE_SMALL, 200, 1150, alpha=p)
        paste_center(frame, QUOTE_DET, W / 2, 700, alpha=p, scale=0.85 + 0.15 * pb)
    elif vis == "quote_c":
        paste_center(frame, PEOPLE_SMALL["C"], 880, 1150, alpha=p)
        paste_center(frame, QUOTE_DET, W / 2, 470, alpha=0.45, scale=0.8)
        paste_center(frame, QUOTE_C, W / 2, 820, alpha=p, scale=0.85 + 0.15 * pb)
    elif vis == "logic":
        paste_center(frame, PEOPLE_BIG["C"], W / 2, 940, alpha=0.9)
        paste_center(frame, STAMP, W / 2 + 230, 520, scale=1.0)
    elif vis == "end":
        paste_center(frame, DETECTIVE, W / 2, 980, alpha=p, scale=0.8)
        stamp = text_layer("事件解決", 120, stroke=10, base_color=GOLD)
        paste_center(frame, stamp, W / 2, 560, alpha=p, scale=0.6 + 0.4 * pb)

    # --- 雷光
    la = lightning_alpha(gt)
    if la > 0:
        flash = Image.new("RGBA", (W, H), (220, 225, 255, int(la * 200)))
        frame.alpha_composite(flash)
    # 正解の赤フラッシュ
    if vis == "reveal" and lt < 0.4:
        frame.alpha_composite(Image.new("RGBA", (W, H), (255, 0, 30, int((0.4 - lt) / 0.4 * 140))))

    frame.alpha_composite(VIGNETTE)

    # --- ヘッダー
    if vis not in ("title",):
        frame.alpha_composite(HEADER)

    # --- 字幕
    sub_y = 1630
    sp = ease_out(lt / 0.25)
    frame.alpha_composite(SUB_PANEL)
    if b["sub_img"] is not None:
        paste_center(frame, b["sub_img"], W / 2, sub_y + (1 - sp) * 40, alpha=sp)
    if "tag_img" in b:
        paste_center(frame, b["tag_img"], W / 2, sub_y - b["sub_img"].height / 2 - 40, alpha=sp)

    # 進行バー
    bar = ImageDraw.Draw(frame)
    bar.rectangle((0, H - 12, int(W * gt / TOTAL), H), fill=RED)
    return frame.convert("RGB")


# ---------------------------------------------------------------------------
# メイン
# ---------------------------------------------------------------------------
print("tts + timeline...")
TOTAL = build_timeline()
print(f"total {TOTAL:.1f}s")
if os.environ.get("STILLS"):
    # 確認用: 各シーンの静止画を書き出して終了
    for i, b in enumerate(BEATS):
        lt = min(b["dur"] * 0.6, 1.5)
        render(b["start"] + lt, i, lt).save(os.path.join(BUILD, f"still_{i:02d}.png"))
    raise SystemExit(0)
apath = make_audio(TOTAL)

nframes = int(TOTAL * FPS)
proc = subprocess.Popen(
    ["ffmpeg", "-y", "-loglevel", "error",
     "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
     "-i", apath,
     "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
     "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000",
     "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", OUT],
    stdin=subprocess.PIPE)

starts = [b["start"] for b in BEATS]
for fi in range(nframes):
    gt = fi / FPS
    bi = 0
    for i, s in enumerate(starts):
        if gt >= s:
            bi = i
    lt = gt - BEATS[bi]["start"]
    if gt < BEATS[0]["start"]:
        lt = 0.0
    img = render(gt, bi, max(lt, 0.0))
    proc.stdin.write(img.tobytes())
    if fi % 150 == 0:
        print(f"frame {fi}/{nframes}")
proc.stdin.close()
proc.wait()
print("done:", OUT)
