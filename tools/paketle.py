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
import os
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

# Geliştirici betikleri: dışarıda kalacakları manifest'teki content_scripts'ten çıkarılır. Manifest değişir de bu
# dosyalar listeden düşerse paket sessizce onlarla birlikte üretilmesin diye adları burada ayrıca denetlenir.
GELISTIRICI = {"kick.js", "kick.css"}
kacan = sorted(name for name in GELISTIRICI - SAYFA if (SRC / name).exists())
if kacan:
    raise SystemExit(f"Mağaza paketine girmemesi gereken dosyalar dışarıda bırakılmıyor: {', '.join(kacan)} "
                     "(manifest.json içindeki content_scripts değişmiş olabilir)")

# Pakete yalnızca uzantının kullandığı türden dosyalar girer. extension/ klasöründe unutulmuş başka bir dosya
# (not, .env, arşiv) mağazaya gitmesin diye beklenmeyen tür hata sayılır; gizli dosyalar ve düzenleyici yedekleri atlanır.
UZANTILAR = {".js", ".css", ".html", ".json", ".png", ".woff2", ".txt"}
YEDEK = ("~", ".bak", ".orig", ".rej", ".swp", ".swo", ".tmp")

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
    # İki pakette de içerik betiği (kick.js) yoktur; işaretten sonrası her zaman çıkarılır, işaret yoksa paket üretilmez.
    if text.count(ISARET) != 1:
        raise SystemExit(f"background.js içinde {ISARET} işareti tam bir kez olmalı")
    text = text.split(ISARET)[0].rstrip() + "\n"
    if FIREFOX:
        first, _, rest = text.partition("\n")
        if first.rstrip("\r") != IMPORT.strip():
            raise SystemExit(f"background.js {IMPORT.strip()!r} satırıyla başlamalı")
        text = rest.lstrip("\r\n")
    return text.encode("utf-8")


def atlanir(path):
    """Gizli dosya ya da klasör (.DS_Store, .git) ve düzenleyici yedeği (panel.js~, panel.js.bak)."""
    return any(part.startswith(".") for part in path.relative_to(SRC).parts) or path.name.lower().endswith(YEDEK)


# Dosyalar önce toplanır ve denetlenir; hata varsa dist/ içine hiçbir şey yazılmaz.
dosyalar, beklenmeyen = [], []
for path in sorted(SRC.rglob("*")):
    name = path.relative_to(SRC).as_posix()
    if not path.is_file() or name == "manifest.json" or name in SAYFA or atlanir(path):
        continue
    if path.suffix.lower() not in UZANTILAR:
        beklenmeyen.append(name)
        continue
    dosyalar.append((name, icerik(path)))
if beklenmeyen:
    raise SystemExit("extension/ içinde pakete girmesi beklenmeyen dosyalar var; silin, taşıyın ya da türünü "
                     f"tools/paketle.py içindeki UZANTILAR'a ekleyin: {', '.join(beklenmeyen)}")
if "background.js" not in dict(dosyalar):
    raise SystemExit("extension/background.js bulunamadı")

target = ROOT / "dist" / f"magnetosphere-{manifest['version']}{'-firefox' if FIREFOX else ''}.zip"
target.parent.mkdir(exist_ok=True)
# Önce geçici dosyaya yazılır, bitince adı değiştirilir: yarıda kalan bir paket sürüm adını taşımaz ve
# aynı sürümün daha önce üretilmiş sağlam paketinin üzerine yazmaz.
temp = target.with_name(target.name + ".tmp")
try:
    with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        for name, data in dosyalar:
            archive.writestr(name, data)
    os.replace(temp, target)
finally:
    temp.unlink(missing_ok=True)

print(f"{target.relative_to(ROOT)} ({target.stat().st_size / 1024:.0f} KiB)")
