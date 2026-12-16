#!/usr/bin/env python3
"""Assemble the Great Pyramid film on CI with ffmpeg (NEVER on the potato).

Per beat: a still (archival jpg / engineered plate png). Photographic beats get a
smooth camera move whose DIRECTION VARIES (pan L/R + vertical tilts, never one way
for long); engineered plates hold still. Beats are joined with real CROSS-DISSOLVES
(xfade), never a hard cut. Captions have a fade + subtle pop (libass \\fad/\\t). VO muxed.

Outputs: gp/out/master.mp4 (1920x1080 crf18), -web (1080 crf24), -review (240 crf30).
Usage: build_video.py [--limit N] [--seconds S] [--noaudio]
"""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FFMPEG = "ffmpeg"
SW = 2112; SH = 1188; FPS = 30            # pan canvas = 1.1x of 1920x1080
GEN = os.path.join(ROOT, "gp", "gen")
OUT = os.path.join(ROOT, "gp", "out")
XFADE = 0.45                               # cross-dissolve length (s)

def sh(cmd, soft=False):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("CMD FAILED:", " ".join(cmd)[:400]); print(r.stderr[-1000:])
        if soft: return False
        sys.exit(1)
    return True

def motion(mv, kind, n, dur):
    """(x_expr, y_expr) for the 1920x1080 crop window over the 2112x1188 canvas."""
    cx, cy = "(in_w-1920)/2", "(in_h-1080)/2"
    if kind in ("card","diagram","map"):
        return cx, cy                              # text plates hold still
    t = f"min(t/{dur:.3f}\\,1)"
    if mv == "panL": return f"(in_w-1920)*(1-{t})", cy
    if mv == "panR": return f"(in_w-1920)*{t}", cy
    if mv == "tilt": return cx, f"(in_h-1080)*{t}"
    m = n % 3                                       # push/pull/drift -> rotate direction
    if m == 0: return f"(in_w-1920)*(1-{t})", cy
    if m == 1: return f"(in_w-1920)*{t}", cy
    return cx, f"(in_h-1080)*{t}"

