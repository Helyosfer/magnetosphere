"""Canlı sunucuda Kick tokenlarının ve ekip davet kodlarının şifreli saklandığını, hiçbir gizli değeri göstermeden doğrular.

Sunucuda, veritabanını ve .env dosyasını okuyabilen bir kullanıcıyla çalıştırılır:

    python sifreleme_dogrula.py --sunucu /opt/magnetosphere/app/server --yedek /opt/backups

Rapor yalnızca sayılardan ve evet/hayır sonuçlarından oluşur; anahtar, token, kullanıcı adı ya da
kimlik numarası yazmaz. Bu yüzden çıktısı olduğu gibi paylaşılabilir. Düz metin token ya da davet kodu bulunursa,
anahtar geçersizse ya da denetimlerden biri yapılamadıysa çıkış kodu 1 olur.

Neyin ölçüldüğünü herkes bu dosyayı okuyarak görebilir. Çıktının bu dosyadan üretildiğini göstermek için
raporun başında dosyanın SHA-256 özeti yazar; depodaki sürümle karşılaştırılabilir.
Yalnızca standart kütüphane ve sunucunun zaten kullandığı `cryptography` paketi gerekir.
"""
import argparse
import base64
import binascii
import gzip
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time

SEALED = "enc:"   # server/app.py'deki önek: şifreli değerler bununla başlar
UYARI = "TOKEN_ENCRYPTION_KEY tanımlı değil"
# Bir yedeğin (sıkıştırılmışsa açılmış hâlinin) okunacak en büyük boyutu. Küçük bir .gz diski dolduracak kadar
# büyük açılabilir; sınır aşılırsa dosya "taranamadı" sayılır.
EN_BUYUK_TARAMA = 4 * 1024 ** 3
PARCA = 1 << 20


class CokBuyuk(Exception):
    """Yedeğin açılmış hâli EN_BUYUK_TARAMA sınırını aşıyor."""


def salt_okunur(path):
    """Dosyayı salt okunur açar. Addaki ?, # ve % SQLite adresinde ayraç sayılmasın diye kaçırılır."""
    for char in "%?#":
        path = path.replace(char, f"%{ord(char):02x}")
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def metin(value):
    """Sütunda metin yerine başka türden bir değer (BLOB, sayı) varsa sayım yarıda kesilmesin diye metne çevirir."""
    if value is None or isinstance(value, str):
        return value
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)


def env_degerleri(path):
    """server/app.py'deki load_dotenv ile aynı kural: KEY=değer, # ile başlayan satırlar yorum."""
    values = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    values.setdefault(key.strip(), value.strip())
    return values


def anahtar_gecerli(key):
    """Fernet anahtarı: URL-güvenli base64 ile yazılmış 32 bayt."""
    try:
        return len(base64.urlsafe_b64decode(key.encode())) == 32
    except (binascii.Error, ValueError):
        return False


COLUMNS = ("access_token", "refresh_token")


def cozulur(cipher, value):
    try:
        cipher.decrypt(value[len(SEALED):].encode())
        return True
    except Exception:
        return False


def token_sayilari(db, cipher=None):
    """users tablosundaki tokenları sayar; değerleri döndürmez.

    Kullanıcı başına: iki sütundan biri bile düz metinse kullanıcı "düz metin" sayılır, şifreli sayılması için
    dolu olan her sütun şifreli olmalı. Ayrıca access_token ve refresh_token sütunları ayrı ayrı sayılır.
    """
    counts = {"kullanici": 0, "sifreli": 0, "duz_metin": 0, "bos": 0}
    columns = {c: {"sifreli": 0, "duz_metin": 0, "bos": 0} for c in COLUMNS}
    if cipher:
        counts["cozulebilen"] = 0
        for c in COLUMNS:
            columns[c]["cozulebilen"] = 0
    for row in db.execute(f"SELECT {', '.join(COLUMNS)} FROM users"):
        row = [metin(value) for value in row]
        counts["kullanici"] += 1
        for column, value in zip(COLUMNS, row):
            kind = "bos" if not value else "sifreli" if value.startswith(SEALED) else "duz_metin"
            columns[column][kind] += 1
            if cipher and kind == "sifreli" and cozulur(cipher, value):
                columns[column]["cozulebilen"] += 1
        if not any(row):
            counts["bos"] += 1   # hesabını silmiş, kaydı başka ekiplerin listesinde kalan kullanıcı
        elif any(value and not value.startswith(SEALED) for value in row):
            counts["duz_metin"] += 1
        else:
            counts["sifreli"] += 1
            if cipher and all(cozulur(cipher, value) for value in row if value):
                counts["cozulebilen"] += 1
    counts["sutunlar"] = columns
    return counts


