"""voicelab: speak text in your own voice with Chatterbox, on your own PC.

    voicelab setup                       first run: consent, reference clip, checks
    voicelab say "<text>"                speak a line now
    voicelab file <path.txt>             speak a text file (background)
    voicelab script <path.txt|.md>       speak a script section by section (background)
    voicelab preview <path.txt|.md>      show exactly what will be spoken, with times
    voicelab status | resume | set | guide | update | version | help

Your files (references, outputs, jobs, settings) live in the workspace, ~/VoiceLab by
default (VOICELAB_WORKSPACE). The program and model weights live in the install folder.
"""

import argparse
import ctypes
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
INSTALL = APP.parent
VERSION = (INSTALL / "VERSION").read_text().strip() if (INSTALL / "VERSION").exists() else "dev"
WS = Path(os.environ.get("VOICELAB_WORKSPACE") or Path.home() / "VoiceLab").expanduser()
CONFIG = WS / "config.json"
JOBS = WS / "jobs"
WORKER_PID = JOBS / "worker.pid"
WORKER_LOG = JOBS / "worker.log"
REFS = WS / "references"
PRON = WS / "pronunciations.txt"
SPEED_FILE = WS / "jobs" / "speed.json"
PASSAGE = INSTALL / "REFERENCE-PASSAGE.txt"
GUIDE = INSTALL / "GUIDE.pdf"
PRESET_NAMES = ("calm", "default", "lively")  # kept in step with engine.PRESETS
WORDS_PER_SEC = 2.6   # calm narration pace, for time estimates
DEFAULT_SPEED = 35    # seconds of work per second of audio on a 4-core CPU, until we measure yours
LOAD_SECS = 90        # model load

sys.path.insert(0, str(APP))
import textprep  # noqa: E402

CONSENT = ("I confirm that the voice in this reference clip is my own, recorded by me, "
           "and that I will only make audio in my own voice.")

DEFAULTS = {
    "ref": None, "preset": "default", "cfg_weight": 0.3, "exaggeration": None,
    "temperature": None, "lufs": -14.0, "takes": 1, "seed": 1000, "pronunciations": True,
    "numbers_to_words": True, "gap_paragraph": 0.4, "gap_section": 0.7,
    "output_dir": "outputs", "threads": 0,
}
KEY_HELP = {
    "ref": "your reference clip in references/, e.g. ref_001 (made by voicelab setup)",
    "preset": "calm | default | lively",
    "cfg_weight": "lower = slower, more deliberate (0.3 is a good start). none = preset's value",
    "exaggeration": "emotion, 0.25 to 2. none = preset's value",
    "temperature": "randomness. none = preset's value",
    "lufs": "loudness target, -14 for YouTube",
    "takes": "takes per say/file job",
    "seed": "take N uses seed + N",
    "pronunciations": "true/false: apply pronunciations.txt",
    "numbers_to_words": "true/false: $18,000 -> eighteen thousand dollars",
    "gap_paragraph": "seconds of silence between paragraphs",
    "gap_section": "seconds of silence between script sections",
    "output_dir": "where outputs/<date>/ folders go (inside the workspace unless absolute)",
    "threads": "CPU threads, 0 = all",
}

PRON_TEMPLATE = """# Pronunciations: one rule per line, written -> spoken.
# Whole words or phrases, case-insensitive. Lines starting with # are ignored.
# Use it for names and words the voice gets wrong. Examples:
# Nguyen -> Win
# GIF -> jif
# SQL -> sequel
"""


# ---------- small helpers ----------

def load_config() -> dict:
    cfg = dict(DEFAULTS)
    if CONFIG.exists():
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
    return cfg


