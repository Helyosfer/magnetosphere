"""Karma moderasyon: kod ön süzgeci + Haiku 5.5. Sunucu (gölge mod) ve ölçüm aracı (tools/haiku_degerlendir.py)
aynı istemi, şemayı ve etiket kurallarını buradan kullanır.

Akış: davranis.Izleyici sinyalleri -> on_suzgec.aday_gruplari -> aday ise Haiku -> etiketle() ile süzgeçle
eşleşmeyen etiketler düşer -> kanalın katmanı hangi etiketlerin "şüpheli" sayılacağını belirler.
Yalnızca Haiku 5.5 kullanılır; daha büyük bir modele yükseltme yoktur.
"""
import json
import os
import re
import unicodedata

import on_suzgec
from on_suzgec import gecerli_etiketler

MODEL = "claude-haiku-5-5"
SURUM = "v7-seviye"
GRUP = 20
FIYAT = {"girdi": 0.10, "cikti": 0.50, "onbellek_yaz": 0.125, "onbellek_oku": 0.01}   # $/1M token (100K altı)
ETIKETLER = ["spam_reklam", "dolandiricilik", "hedefli_hakaret", "tehdit_siddet", "nefret",
             "cinsel", "trol_provokasyon", "kufur_argo"]
# Haiku'ya sorulmayan, kodla verilen etiketler. Tekrar ve bot davranışı (aynı mesajı tekrar yazmak) tek mesajdan
# anlaşılmaz; canlıda kişinin son mesajlarına bakılarak kodla tespit edilir. Yalnızca bağlantıdan oluşan mesaj
# reklam olmayabilir; bağlantıya izin vermeyen kanallar için ayrı etiket.
# Biçim spamı (bütünüyle büyük harf, uzatılmış harf, emote ya da sembol seli) da Nightbot/Moobot filtreleri gibi
# kodla bulunur: Haiku'ya sorulmaz, ön süzgeç adayı olmayan mesajda da kaydedilir.
KOD_ETIKETLERI = ["baglanti", "bicim_spami"]
# Reklam ve dolandırıcılık etiketi, Haiku'nun güven puanı bunun altındaysa geçerlidir. Gerçek reklamlar çok düşük
# puan alır; puanı orta düzeyde kalan "belki tanıtımdır" tahminleri moderatöre gösterilmez.
SPAM_GUVEN = 20
# Her etiket bir seviye alır: 1 hafif, 2 orta, 3 ağır. Kanal hangi seviyeden itibaren görmek istediğini seçer.
# Bazı etiketlerin seviyesi sınırlıdır: hedefsiz küfür en çok 2, dolandırıcılık her zaman 3.
SEVIYE_SINIR = {"kufur_argo": (1, 2), "trol_provokasyon": (1, 2), "spam_reklam": (2, 3), "dolandiricilik": (3, 3),
                "baglanti": (1, 1), "bicim_spami": (1, 2)}
SADECE_BAGLANTI = re.compile(r"^(\s|<link>|\[emote:[^\]]*\]|@kullanici)*<link>(\s|<link>|\[emote:[^\]]*\])*$")
# Sıkılık katmanları (Twitch AutoMod gibi kategori başına eşik): her katman, hangi etiketin hangi seviyeden itibaren
# moderatöre "şüpheli" gösterileceğini söyler; listede olmayan etiket o katmanda gösterilmez. Kanal kendi eşiklerini de
# seçebilir (esikleri_dogrula). Önerilen katman ayrımcılığa en düşük, küfüre en yüksek toleransı tanır. Biçim spamı
# sohbette çok yaygın olduğundan (coşkulu büyük harf) hiçbir hazır katmanda yoktur; kanal isterse kendi eşiğiyle açar.
_AGIR = ("spam_reklam", "dolandiricilik", "hedefli_hakaret", "tehdit_siddet", "nefret", "cinsel")
KATMANLAR = {
    1: ("En az", {e: 3 for e in _AGIR}),
    2: ("Orta", {**{e: 2 for e in _AGIR}, "trol_provokasyon": 2}),
    3: ("Önerilen", {"spam_reklam": 2, "dolandiricilik": 3, "hedefli_hakaret": 2, "tehdit_siddet": 2, "nefret": 1,
                     "cinsel": 2}),
    4: ("Sıkı", {**{e: 1 for e in _AGIR}, "trol_provokasyon": 1, "baglanti": 1}),
    5: ("Küfürsüz", {**{e: 1 for e in ETIKETLER}, "baglanti": 1}),
}
# Bu rozetlerden birini taşıyan hesaplar puanlanmaz: yayıncı, kanal moderatörleri, Kick çalışanları ve
# doğrulanmış hesaplar kanalın kendi duyurularını yapar (indirim kodu, çekiliş, sosyal medya). Aboneler, abonelik
# hediye edenler, VIP, OG ve kurucu rozetliler de kanala bağlı izleyicilerdir ve nadiren banlanır. Haiku'ya gitmez;
# hem yanlış alarm hem maliyet düşer.
GUVENILIR_ROZET = {"broadcaster", "moderator", "staff", "verified",
                   "subscriber", "sub_gifter", "vip", "og", "founder"}

