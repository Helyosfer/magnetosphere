"""Magnetosphere büyüme istatistikleri: haftalık, aylık ve üç aylık özet, bir önceki döneme göre değişimle.

Sunucuda:  python3 tools/istatistik.py /opt/magnetosphere/data/crossban.db
Seçenekler: --json (makinenin okuyacağı çıktı), --hafta N, --ay N, --ceyrek N (gösterilecek dönem sayısı)

Kaynak `daily_stats` tablosudur; yalnızca toplam sayılar içerir. Veritabanı salt okunur açılır.
"""
import argparse
import datetime as dt
import json
import sqlite3

FLOW = {   # dönem içindeki günlerin toplamı
    "ban": "Atılan ban",
    "ban_kaldirma": "Kaldırılan ban",
    "kick_bani": "Ekip kanallarında Kick'ten atılan ban",
    "yeni_kullanici": "Yeni kullanıcı",
    "yeni_ekip": "Yeni ekip",
    "ekibe_katilim": "Ekibe katılan üye",
    "eklenen_kanal": "Eklenen kanal",
    "toplu_yukleme": "Toplu yükleme",
    "siraya_eklenen": "Sıraya eklenen ad",
    "silinen_ekip": "Silinen ekip",
    "silinen_ban": "Silinen ban kaydı",
    "sohbet_mesaji": "Toplanan sohbet mesajı",
}
STATE = {  # dönemin son günündeki değer
    "durum_kullanici": "Toplam kullanıcı",
    "durum_ekip": "Toplam ekip",
    "durum_cok_uyeli_ekip": "Birden çok üyeli ekip",
    "durum_kanal": "Toplam kanal",
    "durum_aktif_kullanici_7g": "Aktif kullanıcı (7 gün)",
    "durum_ban_atan_ekip_7g": "Ban atan ekip (7 gün)",
    "durum_kayitli_ban": "Kayıtlı ban",
}
MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def week_start(d):
    return d - dt.timedelta(days=d.weekday())


def month_start(d):
    return d.replace(day=1)


def quarter_start(d):
    return d.replace(month=(d.month - 1) // 3 * 3 + 1, day=1)


def name(kind, start):
    if kind == "hafta":
        end = start + dt.timedelta(days=6)
        return f"{start.day} {MONTHS[start.month - 1]} – {end.day} {MONTHS[end.month - 1]}"
    if kind == "ay":
        return f"{MONTHS[start.month - 1]} {start.year}"
    return f"{start.year} Ç{(start.month - 1) // 3 + 1}"


def summarize(rows, kind, count, today):
    """rows: {gün: {metrik: değer}} -> son `count` dönemin özeti (eskiden yeniye)."""
    first = {"hafta": week_start, "ay": month_start, "ceyrek": quarter_start}[kind]
    periods = {}
    for day in sorted(rows):
        periods.setdefault(first(day), []).append(day)
    starts = sorted(s for s in periods if s <= today)[-count - 1:]   # bir öncekiyle kıyas için fazladan bir dönem
    out = []
    for start in starts:
        days = periods[start]
        flow = {m: sum(rows[d].get(m, 0) for d in days) for m in FLOW}
        state = {}
        for m in STATE:
            known = [d for d in days if m in rows[d]]
            if known:
                state[m] = rows[max(known)][m]
        out.append({"donem": name(kind, start), "baslangic": start.isoformat(), "gun": len(days),
                    "toplam": flow, "durum": state})
    for prev, cur in zip(out, out[1:]):
        cur["degisim"] = {}
        for group in ("toplam", "durum"):
            for m, v in cur[group].items():
                before = prev[group].get(m)
                if before:
                    cur["degisim"][m] = round((v - before) / before * 100, 1)
    return out[1:] if len(out) > count else out


def table(title, periods):
    lines = [f"\n== {title} =="]
    if not periods:
        return lines + ["(henüz veri yok)"]
    labels = {**FLOW, **STATE}
    shown = [m for m in [*FLOW, *STATE]
             if any(p["toplam"].get(m) or p["durum"].get(m) for p in periods)]
    width = max(len(labels[m]) for m in shown)
    lines.append(" " * (width + 2) + "".join(f"{p['donem']:>22}" for p in periods))
    for m in shown:
        cells = []
        for p in periods:
            v = p["toplam"].get(m) if m in FLOW else p["durum"].get(m)
            change = p.get("degisim", {}).get(m)
            text = "-" if v is None else f"{v:,}".replace(",", ".")
            if change is not None:
                text += f" ({'+' if change >= 0 else ''}{change:g}%)"
            cells.append(f"{text:>22}")
        lines.append(f"{labels[m]:<{width}}  " + "".join(cells))
    lines.append(f"Not: son dönem ({periods[-1]['donem']}) henüz bitmemiş olabilir; kıyas o güne kadarki sayılarla.")
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db", help="veritabanı dosyası (ör. /opt/magnetosphere/data/crossban.db)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--hafta", type=int, default=8)
    ap.add_argument("--ay", type=int, default=6)
    ap.add_argument("--ceyrek", type=int, default=4)
    args = ap.parse_args()
    db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    rows = {}
    for day, metric, value in db.execute("SELECT day, metric, value FROM daily_stats"):
        rows.setdefault(dt.date.fromisoformat(day), {})[metric] = value
    today = dt.datetime.now(dt.timezone.utc).date()
    report = {"haftalik": summarize(rows, "hafta", args.hafta, today),
              "aylik": summarize(rows, "ay", args.ay, today),
              "uc_aylik": summarize(rows, "ceyrek", args.ceyrek, today)}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    lines = [f"Magnetosphere istatistikleri ({today.isoformat()} itibarıyla; parantez içi: bir önceki döneme göre değişim)"]
    lines += table("Haftalık", report["haftalik"])
    lines += table("Aylık", report["aylik"])
    lines += table("Üç aylık", report["uc_aylik"])
    print("\n".join(lines))


if __name__ == "__main__":
    main()