def save_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def slug(text: str, words: int = 5, max_len: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return "-".join(s.split("-")[:words])[:max_len].strip("-") or "voice"


def out_root(cfg: dict) -> Path:
    p = Path(cfg["output_dir"]).expanduser()
    return p if p.is_absolute() else WS / p


def ref_path(ref) -> Path:
    """Only reference clips made by voicelab setup, with their consent record."""
    if not ref:
        sys.exit("No voice set up yet. Run: voicelab setup")
    p = (REFS / Path(ref).name).with_suffix(".wav")
    if not p.exists():
        sys.exit(f"Reference clip not found: {p}. Run: voicelab setup")
    if not p.with_suffix(".json").exists():
        sys.exit(f"{p.name} has no consent record. Make references with: voicelab setup")
    return p


def need_setup() -> dict:
    cfg = load_config()
    ref_path(cfg.get("ref"))
    return cfg


def pid_alive(pid) -> bool:
    if not pid:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    code = ctypes.c_ulong()
    k.GetExitCodeProcess(h, ctypes.byref(code))
    k.CloseHandle(h)
    return code.value == 259  # STILL_ACTIVE


def worker_pid():
    try:
        pid = int(WORKER_PID.read_text().strip())
    except (OSError, ValueError):
        return None
    return pid if pid_alive(pid) else None


def all_jobs() -> list[dict]:
    JOBS.mkdir(parents=True, exist_ok=True)
    jobs = []
    for f in sorted(JOBS.glob("*.json")):
        if f.name == SPEED_FILE.name:
            continue
        try:
            jobs.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return jobs


def job_state(job: dict) -> str:
    st = job["status"]
    if st == "running" and not pid_alive(job.get("pid")):
        return "interrupted"
    if st == "queued" and not worker_pid():
        return "waiting"
    return st


def fmt_secs(s: float) -> str:
    s = int(s)
    return f"{s // 3600}h {s % 3600 // 60:02d}m" if s >= 3600 else f"{s // 60}m {s % 60:02d}s"


def fmt_clock(s: float) -> str:
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


def speed() -> tuple[float, bool]:
    """Seconds of work per second of audio: measured on this PC once a job has finished."""
    try:
        return float(json.loads(SPEED_FILE.read_text())["factor"]), True
    except (OSError, ValueError, KeyError):
        return DEFAULT_SPEED, False


def record_speed(work: float, audio: float) -> None:
    if audio <= 0:
        return
    old, measured = speed()
    new = work / audio
    save_json(SPEED_FILE, {"factor": round(new if not measured else 0.5 * old + 0.5 * new, 1)})


def parse_sections(raw, total: int):
    if not raw:
        return None
    m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+))?\s*", raw)
    if not m:
        sys.exit(f"Bad --section {raw!r}. Use one number (5) or a range (3-5).")
    a, b = int(m.group(1)), int(m.group(2) or m.group(1))
    a, b = min(a, b), max(a, b)
    if a < 1 or b > total:
        sys.exit(f"Section {raw} is out of range: this script has sections 1 to {total}.")
    return a, b


def section_slug(title: str) -> str:
    head = re.sub(r"^\s*(the|a|an)\s+", "", title.split(":", 1)[0], flags=re.IGNORECASE)
    return slug(head, 4, 30) if slug(head) != "voice" else slug(title, 4, 30)


def section_file(label: str, sec: dict, index: int) -> str:
    return f"{label}_{sec.get('n', index + 1):02d}_{section_slug(sec['title'])}.wav"


def speak_sections(sections: list[dict], cfg: dict) -> None:
    for s in sections:
        s["spoken"] = [textprep.prepare(p, cfg["pronunciations"], cfg["numbers_to_words"], PRON)
                       for p in s["paragraphs"]]


def audio_estimate(sections: list[dict], cfg: dict) -> float:
    words = sum(len(p.split()) for s in sections for p in s["spoken"])
    gaps = sum(len(s["spoken"]) - 1 for s in sections) * cfg["gap_paragraph"]
    gaps += max(len(sections) - 1, 0) * cfg["gap_section"]
    return words / WORDS_PER_SEC + gaps


# ---------- reading text ----------

def split_paragraphs(text: str) -> list[str]:
    paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", text)]
    return [p for p in paras if p]


def sections_from_text(text: str) -> list[dict]:
    """Plain text. '===== NAME =====' lines start sections."""
    parts = re.split(r"^=====\s*(.*?)\s*=====\s*$", text, flags=re.MULTILINE)
    sections = []
    if parts[0].strip():
        sections.append({"title": "text", "paragraphs": split_paragraphs(parts[0])})
    for title, body in zip(parts[1::2], parts[2::2]):
        paras = split_paragraphs(body)
        if paras:
            sections.append({"title": title.strip(), "paragraphs": paras})
    return sections


def sections_from_markdown(md: str) -> list[dict]:
    """Markdown: '## ' headings are sections, up to a '## Sources' heading.
    '(ON SCREEN: ...)' notes and markdown marks are dropped."""
    sections, cur, intro = [], None, {"title": "text", "lines": []}
    for line in md.splitlines():
        if line.startswith("## "):
            title = line[3:].strip()
            if title.lower().startswith("source"):
                break
            cur = {"title": title, "lines": []}
            sections.append(cur)
            continue
        if line.startswith("#") or line.strip() == "---":
            continue
        line = re.sub(r"\(ON SCREEN:[^)]*\)", "", line, flags=re.IGNORECASE)
        line = re.sub(r"[*_`>]", "", line).strip()
        (cur or intro)["lines"].append(line)
    out = []
    for s in ([intro] if not sections else []) + sections:
        paras = split_paragraphs("\n".join(s["lines"]))
        if paras:
            out.append({"title": s["title"], "paragraphs": paras})
    return out


def read_script(path: Path) -> list[dict]:
    if not path.exists():
        sys.exit(f"File not found: {path}")
    text = path.read_text(encoding="utf-8-sig")
    sections = sections_from_markdown(text) if path.suffix.lower() == ".md" else sections_from_text(text)
    if not sections:
        sys.exit(f"{path.name} has no text to speak.")
    for i, s in enumerate(sections):
        s["n"] = i + 1
    return sections


# ---------- jobs ----------

