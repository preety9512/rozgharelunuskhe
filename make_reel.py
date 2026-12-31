"""Make reel.mp4 for every queue/ folder that has scenes.json but no reel yet.

Free tools only: Chrome draws the scenes, Kokoro speaks the Hindi lines, ffmpeg joins them.
Expects CACHE to hold Baloo2.ttf and the kokoro-multi-lang-v1_0 folder.
"""
import json, os, re, shutil, subprocess, tempfile
from pathlib import Path

import espeakng_loader
import numpy as np
import onnxruntime as ort
import soundfile as sf
from phonemizer.backend import EspeakBackend
from phonemizer.backend.espeak.wrapper import EspeakWrapper

ROOT = Path(__file__).resolve().parent
CACHE = Path(os.environ.get("CACHE", ROOT / ".cache")).resolve()
MODEL = CACHE / "kokoro-multi-lang-v1_0"
BLUE, CREAM, ORANGE, GOLD, GREEN = "#8FD0E8", "#FFF4DC", "#C9743A", "#F2B441", "#1F5B4A"
HAIR, FADE, FPS = "#3A2A20", 0.4, 30


def face(features, extra=""):
    return f"""<path d="M150 270h100v60c60 10 90 30 96 70H54c6-40 36-60 96-70Z" fill="{GOLD}"/><path d="M160 250h80v70c-20 26-60 26-80 0Z" fill="#D9945F"/><ellipse cx="200" cy="170" rx="88" ry="102" fill="#E8A872"/><path d="M106 170C90 60 160 40 206 44c70 0 104 50 88 126-14-40-34-60-60-68-40 26-90 20-110 24-10 14-14 30-18 44Z" fill="{HAIR}"/>{features}{extra}"""


def line(d, color, width):
    return f'<path d="{d}" stroke="{color}" stroke-width="{width}" fill="none" stroke-linecap="round"/>'


def leaf(x, turn, size, color):
    veins = line("M0 -4V-86M0 -30L-15 -46M0 -30L15 -46M0 -54L-12 -68M0 -54L12 -68", GREEN, 4)
    return f'<g transform="translate({x} 218) rotate({turn}) scale({size})"><path d="M0 0C-36 -26 -34 -78 0 -112C34 -78 36 -26 0 0Z" fill="{color}"/>{veins}</g>'