def davet_sayilari(db, cipher=None):
    """teams.invite_code değerlerini sayar; değerleri döndürmez. Tablo ya da sütun yoksa (çok eski yedek) None."""
    if "invite_code" not in [c[1] for c in db.execute("PRAGMA table_info(teams)")]:
        return None
    counts = {"ekip": 0, "sifreli": 0, "duz_metin": 0}
    if cipher:
        counts["cozulebilen"] = 0
    for (value,) in db.execute("SELECT invite_code FROM teams"):
        value = metin(value)
        counts["ekip"] += 1
        if value and value.startswith(SEALED):
            counts["sifreli"] += 1
            if cipher and cozulur(cipher, value):
                counts["cozulebilen"] += 1
        else:
            counts["duz_metin"] += 1   # boş kod olmaz (sütun NOT NULL); boşsa da şifreli sayılmaz
    return counts


def yedegi_ac(path):
    """.db ya da .db.gz yedeğini salt okunur açar. Sıkıştırılmış yedek geçici bir dosyaya açılır; çağıran siler.

    Açma yarıda kalırsa (bozuk ya da sınırı aşan dosya, dolu disk) geçici dosya burada silinir: içinde
    veritabanının bir kopyası durur."""
    if not path.endswith(".gz"):
        return salt_okunur(path), None
    handle, temp = tempfile.mkstemp(suffix=".db")
    try:
        with os.fdopen(handle, "wb") as out, gzip.open(path, "rb") as src:
            size = 0
            while chunk := src.read(PARCA):
                size += len(chunk)
                if size > EN_BUYUK_TARAMA:
                    raise CokBuyuk
                out.write(chunk)
        return salt_okunur(temp), temp
    except BaseException:
        os.remove(temp)
        raise


def anahtar_kopyasi_var(path, key):
    """Dosyanın (sıkıştırılmışsa açılmış hâlinin) içinde anahtarın kendisi geçiyor mu?

    Dosya parça parça okunur. Sınıra kadar bulunamadıysa ve dosya bitmediyse "yok" denmez: None (tamamı taranamadı)."""
    needle = key.encode()
    try:
        opener = gzip.open if path.endswith(".gz") else open
        with opener(path, "rb") as f:
            size, tail = 0, b""
            while chunk := f.read(PARCA):
                if needle in tail + chunk:
                    return True
                size += len(chunk)
                if size > EN_BUYUK_TARAMA:
                    return None
                tail = chunk[-(len(needle) - 1):] if len(needle) > 1 else b""   # anahtar iki parçaya bölünmüş olabilir
        return False
    except (OSError, EOFError, gzip.BadGzipFile):
        return None


def yedekleri_tara(dirs, key):
    yedekler, kopyalar, taranamayan = [], 0, 0
    for root in dirs:
        for folder, _, files in os.walk(root):
            for name in sorted(files):
                path = os.path.join(folder, name)
                if key:
                    found = anahtar_kopyasi_var(path, key)
                    kopyalar += found is True
                    taranamayan += found is None
                if not re.search(r"\.db(\.gz)?$", name):
                    continue
                db = temp = None
                try:
                    db, temp = yedegi_ac(path)
                    counts = {**token_sayilari(db), "davet_kodlari": davet_sayilari(db)}
                except (sqlite3.DatabaseError, OSError, EOFError, gzip.BadGzipFile, CokBuyuk) as e:
                    counts = {"hata": type(e).__name__}
                finally:
                    if db:
                        db.close()   # açık kalırsa geçici dosya (Windows'ta) silinemez
                    if temp:
                        os.remove(temp)
                yedekler.append({"dosya": os.path.relpath(path, root), "tarih": time.strftime(
                    "%Y-%m-%d", time.gmtime(os.path.getmtime(path))), **counts})
    return yedekler, kopyalar, taranamayan


