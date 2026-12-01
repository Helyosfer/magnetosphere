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

[ "$(id -u)" = 0 ] || { echo "root olarak çalıştırın." >&2; exit 1; }
[ -f "$ENV" ] || { echo "$ENV bulunamadı." >&2; exit 1; }

write_env() {   # $1: yeni satır (boşsa değişken kaldırılır)
    local tmp
    tmp=$(mktemp "$(dirname "$ENV")/.env.XXXXXX")
    chmod 600 "$tmp"
    grep -v "^${NAME}=" "$ENV" > "$tmp" || true
    [ -n "$1" ] && printf '%s\n' "$1" >> "$tmp"
    chown --reference="$ENV" "$tmp"
    mv "$tmp" "$ENV"
    chmod 600 "$ENV"
}

if [ "${1:-}" = "--sil" ]; then
    write_env ""
    echo "Anahtar .env dosyasından kaldırıldı."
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
echo "Anahtar doğrulandı ve $ENV dosyasına yazıldı (izin 600)."
