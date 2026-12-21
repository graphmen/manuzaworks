"""Apply official Flotech brand palette (from flotech.co.zw CSS vars) to Manuza Works UI + icons."""

import re
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"

FOREST = "#14532D"
FOREST_DARK = "#0D381E"
EARTH = "#9A4A1E"
EARTH_DARK = "#7C3B18"
AMBER = "#EAB308"
INK = "#142219"
CREAM = "#FAF8F3"
BORDER = "#E2DDD1"
BORDER_STRONG = "#D3CCBC"
SURFACE_MUTED = "#F3F0E8"
CHIP = "#EFEBE1"

# ---------- 1. App.tsx class replacements (ordered: specific before generic) ----------
replacements = [
    # Primary navy -> Flotech forest
    ("bg-[#0F2942] hover:bg-[#193B5C]", f"bg-[{FOREST}] hover:bg-[{FOREST_DARK}]"),
    ("bg-[#0F2942] border-[#0F2942]", f"bg-[{FOREST}] border-[{FOREST}]"),
    ("focus:border-[#0F2942] focus:ring-1 focus:ring-[#0F2942]", f"focus:border-[{FOREST}] focus:ring-1 focus:ring-[{FOREST}]"),
    ("accent-[#0F2942]", f"accent-[{FOREST}]"),
    ("text-[#0F2942]", f"text-[{FOREST}]"),
    # Active nav / chips / saved state (was slate-900)
    ("bg-slate-900 text-white border-slate-900", f"bg-[{FOREST}] text-white border-[{FOREST}]"),
    ("bg-slate-900 border-slate-900 text-white", f"bg-[{FOREST}] border-[{FOREST}] text-white"),
    ("'bg-slate-900 text-white'", f"'bg-[{FOREST}] text-white'"),
    ("bg-white text-slate-900", f"bg-white text-[{FOREST}]"),
    ("bg-slate-900 text-white px-4", f"bg-[{INK}] text-white px-4"),  # toast
    ("bg-slate-900/40", f"bg-[{INK}]/40"),  # drawer overlay
    # Applied action -> Flotech earth
    ("bg-emerald-700 border-emerald-700 text-white", f"bg-[{EARTH}] border-[{EARTH}] text-white"),
    ("bg-emerald-700 hover:bg-emerald-800", f"bg-[{EARTH}] hover:bg-[{EARTH_DARK}]"),
    ("text-emerald-700", f"text-[{FOREST}]"),
    # Match badges
    ("bg-emerald-50 text-emerald-800 border-emerald-200", f"bg-[#ECF4EE] text-[{FOREST}] border-[#BFD9C6]"),
    ("bg-amber-50 text-amber-800 border-amber-200", "bg-[#FEF8E1] text-[#7A5A06] border-[#F1D77A]"),
    # Translated (RU->EN) badges & banner -> earth tones
    ("bg-blue-50 text-blue-800 border border-blue-200", f"bg-[#F7EDE6] text-[{EARTH}] border border-[#E6CBB8]"),
    ("bg-blue-50 border border-blue-200", f"bg-[#F7EDE6] border border-[#E6CBB8]"),
    ("text-blue-900", f"text-[{EARTH}]"),
    ("text-blue-700", f"text-[{EARTH}]"),
    ("border-blue-300", "border-[#E6CBB8]"),
    ("hover:bg-blue-100", "hover:bg-[#F1E2D7]"),
    # Neutral surfaces -> warm Flotech cream system
    ("bg-[#F8FAFC]", f"bg-[{CREAM}]"),
    ("border-slate-200", f"border-[{BORDER}]"),
    ("border-slate-300", f"border-[{BORDER_STRONG}]"),
    ("border-slate-100", f"border-[{SURFACE_MUTED}]"),
    ("hover:border-slate-400", f"hover:border-[{FOREST}]"),
    ("hover:bg-slate-100", f"hover:bg-[{SURFACE_MUTED}]"),
    ("hover:bg-slate-50", f"hover:bg-[{SURFACE_MUTED}]"),
    ("bg-slate-100", f"bg-[{CHIP}]"),
    ("bg-slate-50", f"bg-[{SURFACE_MUTED}]"),
    ("text-slate-900", f"text-[{INK}]"),
]

app_tsx = APP / "src" / "App.tsx"
src = app_tsx.read_text(encoding="utf-8")
for old, new in replacements:
    src = src.replace(old, new)
