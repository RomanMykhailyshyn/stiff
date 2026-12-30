"""Record the sentences of narration.json with a computer voice. See README.md.

usage (project root): twin/narration/.venv/Scripts/python tools/presentation/narrate.py [scene ...] [--takes 4]
Only new or changed sentences are recorded. Needs the local environment in twin/narration.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import subprocess
import sys

os.environ["HF_HUB_OFFLINE"] = "1"  # use only the local models
HERE = Path(__file__).resolve().parent
LOCAL = HERE.parents[1] / "twin/narration"
sys.path.insert(0, str(LOCAL))

import imageio_ffmpeg
import numpy as np
import soundfile as sf
from faster_whisper import WhisperModel
from breeze import Breeze
from likeness import Likeness

TAKES = LOCAL / "takes"  # unprocessed recordings
VOICE = HERE / "voice"
RATE = 24000
BATCH = 12  # recordings made at the same time
# Studio sound without audible processing: less rumble, a little more presence, an even level
MASTER = ("highpass=f=60,equalizer=f=300:t=q:w=1.0:g=-1,equalizer=f=5000:t=q:w=0.8:g=1.5,"
          "acompressor=threshold=-20dB:ratio=1.8:attack=15:release=200:makeup=1")
SPEED = 1.025  # the film is a little faster than the recordings
LOUDNESS = -16  # LUFS


def ffmpeg(sound, filters):
    """Run mono float audio through ffmpeg filters."""
    args = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-f", "f32le", "-ar", str(RATE), "-ac", "1",
            "-i", "pipe:0", "-af", filters, "-f", "f32le", "-ar", str(RATE), "-ac", "1", "pipe:1"]
    run = subprocess.run(args, input=sound.astype("<f4").tobytes(), capture_output=True, check=True)
    return np.frombuffer(run.stdout, "<f4"), run.stderr.decode("utf8", "ignore")


def trim(sound, before=.03, after=.12):
    """Cut the silence around the sentence and fade the edges."""
    size = RATE//100
    level = np.sqrt([np.mean(sound[i:i+size]**2) for i in range(0, len(sound)-size, size)])
    loud = np.where(level > level.max()*10**(-42/20))[0]
    first, last = max(0, loud[0]*size-int(before*RATE)), min(len(sound), (loud[-1]+1)*size+int(after*RATE))
    part = sound[first:last].copy()
    fade = np.linspace(0, 1, int(.02*RATE))
    part[:len(fade)] *= fade
    tail = np.linspace(1, 0, int(.08*RATE))
    part[-len(tail):] *= tail
    return part


def master(sound):
    """Speed up slightly, equalize, compress and bring every sentence to the same loudness."""
    clean, _ = ffmpeg(sound, f"asetrate={round(RATE*SPEED)},aresample={RATE}:filter_size=64,{MASTER}")
    padded = np.concatenate([clean]*max(1, int(np.ceil(3*RATE/len(clean)))))  # the meter needs a few seconds
    _, log = ffmpeg(padded, "ebur128")
    loudness = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", log)[-1])
    final, _ = ffmpeg(clean*10**((LOUDNESS-loudness)/20), "alimiter=limit=0.84:attack=4:release=60:level=0")
    return final


def number(n):
    """Whole number in words."""
    units = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
             "sixteen seventeen eighteen nineteen").split()
    tens = "twenty thirty forty fifty sixty seventy eighty ninety".split()
    for size, name in ((1000, "thousand"), (100, "hundred")):
        if n >= size:
            return f"{number(n//size)} {name}" + (" "+number(n % size) if n % size else "")
    return units[n] if n < 20 else tens[n//10-2] + ("-"+units[n % 10] if n % 10 else "")


def aloud(text):
    """Caption text as it is spoken: numbers, units and names in words."""
    text = re.sub(r"(\d+)° (and|to) (\d+)°", r"\1 \2 \3 degrees", text)
    for written, said in (("STIFF", "Stiff"), ("ALOHA", "Aloha"), ("ForceACT", "Force-Act"), ("3D", "three-D"), (" mm ", "-millimeter "),
                          ("%", " percent"), ("°", " degrees")):
        text = text.replace(written, said)

    def say(match):
        whole, _, part = match.group().partition(".")
        return number(int(whole)) + (" point "+" ".join(number(int(c)) for c in part) if part else "")
    return re.sub(r"\d+(?:\.\d+)?", say, text)


def words(text):
    """Comparable words: digits, hyphens and case do not matter."""
    text = re.sub(r"(\d)-?(mm|millimeter)", r"\1 millimeter", text.replace("3-D", "3D"))
    return re.sub(r"[^a-z ]", "", aloud(text).lower().replace("-", " ")).split()


@lru_cache
def listener():
    return WhisperModel("small.en", device="cpu", compute_type="int8", cpu_threads=4, num_workers=4,
                        download_root=str(LOCAL / "models"))


def listen(sound, **options):
    """Parts of the sentence as a speech recognizer understands them."""
    slow = np.interp(np.arange(0, len(sound), RATE/16000), np.arange(len(sound)), sound).astype(np.float32)
    return listener().transcribe(slow, language="en", **options)[0]


def timing(sound):
    """Every word with its start time in seconds."""
    return [[w.word.strip(" .,-"), round(float(w.start), 2)] for s in listen(sound, word_timestamps=True) for w in s.words]


def rate(sound, text, alike, narrator):
    """Share of the words a speech recognizer understands, and likeness to the narrator's voice."""
    heard = " ".join(s.text.strip() for s in listen(sound, beam_size=5))
    same = SequenceMatcher(None, words(text), words(heard)).ratio()
    return same, float(alike.embed(sound)@narrator), heard


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenes", nargs="*", help="Record these scenes again")
    parser.add_argument("--takes", type=int, default=4, help="Attempts per sentence, the best one is kept")
    parser.add_argument("--seed", type=int, default=7, help="Another number gives other takes")
    parser.add_argument("--fast", action="store_true", help="Prefer the shorter one of equally good takes")
    parser.add_argument("--master", action="store_true", help="Only repeat the sound processing of the local takes")
    parser.add_argument("--threads", type=int, default=max(1, os.cpu_count()//2))
    args = parser.parse_args()
    listing = VOICE / "clips.json"
    clips = json.loads(listing.read_text(encoding="utf8")) if listing.exists() else {}
    texts, jobs = {}, []
    for scene, d in json.loads((HERE / "narration.json").read_text(encoding="utf8")).items():
        for n, item in enumerate(d["narration"], 1):
            text, name = item if isinstance(item, str) else item[1], f"{scene}_{n}"
            texts[name] = text
            if scene in args.scenes or (clips.get(name, {}).get("text") != text and not args.scenes):
                jobs.append(name)
    (TAKES / "all").mkdir(parents=True, exist_ok=True)
    if args.master:
        jobs = list(texts)
    elif jobs:
        record(sorted(jobs, key=lambda name: len(texts[name])), texts, args)

    # Process the takes and list them for the renderer: text, length and the time of every word
    def finish(name):
        note = TAKES / (name+".json")
        if note.exists() and json.loads(note.read_text(encoding="utf8"))["text"] == texts[name]:
            sound = master(sf.read(TAKES / (name+".flac"), dtype="float32")[0])
            sf.write(VOICE / (name+".flac"), sound, RATE, subtype="PCM_16")
            clips[name] = {"text": texts[name], "seconds": round(len(sound)/RATE, 3), "words": timing(sound)}

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(finish, jobs))
    kept = {k: clips[k] for k in sorted(clips) if k in texts and clips[k]["text"] == texts[k]}
    lines = ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in kept.items())
    listing.write_text("{\n"+lines+"\n}\n", encoding="utf8", newline="\n")
    for f in VOICE.glob("*_*.flac"):
        if f.stem not in texts:
            f.unlink()
    print(len(kept), "of", len(texts), "sentences are ready")