SAD_EYES = line("M150 170q14-12 28 0M222 170q14-12 28 0", HAIR, 7)
SAD = SAD_EYES + line("M172 226q28-20 56 0", "#8A3B2A", 8)
GARGLE = line("M148 160q14 12 28 0M224 160q14 12 28 0", HAIR, 7) + f'<ellipse cx="200" cy="224" rx="30" ry="24" fill="#7A2E24"/><path d="M172 226a28 20 0 0 0 56 0Z" fill="{BLUE}"/>'
ART = {
    "sore_throat": face(SAD, '<circle cx="200" cy="300" r="24" fill="#E0483C" opacity=".85"/><circle cx="200" cy="300" r="40" fill="none" stroke="#E0483C" stroke-width="7" opacity=".6"/>'),
    "salt_water": f'<path d="M110 90H290L268 350a14 14 0 0 1-14 12H146a14 14 0 0 1-14-12Z" fill="#fff" opacity=".9"/><path d="M118 160H282L264 338a10 10 0 0 1-10 9H146a10 10 0 0 1-10-9Z" fill="{BLUE}"/><g opacity=".7">' + line("M160 74q-14-18 0-36t0-36M200 74q-14-18 0-36t0-36M240 74q-14-18 0-36t0-36", CREAM, 7) + "</g>" + line("M212 240L330 70", ORANGE, 14) + f'<ellipse cx="204" cy="252" rx="32" ry="20" fill="{ORANGE}" transform="rotate(-50 204 252)"/><g fill="#fff"><circle cx="198" cy="250" r="6"/><circle cx="210" cy="256" r="6"/><circle cx="208" cy="242" r="6"/></g>',
    "gargle": f'<g transform="rotate(-14 200 220)">{face(GARGLE)}</g><g fill="{BLUE}"><circle cx="180" cy="50" r="12"/><circle cx="150" cy="24" r="8"/><circle cx="214" cy="20" r="9"/></g>',
    "clock": f'<circle cx="200" cy="200" r="150" fill="{CREAM}" stroke="{ORANGE}" stroke-width="18"/>' + line("M200 200V100M200 200L264 236", GREEN, 16) + f'<circle cx="200" cy="200" r="14" fill="{ORANGE}"/>' + "".join(f'<g transform="rotate({a} 200 200)">{line("M200 74v18", GREEN, 9)}</g>' for a in range(0, 360, 30)),
    "honey": f'<rect x="112" y="70" width="176" height="46" rx="14" fill="{ORANGE}"/><path d="M104 130H296a24 24 0 0 1 24 24V320a36 36 0 0 1-36 36H116a36 36 0 0 1-36-36V154a24 24 0 0 1 24-24Z" fill="{GOLD}"/><path d="M80 200q40 26 80 0t80 0t80 0V320a36 36 0 0 1-36 36H116a36 36 0 0 1-36-36Z" fill="#D98A1E"/><rect x="120" y="216" width="160" height="90" rx="14" fill="{CREAM}"/><text x="200" y="280" font-size="54" font-weight="800" text-anchor="middle" fill="{GREEN}">शहद</text>',
    "doctor": line("M110 50V150a70 70 0 0 0 140 0V50M180 220v50a66 66 0 0 0 132 0V236", CREAM, 18) + f'<circle cx="312" cy="206" r="34" fill="{GOLD}"/><circle cx="312" cy="206" r="15" fill="{GREEN}"/>' + line("M92 46h36M232 46h36", GOLD, 20),
    "logo": "".join(f'<g transform="rotate({a} 200 178)">{line("M200 50v-34", GOLD, 15)}</g>' for a in (-75, -50, -25, 0, 25, 75)) + f'<path d="M92 212a108 108 0 0 1 216 0Z" fill="{GOLD}"/>' + line("M246 222L298 112", GREEN, 42) + line("M246 222L298 112", ORANGE, 28) + leaf(168, -34, 1, "#5FA866") + leaf(196, 2, 1.18, "#8CC57A") + f'<path d="M72 212H328C326 280 288 318 244 328V340H270a10 10 0 0 1 10 10v10H120v-10a10 10 0 0 1 10-10H156V328C112 318 74 280 72 212Z" fill="{CREAM}"/><rect x="56" y="198" width="288" height="32" rx="16" fill="{ORANGE}"/>',
}
CSS = """@font-face{font-family:B;src:url(Baloo2.ttf);font-weight:400 800}*{margin:0;box-sizing:border-box;font-family:B}
body{width:1080px;height:1920px;color:CREAM;overflow:hidden;text-align:center;padding:270px 80px 0}
h1{font-size:112px;line-height:1.15;font-weight:800;text-wrap:balance}
p{font-size:62px;line-height:1.3;font-weight:600;color:GREEN;background:GOLD;border-radius:32px;padding:22px 34px 14px;display:inline-block;text-wrap:balance}
.a{height:700px;margin:36px 0 40px}.n{font-size:36px;margin-top:22px;opacity:.85}""".replace("CREAM", CREAM).replace("GREEN", GREEN).replace("GOLD", GOLD)


def draw(s, i, tmp):
    # "art" is a name from ART, or the inside of an svg with a 400x400 view box.
    art = ART.get(s["art"], s["art"])
    note = f'<div class=n>{s["note"]}</div>' if s.get("note") else ""
    (tmp / f"{i}.html").write_text(
        f'<!doctype html><meta charset=utf-8><style>{CSS}</style><body style="background:{s["bg"]}"><h1>{s["title"]}</h1>'
        f'<div class=a><svg width=700 height=700 viewBox="0 0 400 400">{art}</svg></div><p>{s["sub"]}</p>{note}', encoding="utf-8")
    subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--hide-scrollbars", "--window-size=1080,1920",
                    f"--screenshot={tmp}/{i}.png", f"file://{tmp}/{i}.html"], check=True, capture_output=True)


