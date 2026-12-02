"""Karma moderasyon: kod ön süzgeci + Haiku 5.5. Sunucu (gölge mod) ve ölçüm aracı (tools/haiku_degerlendir.py)
aynı istemi, şemayı ve etiket kurallarını buradan kullanır.

Akış: davranis.Izleyici sinyalleri -> on_suzgec.aday_gruplari -> aday ise Haiku -> etiketle() ile süzgeçle
eşleşmeyen etiketler düşer -> kanalın katmanı hangi etiketlerin "şüpheli" sayılacağını belirler.
Yalnızca Haiku 5.5 kullanılır; daha büyük bir modele yükseltme yoktur.
"""
import json
import os
import re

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
KOD_ETIKETLERI = ["baglanti"]
# Reklam ve dolandırıcılık etiketi, Haiku'nun güven puanı bunun altındaysa geçerlidir. Gerçek reklamlar çok düşük
# puan alır; puanı orta düzeyde kalan "belki tanıtımdır" tahminleri moderatöre gösterilmez.
SPAM_GUVEN = 20
# Her etiket bir seviye alır: 1 hafif, 2 orta, 3 ağır. Kanal hangi seviyeden itibaren görmek istediğini seçer.
# Bazı etiketlerin seviyesi sınırlıdır: hedefsiz küfür en çok 2, dolandırıcılık her zaman 3.
SEVIYE_SINIR = {"kufur_argo": (1, 2), "trol_provokasyon": (1, 2), "spam_reklam": (2, 3), "dolandiricilik": (3, 3),
                "baglanti": (1, 1)}
SADECE_BAGLANTI = re.compile(r"^(\s|<link>|\[emote:[^\]]*\]|@kullanici)*<link>(\s|<link>|\[emote:[^\]]*\])*$")
# Sıkılık katmanları: her katman bir öncekinin etiketlerine yenilerini ekler.
KATMANLAR = {
    1: ("Yalnız spam", {"spam_reklam", "dolandiricilik"}),
    2: ("Standart", {"spam_reklam", "dolandiricilik", "hedefli_hakaret", "tehdit_siddet", "nefret"}),
    3: ("Sıkı", {"spam_reklam", "dolandiricilik", "hedefli_hakaret", "tehdit_siddet", "nefret",
                 "cinsel", "trol_provokasyon", "baglanti"}),
    4: ("Küfürsüz", set(ETIKETLER) | set(KOD_ETIKETLERI)),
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


def katmanda(etiketler, seviye):
    return bool(KATMANLAR[seviye][1] & set(etiketler))
