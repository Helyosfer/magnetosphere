"""Chrome Web Store'a yüklenecek zip'i üretir: python tools/paketle.py
Firefox eklenti mağazasına (AMO) yüklenecek zip'i üretir: python tools/paketle.py --firefox

Mağaza manifest'teki `key` alanını kabul etmediği için pakette çıkarılır; elle yüklenen
(paketlenmemiş) extension'ın kimliğini sabitlemek için depoda kalır.

Mağaza paketi hiçbir siteye içerik betiği eklemez: manifest'teki `content_scripts` ve o betiklerin
dosyaları, background.js'in yalnızca o betiklere hizmet eden bölümü pakete girmez. Kick sohbetindeki rozet yalnızca paketlenmemiş (geliştirici) kurulumda çalışır.

Firefox service_worker'ı desteklemez: arka plan betikleri `background.scripts` listesinden sırayla yüklenir,
bu yüzden background.js'in importScripts satırı Firefox paketinde çıkarılır. Sayfaların uzantıya mesaj atması
(externally_connectable) Firefox'ta yoktur; yerine yalnızca davet sayfasında çalışan davet-koprusu.js eklenir. Firefox'ta uzantının adresi (moz-extension://) her kurulumda
değiştiği için sunucunun CORS izin listesi onu tanıyamaz; sunucu adresi host_permissions'a yazılır.
"""
import json
import pathlib
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "extension"
FIREFOX = "--firefox" in sys.argv[1:]

manifest = json.loads((SRC / "manifest.json").read_text(encoding="utf-8"))
manifest.pop("key", None)
# İçerik betikleri ve stilleri: pakete girmeyecek dosyalar.
SAYFA = {name for script in manifest.pop("content_scripts", []) for name in script.get("css", []) + script.get("js", [])}
SAYFA -= {"i18n.js"}     # panel de kullanır
# background.js'te bu işaretten sonrası yalnızca içerik betiğine hizmet eder; betik pakette yoksa o da girmez.
ISARET = "// [sayfa-betigi]"
# Firefox'ta bu dosyalar background.scripts listesinden yüklenir.
IMPORT = 'importScripts("i18n.js", "server-url.js");\n'

# Davet sayfası köprüsü yalnızca Firefox paketine girer; Chrome'da sayfa externally_connectable ile konuşur.
KOPRU = "davet-koprusu.js"
if not FIREFOX:
    SAYFA.add(KOPRU)

if FIREFOX:
    manifest["background"] = {"scripts": ["i18n.js", "server-url.js", "background.js"]}
    manifest.pop("externally_connectable", None)
    # Tek içerik betiği: yalnızca Magnetosphere'in davet sayfasında çalışır, Kick'e ya da başka siteye girmez.
    manifest["content_scripts"] = [{"matches": ["https://magnetosphere.helyosfer.me/join*"], "js": [KOPRU], "run_at": "document_start"}]
    manifest["host_permissions"] = ["https://magnetosphere.helyosfer.me/*"]
    manifest["browser_specific_settings"] = {"gecko": {
        "id": "magnetosphere@helyosfer.me",
        "strict_min_version": "140.0",
        # Uzantı sunucuya Kick oturumunu ve kullanıcı adını gönderir (bkz. gizlilik politikası).
        "data_collection_permissions": {"required": ["authenticationInfo", "personallyIdentifyingInfo"]},
    }}


def icerik(path):
    data = path.read_bytes()
    if path.name != "background.js":
        return data
    text = data.decode("utf-8")
    if SAYFA:
        if text.count(ISARET) != 1:
            raise SystemExit(f"background.js içinde {ISARET} işareti tam bir kez olmalı")
        text = text.split(ISARET)[0].rstrip() + "\n"
    if FIREFOX:
        first, _, rest = text.partition("\n")
        if first.rstrip("\r") != IMPORT.strip():
            raise SystemExit(f"background.js {IMPORT.strip()!r} satırıyla başlamalı")
        text = rest.lstrip("\r\n")
    return text.encode("utf-8")


target = ROOT / "dist" / f"magnetosphere-{manifest['version']}{'-firefox' if FIREFOX else ''}.zip"
target.parent.mkdir(exist_ok=True)

with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
    archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    for path in sorted(SRC.rglob("*")):
        if path.is_file() and path.name != "manifest.json" and path.relative_to(SRC).as_posix() not in SAYFA:
            archive.writestr(path.relative_to(SRC).as_posix(), icerik(path))

print(f"{target.relative_to(ROOT)} ({target.stat().st_size / 1024:.0f} KiB)")