def new_job(kind: str, target: str, sections: list[dict], out_name: str, opts: dict,
            extra: dict | None = None) -> dict:
    cfg = need_setup()
    if opts.get("preset"):
        cfg["preset"] = opts["preset"]
    if opts.get("takes"):
        cfg["takes"] = opts["takes"]
    if kind == "script":
        cfg["takes"] = 1
    ref = ref_path(cfg["ref"])
    speak_sections(sections, cfg)
    now = datetime.now()
    out_dir = out_root(cfg) / now.strftime("%Y-%m-%d")
    job_id = f"{now:%Y%m%d-%H%M%S}_{kind}_{slug(out_name.split('_', 1)[-1] if kind == 'say' else out_name, 4, 24)}"
    job = {
        "id": job_id, "kind": kind, "target": target, "created": now.isoformat(timespec="seconds"),
        "status": "queued", "pid": None, "config": cfg, "ref_path": str(ref),
        "out_dir": str(out_dir), "out_name": out_name, "sections": sections,
        "parts_done": 0, "parts_total": cfg["takes"] * sum(len(s["paragraphs"]) for s in sections),
        "part_seconds": [], "outputs": [], "error": None,
    }
    job.update(extra or {})
    save_json(JOBS / f"{job_id}.json", job)
    return job


def unfinished(kind: str, target: str):
    for j in all_jobs():
        if j["kind"] == kind and j["target"] == target and j["status"] != "done" \
                and job_state(j) in ("interrupted", "waiting", "failed", "queued"):
            return j
    return None


class Engine:
    def __init__(self, threads: int):
        print("Loading the voice model (1 to 3 minutes)...", flush=True)
        import engine  # torch + Chatterbox, slow to import
        self.g = engine
        self.model, self.device, secs = engine.load_model(threads or None)
        print(f"Model loaded on {self.device} in {secs:.0f}s", flush=True)


def unique(path: Path) -> Path:
    if not path.exists():
        return path
    n = 2
    while path.with_name(f"{path.stem}_v{n}{path.suffix}").exists():
        n += 1
    return path.with_name(f"{path.stem}_v{n}{path.suffix}")


def run_job(eng: Engine, job: dict) -> None:
    import numpy as np
    import soundfile as sf
    import torch

    g, model = eng.g, eng.model
    cfg = job["config"]
    settings = dict(g.PRESETS[cfg["preset"]])
    for k in ("exaggeration", "cfg_weight", "temperature"):
        if cfg.get(k) is not None:
            settings[k] = cfg[k]
    path = JOBS / f"{job['id']}.json"
    out_dir = Path(job["out_dir"])
    parts_dir = out_dir / ".parts" / job["id"]
    parts_dir.mkdir(parents=True, exist_ok=True)
    job.update(status="running", pid=os.getpid(), started=job.get("started") or
               datetime.now().isoformat(timespec="seconds"), settings=settings, error=None)
    save_json(path, job)
    print(f"[{job['id']}] {job['parts_total']} part(s), settings {settings}", flush=True)
    work = audio_secs = 0.0

    for take in range(1, cfg["takes"] + 1):
        seed = cfg["seed"] + take
        for si, sec in enumerate(job["sections"]):
            for pi, text in enumerate(sec["spoken"]):
                part = parts_dir / f"t{take}_s{si:02d}_p{pi:03d}.wav"
                if part.exists():
                    continue
                t0 = time.perf_counter()
                audio = g.synth(model, text, job["ref_path"], settings, seed)
                sf.write(part.with_suffix(".tmp.wav"), audio.numpy(), model.sr, subtype="FLOAT")
                os.replace(part.with_suffix(".tmp.wav"), part)
                secs = time.perf_counter() - t0
                work += secs
                audio_secs += len(audio) / model.sr
                job["parts_done"] = len(list(parts_dir.glob("t*_s*_p*.wav")))
                job["part_seconds"].append(round(secs, 1))
                job["heartbeat"] = datetime.now().isoformat(timespec="seconds")
                save_json(path, job)
                print(f"  part {job['parts_done']}/{job['parts_total']} "
                      f"({len(audio) / model.sr:.1f}s audio in {secs:.0f}s)", flush=True)

        sr = model.sr
        sec_audio = []
        for si, sec in enumerate(job["sections"]):
            pieces = []
            for pi in range(len(sec["spoken"])):
                data, _ = sf.read(parts_dir / f"t{take}_s{si:02d}_p{pi:03d}.wav", dtype="float32")
                pieces.append(torch.from_numpy(data))
                if pi < len(sec["spoken"]) - 1:
                    pieces.append(torch.zeros(int(sr * cfg["gap_paragraph"])))
            sec_audio.append(torch.cat(pieces))
        joined = []
        for si, a in enumerate(sec_audio):
            joined.append(a)
            if si < len(sec_audio) - 1:
                joined.append(torch.zeros(int(sr * cfg["gap_section"])))
        full, before, after = g.loudness_match(g.to_out_sr(torch.cat(joined), sr), g.OUT_SR, cfg["lufs"])
        out_dir.mkdir(parents=True, exist_ok=True)

        def save(out, audio, lufs):
            sf.write(out, audio, g.OUT_SR, subtype="PCM_24")
            dur = len(audio) / g.OUT_SR
            job["outputs"].append({"file": str(out), "take": take, "seed": seed,
                                   "audio_seconds": round(dur, 2), "lufs": round(lufs, 1),
                                   "peak_dbfs": round(float(20 * np.log10(np.max(np.abs(audio)))), 1)})
            save_json(path, job)
            print(f"  saved {out} ({dur:.1f}s, {lufs:.1f} LUFS)", flush=True)

        if job["kind"] == "script":
            label, partial = job["label"], job.get("partial", False)
            sec_dir = out_dir if partial else out_dir / f"{label}_sections"
            sec_dir.mkdir(exist_ok=True)
            for si, (sec, a) in enumerate(zip(job["sections"], sec_audio)):
                s_out, _, s_lufs = g.loudness_match(g.to_out_sr(a, sr), g.OUT_SR, cfg["lufs"])
                s_path = unique(sec_dir / section_file(label, sec, si))
                if partial:
                    save(s_path, s_out, s_lufs)
                else:
                    sf.write(s_path, s_out, g.OUT_SR, subtype="PCM_24")
            if not partial:
                save(unique(out_dir / f"{job['out_name']}.wav"), full, after)
        else:
            save(unique(out_dir / f"{job['out_name']}_take{take}.wav"), full, after)

    record_speed(work, audio_secs)
    log = {k: job[k] for k in ("id", "kind", "target", "created", "started", "config",
                               "settings", "ref_path", "outputs", "part_seconds")}
    log["finished"] = datetime.now().isoformat(timespec="seconds")
    log["version"] = VERSION
    log["text"] = [{"title": s["title"], "paragraphs": s["paragraphs"], "spoken": s["spoken"]}
                   for s in job["sections"]]
    log_path = unique(out_dir / (
        f"{job['out_name']}_log.json" if job["kind"] == "script" else
        Path(job["outputs"][0]["file"]).stem.rsplit("_take", 1)[0] + "_log.json"))
    save_json(log_path, log)
    for f in parts_dir.glob("*"):
        f.unlink()
    parts_dir.rmdir()
    try:
        (out_dir / ".parts").rmdir()
    except OSError:
        pass
    job.update(status="done", finished=log["finished"], log=str(log_path))
    save_json(path, job)