# Small amber brand accent bar under sidebar logo label
src = src.replace(
    '<p className="text-xs text-slate-500">Remote GIS & IT Jobs</p>',
    f'<p className="text-xs text-[{EARTH}] font-medium">Remote GIS & IT Jobs</p>',
)
app_tsx.write_text(src, encoding="utf-8")
leftover = sorted(set(re.findall(r"#0F2942|#193B5C|emerald-\d+|blue-\d+", src)))
print("App.tsx rebranded. Leftover old tokens:", leftover or "none")

# ---------- 2. index.css / index.html / manifest ----------
css = APP / "src" / "index.css"
css.write_text(
    css.read_text(encoding="utf-8").replace("#F8FAFC", CREAM).replace("#0F172A", INK),
    encoding="utf-8",
)
html = APP / "index.html"
html.write_text(
    html.read_text(encoding="utf-8")
    .replace('content="#FFFFFF"', f'content="{FOREST}"')
    .replace("bg-[#F8FAFC] text-slate-900", f"bg-[{CREAM}] text-[{INK}]"),
    encoding="utf-8",
)
manifest = APP / "public" / "manifest.webmanifest"
m = manifest.read_text(encoding="utf-8")
m = re.sub(r'"background_color":\s*"[^"]+"', f'"background_color": "{CREAM}"', m)
m = re.sub(r'"theme_color":\s*"[^"]+"', f'"theme_color": "{FOREST}"', m)
manifest.write_text(m, encoding="utf-8")

# ---------- 3. Flat Flotech icon (no gradients) ----------
def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))

S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((0, 0, S - 1, S - 1), radius=220, fill=hex2rgb(FOREST))
# Geometric "M" in white, thick even strokes
w = 92
pts = [(262, 742), (262, 318), (512, 560), (762, 318), (762, 742)]
d.line(pts, fill=(255, 255, 255), width=w, joint="curve")
for (x, y) in (pts[0], pts[-1]):
    d.ellipse((x - w // 2, y - w // 2, x + w // 2, y + w // 2), fill=(255, 255, 255))
for (x, y) in (pts[1], pts[3]):
    d.ellipse((x - w // 2, y - w // 2, x + w // 2, y + w // 2), fill=(255, 255, 255))
# Amber location beacon above the M apex
cx, cy, r = 512, 270, 58
d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=hex2rgb(AMBER))

public = APP / "public"
img.resize((512, 512), Image.LANCZOS).save(public / "icon-512.png")
img.resize((192, 192), Image.LANCZOS).save(public / "icon-192.png")

(public / "icon.svg").write_text(
    f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
  <rect width="1024" height="1024" rx="220" fill="{FOREST}"/>
  <polyline points="262,742 262,318 512,560 762,318 762,742" fill="none" stroke="#FFFFFF"
            stroke-width="92" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="512" cy="270" r="58" fill="{AMBER}"/>
</svg>
''',
    encoding="utf-8",
)

# Android launcher icons
res = APP / "android" / "app" / "src" / "main" / "res"
square = Image.new("RGBA", (S, S), hex2rgb(FOREST) + (255,))
square.alpha_composite(img)
densities = {
    "mipmap-mdpi": (48, 108),
    "mipmap-hdpi": (72, 162),
    "mipmap-xhdpi": (96, 216),
    "mipmap-xxhdpi": (144, 324),
    "mipmap-xxxhdpi": (192, 432),
}
for folder, (ic, fg) in densities.items():
    out = res / folder
    if out.exists():
        img.resize((ic, ic), Image.LANCZOS).save(out / "ic_launcher.png")
        img.resize((ic, ic), Image.LANCZOS).save(out / "ic_launcher_round.png")
        # Adaptive foreground: mark centered in safe zone on transparent canvas
        fg_canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        mark = img.resize((int(S * 0.62), int(S * 0.62)), Image.LANCZOS)
        fg_canvas.alpha_composite(mark, ((S - mark.width) // 2, (S - mark.height) // 2))
        fg_canvas.resize((fg, fg), Image.LANCZOS).save(out / "ic_launcher_foreground.png")

(res / "values" / "ic_launcher_background.xml").write_text(
    '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
    f'    <color name="ic_launcher_background">{FOREST}</color>\n</resources>\n',
    encoding="utf-8",
)
print("Flotech icons generated (web + Android).")
