#!/bin/bash
# Haiku API anahtarını sunucuda Magnetosphere'in .env dosyasına yazar (root olarak, etkileşimli).
#
#   ssh -t root@SUNUCU magnetosphere-haiku-anahtar          # anahtarı gir ya da değiştir
#   ssh -t root@SUNUCU magnetosphere-haiku-anahtar --sil    # anahtarı kaldır
#
# Anahtar gizli girişle alınır; ekrana, komut satırına ya da kabuk geçmişine yazılmaz. Önce Anthropic'e ücretsiz
# bir istekle doğrulanır, sonra MAGNETOSPHERE_HAIKU_KEY olarak yazılır. ANTHROPIC_API_KEY kullanılmaz: o değişken
# bu makinede Claude Code çalıştırılırsa onun kullanımını da API kredisinden düşer.
# Servis yeniden başlatılmaz; anahtarı kullanan bir özellik açıldığında yeniden başlatma gerekir.
set -euo pipefail
ENV=${MAGNETOSPHERE_ENV:-/opt/magnetosphere/app/server/.env}
NAME=MAGNETOSPHERE_HAIKU_KEY

DIR=$(dirname "$ENV")

die() { echo "$1" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "root olarak çalıştırın."
# .env'nin klasörü çoğu kurulumda root'a ait değildir. Klasörün sahibi .env'yi ya da klasörü bir bağlantıyla
# değiştirirse root başka bir dosyayı okur ya da üzerine yazardı; bağlantı görülürse hiçbir şey yapılmaz.
no_links() {
    [ ! -L "$ENV" ] && [ ! -L "$DIR" ] || die "$ENV ya da klasörü bir sembolik bağlantı; işlem yapılmadı."
}
no_links
[ -f "$ENV" ] || die "$ENV bulunamadı."

TMP= BAK=
trap 'rm -f -- ${TMP:+"$TMP"} ${BAK:+"$BAK"}' EXIT

# Klasörde yeni bir geçici dosya oluşturur (mktemp: 0600, O_EXCL), $1 numaralı tanıtıcıya açar ve adını $2
# değişkenine yazar. Dosya kırpılmadan (>>) açılır ve açılan şeyin gerçekten mktemp'in boş dosyası olduğu
# doğrulanır: araya bir bağlantı konduysa hedefe tek bayt yazılmadan çıkılır. Sonraki bütün yazma, chown ve
# chmod adla değil bu tanıtıcıyla (/proc/$$/fd) yapılır.
open_tmp() {
    local fd=$1 name
    name=$(mktemp "$DIR/.env.XXXXXX")
    printf -v "$2" '%s' "$name"
    eval "exec $fd>>\"\$name\""
    if [ -L "$name" ] || [ ! -f "/proc/$$/fd/$fd" ] || [ ! "$name" -ef "/proc/$$/fd/$fd" ] \
        || [ "$(stat -L -c '%u %h %s' "/proc/$$/fd/$fd")" != "0 1 0" ]; then
        die "Geçici dosya oluşturulurken değiştirildi; işlem yapılmadı."
    fi
}

write_env() {   # $1: yeni satır (boşsa değişken kaldırılır)
    local src=/proc/$$/fd/4 new=/proc/$$/fd/3 bak=/proc/$$/fd/5 rc=0
    no_links
    # .env bir kez açılır; içerik, sahip ve izin hep bu açık dosyadan okunur (ad sonradan değiştirilse de).
    exec 4< "$ENV"
    if [ -L "$ENV" ] || [ ! -f "$src" ] || [ ! "$ENV" -ef "$src" ]; then
        die "$ENV okunurken değiştirildi; işlem yapılmadı."
    fi
    open_tmp 5 BAK
    open_tmp 3 TMP

    # Önce yedek: aşağıdaki adımlardan biri yarıda kalırsa öteki gizli ayarlar kaybolmaz (.env.bak: root, 0600).
    cat "$src" >&5
    # Değişkenin eski satırları atılır. Sunucunun load_dotenv'i adın çevresindeki boşlukları yok sayar, burada da
    # öyle eşleşir. grep'in 1 dönmesi (hiç satır kalmadı) olağandır; 2 okuma hatasıdır ve .env'ye dokunulmaz.
    grep -Ev "^[[:space:]]*${NAME}[[:space:]]*=" "$src" >&3 || rc=$?
    [ "$rc" -le 1 ] || die "$ENV okunamadı (grep $rc); dosya değiştirilmedi."
    [ -z "$1" ] || printf '%s\n' "$1" >&3

    # Sahip ve izin eski dosyadan alınır (sunucu grup izniyle okuyorsa bozulmasın); izin en fazla 640 olur.
    MODE=$(printf '%o' $(( 0$(stat -L -c %a "$src") & 0640 )))
    chown "$(stat -L -c %u:%g "$src")" "$new"
    chmod "$MODE" "$new"

    no_links
    if [ ! "$TMP" -ef "$new" ] || [ ! "$BAK" -ef "$bak" ]; then
        die "Geçici dosya değiştirildi; $ENV olduğu gibi bırakıldı."
    fi
    # mv -T: hedef bir bağlantı ya da klasör olsa da içine girilmez, adın kendisi değiştirilir (aynı klasörde atomik).
    mv -T -- "$BAK" "$ENV.bak"; BAK=
    mv -T -- "$TMP" "$ENV"; TMP=
    exec 3>&- 4<&- 5>&-
    # Kalan sınır: yolun üst klasörlerinden biri root dışında birine aitse o kişi bütün klasörü değiştirebilir;
    # klasörün sahibi de .env'yi her zaman kendi dosyasıyla değiştirebilir. Bunlar zaten onun yetkisindedir;
    # burada önlenen, root'un bu sırada başka bir dosyayı okuması ya da üzerine yazmasıdır.
}

if [ "${1:-}" = "--sil" ]; then
    write_env ""
    echo "Anahtar .env dosyasından kaldırıldı (önceki hâli $ENV.bak; içinde eski anahtar durur, gerekmiyorsa silin)."
    exit 0
fi

read -rsp "Haiku API anahtari (yazdiklarin gorunmez): " KEY
echo
KEY=$(printf '%s' "$KEY" | tr -d '[:space:]')
case "$KEY" in
    sk-ant-*) ;;
    *) echo "Bu bir Anthropic API anahtarına benzemiyor (sk-ant- ile başlamalı). Kaydedilmedi." >&2; exit 1 ;;
esac
# Anahtar curl'e komut satırından değil, standart girdiden başlık olarak verilir (ps çıktısında görünmez).
STATUS=$(printf 'x-api-key: %s\nanthropic-version: 2023-06-01\n' "$KEY" |
    curl -s -o /dev/null -w '%{http_code}' -H @- "https://api.anthropic.com/v1/models?limit=1" || true)
if [ "$STATUS" != "200" ]; then
    echo "Anthropic anahtarı kabul etmedi (HTTP $STATUS). Kaydedilmedi." >&2
    exit 1
fi
write_env "${NAME}=${KEY}"
unset KEY
echo "Anahtar doğrulandı ve $ENV dosyasına yazıldı (izin $MODE; önceki hâli $ENV.bak)."
