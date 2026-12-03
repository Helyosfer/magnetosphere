"""Chrome Web Store'a yüklenecek zip'i üretir: python tools/paketle.py

Mağaza manifest'teki `key` alanını kabul etmediği için pakette çıkarılır; elle yüklenen
(paketlenmemiş) extension'ın kimliğini sabitlemek için depoda kalır.

Mağaza paketi hiçbir siteye içerik betiği eklemez: manifest'teki `content_scripts` ve o betiklerin
dosyaları, background.js'in yalnızca o betiklere hizmet eden bölümü pakete girmez. Kick sohbetindeki rozet yalnızca paketlenmemiş (geliştirici) kurulumda çalışır.
"""
import json
import pathlib
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "extension"

manifest = json.loads((SRC / "manifest.json").read_text(encoding="utf-8"))
manifest.pop("key", None)
# İçerik betikleri ve stilleri: pakete girmeyecek dosyalar.
SAYFA = {name for script in manifest.pop("content_scripts", []) for name in script.get("css", []) + script.get("js", [])}
SAYFA -= {"i18n.js"}     # panel de kullanır
# background.js'te bu işaretten sonrası yalnızca içerik betiğine hizmet eder; betik pakette yoksa o da girmez.
ISARET = "// [sayfa-betigi]"


def icerik(path):
    data = path.read_bytes()
    if path.name != "background.js" or not SAYFA:
        return data
    text = data.decode("utf-8")
    if text.count(ISARET) != 1:
        raise SystemExit(f"background.js içinde {ISARET} işareti tam bir kez olmalı")
    return (text.split(ISARET)[0].rstrip() + "\n").encode("utf-8")


target = ROOT / "dist" / f"magnetosphere-{manifest['version']}.zip"
target.parent.mkdir(exist_ok=True)

with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
    archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    for path in sorted(SRC.rglob("*")):
        if path.is_file() and path.name != "manifest.json" and path.relative_to(SRC).as_posix() not in SAYFA:
            archive.writestr(path.relative_to(SRC).as_posix(), icerik(path))

print(f"{target.relative_to(ROOT)} ({target.stat().st_size / 1024:.0f} KiB)")