def record(jobs, texts, args):
    """Speak every sentence several times and keep the best take."""
    voice = Breeze(args.threads)
    alike = Likeness()
    reference = VOICE / "reference.flac"
    spoken = json.loads((VOICE / "reference.json").read_text(encoding="utf8"))["text"]
    narrator = alike.embed(sf.read(reference, dtype="float32")[0])
    group = max(1, BATCH//args.takes)
    for i in range(0, len(jobs), group):
        names = [name for name in jobs[i:i+group] for _ in range(args.takes)]
        sounds = voice.speak([aloud(texts[name]) for name in names], reference=(reference, spoken), seed=args.seed+i,
                             seconds=max(len(texts[name].split()) for name in names)*.75+3)
        with ThreadPoolExecutor(4) as pool:
            takes = [trim(sound) for sound in sounds]
            rated = list(pool.map(lambda job: rate(job[0], texts[job[1]], alike, narrator), zip(takes, names)))
        for name in dict.fromkeys(names):
            own = [(*rated[k], takes[k]) for k in range(len(names)) if names[k] == name]
            usual = np.median([len(take[3]) for take in own])
            for k, take in enumerate(own):  # keep all takes for a later choice
                sf.write(TAKES / "all" / f"{name}_{args.seed+i}_{k}.flac", take[3], RATE, subtype="PCM_24")
            same, near, heard, best = max(own, key=lambda r: (
                round(r[0], 2), r[1]-(len(r[3])/usual-1 if args.fast else abs(len(r[3])/usual-1))))
            sf.write(TAKES / (name+".flac"), best, RATE, subtype="PCM_24")
            (TAKES / (name+".json")).write_text(json.dumps({"text": texts[name]}), encoding="utf8")
            others = " ".join(f"{r[0]:.2f}/{r[1]:.2f}/{len(r[3])/RATE:.1f}s" for r in own)
            print(f"{name:16s} {len(best)/RATE:5.2f} s  understood {same:.2f}  voice {near:.2f}  [{others}]  {heard}", flush=True)


if __name__ == "__main__":
    main()
