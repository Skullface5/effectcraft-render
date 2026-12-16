#!/usr/bin/env python3
"""Render the engineered shots (cards / diagrams / maps) to themed 1920x1080 PNGs.
Runs on CI (needs Pillow + the project fonts). Reads gp/shots.json, writes gp/gen/NNN.png.
ch2 look: dark graded plate, small gold kicker, Anton headline (cream), thin red rule.
"""
import json, os, re
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(ROOT, "project", "fonts")
ANTON = os.path.join(FONTS, "Anton-Regular.ttf")
BARLOW = os.path.join(FONTS, "Barlow-SemiBold.ttf")
OUT = os.path.join(ROOT, "gp", "gen")
W, H = 1920, 1080
CREAM = (244, 239, 228); GOLD = (206, 168, 92); RED = (176, 42, 34); INK = (10, 10, 10)

def f(path, sz): return ImageFont.truetype(path, sz)

def bg():
    im = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(im)
    for y in range(H):                      # vertical gradient
        t = y / H
        c = (int(26 - 18*t), int(22 - 15*t), int(16 - 11*t))
        d.line([(0, y), (W, y)], fill=c)
    # vignette
    v = Image.new("L", (W, H), 0); vd = ImageDraw.Draw(v)
    vd.ellipse([-W*0.35, -H*0.35, W*1.35, H*1.35], fill=255)
    v = v.filter(ImageFilter.GaussianBlur(180))
    dark = Image.new("RGB", (W, H), (0,0,0))
    im = Image.composite(im, dark, v)
    return im

def tw(d, s, font, track=0):
    return sum(d.textlength(c, font=font) for c in s) + track*max(len(s)-1, 0)

def tracked(d, cx, y, s, font, fill, track=0):
    x = cx - tw(d, s, font, track)/2.0
    for c in s:
        d.text((x, y), c, font=font, fill=fill)
        x += d.textlength(c, font=font) + track
    return x

def wrap(d, text, font, maxw):
    words = text.split(); lines = []; cur = ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= maxw or not cur: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def fit_headline(d, text, maxw, maxh, start=150, minsz=64):
    sz = start
    while sz > minsz:
        font = f(ANTON, sz); lines = wrap(d, text, font, maxw)
        lh = int(sz*1.02); total = lh*len(lines)
        if total <= maxh and all(d.textlength(l, font=font) <= maxw for l in lines):
            return font, lines, lh
        sz -= 6
    return f(ANTON, minsz), wrap(d, text, f(ANTON, minsz), maxw), int(minsz*1.02)

def schematic(d, vis):
    """A small on-brand line hint below the headline, keyed off the visual text."""
    v = vis.lower(); cx, cy = W//2, 760
    col = (120, 104, 70)
    def line(x1,y1,x2,y2,c=col,w=3): d.line([(x1,y1),(x2,y2)], fill=c, width=w)
    if any(k in v for k in ["timeline","date card","→"]):
        line(cx-420,cy,cx+420,cy); 
        for i in range(6):
            x=cx-420+i*168; line(x,cy-26,x,cy+26); 
    elif any(k in v for k in ["ramp","straight","spiral","internal","slope"]):
        line(cx-380,cy+60,cx+300,cy-120,c=(150,120,70),w=5)      # incline
        line(cx-380,cy+60,cx+380,cy+60)
    elif any(k in v for k in ["align","north","sky","star"]):
        line(cx,cy-90,cx,cy+90,c=(170,150,90),w=4); line(cx-90,cy,cx+90,cy,c=(170,150,90),w=4)
        d.text((cx-14,cy-150),"N",font=f(BARLOW,46),fill=(170,150,90))
    elif any(k in v for k in ["void","chamber","cutaway","relief","shaft","gallery","interior","core"]):
        base=[(cx-220,cy+120),(cx+220,cy+120),(cx,cy-140)]
        d.line(base+[base[0]], fill=(150,120,70), width=4)
        d.rectangle([cx-70,cy-10,cx+70,cy+90], outline=(190,160,95), width=3)
    elif any(k in v for k in ["map","route","supply","sinai","aswan","tura","harbour","waterfront","river"]):
        d.arc([cx-360,cy-160,cx+360,cy+160], start=200, end=340, fill=(150,120,70), width=4)
        d.ellipse([cx-372,cy+70,cx-344,cy+98], outline=(190,160,95), width=3)
        d.ellipse([cx+344,cy+70,cx+372,cy+98], outline=(190,160,95), width=3)
    elif any(k in v for k in ["flow","→","build"]):
        for i in range(4):
            x=cx-330+i*220; d.rectangle([x,cy-40,x+140,cy+40], outline=(150,120,70), width=3)
            if i<3: line(x+140,cy,x+220,cy)
    else:
        for i in range(3):
            x=cx-200+i*200; line(x,cy-40,x,cy+40)

def make_card(shot):
    im = bg(); d = ImageDraw.Draw(im)
    cap = shot["cap"]; vis = shot["vis"]; kind = shot["kind"]
    # gold kicker
    tracked(d, W//2, 92, "THE GREAT PYRAMID", f(BARLOW, 30), GOLD, track=10)
    # headline
    numeric = bool(re.search(r"\d", cap)) or any(w in cap.upper() for w in ["MILLION","TONNES","METRES","YEARS","ARCMIN","BLOCKS"])
    start = 210 if numeric else 150
    maxh = 420 if numeric else 360
    font, lines, lh = fit_headline(d, cap, 1560, maxh, start=start)
    total = lh*len(lines); y0 = 470 - total//2
    for i, ln in enumerate(lines):
        d.text((W//2, y0 + i*lh), ln, font=font, fill=CREAM, anchor="ma")
    # thin red rule under headline
    ry = y0 + total + 34
    d.line([(W//2-90, ry), (W//2+90, ry)], fill=RED, width=6)
    # diagram/map plate framing + schematic
    if kind in ("diagram","map"):
        d.rectangle([90, 60, W-90, H-60], outline=(70,58,36), width=2)
        schematic(d, vis)
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, f"{shot['n']:03d}.png")
    im.save(p, "PNG")

def main():
    shots = json.load(open(os.path.join(ROOT, "gp", "shots.json")))
    eng = [s for s in shots if s["kind"] in ("card","diagram","map")]
    for s in eng:
        try: make_card(s)
        except Exception as e:
            print("ERR", s["n"], e)
    print(f"generated {len(eng)} engineered plates -> gp/gen/")

if __name__ == "__main__":
    main()