class Voice:
    def __init__(self, number=31):  # 31 is a Hindi woman's voice
        EspeakWrapper.set_library(espeakng_loader.get_library_path())
        EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
        self.speech = EspeakBackend("hi", preserve_punctuation=True, with_stress=True, tie="^", language_switch="remove-flags")
        self.ids = {}
        for row in (MODEL / "tokens.txt").read_text(encoding="utf-8").split("\n"):
            if row:
                key, n = row.rsplit(" ", 1)
                self.ids[key or " "] = int(n)
        self.style = np.fromfile(MODEL / "voices.bin", dtype=np.float32).reshape(-1, 510, 256)[number]
        self.model = ort.InferenceSession(str(MODEL / "model.onnx"), providers=["CPUExecutionProvider"])

    def say(self, text, out, speed):
        p = self.speech.phonemize([text.replace("।", ".")])[0].strip()
        for a, b in (("a^ɪ", "I"), ("a^ʊ", "W"), ("d^ʒ", "ʤ"), ("t^ʃ", "ʧ"), ("e^ɪ", "A"), ("o^ʊ", "O"), ("^", "")):
            p = p.replace(a, b)
        ids = [self.ids[c] for c in p if c in self.ids]
        names = [x.name for x in self.model.get_inputs()]
        a = self.model.run(None, {names[0]: np.array([[0, *ids, 0]], np.int64), names[1]: self.style[len(ids)][None],
                                  names[2]: np.array([speed], np.float32)})[0].squeeze()
        sf.write(out, a, 24000)
        return len(a) / 24000


def make(folder, voice):
    post = json.loads((folder / "scenes.json").read_text(encoding="utf-8"))
    scenes, tmp = post["scenes"], Path(tempfile.mkdtemp())
    shutil.copy(CACHE / "Baloo2.ttf", tmp)
    n, start, inputs, sounds, f, lengths = len(scenes), 0, [], [], [], []
    for i, s in enumerate(scenes):
        draw(s, i, tmp)
        secs = voice.say(s["say"], tmp / f"{i}.wav", post.get("speed", 1.0))
        d = round(secs + (1.0 if i == n - 1 else 0.15), 2)
        frames = round((d + FADE) * FPS)
        inputs += ["-i", f"{tmp}/{i}.png"]
        sounds += ["-i", f"{tmp}/{i}.wav"]
        f.append(f"[{i}]scale=2160:-1,zoompan=z='1+0.05*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih*0.42-(ih/zoom*0.42)':d={frames}:s=1080x1920:fps={FPS},format=yuv420p,settb=AVTB[v{i}]")
        f.append(f"[{n + i}]aresample=44100,adelay={round((start + (0.2 if i else 0)) * 1000)}:all=1[a{i}]")
        lengths.append(d)
        start += d
    last, at = "v0", 0
    for i in range(1, n):
        at += lengths[i - 1]
        f.append(f"[{last}][v{i}]xfade=transition=slideleft:duration={FADE}:offset={at:.2f}[x{i}]")
        last = f"x{i}"
    f.append("".join(f"[a{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100,apad,pan=stereo|c0=c0|c1=c0[au]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, *sounds, "-filter_complex", ";".join(f), "-map", f"[{last}]", "-map", "[au]",
                    "-t", f"{start + FADE:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac",
                    "-movflags", "+faststart", str(tmp / "reel.mp4")], check=True)
    shutil.move(tmp / "reel.mp4", folder / "reel.mp4")
    print(folder.name, f"{start + FADE:.1f} seconds")


if __name__ == "__main__":
    todo = [p.parent for p in sorted((ROOT / "queue").glob("*/scenes.json")) if not (p.parent / "reel.mp4").exists()]
    voice = Voice() if todo else None
    for folder in todo:
        make(folder, voice)