def worker_main() -> int:
    """Background worker: runs queued and interrupted jobs one at a time, model loaded once."""
    JOBS.mkdir(parents=True, exist_ok=True)
    other = worker_pid()
    if other and other != os.getpid():
        print(f"Another worker is running (pid {other}).", flush=True)
        return 0
    WORKER_PID.write_text(str(os.getpid()))
    eng = None
    try:
        while True:
            todo = [j for j in all_jobs() if j["status"] == "queued" or
                    (j["status"] == "running" and not pid_alive(j.get("pid")))]
            if not todo:
                return 0
            job = todo[0]
            if eng is None:
                eng = Engine(job["config"].get("threads", 0))
            try:
                run_job(eng, job)
            except Exception as e:  # keep the queue moving
                job.update(status="failed", error=f"{type(e).__name__}: {e}")
                save_json(JOBS / f"{job['id']}.json", job)
                print(f"[{job['id']}] FAILED: {job['error']}", flush=True)
    finally:
        try:
            if WORKER_PID.read_text().strip() == str(os.getpid()):
                WORKER_PID.unlink()
        except OSError:
            pass


def start_worker() -> None:
    if worker_pid():
        return
    JOBS.mkdir(parents=True, exist_ok=True)
    log = open(WORKER_LOG, "a", encoding="utf-8")
    log.write(f"\n=== worker started {datetime.now():%Y-%m-%d %H:%M:%S} ===\n")
    log.flush()
    cmd = [sys.executable, "-u", str(Path(__file__)), "_worker"]
    kw = dict(stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=str(WS))
    if os.name == "nt":
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        try:
            subprocess.Popen(cmd, creationflags=flags | 0x01000000, **kw)  # + BREAKAWAY_FROM_JOB
        except OSError:
            subprocess.Popen(cmd, creationflags=flags, **kw)
    else:
        subprocess.Popen(cmd, start_new_session=True, **kw)


def submit(job: dict, foreground: bool) -> None:
    words = sum(len(p.split()) for s in job["sections"] for p in s["spoken"]) * job["config"]["takes"]
    factor, measured = speed()
    est = words / WORDS_PER_SEC * factor + LOAD_SECS
    print(f"Job {job['id']}: {job['parts_total']} part(s), about {words} words, "
          f"rough time {fmt_secs(est)}{'' if measured else ' (a guess until your first job finishes)'}.")
    if foreground:
        if worker_pid():
            print("Note: a background job is running too, so both will be slower.")
        job.update(status="running", pid=os.getpid())
        save_json(JOBS / f"{job['id']}.json", job)
        run_job(Engine(job["config"].get("threads", 0)), job)
        for o in job["outputs"]:
            print(f"Saved: {o['file']}")
        return
    busy = worker_pid()
    start_worker()
    print("Queued behind the running job." if busy else "Running in the background.")
    print(f"Check with: voicelab status   (log: {WORKER_LOG})")


