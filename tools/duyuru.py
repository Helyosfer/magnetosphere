"""Panelde görünen duyuruları yönetir (sunucuda, veritabanı sahibi kullanıcıyla).

    sudo -u magnetosphere python3 tools/duyuru.py /opt/magnetosphere/data/crossban.db ekle \\
        --tr "Kick API'sinde gecikme var; banlar birkaç dakika geç uygulanabilir." \\
        --en "Kick's API is slow; bans may be applied a few minutes late." --kritik --saat 6
    sudo -u magnetosphere python3 tools/duyuru.py /opt/magnetosphere/data/crossban.db liste
    sudo -u magnetosphere python3 tools/duyuru.py /opt/magnetosphere/data/crossban.db bitir 3

kritik: panelin üstünde şerit olarak da çıkar (kullanıcı kapatana kadar). Normal duyuru yalnızca zilin altındaki
Duyurular sekmesinde görünür. Süresi dolan duyuru kendiliğinden kaybolur. Panel kendi dilindeki metni, yoksa
İngilizceyi, yoksa Türkçeyi gösterir; en az --tr ya da --en verilmeli.
"""
import argparse
import json
import math
import os
import sqlite3
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from i18n import LANGS as CEVIRILER  # noqa: E402

LANGS = ["tr"] + [lang for lang in CEVIRILER if lang != "tr"]   # sunucu çevirileri Türkçe kaynaktan

MAX_TEXT = 300


def baglanti_gecerli(link):
    """Bağlantı panelde herkese gösterilir: yalnızca https, bir sunucu adı olmalı; kullanıcı bilgisi
    (https://kick.com@baska.site gibi yanıltıcı adresler), boşluk ve denetim karakteri olmamalı."""
    if any(c.isspace() or not c.isprintable() for c in link):
        return False
    try:
        url = urllib.parse.urlsplit(link)
        url.port   # geçersiz port burada ValueError verir
    except ValueError:
        return False
    return url.scheme == "https" and bool(url.hostname) and url.username is None and url.password is None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    sub = ap.add_subparsers(dest="komut", required=True)
    ekle = sub.add_parser("ekle")
    for lang in LANGS:
        ekle.add_argument(f"--{lang}", default="")
    ekle.add_argument("--kritik", action="store_true", help="panelin üstünde de göster")
    ekle.add_argument("--saat", type=float, default=72, help="kaç saat geçerli (varsayılan 72)")
    ekle.add_argument("--baglanti", default="", help="isteğe bağlı https:// bağlantı")
    sub.add_parser("liste")
    bitir = sub.add_parser("bitir")
    bitir.add_argument("id", type=int)
    args = ap.parse_args()

    db = sqlite3.connect(args.db, timeout=30)
    db.execute("PRAGMA busy_timeout = 30000")
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'announcements'").fetchone():
        sys.exit("announcements tablosu yok: sunucu 0.16.0 ya da sonrası olmalı (bir kez başlatılınca oluşur).")
    now = int(time.time())
    if args.komut == "ekle":
        texts = {lang: getattr(args, lang).strip() for lang in LANGS if getattr(args, lang).strip()}
        if not ({"tr", "en"} & set(texts)):
            sys.exit("En az --tr ya da --en verilmeli.")
        if any(len(v) > MAX_TEXT for v in texts.values()):
            sys.exit(f"Metinler en fazla {MAX_TEXT} karakter olmalı.")
        if args.baglanti and not (args.baglanti.startswith("https://") and baglanti_gecerli(args.baglanti)):
            sys.exit("Bağlantı https:// ile başlamalı; sunucu adı olmalı, kullanıcı bilgisi ve boşluk içermemeli.")
        # nan ve inf int()'e çevrilemez; sıfır ya da eksi süre duyuruyu hiç göstermeden bitirir.
        if not math.isfinite(args.saat) or args.saat <= 0:
            sys.exit("--saat sıfırdan büyük bir sayı olmalı.")
        with db:
            cur = db.execute("INSERT INTO announcements (level, texts, link, starts_at, ends_at) VALUES (?,?,?,?,?)",
                             ("kritik" if args.kritik else "normal", json.dumps(texts, ensure_ascii=False),
                              args.baglanti or None, now, now + int(args.saat * 3600)))
        print(f"Duyuru {cur.lastrowid} eklendi ({'kritik' if args.kritik else 'normal'}, {args.saat:g} saat, "
              f"diller: {', '.join(sorted(texts))}).")
    elif args.komut == "liste":
        for i, level, texts, starts, ends in db.execute(
                "SELECT id, level, texts, starts_at, ends_at FROM announcements ORDER BY id DESC LIMIT 20"):
            state = "geçerli" if starts <= now < ends else "bitti"
            first = next(iter(json.loads(texts).values()), "")
            print(f"{i:>4} {level:<7} {state:<8} {time.strftime('%Y-%m-%d %H:%M', time.gmtime(ends))} UTC  {first[:70]}")
    else:
        with db:
            n = db.execute("UPDATE announcements SET ends_at = ? WHERE id = ? AND ends_at > ?",
                           (now, args.id, now)).rowcount
        print("Duyuru bitirildi." if n else "Böyle geçerli bir duyuru yok.")


if __name__ == "__main__":
    main()
