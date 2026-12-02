"""Haiku 5.5'in sohbet moderasyonu etiketlerini anonim örneklerle ölçer.

    python tools/haiku_degerlendir.py ornekler.jsonl --kuru          # API'ye istek yok: boyut ve maliyet tahmini
    python tools/haiku_degerlendir.py ornekler.jsonl --sinir 300     # gerçek çalışma, en fazla 300 örnek

Anahtar MAGNETOSPHERE_HAIKU_KEY ortam değişkeninden okunur (ANTHROPIC_API_KEY kullanılmaz; tools/haiku.ps1 bunu
şifreli saklanan anahtardan kurar). Örnekler anonimdir: kişi kimliği, kullanıcı adı ve kanal içermez.

Haiku her mesajı bir kez değerlendirir: hangi tür içerik olduğunu (etiketler) ve genel bir güven puanı verir.
Kanal, dört sıkılık katmanından birini seçer; katman hangi etiketlerin moderatöre "şüpheli" olarak
gösterileceğini belirler. Böylece katman değişse de mesaj yeniden puanlanmaz. Model eğitilmez; yalnızca istem
(prompt) ölçülür. Sonuçlar ve maliyet sonuc-<zaman>.json dosyasına yazılır.
"""
import argparse
import collections
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import on_suzgec  # noqa: E402
from karma import (FIYAT, GRUP, GUVENILIR_ROZET, KATMANLAR, MODEL, katmanda, SISTEM, SURUM,  # noqa: E402
                   etiketle, istek_metni, maliyet, sor)



def gruplar(ornekler):
    for start in range(0, len(ornekler), GRUP):
        yield start, ornekler[start:start + GRUP]


def istek(grup, start):
    return istek_metni([{"i": start + n, **o} for n, o in enumerate(grup)])


def oran(tp, fp, fn):
    return (round(tp / (tp + fp), 3) if tp + fp else 0, round(tp / (tp + fn), 3) if tp + fn else 0)