# Haiku talimatı (etiket tanımları ve örnekler) depoda değildir. KARMA_ISTEM ortam değişkenindeki dosyadan ya da
# server/karma_istem.txt'den okunur; yoksa depodaki genel örnek talimat kullanılır.
ISTEM_GERCEK = os.environ.get("KARMA_ISTEM") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "karma_istem.txt")
ISTEM_ORNEK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "karma_istem.ornek.txt")
SISTEM = open(ISTEM_GERCEK if os.path.exists(ISTEM_GERCEK) else ISTEM_ORNEK, encoding="utf-8").read()

SEMA = {
    "type": "object",
    "properties": {"sonuclar": {"type": "array", "items": {
        "type": "object",
        "properties": {"i": {"type": "integer"},
                       "etiketler": {"type": "array", "items": {"type": "string", "enum": ETIKETLER}},
                       "seviyeler": {"type": "array", "items": {"type": "integer"}},
                       "guven": {"type": "integer"}, "gerekce": {"type": "string"}},
        "required": ["i", "etiketler", "seviyeler", "guven", "gerekce"], "additionalProperties": False}}},
    "required": ["sonuclar"], "additionalProperties": False,
}
SINYALLER = ("metin", "kanaldaki_kacinci_mesaj", "ilk_gorulmeden_dakika", "rozetler", "dogrulanmis", "hesap_dilimi",
             "davranis")


def maliyet(usage):
    return (usage["girdi"] * FIYAT["girdi"] + usage["cikti"] * FIYAT["cikti"]
            + usage["onbellek_yaz"] * FIYAT["onbellek_yaz"] + usage["onbellek_oku"] * FIYAT["onbellek_oku"]) / 1e6


def tahmini_maliyet(ogeler, deneme=3):
    """Yanıtı alınamayan bir isteğin en kötü durumdaki tutarı (istemci en çok `deneme` kez dener)."""
    girdi = (len(SISTEM) + len(istek_metni(ogeler))) / 2        # Türkçe metinde belirteç başına ~2-3 karakter
    return deneme * (girdi * FIYAT["girdi"] + len(ogeler) * 60 * FIYAT["cikti"]) / 1e6


def guvenilir(rozetler):
    return bool(GUVENILIR_ROZET & set(rozetler)) or "bot" in rozetler


def istek_metni(ogeler):
    """ogeler: [{"i": ..., SINYALLER...}] -> Haiku'ya giden JSON. Boş davranis alanı gönderilmez."""
    return json.dumps([{k: v for k, v in o.items() if k in SINYALLER + ("i",) and not (k == "davranis" and not v)}
                       for o in ogeler], ensure_ascii=False)


