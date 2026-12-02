"""Karma moderasyonun kod ön süzgeci: Haiku'ya hangi mesajların gideceğine karar verir.

Süzgeç ucuz ve kaba bir elektir: şüpheli olabilecek her mesajı aday yapar, normal sohbetin büyük kısmını eler.
Asıl kararı Haiku verir; Haiku'nun verdiği bir etiket de ancak süzgecin o konuda bir işaret bulduğu mesajda geçerli
sayılır (ör. süzgeç yalnızca küfür bulduysa Haiku'nun "reklam" etiketi yok sayılır). Böylece oyun içi "kolay para"
gibi konuşmalar Haiku'ya hiç gitmez, gitse de reklam sayılmaz.

    aday_gruplari(metin, sinyaller) -> {"spam", "hakaret", "tehdit", "nefret", "cinsel", "kufur", "davranis"} alt kümesi

sinyaller, davranis.Izleyici'nin verdiği kümedir. "tekrar" ve "kanal_atlama" mesajı kelime bulunmasa da aday
yapar ("davranis" grubu). "sel" aday yapmaz: hızlı yazmak çoğunlukla emote ve coşkulu sohbettir; yalnızca Haiku'ya
bilgi olarak gösterilir.
"""
import json
import os
import re
import unicodedata

# Kiril ve benzeri harfler, leet yazımı ve Türkçe harfler Latin karşılığına indirilir.
HARF = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "ѕ": "s", "і": "i", "у": "y", "к": "k",
    "м": "m", "т": "t", "в": "b", "н": "h", "ј": "j", "ԁ": "d", "ɡ": "g", "ո": "n",
    "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "€": "e",
    "ş": "s", "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ü": "u", "â": "a", "î": "i", "û": "u",
})
EMOTE = re.compile(r"\[emote:[^\]]*\]")


def katla(metin):
    """Karşılaştırma için sadeleştirilmiş metin: küçük harf, Latin harfler, tekrarlanan harfler tekilleşmiş."""
    t = EMOTE.sub(" ", metin).replace("İ", "i").replace("I", "ı").lower()
    t = unicodedata.normalize("NFKC", t).translate(HARF)
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))
    return re.sub(r"(\w)\1{2,}", r"\1", t)


def sikistir(t):
    """Harf aralarına konan boşluk, nokta, yıldızları kaldırır: 'b . o . n . u . s' -> 'bonus'."""
    return re.sub(r"[^a-z<>]", "", t)


def _k(*kelimeler):
    return re.compile(r"(?<![a-z])(?:" + "|".join(kelimeler) + r")", re.I)


# Kelime listeleri depoda değildir (spam yapanlar listeyi görüp yazımını değiştirmesin). Gerçek liste
# ON_SUZGEC_KURALLARI ortam değişkenindeki dosyadan ya da server/on_suzgec_kurallar.json'dan okunur; yoksa depodaki
# zararsız örnek liste kullanılır ve uyarı yazılır. Biçim için on_suzgec_kurallar.ornek.json'a bakın.
HERE = os.path.dirname(os.path.abspath(__file__))
ORNEK = os.path.join(HERE, "on_suzgec_kurallar.ornek.json")
GERCEK = os.environ.get("ON_SUZGEC_KURALLARI") or os.path.join(HERE, "on_suzgec_kurallar.json")
# Kelimeden bağımsız yapısal işaretler: bağlantı ve numara yer tutucuları, alan adı biçimi, yıldızla gizlenmiş ad.
YAPISAL_SPAM = [
    re.compile(r"<link>|<numara>"),
    re.compile(r"\w\s*(?:\.|nokta|dot)\s*(?:com|net|org|tv|gg|io|xyz|bet|vip|site|online|link|me|co|cc|ru)\b"),
    re.compile(r"\*{3,}"),
]
GRUPLAR = ("spam", "hakaret", "tehdit", "nefret", "cinsel", "kufur")
KURALLAR, SIKISIK_SPAM, HEDEF, HEDEF_DISI, TROL_KOPYA, KAYNAK = {}, None, None, None, None, ""


