#!/usr/bin/env python3
"""Turn a shot-list spec into a jianying-local-mcp plan with dissolves that CapCut can't break.

Usage:
    python3 build_draft.py spec.json [--verify]

Writes <work_dir>/plan.json and the pre-rendered media it needs, then prints a summary.
Create the managed project from that plan with create_project.py (repo venv).

Layout it produces:
- V1: every shot butted end to end, no gaps. If anything else fails you get a hard
  cut, never black.
- V2: one short "dissolve" clip per cut: the outgoing shot's continuation, rendered to
  its own file (starts at 0, speed 1) and faded 1 -> 0 over the incoming shot.
- The last shot is rendered too, so its fade-out keyframes start from 0.
Opacity keyframes only ever sit on clips that start at 0 of their file at speed 1,
because CapCut mistimes keyframes on trimmed or speed-changed clips (see SKILL.md).

Spec (JSON), times in seconds:
{
  "name": "trip-v1",                      # new managed project name (never reuse one)
  "work_dir": "~/Movies/trip-edit/v1",    # rendered media + plan.json go here
  "fps": 60, "width": 1920, "height": 1080,
  "dissolve": 0.4,                         # 0 = hard cuts only
  "end_fade": 1.5,                         # fade to black on the last shot, 0 = none
  "shots": [
    {"id": "intro", "path": "/abs/photo.jpg", "duration": 7, "zoom": true, "name": "Gondola"},
    {"id": "run1", "path": "/abs/clip.mp4", "in": 15.0, "out": 20.5, "speed": 0.6,
     "scale": 1.2, "name": "Brother leads"}
  ],
  "captions": [
    {"text": "Whistler", "start": 0.5, "duration": 4.5, "size": 120, "y": 0.12, "bold": true},
    {"text": "Above the clouds", "shot": "run1", "offset": 1.0, "duration": 4.5},
    {"text": "Until next season", "shot": "outro", "offset": 1.5, "to_end": true, "size": 84}
  ],
  "music": {"generate": true, "volume": 0.9}   # or {"path": "/abs/song.wav"}, or omit
}
Shot keys: images take "duration"; videos take "in"/"out" (source seconds) and "speed".
"zoom" = slow 1.0 -> 1.08 push-in (images), "scale" = static zoom-in crop.
Caption keys: "start" (timeline) or "shot"+"offset"; "duration" or "to_end";
optional "size" (48), "y" (-0.8), "color", "bold", "letter_spacing", "track" ("Title"; use another
track name for captions that overlap in time).
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TAIL_PAD = 0.1
SHADOW = {"shadow_color": "#000000", "shadow_opacity": 0.55, "shadow_diffuse": 18,
          "shadow_distance": 4, "shadow_angle": -45}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".heic", ".webp"}


def us(x):
    return int(round(x * 1_000_000))


def sec(u):
    return round(u / 1_000_000, 6)


def kf(points):
    return [{"time": round(t, 6), "value": v} for t, v in points]


def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=color_range,avg_frame_rate:format=duration", "-of", "json", path],
        check=True, capture_output=True, text=True).stdout
    info = json.loads(out)
    stream = info["streams"][0]
    num, den = (stream.get("avg_frame_rate") or "0/1").split("/")
    fps = float(num) / float(den) if float(den) else 0.0
    return float(info["format"]["duration"]), stream.get("color_range", "tv"), fps


def render(src, start, src_len, speed, out, fps):
    """Render src[start, start+src_len] at `speed` to an fps-locked file that starts at 0."""
    if out.exists():
        return
    _, rng, _ = probe(src)
    full = rng == "pc"  # GoPro/phone footage is often full range; keep it so frames match
    tags = ["-color_range", "pc" if full else "tv", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "iec61966-2-1" if full else "bt709"]
    vf = f"setpts=(PTS-STARTPTS)/{speed},fps={fps},format={'yuvj420p' if full else 'yuv420p'}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.6f}", "-t", f"{src_len:.6f}",
                    "-i", src, "-vf", vf, "-an", "-c:v", "libx264", "-preset", "slow",
                    "-crf", "12", *tags, str(out)], check=True)


def psnr(a, a_at, b):
    """PSNR between frame at a_at of file a and the first frame of file b."""
    err = subprocess.run(
        ["ffmpeg", "-v", "info", "-ss", f"{a_at}", "-i", a, "-i", b, "-filter_complex",
         "[0:v]trim=end_frame=1,format=yuv420p,setpts=PTS-STARTPTS[x];"
         "[1:v]trim=end_frame=1,format=yuv420p,setpts=PTS-STARTPTS[y];[x][y]psnr",
         "-f", "null", "-"], capture_output=True, text=True).stderr
    lines = [line for line in err.splitlines() if "average:" in line]
    return float(lines[-1].split("average:")[1].split()[0]) if lines else 0.0


def build(spec, verify=False):
    work = Path(spec["work_dir"]).expanduser()
    work.mkdir(parents=True, exist_ok=True)
    fps = spec.get("fps", 60)
    xf = float(spec.get("dissolve", 0.4))
    end_fade = float(spec.get("end_fade", 1.5))
    shots = spec["shots"]
    ids = [s["id"] for s in shots]
    if len(set(ids)) != len(ids):
        sys.exit("shot ids must be unique")

    clips, starts, warnings, checks = [], {}, [], []
    t, last = 0, len(shots) - 1
    for i, shot in enumerate(shots):
        cid, path = shot["id"], str(Path(shot["path"]).expanduser())
        image = Path(path).suffix.lower() in IMAGE_EXT
        name = shot.get("name", cid)
        if image:
            d = us(shot["duration"])
        else:
            s0, s1, speed = float(shot["in"]), float(shot["out"]), float(shot.get("speed", 1))
            d = us((s1 - s0) / speed)
            media_len, _, src_fps = probe(path)
            if s1 > media_len + 0.005:
                sys.exit(f"{cid}: out {s1} is past the end of {path} ({media_len:.2f}s)")
            if src_fps >= 50 > fps:
                warnings.append(f"{cid}: source is {src_fps:.0f} fps; a 60 fps timeline would keep "
                                f"its motion smoother than {fps}")
        starts[cid] = t
        clip = {"id": cid, "kind": "image" if image else "video", "track": "V1",
                "start": sec(t), "duration": sec(d), "path": path, "display_name": name}
        frames = {}
        if not image:
            clip.update(source_start=s0, speed=speed, volume=shot.get("volume", 0))
        if i == last and end_fade > 0:
            if not image:  # bake so the fade keyframes are anchored at 0
                baked = work / f"{cid}.mp4"
                render(path, s0, s1 - s0, speed, baked, fps)
                clip.update(path=str(baked), source_start=0, speed=1, volume=0)
            frames["opacity"] = kf([(max(0, sec(d) - end_fade), 1), (sec(d), 0)])
        if shot.get("zoom"):
            frames["scale_x"] = kf([(0, 1.0), (sec(d), 1.08)])
            frames["scale_y"] = kf([(0, 1.0), (sec(d), 1.08)])
        if shot.get("scale"):
            clip["transform"] = {"scale_x": shot["scale"], "scale_y": shot["scale"]}
        if frames:
            clip["keyframes"] = frames
        clips.append(clip)

        if i < last and xf > 0:
            tail = {"id": f"{cid}_dissolve", "track": "V2", "start": sec(t + d), "duration": xf,
                    "display_name": f"{name} (dissolve)"}
            fade = kf([(0, 1), (xf, 0)])
            if image:
                z0 = 1.08 if shot.get("zoom") else 1.0
                z1 = z0 + (0.08 * xf / sec(d) if shot.get("zoom") else 0)
                tail.update(kind="image", path=path, keyframes={
                    "opacity": fade, "scale_x": kf([(0, z0), (xf, z1)]),
                    "scale_y": kf([(0, z0), (xf, z1)])})
            else:
                need = (xf + TAIL_PAD) * speed
                if s1 + need > media_len:
                    sys.exit(f"{cid}: needs {need:.2f}s of footage after out={s1} for the "
                             f"dissolve, but {path} ends at {media_len:.2f}s. Pull 'out' earlier.")
                baked = work / f"{cid}_tail.mp4"
                render(path, s1, need, speed, baked, fps)
                tail.update(kind="video", path=str(baked), source_start=0, speed=1, volume=0,
                            keyframes={"opacity": fade})
                checks.append((cid, path, s1, baked))
            if shot.get("scale"):
                tail["transform"] = {"scale_x": shot["scale"], "scale_y": shot["scale"]}
            clips.append(tail)
        t += d
    total = sec(t)

    for n, cap in enumerate(spec.get("captions", [])):
        start = cap["start"] if "start" in cap else sec(starts[cap["shot"]]) + cap.get("offset", 0)
        dur = (total - start - 0.3) if cap.get("to_end") else cap["duration"]
        fade = min(0.6, dur / 3)
        style = dict(SHADOW, **({"bold": True} if cap.get("bold") else {}))
        if "letter_spacing" in cap:
            style["letter_spacing"] = cap["letter_spacing"]
        clips.append({"id": cap.get("id", f"caption{n + 1}"), "kind": "text",
                      "track": cap.get("track", "Title"), "start": round(start, 4),
                      "duration": round(dur, 4), "text": cap["text"],
                      "font_size": cap.get("size", 48), "y": cap.get("y", -0.8),
                      "color": cap.get("color", "#FFFFFF"), "text_style": style,
                      "keyframes": {"opacity": kf([(0, 0), (fade, 1), (dur - fade, 1), (dur, 0)])}})

    music = spec.get("music")
    if music:
        if music.get("generate"):
            path = work / "music.wav"
            if not path.exists():
                subprocess.run([sys.executable, str(HERE / "make_music.py"), f"{total + 0.5}",
                                str(path)], check=True)
            label = "Generated theme (original)"
        else:
            path = Path(music["path"]).expanduser()
            label = music.get("name", path.stem)
        clips.append({"id": "music", "kind": "audio", "track": "Music", "start": 0,
                      "duration": total, "path": str(path), "display_name": label,
                      "volume": music.get("volume", 0.9),
                      "audio_fade": {"in": music.get("fade_in", 1.0), "out": music.get("fade_out", 3.0)}})

    plan = {"name": spec["name"], "width": spec.get("width", 1920),
            "height": spec.get("height", 1080), "fps": fps, "clips": clips}
    (work / "plan.json").write_text(json.dumps(plan, indent=1, ensure_ascii=False))

    print(f"plan: {work / 'plan.json'}")
    print(f"length {total:.2f}s, {len(shots)} shots, {sum(c['track'] == 'V2' for c in clips)} dissolves, "
          f"{len(clips)} clips")
    for w in warnings:
        print("warning:", w)
    if verify:
        for cid, src, at, baked in checks:
            score = psnr(src, at, str(baked))
            flag = "" if score >= 40 else "  <-- mismatch, check this dissolve"
            print(f"dissolve {cid:14s} PSNR {score:5.1f} dB{flag}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    build(json.loads(Path(sys.argv[1]).expanduser().read_text()), verify="--verify" in sys.argv)
