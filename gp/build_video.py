#!/usr/bin/env python3
"""Assemble the Great Pyramid film on CI with ffmpeg (NEVER on the potato).

Groups of <=GROUP beats are built STRAIGHT from the stills: each still gets its
motion (scale/crop pan, direction varies), then the beats cross-dissolve (xfade)
into one group clip. The group clips are cross-dissolved into the full picture,
then a scrim is laid, captions burned (fade+pop) and the VO muxed.

Chunking keeps every ffmpeg pass light (a single 283-input xfade graph gets killed).

Outputs: gp/out/master.mp4 (1920x1080 crf18), -web (1080 crf24), -review (240 crf30).
Usage: build_video.py [--limit N] [--seconds S] [--noaudio]
"""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FFMPEG = "ffmpeg"
SW = 2112; SH = 1188; FPS = 30
GEN = os.path.join(ROOT, "gp", "gen")
OUT = os.path.join(ROOT, "gp", "out")
XFADE = 0.45
GROUP = 24

def sh(cmd, soft=False):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("CMD FAILED:", " ".join(cmd)[:300]); print(r.stderr[-1200:])
        if soft: return False
        sys.exit(1)
    return True

def motion(mv, kind, n, dur):
    cx, cy = "(in_w-1920)/2", "(in_h-1080)/2"
    if kind in ("card","diagram","map"):
        return cx, cy
    t = f"min(t/{dur:.3f}\\,1)"
    if mv == "panL": return f"(in_w-1920)*(1-{t})", cy
    if mv == "panR": return f"(in_w-1920)*{t}", cy
    if mv == "tilt": return cx, f"(in_h-1080)*{t}"
    m = n % 3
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

    # resolve each beat -> src + duration (skip genuinely missing files)
    beats = []
    for i, s in enumerate(shots):
        n = s["n"]
        src = os.path.join(GEN, f"{n:03d}.png") if s["kind"] in ("card","diagram","map") else os.path.join(ROOT, arch.get(n, ""))
        if not os.path.exists(src): print(f"skip #{n}: missing"); continue
        nxt = shots[i+1]["t0"] if i+1 < len(shots) else total_end
        beats.append({"s": s, "src": src, "dur": max(1.8, nxt - s["t0"])})

    # --- captions: VERBATIM per-word karaoke from the real transcript ---
    def tc(t):
        h=int(t//3600); m=int(t%3600//60); sec=t%60
        return f"{h}:{m:02d}:{sec:05.2f}"
    ass = ["[Script Info]","ScriptType: v4.00+","PlayResX: 1920","PlayResY: 1080","WrapStyle: 2","",
      "[V4+ Styles]",
      "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
      "Style: cap,Barlow SemiBold,50,&H00E4EFF4,&H00807A70,&H00000000,&H78000000,-1,0,0,0,100,100,3,0,1,3,2,2,120,120,76,1","",
      "[Events]","Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    wf = os.path.join(ROOT,"gp","words.json")
    if os.path.exists(wf):
        words = json.load(open(wf))
        lines=[]; cur=[]
        for i,w in enumerate(words):
            cur.append(w)
            gap=(words[i+1]["start"]-w["end"]) if i+1<len(words) else 9.0
            tl=sum(len(x["word"])+1 for x in cur)
            if w["word"][-1:] in ".!?:" or gap>0.45 or len(cur)>=6 or tl>34:
                lines.append(cur); cur=[]
        if cur: lines.append(cur)
        for li,ln in enumerate(lines):
            st=ln[0]["start"]; last_end=ln[-1]["end"]
            nxt_start=lines[li+1][0]["start"] if li+1<len(lines) else last_end+0.6
            en=max(last_end+0.08, st+0.3)
            if nxt_start>st+0.3 and en>nxt_start: en=nxt_start
            parts=[]
            for k,w in enumerate(ln):
                nk = ln[k+1]["start"] if k+1<len(ln) else en
                kcs=max(1,int(round((nk-w["start"])*100)))
                sep=" " if k<len(ln)-1 else ""
                parts.append("{\\k%d}%s%s" % (kcs, w["word"], sep))
            txt="".join(parts)
            ass.append("Dialogue: 0,%s,%s,cap,,0,0,0,,{\\fad(120,120)}%s" % (tc(st), tc(en), txt))
    else:
        print("WARNING: gp/words.json missing -> no captions")
    assf=os.path.join(OUT,"caps.ass"); open(assf,"w").write("\n".join(ass))

    # scrim
    from PIL import Image, ImageDraw
    scrim=os.path.join(OUT,"scrim.png")
    sc=Image.new("RGBA",(1920,1080),(0,0,0,0)); dd=ImageDraw.Draw(sc)
    for y in range(680,1080):
        al=int(150*((y-680)/400.0)**1.3); dd.line([(0,y),(1920,y)],fill=(0,0,0,al))
    sc.save(scrim)

    # build groups straight from stills. Each beat's clip is XFADE LONGER than its
    # on-screen time (so the cross-dissolve is absorbed and the timeline stays true
    # to the VO); the very last beat gets no extra so the film ends exactly on time.
    groups=[]; gdurs=[]
    total_beats=len(beats)
    for gi in range(0,total_beats,GROUP):
        part=beats[gi:gi+GROUP]
        lens=[ (b["dur"] if (gi+k+1==total_beats) else b["dur"]+XFADE) for k,b in enumerate(part) ]
        cmd=[FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y"]
        for k,b in enumerate(part): cmd += ["-loop","1","-t",f"{lens[k]:.3f}","-i",b["src"]]
        fc=[]
        for k,b in enumerate(part):
            x,y=motion(b["s"]["mv"], b["s"]["kind"], b["s"]["n"], lens[k])
            fc.append(f"[{k}:v]scale={SW}:{SH}:force_original_aspect_ratio=increase,"
                      f"crop={SW}:{SH},crop=1920:1080:x='{x}':y='{y}',setsar=1,fps={FPS},format=yuv420p[v{k}]")
        cum=lens[0]; prev="[v0]"
        for k in range(1,len(lens)):
            off=cum-XFADE
            fc.append(f"{prev}[v{k}]xfade=transition=fade:duration={XFADE}:offset={off:.3f}[x{k}]")
            cum+=lens[k]-XFADE; prev=f"[x{k}]"
        gf=os.path.join(OUT,f"group_{gi//GROUP:02d}.mp4")
        cmd += ["-filter_complex",";\n".join(fc),"-map",prev,"-frames:v",str(int(round(cum*FPS))),
                "-c:v","libx264","-preset","veryfast","-crf","18","-pix_fmt","yuv420p","-an",gf]
        print(f"group {gi//GROUP:02d}: {len(part)} beats, {cum:.1f}s")
        if not sh(cmd, soft=True): print("GROUP FAILED", gi//GROUP); sys.exit(1)
        groups.append(gf); gdurs.append(cum)

    # join groups with cross-dissolves
    if len(groups)==1:
        picture=groups[0]
    else:
        cmd=[FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y"]
        for g in groups: cmd += ["-i", g]
        fc=[]; cum=gdurs[0]; prev="[0:v]"
        for i in range(1,len(groups)):
            off=cum-XFADE
            fc.append(f"{prev}[{i}:v]xfade=transition=fade:duration={XFADE}:offset={off:.3f}[x{i}]")
            cum+=gdurs[i]-XFADE; prev=f"[x{i}]"
        picture=os.path.join(OUT,"picture.mp4")
        cmd += ["-filter_complex",";\n".join(fc),"-map",prev,"-c:v","libx264","-preset","veryfast","-crf","18","-pix_fmt","yuv420p","-an",picture]
        sh(cmd)

    # scrim + captions + audio
    audio=os.path.join(ROOT,"gp","vo.mp3")
    has_audio=(not noaudio) and os.path.exists(audio)
    master=os.path.join(OUT,"master.mp4")
    fc=f"[0:v][1:v]overlay=0:0:format=auto[v0];[v0]ass={assf}[v]"
    cmd=[FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y","-i",picture,"-i",scrim]
    if has_audio: cmd += ["-i",audio]
    cmd += ["-filter_complex",fc,"-map","[v]"]
    if has_audio: cmd += ["-map","2:a","-shortest","-c:a","aac","-b:a","192k"]
    else: cmd += ["-an"]
    cmd += ["-c:v","libx264","-preset","faster","-crf","18","-pix_fmt","yuv420p","-movflags","+faststart",master]
    sh(cmd)
    sh([FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y","-i",master,"-vf","scale=-2:1080",
        "-c:v","libx264","-crf","24","-preset","veryfast","-pix_fmt","yuv420p","-c:a","copy","-movflags","+faststart",
        os.path.join(OUT,"master-web.mp4")])
    sh([FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-y","-i",master,"-vf","scale=-2:240",
        "-c:v","libx264","-crf","30","-preset","veryfast","-pix_fmt","yuv420p","-c:a","copy","-movflags","+faststart",
        os.path.join(OUT,"master-review.mp4")])
    print("groups:",len(groups),"beats:",len(beats),"audio:",has_audio)
    for f in ["master.mp4","master-web.mp4","master-review.mp4"]:
        p=os.path.join(OUT,f)
        if os.path.exists(p): print(f, os.path.getsize(p)//1024,"KB")

if __name__ == "__main__":
    main()