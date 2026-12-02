"""Karma moderasyon gölge modunun raporu (sunucuda, salt okunur).

    python3 tools/karma_rapor.py /opt/magnetosphere/data/crossban.db            # son 7 gün
    python3 tools/karma_rapor.py /opt/magnetosphere/data/crossban.db --gun 1 --ornek 30

İncelenen ve aday mesaj sayıları, Haiku harcaması, katmanlara göre işaretlenen mesajlar ve bunların ne kadarının
15 dakika içinde kanalda banlandığı. Örnekler `app.scrub` ile temizlenmiş metinle yazılır.
"""
import argparse
import collections
import json
import os
import sqlite3
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import app  # noqa: E402
import karma  # noqa: E402

BANA_YAKIN = 15 * 60


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--gun", type=int, default=7)
    ap.add_argument("--ornek", type=int, default=15, help="katman başına gösterilecek örnek")
    args = ap.parse_args()
    db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    since = int(time.time()) - args.gun * 86400
    first_day = time.strftime("%Y-%m-%d", time.gmtime(since))

    stats = dict(db.execute("SELECT metric, SUM(value) FROM daily_stats WHERE day >= ? AND metric LIKE 'karma_%' "
                            "GROUP BY metric", (first_day,)).fetchall())
    harcama = db.execute("SELECT COALESCE(SUM(dolar), 0), COALESCE(SUM(istek), 0), COALESCE(SUM(mesaj), 0) "
                         "FROM karma_harcama WHERE day >= ?", (first_day,)).fetchone()
    incelenen, aday = stats.get("karma_incelenen", 0), stats.get("karma_aday", 0)
    print(f"Son {args.gun} gün: {incelenen} rozetsiz mesaj incelendi, {aday} aday "
          f"({100 * aday / incelenen if incelenen else 0:.1f}%)")
    print(f"Haiku: {harcama[1]} istek, {harcama[2]} mesaj, ${harcama[0]:.4f} "
          f"(1.000 incelenen mesaj başına ${1000 * harcama[0] / incelenen if incelenen else 0:.4f})")
    durum = dict(db.execute("SELECT durum, COUNT(*) FROM karma_kayit WHERE created_at >= ? GROUP BY durum", (since,)))
    print(f"durum: {durum}")
    atlanan = dict(db.execute("SELECT gerekce, COUNT(*) FROM karma_kayit WHERE created_at >= ? AND durum = 'atlandi' "
                              "GROUP BY gerekce", (since,)))
    if atlanan:
        print(f"atlanan nedenleri: {atlanan}")

    names = {r[0].lower() for r in db.execute("SELECT username FROM chat_users")}
    channels = {r[0].lower() for r in db.execute("SELECT slug FROM channels")}
    rows = db.execute("SELECT k.*, m.content FROM karma_kayit k LEFT JOIN chat_messages m USING (message_id) "
                      "WHERE k.created_at >= ? AND k.durum = 'tamam' ORDER BY k.created_at", (since,)).fetchall()
    etiket = collections.Counter()
    print("\nkatman          | işaretlenen | 15 dk içinde banlanan | oran")
    ornekler = {}
    for seviye, (ad, _) in karma.KATMANLAR.items():
        isaret = banli = 0
        ornekler[seviye] = []
        for r in rows:
            et = json.loads(r["etiketler"] or "[]")
            if seviye == 1:
                etiket.update(et)
            if not karma.katmanda(et, seviye, json.loads(r["seviyeler"] or "null")):
                continue
            isaret += 1
            ban = db.execute("SELECT 1 FROM channel_bans WHERE user_id = ? AND broadcaster_id = ? AND created_at >= ? "
                             "AND created_at <= ?", (r["user_id"], r["broadcaster_id"], r["created_at"],
                                                     r["created_at"] + BANA_YAKIN)).fetchone()
            banli += ban is not None
            if r["content"] and len(ornekler[seviye]) < args.ornek:
                ornekler[seviye].append((ban is not None, et, app.scrub(r["content"], names, channels)[:90],
                                         r["gerekce"]))
        print(f"{seviye} {ad:<13} | {isaret:>11} | {banli:>21} | {banli / isaret if isaret else 0:.2f}")
    print(f"etiketler: {dict(etiket.most_common())}")
    for seviye, liste in ornekler.items():
        if not liste:
            continue
        print(f"\n== {seviye} {karma.KATMANLAR[seviye][0]} (BAN = 15 dk içinde banlandı)")
        for ban, et, metin, gerekce in liste:
            print(f"  {'BAN' if ban else '   '} {','.join(et):<30} {metin}  | {gerekce}")


if __name__ == "__main__":
    main()