def olc(ornekler, detay):
    """Katmanlara göre: mesaj, katmanın etiketlerinden birini aldıysa 'işaretlendi'. Etiket = sonradan banlandı."""
    katman = []
    for seviye, (ad, _) in KATMANLAR.items():
        tp = fp = fn = 0
        for o, d in zip(ornekler, detay):
            if d is None:
                continue
            isaret = katmanda(d["etiketler"], seviye, d.get("seviyeler"))
            tp += isaret and o["banlandi"]
            fp += isaret and not o["banlandi"]
            fn += (not isaret) and o["banlandi"]
        kesinlik, duyarlilik = oran(tp, fp, fn)
        katman.append({"katman": seviye, "ad": ad, "isaretlenen": tp + fp, "banli_yakalanan": tp, "banlanmamis_isaret": fp,
                       "kacirilan_banli": fn, "kesinlik": kesinlik, "duyarlilik": duyarlilik})
    sayac = collections.Counter(e for d in detay if d for e in d["etiketler"])
    regex = {"yakalanan_banli": sum(bool(("spam" in on_suzgec.aday_gruplari(o["metin"]))) and o["banlandi"] for o in ornekler),
             "yanlis_alarm": sum(bool(("spam" in on_suzgec.aday_gruplari(o["metin"]))) and not o["banlandi"] for o in ornekler),
             "toplam_banli": sum(o["banlandi"] for o in ornekler)}
    return katman, sayac, regex


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dosya")
    ap.add_argument("--kuru", action="store_true", help="API'ye istek gönderme; yalnızca tahmin")
    ap.add_argument("--sinir", type=int, default=300, help="en fazla kaç örnek gönderilsin")
    ap.add_argument("--azami-dolar", type=float, default=1.0, help="bu tutar aşılırsa çalışma durur")
    ap.add_argument("--karma", action="store_true",
                    help="kod ön süzgeci (on_suzgec.py): yalnızca adaylar Haiku'ya gider, etiket süzgeçle eşleşmeli")
    args = ap.parse_args()
    tumu = [json.loads(line) for line in open(args.dosya, encoding="utf-8") if line.strip()]
    ornekler = [o for o in tumu if not GUVENILIR_ROZET & set(o["rozetler"])][:args.sinir]
    elenen = []
    if args.karma:
        for o in ornekler:
            o["_gruplar"] = on_suzgec.aday_gruplari(o["metin"])
        elenen = [o for o in ornekler if not o["_gruplar"]]
        print(f"ön süzgeç: {len(ornekler)} mesajdan {len(ornekler) - len(elenen)} aday Haiku'ya gidecek; "
              f"elenen {len(elenen)} mesajın {sum(o['banlandi'] for o in elenen)} tanesi banlı")
        ornekler = [o for o in ornekler if o["_gruplar"]]
    atlanan = [o for o in tumu if GUVENILIR_ROZET & set(o["rozetler"])]
    print(f"güvenilir rozetli {len(atlanan)} örnek puanlanmadı ({sum(o['banlandi'] for o in atlanan)} tanesi banlı)")
    banli = sum(o["banlandi"] for o in ornekler)
    karakter = sum(len(istek(g, s)) for s, g in gruplar(ornekler))
    tahmini_girdi = karakter // 3 + len(SISTEM) // 3 * (len(ornekler) // GRUP + 1)
    tahmini_cikti = len(ornekler) * 40
    print(f"{len(ornekler)} örnek ({banli} banlanan), {len(ornekler) // GRUP + 1} istek")
    print(f"tahmini token: girdi ~{tahmini_girdi:,}, çıktı ~{tahmini_cikti:,} | "
          f"tahmini maliyet ~${(tahmini_girdi * FIYAT['girdi'] + tahmini_cikti * FIYAT['cikti']) / 1e6:.4f}")
    if args.kuru:
        print("Kuru çalışma: API'ye istek gönderilmedi. İlk istek örneği:")
        print(istek(ornekler[:2], 0))
        return

    key = os.environ.get("MAGNETOSPHERE_HAIKU_KEY")
    if not key:
        sys.exit("MAGNETOSPHERE_HAIKU_KEY ortam değişkeni tanımlı değil.")
    import anthropic
    client = anthropic.Anthropic(api_key=key)
    detay = [None] * len(ornekler)
    usage = {"girdi": 0, "cikti": 0, "onbellek_yaz": 0, "onbellek_oku": 0}
    reddedilen = 0
    for start, grup in gruplar(ornekler):
        if maliyet(usage) > args.azami_dolar:
            print(f"Azami tutar (${args.azami_dolar}) aşıldı, durduruldu.")
            break
        sonuclar, u, reddedildi = sor(client, [{"i": start + n, **o} for n, o in enumerate(grup)])
        for k in usage:
            usage[k] += u[k]
        if reddedildi:
            reddedilen += len(grup)
            print(f"grup {start}: model yanıt vermeyi reddetti")
            continue
        if not sonuclar:
            print(f"grup {start}: yanıt okunamadı")
        for i, r in sonuclar.items():
            if start <= i < start + len(grup):
                r["guven"] = max(0, min(100, int(r.get("guven", 50))))
                r["etiketler"] = etiketle(r.get("etiketler"), ornekler[i]["metin"],
                                          ornekler[i]["_gruplar"] if args.karma else None, r["guven"])
                detay[i] = r
        print(f"{min(start + GRUP, len(ornekler))}/{len(ornekler)} | ${maliyet(usage):.4f}", end="\r")
    print()
    # Süzgecin elediği mesajlar Haiku'ya gitmedi: etiketsiz (normal) sayılır.
    ornekler = ornekler + elenen
    detay = detay + [{"etiketler": [], "guven": 100, "gerekce": "ön süzgeç: aday değil"} for _ in elenen]
    for o in ornekler:
        o.pop("_gruplar", None)
    katman, sayac, regex = olc(ornekler, detay)
    print(f"maliyet: ${maliyet(usage):.4f} | token: {usage} | puanlanamayan: {detay.count(None)} (reddedilen {reddedilen})")
    print("katman          | işaretlenen | banlı yakalanan | banlanmamış işaret | kaçırılan banlı | kesinlik | duyarlılık")
    for k in katman:
        print(f"{k['katman']} {k['ad']:<13} | {k['isaretlenen']:>11} | {k['banli_yakalanan']:>15} | "
              f"{k['banlanmamis_isaret']:>18} | {k['kacirilan_banli']:>15} | {k['kesinlik']:>8} | {k['duyarlilik']:>10}")
    print(f"etiket sayıları: {dict(sayac.most_common())}")
    print(f"karşılaştırma, yalnız ön süzgeç (spam): {regex}")
    tum = [{"metin": o["metin"], "banlandi": o["banlandi"], "ban_turu": o["ban_turu"], **(d or {})}
           for o, d in zip(ornekler, detay)]
    out = f"sonuc-{time.strftime('%Y%m%d-%H%M%S')}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"model": MODEL, "istem": SURUM, "ornek": len(ornekler), "maliyet_dolar": maliyet(usage),
                   "token": usage, "katmanlar": katman, "etiket_sayilari": dict(sayac), "bahis_kalibi": regex,
                   "sonuclar": tum}, f, ensure_ascii=False, indent=2)
    print(f"ayrıntılar: {out}")


if __name__ == "__main__":
    main()
