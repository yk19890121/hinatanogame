"""新機能の 効果音と セリフを ゲームに 取りこみ、js/media-extra.js を 作りなおす

つかいかた（リポジトリの どこからでも）:
  python tools/add_sounds.py se <se_design.py の 出力先>   … A案・B案を source/se/ に 保管し、ゲームに 入れる
  python tools/add_sounds.py pick evolve=B stamp_get=A ... … 効果音の 案を 切りかえる（指定しない ものは そのまま）
  python tools/add_sounds.py voice <WAVの フォルダ>        … AI Studio で 作った「セリフ全文.wav」を 取りこむ
  python tools/add_sounds.py list                          … まだ 声が ない セリフを 話者ごとに 表示
必要: ffmpeg（voice は numpy も）
"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
LINES = os.path.join(REPO, "content", "voice", "lines.json")
SE_SRC = os.path.join(REPO, "source", "se")
VOICE_SRC = os.path.join(REPO, "source", "voice", "lines")
PICKS = os.path.join(SE_SRC, "picks.json")
VOICE_LUFS = -13.5  # いままでの 声と おなじ 大きさ（build_media.py）
# ゲームで ならす 大きさ（合成した もとは だいたい -9 LUFS。いままでの SE の -15 前後に そろえる）
SE_VOL = {
    "evolve": 0.6, "mega_evolve": 0.7,
    # 系統の アクセントは しんかの 音に かさねるので ひかえめ
    "evo_fire": 0.4, "evo_machine": 0.45, "evo_sun": 0.4, "evo_moon": 0.45, "evo_dragon": 0.5, "evo_tiger": 0.45, "evo_space": 0.45,
    "quiz_correct": 0.6, "quiz_wrong": 0.45, "quiz_hint": 0.8, "flag_break": 0.7, "otasuke": 0.55, "player_new": 0.55, "daily_start": 0.45, "stamp_get": 0.65,
}


# ゲームの コードでの よび名が ファイル名と ちがう もの（media.js の 音を 上書きする）
ALIAS = {"quiz_correct": "quizCorrect", "quiz_wrong": "quizWrong"}


def stamp(path):
    """中身が かわると かわる ?h=（ブラウザに ふるい 音が のこらない ように）"""
    with open(path, "rb") as fp:
        return hashlib.sha1(fp.read()).hexdigest()[:8]


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fp:
        return json.load(fp)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    return round(float(out.stdout.strip()), 3)


def write_manifest():
    sfx, voice = {}, {}
    for key, vol in SE_VOL.items():
        path = os.path.join(REPO, "assets", "sfx", key + ".mp3")
        if os.path.exists(path):
            sfx[ALIAS.get(key, key)] = {"src": f"assets/sfx/{key}.mp3?h={stamp(path)}", "orig": f"tools/se_design.py {key}", "duration": duration(path), "vol": vol}
    for line in load_json(LINES, {})["lines"]:
        rel = f"assets/voice/lines/{line['id']}.mp3"
        path = os.path.join(REPO, rel)
        if os.path.exists(path):
            voice["line_" + line["id"]] = {"src": rel, "line": line["text"], "duration": duration(path)}
    dump = lambda v: json.dumps(v, ensure_ascii=False, indent=2)
    with open(os.path.join(REPO, "js", "media-extra.js"), "w", encoding="utf-8", newline="\n") as fp:
        fp.write("'use strict';\n/* 新機能の 効果音・セリフ（tools/add_sounds.py で 自動生成。media.js の あとに よむ） */\n"
                 f"Object.assign(MEDIA.sfx, {dump(sfx)});\nObject.assign(MEDIA.voice, {dump(voice)});\n")
    # index.html の ?v= も 中身に あわせる
    index = os.path.join(REPO, "index.html")
    with open(index, encoding="utf-8") as fp:
        html = fp.read()
    html = re.sub(r'(js/media-extra\.js\?v=)[^"]+', r"\g<1>" + stamp(os.path.join(REPO, "js", "media-extra.js")), html)
    with open(index, "w", encoding="utf-8", newline="") as fp:
        fp.write(html)
    print(f"js/media-extra.js: sfx {len(sfx)} / voice {len(voice)}")


def apply_picks(picks):
    for key in SE_VOL:
        src = os.path.join(SE_SRC, picks.get(key, "A"), key + ".mp3")
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(REPO, "assets", "sfx", key + ".mp3"))
    with open(PICKS, "w", encoding="utf-8", newline="\n") as fp:
        json.dump({k: picks.get(k, "A") for k in SE_VOL}, fp, indent=1)
        fp.write("\n")


def import_se(out_dir):
    for var in "AB":
        os.makedirs(os.path.join(SE_SRC, var), exist_ok=True)
        for key in SE_VOL:  # 一部だけ 合成した フォルダでも よい
            src = os.path.join(out_dir, var, key + ".mp3")
            if os.path.exists(src):
                shutil.copyfile(src, os.path.join(SE_SRC, var, key + ".mp3"))
    apply_picks(load_json(PICKS, {}))


def norm_text(s):
    """ファイル名と セリフを くらべる ための かたち（全角半角・空白・！？の ちがいは むし）"""
    return re.sub(r"[\s!?。、._-]", "", unicodedata.normalize("NFKC", s))


def import_voice(folder):
    import trim_voices
    wavs = {}
    for root, _, files in os.walk(folder):
        for f in files:
            if f.lower().endswith(".wav"):
                wavs[norm_text(f[:-4])] = os.path.join(root, f)
    os.makedirs(VOICE_SRC, exist_ok=True)
    os.makedirs(os.path.join(REPO, "assets", "voice", "lines"), exist_ok=True)
    used = set()
    for line in load_json(LINES, {})["lines"]:
        name = norm_text(line["text"])
        src = wavs.get(name)
        if not src:
            continue
        used.add(name)
        keep = os.path.join(VOICE_SRC, line["id"] + ".wav")
        if os.path.abspath(src) != os.path.abspath(keep):
            shutil.copyfile(src, keep)
        fd, tmp = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        # 前後の 無音を けずる → 大きさを そろえる（16bit で ない WAV も うけられる ように ffmpeg で 一度 そろえる）
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", keep, "-acodec", "pcm_s16le", tmp], check=True)
        trim_voices.write(trim_voices.analyze(tmp), tmp)
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", tmp, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
        found = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
        lufs = float(found[-1]) if found else VOICE_LUFS
        # 0.4秒より 短い 声は はかれない（-70 と 出る）ので そのまま
        db = 0.0 if lufs <= -60 else max(-10.0, min(10.0, VOICE_LUFS - lufs))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-af", f"volume={db:.2f}dB,alimiter=limit=0.95:level=disabled",
                        "-codec:a", "libmp3lame", "-b:a", "128k", os.path.join(REPO, "assets", "voice", "lines", line["id"] + ".mp3")], check=True)
        os.remove(tmp)
    print(f"取りこんだ セリフ {len(used)}")
    for name, path in wavs.items():
        if name not in used:
            print("  一覧に ない ファイル:", os.path.basename(path))


def list_missing():
    data = load_json(LINES, {})
    for who, sp in data["speakers"].items():
        rest = [l["text"] for l in data["lines"] if l["who"] == who and not os.path.exists(os.path.join(REPO, "assets", "voice", "lines", l["id"] + ".mp3"))]
        print(f"\n# {sp['name']}　{len(rest)}本　声: {sp['voice']}\nStyle: {sp['style']}\n")
        print("\n".join(rest))


def main():
    sys.path.insert(0, HERE)
    cmd, args = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if cmd == "se" and len(args) == 1:
        import_se(args[0])
    elif cmd == "pick" and args:
        picks = load_json(PICKS, {})
        for a in args:
            key, _, var = a.partition("=")
            if key not in SE_VOL or var not in ("A", "B"):
                sys.exit(f"わからない 指定: {a}")
            picks[key] = var
        apply_picks(picks)
    elif cmd == "voice" and len(args) == 1:
        import_voice(args[0])
    elif cmd == "list":
        return list_missing()
    else:
        sys.exit(__doc__)
    write_manifest()


if __name__ == "__main__":
    main()
