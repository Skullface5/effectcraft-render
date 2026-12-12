#!/usr/bin/env python3
"""Build the vertical 9:16 Short natively from the source stills (no burned captions).
Each still cover-fills 1080x1920 for its shot duration, hard-cut concat, a bottom scrim,
then the karaoke .ass captions and the film's own audio segment. Runs on CI only."""
import json, os, subprocess

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
m = json.load(open("short/shots.json"))
n = len(m)

cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-y"]
for s in m:
    cmd += ["-loop", "1", "-t", str(s["dur"]), "-i", "short/" + s["file"]]
cmd += ["-i", "short/scrim.png", "-i", "short/seg.m4a"]   # indices: n = scrim, n+1 = audio

fc = "".join(
    f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=increase,"
    f"crop=1080:1920,setsar=1,fps=30[v{i}];" for i in range(n)
)
fc += "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vc];"
fc += f"[vc][{n}:v]overlay=0:0[vo];[vo]ass=short/caps.ass[vs]"

cmd += ["-filter_complex", fc, "-map", "[vs]", "-map", f"{n+1}:a",
        "-r", "30", "-c:v", "libx264", "-crf", "21", "-preset", "veryfast",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", "out.mp4"]

print("shots:", n, "| filter:", fc[:120], "...")
subprocess.run(cmd, check=True)
