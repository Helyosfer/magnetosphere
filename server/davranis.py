"""Karma moderasyonun davranış sinyalleri: tek mesajdan anlaşılmayan, kişinin son mesajlarına bakılarak bulunanlar.

Sinyaller (ücretsiz, kodla):
- tekrar:       aynı (sadeleştirilmiş) metni kısa sürede TEKRAR_SAYISI kez yazmak (bot, flood, spam)
- kanal_atlama: aynı metni birden çok kanalda yazmak (bahis botları böyle dolaşır)
- sel:          bir kanalda çok kısa sürede çok sayıda mesaj

Sinyal alan mesaj, kelime süzgeci bir şey bulmasa da Haiku'ya aday olur; sinyal Haiku'ya da gösterilir.

    python3 server/davranis.py /opt/magnetosphere/data/crossban.db     # sunucuda, salt okunur ölçüm
"""
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from on_suzgec import katla  # noqa: E402

TEKRAR_SAYISI, TEKRAR_SURE = 3, 10 * 60
KANAL_SURE = 30 * 60
SEL_SAYISI, SEL_SURE = 8, 30
EN_KISA = 8                      # bundan kısa metinler ("w", "gg", tek emote) tekrar sayılmaz
SAKLA = 30 * 60
KISI_BASINA = 200                # bir kişinin bellekte tutulan en fazla son mesajı


def iz(metin):
    """Tekrarı yakalamak için metnin izi: emote, rakam, noktalama ve boşluklar atılır."""
    return re.sub(r"[^a-z]", "", katla(metin))


class Izleyici:
    """Kullanıcı başına son mesajları bellekte tutar. Canlıda her mesaj geldiğinde ekle() çağrılır."""

    def __init__(self):
        # user_id -> (zaman, kanal, iz); kişi başına en çok KISI_BASINA kayıt
        self.son = collections.defaultdict(lambda: collections.deque(maxlen=KISI_BASINA))
        self.eklenen = 0

    def temizle(self, zaman):
        """Son SAKLA süresinde yazmamış kişileri bellekten atar."""
        for u in [u for u, q in self.son.items() if not q or q[-1][0] < zaman - SAKLA]:
            del self.son[u]

    def ekle(self, user_id, kanal, zaman, metin):
        self.eklenen += 1
        if self.eklenen % 5000 == 0:
            self.temizle(zaman)
        q = self.son[user_id]
        while q and q[0][0] < zaman - SAKLA:
            q.popleft()
        i = iz(metin)
        q.append((zaman, kanal, i))
        sinyal = set()
        if len(i) >= EN_KISA:
            ayni = [(t, k) for t, k, j in q if j == i]
            if sum(t >= zaman - TEKRAR_SURE for t, _ in ayni) >= TEKRAR_SAYISI:
                sinyal.add("tekrar")
            if len({k for t, k in ayni if t >= zaman - KANAL_SURE}) >= 2:
                sinyal.add("kanal_atlama")
        if sum(t >= zaman - SEL_SURE and k == kanal for t, k, _ in q) >= SEL_SAYISI:
            sinyal.add("sel")
        return sinyal


def olc(db_yolu):
    import sqlite3
    db = sqlite3.connect(f"file:{db_yolu}?mode=ro", uri=True)
    import app
    names = {r[0].lower() for r in db.execute("SELECT username FROM chat_users")}
    channels = {r[0].lower() for r in db.execute("SELECT slug FROM channels")}
    guvenilir = {"broadcaster", "moderator", "staff", "verified", "subscriber", "sub_gifter", "vip", "og", "founder",
                 "bot"}
    import json
    rozet = {u: set(json.loads(b)) for u, b in db.execute("SELECT user_id, badges FROM chat_users")}
    banlar = collections.defaultdict(list)
    for u, k, t in db.execute("SELECT user_id, broadcaster_id, created_at FROM channel_bans"):
        banlar[u].append(t)
    izleyici = Izleyici()
    sayac, kisiler, banli_kisiler, ornek = (collections.Counter(), collections.defaultdict(set),
                                           collections.defaultdict(set), collections.defaultdict(list))
    toplam = 0
    for u, k, t, metin in db.execute("SELECT user_id, broadcaster_id, created_at, content FROM chat_messages "
                                      "ORDER BY created_at"):
        if rozet.get(u, set()) & guvenilir:
            continue
        toplam += 1
        for s in izleyici.ekle(u, k, t, metin):
            sayac[s] += 1
            kisiler[s].add(u)
            if any(0 <= b - t <= 3600 for b in banlar[u]):
                banli_kisiler[s].add(u)
            if len(ornek[s]) < 12:
                ornek[s].append(app.scrub(metin, names, channels)[:90])
    print(f"rozetsiz mesaj: {toplam}")
    for s in ("tekrar", "kanal_atlama", "sel"):
        print(f"{s}: {sayac[s]} mesaj, {len(kisiler[s])} kişi, bunların {len(banli_kisiler[s])} tanesi 1 saat içinde banlandı")
        for m in ornek[s]:
            print("    ", m)


if __name__ == "__main__":
    olc(sys.argv[1])
