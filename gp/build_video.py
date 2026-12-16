#!/usr/bin/env python3
"""Assemble the Great Pyramid film on CI with ffmpeg (NEVER on the potato).

Per beat: a still (archival jpg or engineered plate png) gets a smooth camera move
(pan, per the shot's `mv`) sized to fill until the next beat, so the picture timeline
is continuous and never frozen. Segments are hard-cut concat'd, a bottom scrim is laid
for legibility, the beat captions are burned (Barlow, cream), and the VO is muxed.

Outputs: gp/out/master.mp4 (1920x1080 crf18), -web (1080p crf24), -review (240p crf30).

Usage: build_video.py [--limit N] [--seconds S] [--noaudio]
"""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FFMPEG = "ffmpeg"
SI = 1920; SO = 1080                 # target
SW = 2112; SH = 1188                 # pan canvas (1.1x)
GEN = os.path.join(ROOT, "gp", "gen")
IMG = os.path.join(ROOT, "gp", "img")
OUT = os.path.join(ROOT, "gp", "out")
FPS = 30

def sh(cmd, soft=False):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("CMD FAILED:", " ".join(cmd)[:300]); print(r.stderr[-800:])
        if soft: return False
        sys.exit(1)
    return True

def pan_expr(mv, dur):
    t = f"min(t/{dur:.3f}\\,1)"
    if mv == "panL": return f"(in_w-1920)*(1-{t})", "(in_h-1080)/2"
    if mv == "tilt": return "(in_w-1920)/2", f"(in_h-1080)*{t}"
    if mv == "panR": return f"(in_w-1920)*{t}", "(in_h-1080)/2"
    # push / pull / drift -> gentle lateral drift
    if mv == "panL": return f"(in_w-1920)*(1-{t})", "(in_h-1080)/2"
    return f"(in_w-1920)*{t}", "(in_h-1080)/2"

def main():
    a = sys.argv[1:]
    limit  = int(a[a.index("--limit")+1])   if "--limit"   in a else 0
    secs   = float(a[a.index("--seconds")+1]) if "--seconds" in a else 0
    noaudio= "--noaudio" in a
    shots = json.load(open(os.path.join(ROOT, "gp", "shots.json")))
    man   = json.load(open(os.path.join(ROOT, "gp", "img-manifest.json")))
    arch  = {m["n"]: m["file"] for m in man["archival"]}
    shots.sort(key=lambda s: s["n"])
    if secs: shots = [s for s in shots if s["t0"] < secs]
    if limit: shots = shots[:limit]
    total_end = shots[-1]["t1"]
    os.makedirs(OUT, exist_ok=True)

    segs = []
    for i, s in enumerate(shots):
        n = s["n"]
        src = os.path.join(GEN, f"{n:03d}.png") if s["kind"] in ("card","diagram","map") else os.path.join(ROOT, arch.get(n, ""))
        if not os.path.exists(src):
            print(f"skip #{n}: missing {src}"); continue
        nxt = shots[i+1]["t0"] if i+1 < len(shots) else total_end
        dur = max(1.6, nxt - s["t0"])
        x, y = pan_expr(s["mv"], dur)
        seg = os.path.join(OUT, f"seg_{n:03d}.mp4")
        vf = (f"scale={SW}:{SH}:force_original_aspect_ratio=increase,crop={SW}:{SH},"
              f"crop=1920:1080:x='{x}':y='{y}',setsar=1,fps={FPS},format=yuv420p")
        ok = sh([FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y","-loop","1","-t",f"{dur:.3f}",
            "-i", src, "-vf", vf, "-frames:v", str(int(round(dur*FPS))),
            "-c:v","libx264","-preset","veryfast","-crf","18","-an", seg], soft=True)
        if not ok:
            print(f"skip seg #{n} (unreadable {src})"); continue
        segs.append(seg)
        if i % 25 == 0: print(f"  seg {i+1}/{len(shots)} #{n} dur={dur:.1f} mv={s['mv']}")

    listf = os.path.join(OUT, "list.txt")
    with open(listf, "w") as fh:
        for s in segs: fh.write(f"file '{s}'\n")
    cat = os.path.join(OUT, "concat.mp4")
    sh([FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0",
        "-i", listf, "-c","copy", cat])

    # captions
    def tc(t):
        h=int(t//3600); m=int(t%3600//60); sec=t%60
        return f"{h}:{m:02d}:{sec:05.2f}"
    ass = ["[Script Info]","ScriptType: v4.00+","PlayResX: 1920","PlayResY: 1080","WrapStyle: 2","",
           "[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
           "Style: cap,Barlow SemiBold,44,&H00F4EFE4,&H00F4EFE4,&H00000000,&H78000000,-1,0,0,0,100,100,6,0,1,3,2,2,80,80,74,1","",
           "[Events]","Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for s in shots:
        if s["kind"] in ("card","diagram","map"):   # the plate already carries this text
            continue
        txt = s["cap"].replace("\n"," ")
        ass.append(f"Dialogue: 0,{tc(s['t0'])},{tc(s['t1'])},cap,,0,0,0,,{txt}")
    assf = os.path.join(OUT, "caps.ass"); open(assf,"w").write("\n".join(ass))

    # scrim (bottom gradient, alpha)
    scrim = os.path.join(OUT, "scrim.png")
    from PIL import Image, ImageDraw
    sc = Image.new("RGBA", (1920,1080), (0,0,0,0)); dd = ImageDraw.Draw(sc)
    for y in range(680, 1080):
        al = int(150 * ((y-680)/400.0)**1.3); dd.line([(0,y),(1920,y)], fill=(0,0,0,al))
    sc.save(scrim)

    audio = os.path.join(ROOT,"gp","vo.mp3")
    has_audio = (not noaudio) and os.path.exists(audio)
    master = os.path.join(OUT,"master.mp4")
    fc = "[0:v][1:v]overlay=0:0:format=auto[v0];[v0]ass=%s[v]" % assf
    cmd = [FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y","-i",cat,"-i",scrim]
    if has_audio:
        cmd += ["-i", audio, "-filter_complex", fc, "-map","[v]","-map","2:a","-shortest",
                "-c:a","aac","-b:a","192k"]
    else:
        cmd += ["-filter_complex", fc, "-map","[v]","-an"]
    cmd += ["-c:v","libx264","-preset","medium","-crf","18","-pix_fmt","yuv420p","-movflags","+faststart", master]
    sh(cmd)
    sh([FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y","-i",master,"-vf","scale=-2:1080",
        "-c:v","libx264","-crf","24","-preset","veryfast","-pix_fmt","yuv420p","-c:a","copy","-movflags","+faststart",
        os.path.join(OUT,"master-web.mp4")])
    sh([FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y","-i",master,"-vf","scale=-2:240",
        "-c:v","libx264","-crf","30","-preset","veryfast","-pix_fmt","yuv420p","-c:a","copy","-movflags","+faststart",
        os.path.join(OUT,"master-review.mp4")])
    print("shots:", len(segs), "audio:", has_audio)
    for f in ["master.mp4","master-web.mp4","master-review.mp4"]:
        p=os.path.join(OUT,f); 
        if os.path.exists(p): print(f, os.path.getsize(p)//1024, "KB")

if __name__ == "__main__":
    main()