def sunucu_uyarisi(service):
    """Servisin son açılışından beri 'anahtar tanımlı değil' uyarısı basıldı mı?

    Günlüğe bakılamadıysa (journalctl yok, yetki yok, servis adı yanlış ya da servis çalışmıyor) bu açıkça
    bildirilir; denetim sessizce atlanıp geçmiş sayılmaz."""
    try:
        since = subprocess.run(["systemctl", "show", "-p", "ActiveEnterTimestamp", "--value", service],
                               capture_output=True, text=True, timeout=10, check=True).stdout.strip()
        if not since:   # bilinmeyen ya da hiç başlamamış servis: systemctl hata vermez, boş döner
            return {"bakilamadi": True}
        log = subprocess.run(["journalctl", "-u", service, "--since", since, "--no-pager", "-o", "cat"],
                             capture_output=True, text=True, timeout=30, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return {"bakilamadi": True}
    return {"son_acilis": since, "uyari_sayisi": log.count(UYARI)}


def surum(server_dir):
    try:
        with open(os.path.join(server_dir, "app.py"), encoding="utf-8") as f:
            match = re.search(r'^VERSION = "([^"]+)"', f.read(), re.M)
        return match.group(1) if match else None
    except OSError:
        return None


def commit(server_dir):
    try:
        return subprocess.run(["git", "-c", "safe.directory=*", "-C", server_dir, "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=10, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def rapor(args):
    env = env_degerleri(os.path.join(args.sunucu, ".env"))
    # server/app.py ile aynı öncelik: ortam değişkeni .env'deki değerden önce gelir.
    key = os.environ.get("TOKEN_ENCRYPTION_KEY") or env.get("TOKEN_ENCRYPTION_KEY", "")
    db_path = os.environ.get("DB_PATH") or env.get("DB_PATH") or os.path.join(args.sunucu, "crossban.db")
    cipher = None
    if key and anahtar_gecerli(key):
        from cryptography.fernet import Fernet
        cipher = Fernet(key.encode())

    db = salt_okunur(db_path)
    canli = token_sayilari(db, cipher)
    davet = davet_sayilari(db, cipher)
    db.close()
    yedekler, kopyalar, taranamayan = yedekleri_tara(args.yedek, key)

    with open(os.path.abspath(__file__), "rb") as f:
        own_hash = hashlib.sha256(f.read()).hexdigest()
    return {
        "rapor_zamani": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "betik_sha256": own_hash,
        "sunucu_surumu": surum(args.sunucu),
        "sunucu_commit": commit(args.sunucu),
        "anahtar": {"tanimli": bool(key), "gecerli_fernet_anahtari": bool(cipher)},
        "sunucu_acilisi": sunucu_uyarisi(args.servis) if args.servis else None,
        "canli_veritabani": canli,
        "davet_kodlari": davet,
        "yedekler": yedekler,
        "yedeklerde_anahtar_kopyasi": kopyalar if key else None,
        "taranamayan_yedek_dosyasi": taranamayan if key else None,
    }


def basarili(r):
    canli = r["canli_veritabani"]
    davet = r["davet_kodlari"]
    acilis = r["sunucu_acilisi"] or {}   # None: --servis boş verildi, günlüğe bilerek bakılmadı
    return (r["anahtar"]["gecerli_fernet_anahtari"] and canli["duz_metin"] == 0
            and canli.get("cozulebilen") == canli["sifreli"]
            and all(c["duz_metin"] == 0 and c.get("cozulebilen") == c["sifreli"]
                    for c in canli["sutunlar"].values())
            and (davet is None or (davet["duz_metin"] == 0 and davet.get("cozulebilen") == davet["sifreli"]))
            and all(y.get("duz_metin", 0) == 0 and "hata" not in y
                    and not (y.get("davet_kodlari") or {}).get("duz_metin") for y in r["yedekler"])
            and not r["yedeklerde_anahtar_kopyasi"]
            and not acilis.get("bakilamadi") and not acilis.get("uyari_sayisi"))


def yazdir(r):
    evet = lambda b: "evet" if b else "HAYIR"
    canli = r["canli_veritabani"]
    print(f"Magnetosphere şifreleme doğrulaması · {r['rapor_zamani']}")
    print(f"Betik SHA-256: {r['betik_sha256']}")
    print(f"Sunucu sürümü: {r['sunucu_surumu'] or '?'} · commit {r['sunucu_commit'] or '?'}")
    print()
    print(f"Anahtar tanımlı:                 {evet(r['anahtar']['tanimli'])}")
    print(f"Geçerli Fernet anahtarı:         {evet(r['anahtar']['gecerli_fernet_anahtari'])}")
    if r["sunucu_acilisi"] is None:
        print("Son açılıştan beri uyarı:        bakılmadı (--servis boş verildi)")
    elif r["sunucu_acilisi"].get("bakilamadi"):
        print("Son açılıştan beri uyarı:        BAKILAMADI (systemctl/journalctl çalışmadı ya da servis bulunamadı; "
              "--servis adını ve yetkiyi kontrol edin)")
    else:
        print(f"Son açılıştan beri uyarı:        {r['sunucu_acilisi']['uyari_sayisi']}"
              f"  (açılış: {r['sunucu_acilisi']['son_acilis']})")
    print()
    print("Canlı veritabanı")
    print(f"  Kullanıcı:                     {canli['kullanici']}")
    print(f"  Şifreli token:                 {canli['sifreli']}")
    print(f"  Düz metin token:               {canli['duz_metin']}")
    print(f"  Boş (silinmiş hesap):          {canli['bos']}")
    if "cozulebilen" in canli:
        print(f"  Anahtarla çözülebilen:         {canli['cozulebilen']}/{canli['sifreli']}")
    print("  Sütun bazında (şifreli / düz metin / boş / çözülebilen):")
    for column, c in canli["sutunlar"].items():
        print(f"    {column + ':':<28} {c['sifreli']} / {c['duz_metin']} / {c['bos']} / {c.get('cozulebilen', '-')}")
    davet = r["davet_kodlari"]
    print("  Ekip davet kodları (teams.invite_code):")
    if davet is None:
        print("    teams tablosu ya da invite_code sütunu yok; bakılmadı")
    else:
        print(f"    Ekip:                        {davet['ekip']}")
        print(f"    Şifreli kod:                 {davet['sifreli']}")
        print(f"    Düz metin kod:               {davet['duz_metin']}")
        if "cozulebilen" in davet:
            print(f"    Anahtarla çözülebilen:       {davet['cozulebilen']}/{davet['sifreli']}")
    print()
    print(f"Yedekler ({len(r['yedekler'])} veritabanı yedeği; sütunlar: şifreli/düz metin)")
    for y in r["yedekler"]:
        if y.get("hata") == "CokBuyuk":
            print(f"  {y['tarih']}  {y['dosya']}: taranamadı (açılmış hâli {EN_BUYUK_TARAMA // 1024 ** 3} GiB sınırını aşıyor)")
        elif "hata" in y:
            print(f"  {y['tarih']}  {y['dosya']}: açılamadı ({y['hata']})")
        else:
            cols = " · ".join(f"{name.split('_')[0]} {c['sifreli']}/{c['duz_metin']}" for name, c in y["sutunlar"].items())
            d = y.get("davet_kodlari")
            cols += f" · davet {d['sifreli']}/{d['duz_metin']}" if d else " · davet kodu sütunu yok"
            print(f"  {y['tarih']}  {y['dosya']}: {y['sifreli']} şifreli, {y['duz_metin']} düz metin ({cols})")
    if r["yedeklerde_anahtar_kopyasi"] is not None:
        print(f"  Yedek klasörlerinde anahtarın kopyası: {r['yedeklerde_anahtar_kopyasi']} dosya"
              + (f" ({r['taranamayan_yedek_dosyasi']} dosya okunamadı ya da tamamı taranamadı)"
                 if r["taranamayan_yedek_dosyasi"] else ""))
    print()
    print("SONUÇ: " + ("düz metin token ya da davet kodu yok, şifreleme çalışıyor" if basarili(r)
                       else "SORUN VAR, yukarıdaki HAYIR, BAKILAMADI ve sıfır olmayan değerlere bak"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--sunucu", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"),
                        help="app.py ve .env'nin bulunduğu klasör")
    parser.add_argument("--yedek", action="append", default=[], help="taranacak yedek klasörü (birden çok verilebilir)")
    parser.add_argument("--servis", default="magnetosphere", help="systemd servisinin adı; boş verilirse günlüğe bakılmaz")
    parser.add_argument("--json", action="store_true", help="raporu JSON olarak yaz")
    args = parser.parse_args(argv)
    r = rapor(args)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        yazdir(r)
    return 0 if basarili(r) else 1


if __name__ == "__main__":
    sys.exit(main())