def main():
    a = sys.argv[1:]
    limit   = int(a[a.index("--limit")+1])     if "--limit"   in a else 0
    secs    = float(a[a.index("--seconds")+1]) if "--seconds" in a else 0
    noaudio = "--noaudio" in a
    shots = json.load(open(os.path.join(ROOT,"gp","shots.json")))
    man   = json.load(open(os.path.join(ROOT,"gp","img-manifest.json")))
    arch  = {m["n"]: m["file"] for m in man["archival"]}
    shots.sort(key=lambda s: s["n"])
    if secs:  shots = [s for s in shots if s["t0"] < secs]
    if limit: shots = shots[:limit]
    total_end = shots[-1]["t1"]
    os.makedirs(OUT, exist_ok=True)

    # 1. per-beat segments (uniform encode so xfade is clean)
    segs, durs = [], []
    for i, s in enumerate(shots):
        n = s["n"]
        src = os.path.join(GEN, f"{n:03d}.png") if s["kind"] in ("card","diagram","map") else os.path.join(ROOT, arch.get(n,""))
        if not os.path.exists(src): print(f"skip #{n}: missing"); continue
        nxt = shots[i+1]["t0"] if i+1 < len(shots) else total_end
        dur = max(1.8, nxt - s["t0"])
        x, y = motion(s["mv"], s["kind"], n, dur)
        seg = os.path.join(OUT, f"seg_{n:03d}.mp4")
        vf = (f"scale={SW}:{SH}:force_original_aspect_ratio=increase,crop={SW}:{SH},"
              f"crop=1920:1080:x='{x}':y='{y}',setsar=1,fps={FPS},format=yuv420p")
        if sh([FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y","-loop","1","-t",f"{dur:.3f}",
               "-i",src,"-vf",vf,"-frames:v",str(int(round(dur*FPS))),
               "-c:v","libx264","-preset","veryfast","-crf","18","-an",seg], soft=True):
            segs.append(seg); durs.append(dur)
        else:
            print(f"skip seg #{n}")
        if i % 25 == 0: print(f"  seg {i+1}/{len(shots)} #{n} {dur:.1f}s")

    # 2. captions on the FINAL (xfaded) timeline: start_i = sum(durs[:i]) - i*XFADE
    starts = []; acc = 0.0
    for i,d in enumerate(durs):
        starts.append(acc); acc += d - (XFADE if i < len(durs)-1 else 0.0)
    def tc(t):
        h=int(t//3600); m=int(t%3600//60); sec=t%60
        return f"{h}:{m:02d}:{sec:05.2f}"
    ass = ["[Script Info]","ScriptType: v4.00+","PlayResX: 1920","PlayResY: 1080","WrapStyle: 2","",
      "[V4+ Styles]",
      "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
      "Style: cap,Barlow SemiBold,44,&H00F4EFE4,&H00F4EFE4,&H00000000,&H78000000,-1,0,0,0,100,100,6,0,1,3,2,2,80,80,74,1","",
      "[Events]","Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for i,s in enumerate(shots):
        if i >= len(starts): break
        if s["kind"] in ("card","diagram","map"): continue
        st = starts[i]; en = st + durs[i] - XFADE   # clear before the dissolve
        if en <= st + 0.3: en = st + 0.3
        txt = s["cap"].replace("\n"," ")
        ass.append(f"Dialogue: 0,{tc(st)},{tc(en)},cap,,0,0,0,,{{\\fad(200,180)\\t(0,260,\\fscx100\\fscy100)\\fscx97\\fscy97}}{txt}")
    assf = os.path.join(OUT,"caps.ass"); open(assf,"w").write("\n".join(ass))

    # 3. bottom scrim
    from PIL import Image, ImageDraw
    scrim = os.path.join(OUT,"scrim.png")
    sc = Image.new("RGBA",(1920,1080),(0,0,0,0)); dd = ImageDraw.Draw(sc)
    for y in range(680,1080):
        al=int(150*((y-680)/400.0)**1.3); dd.line([(0,y),(1920,y)],fill=(0,0,0,al))
    sc.save(scrim)

    # 4. assemble: xfade chain over all segments -> scrim -> captions
    inputs = []
    for s in segs: inputs += ["-i", s]
    inputs += ["-i", scrim]
    sc_idx = len(segs)
    fc = []
    if len(segs) == 1:
        last = "[0:v]"
    else:
        prev = "[0:v]"; cum = durs[0]
        for i in range(1, len(segs)):
            off = cum - XFADE
            outl = f"[x{i}]"
            fc.append(f"{prev}[{i}:v]xfade=transition=fade:duration={XFADE}:offset={off:.3f}{outl}")
            cum = cum + durs[i] - XFADE
            prev = outl
        last = prev
    fc.append(f"{last}[{sc_idx}:v]overlay=0:0:format=auto[v0]")
    fc.append(f"[v0]ass={assf}[v]")
    fcs = os.path.join(OUT,"filter.txt"); open(fcs,"w").write(";\n".join(fc))

    audio = os.path.join(ROOT,"gp","vo.mp3")
    has_audio = (not noaudio) and os.path.exists(audio)
    master = os.path.join(OUT,"master.mp4")
    cmd = [FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y"] + inputs
    if has_audio: cmd += ["-i", audio]
    cmd += ["-filter_complex_script", fcs, "-map","[v]"]
    if has_audio: cmd += ["-map", f"{len(segs)+1}:a","-shortest","-c:a","aac","-b:a","192k"]
    else: cmd += ["-an"]
    cmd += ["-c:v","libx264","-preset","medium","-crf","18","-pix_fmt","yuv420p","-movflags","+faststart",master]
    sh(cmd)
    sh([FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y","-i",master,"-vf","scale=-2:1080",
        "-c:v","libx264","-crf","24","-preset","veryfast","-pix_fmt","yuv420p","-c:a","copy","-movflags","+faststart",
        os.path.join(OUT,"master-web.mp4")])
    sh([FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y","-i",master,"-vf","scale=-2:240",
        "-c:v","libx264","-crf","30","-preset","veryfast","-pix_fmt","yuv420p","-c:a","copy","-movflags","+faststart",
        os.path.join(OUT,"master-review.mp4")])
    print("segments:", len(segs), "audio:", has_audio)
    for f in ["master.mp4","master-web.mp4","master-review.mp4"]:
        p=os.path.join(OUT,f)
        if os.path.exists(p): print(f, os.path.getsize(p)//1024,"KB")

if __name__ == "__main__":
    main()