def kurallari_yukle(yol=None):
    """Kelime listelerini dosyadan yükler; yol verilmezse gerçek dosya, o yoksa örnek dosya. Kaynağı döndürür."""
    global KURALLAR, SIKISIK_SPAM, HEDEF, HEDEF_DISI, TROL_KOPYA, KAYNAK
    if yol is None:
        yol = GERCEK if os.path.exists(GERCEK) else ORNEK
        if yol == ORNEK:
            print("Ön süzgeç: gerçek kural dosyası yok, depodaki örnek liste kullanılıyor.")
    with open(yol, encoding="utf-8") as f:
        veri = json.load(f)
    gruplar = veri.get("gruplar") or {}
    kurallar = {g: [_k(*gruplar[g])] if gruplar.get(g) else [] for g in GRUPLAR}
    kurallar["spam"] = YAPISAL_SPAM + kurallar["spam"]
    sikisik = [s for s in veri.get("sikisik_spam") or [] if s]
    KURALLAR = kurallar
    SIKISIK_SPAM = re.compile("|".join(sikisik)) if sikisik else None
    HEDEF = _k(*(veri.get("hedef") or [r"@kullanici", r"<kullanici>", r"<kanal>"]))
    # Sohbette olmayan bilinen adlar (maçtaki oyuncular, oyun karakterleri, kamusal kişiler) ve bilinen trol kopyaları.
    HEDEF_DISI = _k(*veri["hedef_disi"]) if veri.get("hedef_disi") else None
    TROL_KOPYA = _k(*veri["trol_kopya"]) if veri.get("trol_kopya") else None
    KAYNAK = yol
    return yol


kurallari_yukle()

# Haiku etiketi -> o etiketin geçerli sayılması için süzgecin bulması gereken gruplardan biri
ETIKET_GRUBU = {
    "spam_reklam": {"spam", "davranis"},
    "dolandiricilik": {"spam", "davranis"},
    "hedefli_hakaret": {"hakaret", "kufur", "cinsel", "nefret"},
    "tehdit_siddet": {"tehdit"},
    "nefret": {"nefret", "hakaret"},
    "cinsel": {"cinsel"},
    "trol_provokasyon": {"hakaret", "kufur", "spam", "tehdit", "nefret", "cinsel", "davranis"},
    "kufur_argo": {"kufur", "hakaret", "cinsel"},
}


# Hedefli hakaret için mesajda bir hedef işareti olmalı: kişiye seslenme, ikinci tekil şahıs ya da aileye gönderme.
# Oyun karakteri ya da genel bir durum hakkındaki küfür hedefli sayılmaz. İşaretler kelime listesiyle aynı dosyadadır.


ADAY_SINYAL = {"tekrar", "kanal_atlama"}
# Tek kelimelik kanal komutu ("!followage", "!youtube"): kelime spam listesine benzese de reklam değildir. Yalnızca
# spam adaylığı düşer; komut kılığındaki küfür ("!" + küfür) yine küfür olarak aday olur.
KOMUT = re.compile(r"\s*![^\s!]+\s*")
# Kick küfürleri yıldızla gizler ("*** kicki"); kelime listesi bunları göremez, küfür adayı sayılır.
SANSUR = re.compile(r"\*{3,}")
# Kick'te birine "@ad" diye seslenilir; katlama "@" işaretini harfe çevirdiği için ham metinde aranır.
SESLENME = re.compile(r"@\w")


def aday_gruplari(metin, sinyaller=frozenset()):
    # "sık" (sıkmak: ateş etmek, sıkılmak) noktasız ı ile yazılır; katlamada "sik" ile karışmasın.
    t = katla(re.sub(r"s[ıI][kK]", "sxk", metin))
    gruplar = {g for g, kurallar in KURALLAR.items() if any(k.search(t) for k in kurallar)}
    if SIKISIK_SPAM is not None and SIKISIK_SPAM.search(sikistir(t)):
        gruplar.add("spam")
    if KOMUT.fullmatch(metin):
        gruplar.discard("spam")
    if SANSUR.search(metin):
        gruplar.add("kufur")
    if ADAY_SINYAL & set(sinyaller):
        gruplar.add("davranis")
    if gruplar and (HEDEF.search(t) or SESLENME.search(metin)):
        gruplar.add("hedef")
    return gruplar


def gecerli_etiketler(etiketler, gruplar):
    gecerli = {e for e in etiketler if ETIKET_GRUBU.get(e, set()) & gruplar or e not in ETIKET_GRUBU}
    if "hedefli_hakaret" in gecerli and "hedef" not in gruplar:
        gecerli.discard("hedefli_hakaret")
    return sorted(gecerli)