# ---------- setup ----------

def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def cmd_setup(a):
    import refclip

    print(f"Voice Lab {VERSION} setup\nWorkspace: {WS}\n")
    for d in (WS, REFS, JOBS, out_root(load_config())):
        d.mkdir(parents=True, exist_ok=True)
    if not PRON.exists():
        PRON.write_text(PRON_TEMPLATE, encoding="utf-8")
    if not CONFIG.exists():
        save_json(CONFIG, dict(DEFAULTS))

    print("Step 1 of 3: your consent\n")
    print("Voice Lab copies the voice in a short reference clip. Use it only with your own voice.")
    print("Never use a recording of anyone else, even with their permission.\n")
    print(f'  "{CONSENT}"\n')
    if a.i_confirm_own_voice:
        print("Confirmed with --i-confirm-own-voice.")
    elif ask("Type YES to confirm: ").lower() != "yes":
        sys.exit("Setup stopped. Nothing was saved.")

    print("\nStep 2 of 3: your reference clip (15 to 20 seconds)\n")
    passage = PASSAGE.read_text(encoding="utf-8").strip() if PASSAGE.exists() else ""
    if passage:
        print("Read this passage aloud, calmly, at your normal pace:\n")
        print("    " + "\n    ".join(passage.splitlines()) + "\n")
    print("Tips: quiet room, mic a hand's width from your mouth, no music, read straight through.\n")
    if a.import_file:
        src = Path(a.import_file).expanduser()
        if not src.exists():
            sys.exit(f"File not found: {src}")
        x, origin = refclip.load(src), f"imported from {src.name}"
    else:
        if not a.record and ask("Record now with your microphone (R) or import a file (I)? [R/i] ").lower() == "i":
            src = Path(ask("Path to the audio file: ").strip('"')).expanduser()
            if not src.exists():
                sys.exit(f"File not found: {src}")
            x, origin = refclip.load(src), f"imported from {src.name}"
        else:
            x, origin = refclip.record(), "recorded in voicelab setup"

    print("\nStep 3 of 3: checking the clip\n")
    x, notes = refclip.trim(x)
    for n in notes:
        print(f"  note  {n}")
    results = refclip.check(x)
    for level, msg in results:
        print(f"  {level.upper():<5} {msg}")
    failed = any(lv == "fail" for lv, _ in results)
    if failed and not a.force:
        sys.exit("\nNot saved: fix the FAIL lines and run voicelab setup again "
                 "(or add --force to keep it anyway).")
    x = refclip.finish(x)
    n = 1
    while (REFS / f"ref_{n:03d}.wav").exists():
        n += 1
    out = REFS / f"ref_{n:03d}.wav"
    refclip.save(x, out)
    save_json(out.with_suffix(".json"), {
        "file": out.name, "created": datetime.now().isoformat(timespec="seconds"),
        "consent": CONSENT, "confirmed": True, "source": origin,
        "seconds": round(len(x) / refclip.SR, 2), "checks": results, "forced": bool(failed),
        "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
    })
    cfg = load_config()
    old = cfg.get("ref")
    cfg["ref"] = out.stem
    save_json(CONFIG, cfg)
    print(f"\nSaved {out} and made it your voice" + (f" (was {old})." if old else "."))
    print('Next, try it:  voicelab say "Hello. This is my voice, made on my own computer."')


# ---------- commands ----------

def cmd_say(a):
    text = " ".join(a.text)
    if not text.strip():
        sys.exit('Give the text in quotes: voicelab say "Your sentence here."')
    job = new_job("say", text, [{"title": "say", "paragraphs": [" ".join(text.split())]}],
                  f"{datetime.now():%H%M}_{slug(text)}", {"takes": a.takes, "preset": a.preset})
    print(f"Spoken text: {job['sections'][0]['spoken'][0]}")
    submit(job, foreground=not a.bg)


def resume_or(kind, target, fg):
    old = unfinished(kind, target)
    if old:
        print(f"Resuming unfinished job {old['id']} ({old['parts_done']}/{old['parts_total']} parts done).")
        old.update(status="queued", pid=None)
        save_json(JOBS / f"{old['id']}.json", old)
        submit(old, fg)
        return True
    return False


def cmd_file(a):
    need_setup()
    path = Path(a.path).expanduser()
    if not path.exists():
        sys.exit(f"File not found: {path}")
    target = str(path.resolve())
    if resume_or("file", target, a.fg):
        return
    sections = sections_from_text(path.read_text(encoding="utf-8-sig"))
    if not sections:
        sys.exit("The file has no text.")
    submit(new_job("file", target, sections, slug(path.stem, 6),
                   {"takes": a.takes, "preset": a.preset}), a.fg)


def load_selection(a):
    path = Path(a.path).expanduser()
    sections = read_script(path)
    sel = parse_sections(a.section, len(sections))
    if sel:
        sections = sections[sel[0] - 1:sel[1]]
    return path, sections, sel


