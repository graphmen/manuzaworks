"""Install Manuza Works custom icons into Android mipmap densities and enable cleartext LAN traffic."""

from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "app" / "public" / "icon-512.png"
RES = ROOT / "app" / "android" / "app" / "src" / "main" / "res"
MANIFEST = ROOT / "app" / "android" / "app" / "src" / "main" / "AndroidManifest.xml"

im = Image.open(SRC).convert("RGBA")

sizes = {
    "mipmap-mdpi": (48, 108),
    "mipmap-hdpi": (72, 162),
    "mipmap-xhdpi": (96, 216),
    "mipmap-xxhdpi": (144, 324),
    "mipmap-xxxhdpi": (192, 432),
}

for folder, (ic_size, fg_size) in sizes.items():
    out_dir = RES / folder
    if out_dir.exists():
        im.resize((ic_size, ic_size), Image.LANCZOS).save(out_dir / "ic_launcher.png")
        im.resize((ic_size, ic_size), Image.LANCZOS).save(out_dir / "ic_launcher_round.png")
        im.resize((fg_size, fg_size), Image.LANCZOS).save(out_dir / "ic_launcher_foreground.png")

bg_xml = RES / "values" / "ic_launcher_background.xml"
bg_xml.write_text(
    '<?xml version="1.0" encoding="utf-8"?>\n'
    "<resources>\n"
    '    <color name="ic_launcher_background">#091926</color>\n'
    "</resources>\n",
    encoding="utf-8",
)

mf = MANIFEST.read_text(encoding="utf-8")
if "usesCleartextTraffic" not in mf:
    mf = mf.replace("<application", '<application\n        android:usesCleartextTraffic="true"', 1)
    MANIFEST.write_text(mf, encoding="utf-8")

print("Android launcher icons & cleartext manifest configured successfully.")