def sor(client, ogeler):
    """Bir grup mesajı Haiku'ya sorar. (sonuçlar {i: r}, usage sözlüğü, reddedildi mi) döndürür."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=4000,
        thinking={"type": "disabled"},
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SEMA}},
        system=[{"type": "text", "text": SISTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": istek_metni(ogeler)}],
    )
    u = response.usage
    usage = {"girdi": u.input_tokens, "cikti": u.output_tokens,
             "onbellek_yaz": getattr(u, "cache_creation_input_tokens", 0) or 0,
             "onbellek_oku": getattr(u, "cache_read_input_tokens", 0) or 0}
    if response.stop_reason == "refusal":
        return {}, usage, True
    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        sonuclar = {r["i"]: r for r in json.loads(text)["sonuclar"] if isinstance(r, dict) and "i" in r}
    except (ValueError, KeyError, TypeError):
        sonuclar = {}
    return sonuclar, usage, False


def etiketle(ham, metin, gruplar=None, guven=None):
    """Haiku'nun etiketlerini temizler: bilinmeyenler atılır, yalnız bağlantı 'baglanti' olur, karma modda
    (gruplar verildiyse) süzgecin bulmadığı konudaki etiketler düşer. Haiku mesajı büyük ölçüde zararsız
    bulduysa (guven >= SPAM_GUVEN) reklam ve dolandırıcılık etiketleri de düşer."""
    etiketler = set(ham or []) & set(ETIKETLER)
    if guven is not None and guven >= SPAM_GUVEN:
        etiketler -= {"spam_reklam", "dolandiricilik"}
    if SADECE_BAGLANTI.match(metin.strip()):
        etiketler = (etiketler - {"spam_reklam"}) | {"baglanti"}
    if gruplar is not None:
        etiketler = set(gecerli_etiketler(etiketler, gruplar))
    return sorted(etiketler)


# Kimseye yönelmeyen (süzgeç hedef işareti bulmadı) cinsel ve nefret içeriği hafif sayılır: birine yönelik söylendiğinde
# daha ağırdır.
HEDEFSIZ_UST = {"cinsel": 1, "nefret": 1}


def seviyele(ham_etiketler, ham_seviyeler, etiketler, gruplar=None):
    """Haiku'nun etiketlerle aynı sırada verdiği seviyeleri, temizlenmiş etiketlere eşler: {etiket: 1-3}.
    Seviyesi eksik ya da geçersiz olan etiket 2 (orta) sayılır; etiketin sınırları dışındaki seviye kırpılır.
    Karma modda (gruplar verildiyse) hedef işareti olmayan mesajda HEDEFSIZ_UST sınırı uygulanır."""
    ham = {}
    if isinstance(ham_etiketler, list) and isinstance(ham_seviyeler, list):
        for e, v in zip(ham_etiketler, ham_seviyeler):
            if isinstance(e, str) and isinstance(v, int) and not isinstance(v, bool):
                ham.setdefault(e, v)
    sonuc = {}
    for e in etiketler:
        alt, ust = SEVIYE_SINIR.get(e, (1, 3))
        if gruplar is not None and "hedef" not in gruplar:
            ust = min(ust, HEDEFSIZ_UST.get(e, ust))
        sonuc[e] = max(alt, min(ust, ham.get(e, 2)))
    return sonuc


def isaretli(seviyeler, esikler):
    """Eşiğe ulaşan etiketler. seviyeler: {etiket: 1-3}; esikler: {etiket: en düşük gösterilen seviye}."""
    return sorted(e for e, v in seviyeler.items() if e in esikler and v >= esikler[e])


def katmanda(etiketler, katman, seviyeler=None):
    """Mesaj bu katmanda şüpheli mi. Seviyesi bilinmeyen (eski) kayıtta etiketin en yüksek seviyesi varsayılır."""
    seviyeler = seviyeler or {e: SEVIYE_SINIR.get(e, (1, 3))[1] for e in etiketler}
    return bool(isaretli({e: v for e, v in seviyeler.items() if e in etiketler}, KATMANLAR[katman][1]))


def esikleri_dogrula(ham):
    """Kanalın kendi seçtiği eşikler: bilinen etiket -> 1-3 (bu seviyeden itibaren göster) ya da 0 (hiç gösterme);
    geçersiz girdiler atılır."""
    if not isinstance(ham, dict):
        return {}
    return {e: v for e, v in ham.items() if e in ETIKETLER + KOD_ETIKETLERI and isinstance(v, int)
            and not isinstance(v, bool) and 0 <= v <= 3}


# Kanal bir katman seçmediyse önerilen katman geçerlidir.
VARSAYILAN_KATMAN = 3


def kanal_esikleri(katman=None, ozel=None):
    """Kanalın etkin eşikleri: seçtiği katman, üstüne kanalın etiket başına eşikleri (0 = o etiket gösterilmez).
    Ör. sakin bir kanal önerilen katmanda kalıp hafif nefreti gizlemek için {"nefret": 2} seçer."""
    if katman == 0:                      # kanal denetimi kapattı
        return {}
    esik = dict(KATMANLAR.get(katman, KATMANLAR[VARSAYILAN_KATMAN])[1])
    for e, v in esikleri_dogrula(ozel).items():
        if v:
            esik[e] = v
        else:
            esik.pop(e, None)
    return esik


EMOTE_ETIKETI = re.compile(r"\[emote:[^\]]*\]")
UZATMA = re.compile(r"(\w)\1{9,}")


def bicim_seviyesi(metin):
    """Biçim spamı seviyesi (0 yok): 2 zalgo/üst üste binen işaretler; 1 bütünüyle büyük harf (15+ harf, %80),
    10+ kez uzatılmış harf, 8+ emote ya da çoğunluğu sembol olan uzun mesaj."""
    emote = len(EMOTE_ETIKETI.findall(metin))
    t = EMOTE_ETIKETI.sub(" ", metin)
    if sum(unicodedata.combining(c) > 0 for c in t) >= 6:
        return 2
    harf = [c for c in t if c.isalpha()]
    if len(harf) >= 15 and sum(c.isupper() for c in harf) >= 0.8 * len(harf):
        return 1
    dolu = [c for c in t if not c.isspace()]
    if UZATMA.search(t) or emote >= 8 or (len(dolu) >= 15 and sum(not c.isalnum() for c in dolu) >= 0.5 * len(dolu)):
        return 1
    return 0


SEMBOL_RESMI = re.compile(r"[⠀-⣿]{12,}|[\U00012000-\U0001247f]{8,}")     # braille ya da çivi yazısı resmi


def tekrar_seli(metin):
    """Sohbeti doldurmak için aynı ifadenin uzun tekrarı ("X yap X yap X yap ...") ya da sembol resmi."""
    if SEMBOL_RESMI.search(metin):
        return True
    k = EMOTE_ETIKETI.sub(" ", metin).lower().split()
    if len(k) >= 8:
        for n in (1, 2, 3):
            parca = [" ".join(k[i:i + n]) for i in range(0, len(k) - n + 1, n)]
            if max(parca.count(p) for p in set(parca)) >= 5 and len(set(parca)) <= 3:
                return True
    # Boşluksuz tekrar ("ziplaziplazipla..."); tek harfin uzatılması ("abiiiii", "aaaa") ve "haha" sel sayılmaz.
    t = re.sub(r"\s", "", EMOTE_ETIKETI.sub("", metin))
    return len(t) >= 40 and any(len(set(t[i:i + 5].lower())) >= 3 and t.count(t[i:i + 5]) >= 6
                                for i in range(min(len(t) - 5, 20)))


def kod_etiketleri(metin, etiketler, seviyeler):
    """Haiku sonucunu kod kurallarıyla düzeltir. Doğrulanmış örneklerde Haiku'nun trol etiketi çoğunlukla yanlış
    çıktığı için trol yalnızca koddan gelir (tekrar seli, sembol resmi, bilinen trol kopyası). Sohbette olmayan
    bilinen bir ada (maçtaki oyuncu, oyun karakteri, kamusal kişi) yönelik ve kimseye seslenmeyen mesajda hedefli
    hakaret düşer. Hedefli hakaret yoksa nefret ve cinsel HEDEFSIZ_UST seviyesini aşmaz: birine yönelmeyen ırk
    kelimesi ya da cinsel söz hafif sayılır. Biçim spamı eklenir."""
    seviyeler = {e: v for e, v in seviyeler.items() if e != "trol_provokasyon"}
    t = on_suzgec.katla(metin)
    if tekrar_seli(metin) or (on_suzgec.TROL_KOPYA is not None and on_suzgec.TROL_KOPYA.search(t)):
        seviyeler["trol_provokasyon"] = 1
    if ("hedefli_hakaret" in seviyeler and on_suzgec.HEDEF_DISI is not None and on_suzgec.HEDEF_DISI.search(t)
            and not on_suzgec.SESLENME.search(metin)):
        del seviyeler["hedefli_hakaret"]
    if "hedefli_hakaret" not in seviyeler:
        for e, ust in HEDEFSIZ_UST.items():
            if e in seviyeler:
                seviyeler[e] = min(seviyeler[e], ust)
    b = bicim_seviyesi(metin)
    if b:
        seviyeler["bicim_spami"] = b
    return sorted(seviyeler), seviyeler
