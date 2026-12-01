"""Haiku değerlendirmesi için anonim örnek dosyası üretir (sunucuda, salt okunur).

    python3 tools/haiku_ornekler.py /opt/magnetosphere/data/crossban.db --normal 600 > ornekler.jsonl

Örneklerde kişi kimliği, kullanıcı adı, kanal ve tam zaman yoktur; metin `app.scrub` ile temizlenir (anonim
örnek tablosuyla aynı kurallar). Etiket: yazan, mesajdan sonraki 15 dakika içinde bir ekip kanalında banlandı mı. Sonradan banlanan
birinin bandan daha önceki mesajları alınmaz (bana yol açıp açmadıkları belli değildir).
Son ETIKET_PAYI saatteki mesajlar alınmaz; banlanıp banlanmadıkları henüz belli olmayabilir.
Banlananların hepsi, banlanmayanlardan rastgele --normal kadarı alınır.
"""
import argparse
import json
import os
import random
import sqlite3
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import app  # noqa: E402

ETIKET_PAYI = 6 * 3600
BANA_YAKIN = 15 * 60     # bandan en fazla bu kadar önce yazılan mesaj "banlandı" sayılır


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--normal", type=int, default=600, help="banlanmayanlardan alınacak örnek sayısı")
    ap.add_argument("--tohum", type=int, default=7)
    ap.add_argument("--pay", type=float, default=ETIKET_PAYI / 3600,
                    help="son kaç saatteki mesajlar alınmasın (banlanıp banlanmadıkları henüz belli değil)")
    ap.add_argument("--sonra", default="", help="yalnızca bu UTC zamandan sonraki mesajlar (ör. 2026-11-30T15:47); "
                    "önceki ölçümde kullanılmamış, yeni bir sınav seti için")
    args = ap.parse_args()
    db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    cutoff = int(time.time() - args.pay * 3600)
    start = int(time.mktime(time.strptime(args.sonra, "%Y-%m-%dT%H:%M")) - time.timezone) if args.sonra else 0
    names = {r[0].lower() for r in db.execute("SELECT username FROM chat_users")}
    names |= {r[0].lower() for r in db.execute("SELECT username FROM channel_bans")}
    channels = {r[0].lower() for r in db.execute("SELECT slug FROM channels")}
    rows = db.execute(
        "SELECT m.*, u.first_seen, u.badges, u.verified FROM chat_messages m JOIN chat_users u USING (user_id) "
        "WHERE m.created_at <= ? AND m.created_at > ? ORDER BY m.created_at", (cutoff, start)).fetchall()
    banned, normal = [], []
    for m in rows:
        badges = json.loads(m["badges"])
        if "bot" in badges or not app.EMOTE_RE.sub("", m["content"]).strip():
            continue
        nth = db.execute("SELECT COUNT(*) FROM chat_messages WHERE user_id = ? AND broadcaster_id = ? "
                         "AND created_at <= ?", (m["user_id"], m["broadcaster_id"], m["created_at"])).fetchone()[0]
        ban = db.execute("SELECT reason, created_at FROM channel_bans WHERE user_id = ? AND created_at >= ? "
                         "AND created_at <= ? ORDER BY created_at LIMIT 1",
                         (m["user_id"], m["created_at"], m["created_at"] + app.BAN_WINDOW)).fetchone()
        if ban and ban["created_at"] - m["created_at"] > BANA_YAKIN:
            continue    # banlanan kişinin bandan çok önceki mesajı: bana yol açan mesaj olup olmadığı belli değil
        item = {"metin": app.scrub(m["content"], names, channels), "kanaldaki_kacinci_mesaj": min(nth, 50),
                "ilk_gorulmeden_dakika": max(0, min((m["created_at"] - m["first_seen"]) // 60, 7 * 1440)),
                "rozetler": badges, "dogrulanmis": bool(m["verified"]), "hesap_dilimi": m["user_id"] // 10_000_000,
                "banlandi": ban is not None, "ban_turu": app.ban_kind(ban[0]) if ban else None}
        (banned if ban else normal).append(item)
    random.Random(args.tohum).shuffle(normal)
    out = banned + normal[:args.normal]
    random.Random(args.tohum + 1).shuffle(out)
    for item in out:
        print(json.dumps(item, ensure_ascii=False))
    print(f"{len(banned)} banlanan, {min(len(normal), args.normal)}/{len(normal)} normal örnek "
          f"({time.strftime('%Y-%m-%d %H:%M', time.gmtime(cutoff))} UTC öncesi)", file=sys.stderr)


if __name__ == "__main__":
    main()