def sel_tag(sel) -> str:
    return "" if not sel else f"s{sel[0]:02d}" if sel[0] == sel[1] else f"s{sel[0]:02d}-{sel[1]:02d}"


def cmd_script(a):
    need_setup()
    path, sections, sel = load_selection(a)
    label, tag = slug(path.stem, 6), sel_tag(sel)
    target = f"{path.resolve()}#{tag}" if tag else str(path.resolve())
    if resume_or("script", target, a.fg):
        return
    which = "all" if not sel else ", ".join(f"{s['n']:02d} {s['title']}" for s in sections)
    print(f"Script: {path.name}: sections {which} ({sum(len(s['paragraphs']) for s in sections)} paragraphs)")
    out_name = f"{label}_{tag}" if tag else f"{label}_voice"
    extra = {"label": label, "partial": bool(sel)}
    submit(new_job("script", target, sections, out_name, {"preset": a.preset}, extra), a.fg)


def cmd_preview(a):
    cfg = load_config()
    path, sections, sel = load_selection(a)
    speak_sections(sections, cfg)
    label = slug(path.stem, 6)
    print(f"Preview of {path.name}")
    print(f"Pronunciations {'on' if cfg['pronunciations'] else 'off'}, numbers to words "
          f"{'on' if cfg['numbers_to_words'] else 'off'}. Times at {WORDS_PER_SEC * 60:.0f} "
          f"words a minute, with {cfg['gap_paragraph']}s / {cfg['gap_section']}s gaps.")
    for i, s in enumerate(sections):
        words = sum(len(p.split()) for p in s["spoken"])
        name = section_file(label, s, i) if sel else ""
        print(f"\n===== {s['n']:02d}  {s['title']}  ({words} words, about {fmt_clock(audio_estimate([s], cfg))})"
              + (f"  -> {name}" if name else "") + " =====")
        for p in s["spoken"]:
            print(f"\n{p}")
    total = audio_estimate(sections, cfg)
    words = sum(len(p.split()) for s in sections for p in s["spoken"])
    factor, measured = speed()
    print(f"\nTotal: {len(sections)} section(s), {words} words, about {fmt_clock(total)} of audio. "
          f"Generating it would take roughly {fmt_secs(total * factor + LOAD_SECS)}"
          f"{' on this PC' if measured else ' (a guess until your first job finishes)'}.")


def cmd_status(_a):
    cfg = load_config()
    over = ", ".join(f"{k} {cfg[k]}" for k in ("cfg_weight", "exaggeration", "temperature")
                     if cfg[k] is not None)
    print(f"Voice Lab {VERSION}. Workspace: {WS}")
    print(f"Voice: {cfg['ref'] or 'not set up (run voicelab setup)'}, preset {cfg['preset']}"
          + (f", {over}" if over else "") + f", {cfg['lufs']} LUFS, takes {cfg['takes']}, "
          f"pronunciations {'on' if cfg['pronunciations'] else 'off'}")
    factor, measured = speed()
    print(f"Speed: {'about %.0fx real time on this PC' % factor if measured else 'not measured yet'}")
    wp = worker_pid()
    print(f"Background worker: {'running (pid %d)' % wp if wp else 'not running'}")
    jobs = all_jobs()
    if not jobs:
        print("No jobs yet.")
        return
    print()
    for j in jobs[-10:]:
        st = job_state(j)
        line = f"{j['id']:<45} {st:<11} {j['parts_done']}/{j['parts_total']} parts"
        if st == "running" and j["part_seconds"]:
            avg = sum(j["part_seconds"]) / len(j["part_seconds"])
            line += f", about {fmt_secs(avg * (j['parts_total'] - j['parts_done']))} left"
        print(line)
        for o in j.get("outputs", []):
            print(f"    -> {o['file']}")
        if j.get("error"):
            print(f"    error: {j['error']}")
    if any(job_state(j) in ("interrupted", "waiting") for j in jobs):
        print("\nSome jobs stopped before finishing. Run: voicelab resume")


def cmd_resume(_a):
    todo = [j for j in all_jobs() if job_state(j) in ("interrupted", "waiting", "failed")]
    if not todo:
        print("Nothing to resume.")
        return
    for j in todo:
        j.update(status="queued", pid=None)
        save_json(JOBS / f"{j['id']}.json", j)
        print(f"Resuming {j['id']} ({j['parts_done']}/{j['parts_total']} parts already done)")
    start_worker()
    print("Running in the background. Check with: voicelab status")


def parse_value(key: str, raw: str):
    cur = DEFAULTS[key]
    low = raw.lower()
    if low in ("none", "null", "preset") and key in ("exaggeration", "temperature", "cfg_weight"):
        return None
    if isinstance(cur, bool):
        if low in ("true", "on", "yes", "1"):
            return True
        if low in ("false", "off", "no", "0"):
            return False
        sys.exit(f"{key} must be true or false")
    try:
        if isinstance(cur, int):
            return int(raw)
        if isinstance(cur, float) or (cur is None and key != "ref"):
            return float(raw)
    except ValueError:
        sys.exit(f"{key} must be a number")
    return raw


