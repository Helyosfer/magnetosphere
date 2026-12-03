"""Chrome Web Store'a yüklenecek zip'i üretir: python tools/paketle.py

Mağaza manifest'teki `key` alanını kabul etmediği için pakette çıkarılır; elle yüklenen
(paketlenmemiş) extension'ın kimliğini sabitlemek için depoda kalır.

Mağaza paketi hiçbir siteye içerik betiği eklemez: manifest'teki `content_scripts` ve o betiklerin
dosyaları pakete girmez. Kick sohbetindeki rozet yalnızca paketlenmemiş (geliştirici) kurulumda çalışır.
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
target = ROOT / "dist" / f"magnetosphere-{manifest['version']}.zip"
target.parent.mkdir(exist_ok=True)

with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
    archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    for path in sorted(SRC.rglob("*")):
        if path.is_file() and path.name != "manifest.json" and path.relative_to(SRC).as_posix() not in SAYFA:
            archive.write(path, path.relative_to(SRC).as_posix())

print(f"{target.relative_to(ROOT)} ({target.stat().st_size / 1024:.0f} KiB)")