def cmd_set(a):
    key = a.key.replace("-", "_")
    if key == "cfg":
        key = "cfg_weight"
    if key not in DEFAULTS:
        sys.exit("Unknown key. Keys:\n" + "\n".join(f"  {k:<17} {v}" for k, v in KEY_HELP.items()))
    value = parse_value(key, a.value)
    if key == "preset" and value not in PRESET_NAMES:
        sys.exit(f"preset must be one of: {', '.join(PRESET_NAMES)}")
    if key == "ref":
        value = ref_path(value).stem
    if key == "takes" and value < 1:
        sys.exit("takes must be 1 or more")
    cfg = load_config()
    old = cfg.get(key)
    cfg[key] = value
    save_json(CONFIG, cfg)
    print(f"{key}: {old} -> {value}")


# ---------- versions and updates ----------
# Releases are git tags vX.Y.Z on the Voice Lab repo. The installer records the git clone it
# was run from in install.json; updates come from that clone, with the user's own GitHub login.

INSTALL_INFO = INSTALL / "install.json"
UPDATE_CACHE = INSTALL / "update-check.json"
CHECK_EVERY = 24 * 3600


def vtuple(v: str):
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", v.strip())
    return tuple(map(int, m.groups())) if m else None


def install_info() -> dict:
    try:
        return json.loads(INSTALL_INFO.read_text(encoding="utf-8-sig"))  # PowerShell 5.1 writes a BOM
    except (OSError, ValueError):
        return {}


def source_clone():
    src = install_info().get("source")
    return Path(src) if src and (Path(src) / ".git").exists() else None


def git(src: Path, *args, timeout=20):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    return subprocess.run(["git", "-C", str(src), *args], capture_output=True, text=True,
                          timeout=timeout, env=env, stdin=subprocess.DEVNULL)


def latest_tag(src: Path, timeout=8):
    """Highest vX.Y.Z tag on the remote, or None (offline, not signed in, no git)."""
    try:
        r = git(src, "ls-remote", "--tags", "--refs", "origin", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode:
        return None
    tags = [line.rsplit("/", 1)[-1] for line in r.stdout.splitlines()]
    tags = [t for t in tags if vtuple(t)]
    return max(tags, key=vtuple) if tags else None


def check_for_update() -> None:
    """At most once a day, quietly: tell the user when a newer release is tagged."""
    if os.environ.get("VOICELAB_NO_UPDATE_CHECK") or not vtuple(VERSION):
        return
    try:
        cache = json.loads(UPDATE_CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    if time.time() - cache.get("checked", 0) > CHECK_EVERY:
        src = source_clone()
        tag = latest_tag(src) if src else None
        cache = {"checked": time.time(), "latest": tag or cache.get("latest")}
        try:
            save_json(UPDATE_CACHE, cache)
        except OSError:
            return
    latest = cache.get("latest")
    if latest and vtuple(latest) and vtuple(latest) > vtuple(VERSION):
        print(f"Update available: {VERSION} -> {latest.lstrip('v')}. Run: voicelab update\n")


def cmd_update(a):
    src = source_clone()
    if not src:
        sys.exit("This copy wasn't installed from a git clone, so it can't update itself.\n"
                 "Clone the repo (git clone https://github.com/heisbayour/voicelab), then run\n"
                 "install.ps1 from that folder once. Your workspace and the model are kept.")
    if worker_pid():
        sys.exit("A background job is running. Wait for it (voicelab status), then update.")
    print(f"Voice Lab {VERSION}. Checking {src} for a newer release...")
    try:
        r = git(src, "fetch", "--tags", "--quiet", "origin", timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        sys.exit(f"Couldn't reach the repo ({e}). Check your connection and try again.")
    if r.returncode:
        sys.exit("Couldn't reach the repo. Check your connection and that you're signed in to GitHub\n"
                 f"(git said: {r.stderr.strip()[-300:]})")
    tags = [t for t in git(src, "tag", "--list", "v*").stdout.split() if vtuple(t)]
    latest = max(tags, key=vtuple) if tags else None
    save_json(UPDATE_CACHE, {"checked": time.time(), "latest": latest})
    if not latest or (vtuple(VERSION) and vtuple(latest) <= vtuple(VERSION) and not a.force):
        print("You have the latest version.")
        return
    if git(src, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        sys.exit(f"Files in {src} were changed by hand. Undo those changes (git -C \"{src}\" checkout .) and try again.")
    if vtuple(VERSION):
        notes = git(src, "log", "--oneline", f"v{VERSION}..{latest}").stdout.strip()
        if notes:
            print("What's new:\n  " + "\n  ".join(notes.splitlines()))
    r = git(src, "-c", "advice.detachedHead=false", "checkout", "--quiet", latest)
    if r.returncode:
        sys.exit(f"Couldn't switch to {latest}: {r.stderr.strip()[-300:]}")
    print(f"\nInstalling {latest}: program files and any changed packages. The voice model is not downloaded again.\n")
    ps = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(src / "install.ps1"),
          "-Update", "-InstallDir", str(INSTALL), "-Workspace", str(WS)]
    if install_info().get("no_path"):
        ps.append("-NoPath")
    sys.stdout.flush()
    sys.exit(subprocess.run(ps).returncode)


def cmd_version(_a):
    print(f"Voice Lab {VERSION}")
    src = source_clone()
    print(f"Installed from: {src or install_info().get('source') or 'unknown'}")
    print(f"Program: {INSTALL}\nWorkspace: {WS}")


def cmd_guide(_a):
    if not GUIDE.exists():
        sys.exit(f"Guide not found: {GUIDE}")
    print(f"Opening {GUIDE}")
    if os.name == "nt":
        os.startfile(GUIDE)  # noqa: S606
    else:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", str(GUIDE)])


def cmd_help(_a=None):
    cfg = load_config()
    print(f"""voicelab {VERSION}: speak text in your own voice (Chatterbox, runs on your PC)

  voicelab setup                         first run: consent, record or import a 15 to 20 s
                                         reference clip, check it's clean (run again for a new one)
      --import FILE                      use an existing recording of your own voice
      --record                           go straight to recording
  voicelab say "<text>" [-t N] [-p P]    speak a line now (add --bg for background)
  voicelab file <path.txt> [-t N] [-p P] speak a text file in the background, one output file
                                         blank lines = paragraphs, ===== NAME ===== = sections
  voicelab script <path.txt|.md>         speak a script in the background: one file per section
                                         in <name>_sections/, plus the joined <name>_voice.wav
      --section 5   (or 3-5)             only those sections, one file each
  voicelab preview <path.txt|.md>        print exactly what will be spoken, with times. Fast,
                                         generates nothing (--section works here too)
  voicelab status                        your voice, settings, background jobs
  voicelab resume                        restart jobs that stopped part-way
  voicelab set <key> <value>             change a setting (voicelab set cfg 0.3)
  voicelab guide                         open the user guide (PDF)
  voicelab update                        install the newest release (code and changed packages only)
  voicelab version                       this version and where it was installed from
  voicelab help                          this help

-t N = takes, -p P = preset (calm, default, lively). file and script run in the
background (add --fg to wait). Run the same command again, or voicelab resume, to
carry on after a restart: finished paragraphs are kept.
Workspace: {WS}
Output: {out_root(cfg)}\\<date>\\     Pronunciations: {PRON}

Only use your own voice. Everything made here carries Chatterbox's Perth watermark.

Settings ({CONFIG}):""")
    for k, v in KEY_HELP.items():
        print(f"  {k:<17} {str(cfg.get(k)):<12} {v}")


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "_worker":
        return worker_main()
    try:  # never crash on a character the console can't show
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    p = argparse.ArgumentParser(prog="voicelab", add_help=False)
    sub = p.add_subparsers(dest="cmd")
    su = sub.add_parser("setup", add_help=False)
    su.add_argument("--import", dest="import_file")
    su.add_argument("--record", action="store_true")
    su.add_argument("--force", action="store_true")
    su.add_argument("--i-confirm-own-voice", action="store_true")
    su.set_defaults(fn=cmd_setup)
    s = sub.add_parser("say", add_help=False)
    s.add_argument("text", nargs="+")
    s.add_argument("-t", "--takes", type=int)
    s.add_argument("-p", "--preset", choices=PRESET_NAMES)
    s.add_argument("--bg", action="store_true")
    s.set_defaults(fn=cmd_say)
    f = sub.add_parser("file", add_help=False)
    f.add_argument("path")
    f.add_argument("-t", "--takes", type=int)
    f.add_argument("-p", "--preset", choices=PRESET_NAMES)
    f.add_argument("--fg", action="store_true")
    f.set_defaults(fn=cmd_file)
    for name, fn in (("script", cmd_script), ("preview", cmd_preview)):
        c = sub.add_parser(name, add_help=False)
        c.add_argument("path")
        c.add_argument("-s", "--section")
        if name == "script":
            c.add_argument("-p", "--preset", choices=PRESET_NAMES)
            c.add_argument("--fg", action="store_true")
        c.set_defaults(fn=fn)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    sub.add_parser("resume").set_defaults(fn=cmd_resume)
    st = sub.add_parser("set", add_help=False)
    st.add_argument("key")
    st.add_argument("value")
    st.set_defaults(fn=cmd_set)
    sub.add_parser("guide").set_defaults(fn=cmd_guide)
    up = sub.add_parser("update", add_help=False)
    up.add_argument("--force", action="store_true")
    up.set_defaults(fn=cmd_update)
    sub.add_parser("version").set_defaults(fn=cmd_version)
    sub.add_parser("help").set_defaults(fn=cmd_help)
    if len(sys.argv) == 1 or sys.argv[1] in ("-h", "--help", "/?"):
        check_for_update()
        cmd_help()
        return 0
    a = p.parse_args()
    if a.cmd not in ("update", "version"):
        check_for_update()
    a.fn(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
