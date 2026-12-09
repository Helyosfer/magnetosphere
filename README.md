<div align="center">

<sub>[Türkçe](README.md) · [English](README.en.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [العربية](README.ar.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Bahasa Indonesia](README.id.md) · [Русский](README.ru.md)</sub>

<img src="store/tanitim-buyuk-1400x560.png" alt="Magnetosphere: Kick mod ekipleri için ortak ban listesi" width="100%">

**Kick moderatörleri ve mod ekipleri için ortak ban listesi.**<br>
Bir kullanıcıyı moderatörü olduğun tüm kanallarda tek seferde banla.

[![Chrome Web Store](https://img.shields.io/chrome-web-store/v/kjbbjooackbcfeeoolkfpmdbkomjiflh?label=Chrome%20Web%20Store&style=flat-square&color=5eead4)](https://chromewebstore.google.com/detail/magnetosphere/kjbbjooackbcfeeoolkfpmdbkomjiflh)
[![Firefox Add-ons](https://img.shields.io/badge/Firefox-Add--ons-5eead4?style=flat-square&logo=firefoxbrowser&logoColor=white)](https://addons.mozilla.org/firefox/addon/magnetosphere/)
[![Lisans: GPL-3.0](https://img.shields.io/badge/lisans-GPL--3.0-38bdf8?style=flat-square)](LICENSE)
![Manifest V3](https://img.shields.io/badge/chrome-Manifest%20V3-5eead4?style=flat-square)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-38bdf8?style=flat-square)

[Ekran görüntüleri](#ekran-görüntüleri) ·
[Özellikler](#özellikler) ·
[Başlarken](#başlarken) ·
[Roller](#roller-ve-yetkiler) ·
[Nasıl çalışır](#nasıl-çalışır) ·
[Kendi sunucun](#kendi-sunucunu-kurmak) ·
[Güvenlik](#güvenlik) ·
[Geliştirme](#geliştirme)

</div>

<br>

Birden fazla kanalda moderatörlük yapıyorsan bir trolü ya da spam botunu her kanalda ayrı ayrı banlaman
gerekir. Magnetosphere bunu tek adıma indirir: kullanıcı adını bir kez yazarsın (ya da binlerce adı bir
dosyadan yüklersin), ban listendeki bütün kanallara uygulanır. Kimin kimi, ne zaman ve neden banladığı da
kaydedilir.

**Tek başına** kullanabilirsin: kimseyi davet etmeden moderatörü olduğun kanalları ekler ve ban atarsın.
**Ekip olarak** kullanırsan şunlar da gelir:

- Herkes aynı ban listesini görür.
- Bir kişinin attığı ban, ekibin bütün kanallarına uygulanır.
- Ekipteki bir yayıncı yetkisini paylaşırsa, o kanalda moderatör olmayan üyelerin banları da orada geçerli olur.

Adını, Dünya'yı güneş rüzgârına karşı koruyan manyetik kalkandan (manyetosfer) alır.

> Magnetosphere bağımsız bir projedir; Kick ile bağlantılı ya da Kick tarafından onaylanmış değildir.

## Ekran görüntüleri

| | |
|:-:|:-:|
| <img src="store/ekran-1-banla.png" alt="Banla sekmesi: kullanıcı adları, sebep ve süre" width="420"> | <img src="store/ekran-5-sagtik.png" alt="Sağ tık: kullanıcı kartındaki ada sağ tıklayıp bütün kanallarda banlama" width="420"> |
| **Banla:** adları yaz, sebep ve süre seç; ban tüm kanallara birden gider. | **Sağ tık:** sohbette kullanıcının kartını aç, adına sağ tıkla; panel o adla açılır. |
| <img src="store/ekran-2-liste.png" alt="Liste sekmesi: aktif banlar ve her kanaldaki sonuç" width="420"> | <img src="store/ekran-3-sira.png" alt="Sıra: uzun listelerin arka planda işlenmesi" width="420"> |
| **Liste:** aktif banlar; kim kimi neden banladı, ban hangi kanallarda uygulandı. | **Sıra:** binlerce ad arka planda işlenir; panel kapansa da devam eder. |
| <img src="store/ekran-4-ekip.png" alt="Ekip sekmesi: kanallar, yayıncı yetkisi ve roller" width="420"> | |
| **Ekip:** kanallar, yayıncı yetkisi paylaşımı, üyeler ve rolleri. | |

## Özellikler

| | |
|---|---|
| **Birden çok kanalda tek seferde ban** | Kalıcı ban ya da 10 dakika, 1 saat, 1 gün veya 7 günlük uzaklaştırma; bütün kanallara aynı anda uygulanır. |
| **Kanal seçimi** | Ekipte birden çok kanal varken **Banla** ve **Ban kaldır** işlemlerinde kanallar seçilir: **Tümü**, **Sadece benimki** ya da **Seç…** ile işaretlenen kanallar. Seçim yalnızca o işlem içindir; işlem yapılınca **Tümü**'ne döner. Banı yalnızca bazı kanallardan kaldırınca kayıt, ban sürdüğü kanallarda aktif kalır; kaldırılan kanal kartta gri görünür ve **Tekrar dene** oraya yeniden ban atmaz. Moderatör olmadığın bir kanalda kaldırma hata verdiği için, yalnızca yetkin olan kanalı seçmek temiz bir sonuç verir. Uzun listelerde kanallar sıraya girerken sabitlenir: liste işlenirken ekibe eklenen kanal kalan adlara uygulanmaz. |
| **Toplu ban, içe ve dışa aktarma** | Adları yapıştır ya da `.txt`, `.csv`, `.json` dosyası yükle (tek seferde 6.000 ada kadar). CSV dosyalarında yalnızca ilk sütun okunur, başlık satırı atlanır. **Liste > Dışa aktar**, ekibin bütün kalıcı banlarını her satırda bir kullanıcı adı olan bir `.txt` dosyası olarak indirir; dosya başka bir ekibe olduğu gibi yüklenebilir. |
| **Arka plan sırası** | Uzun listeler sunucuda sıraya alınır; panel ya da tarayıcı kapansa da banlar atılmaya devam eder. İlerleme, bulunamayan adlar ve iptal panelden yönetilir. |
| **Kick'in istek sınırına uyum** | İstek hızı kendiliğinden ayarlanır. Kick istekleri yavaşlatırsa hiçbir ad kaybolmaz, sıraya geri döner. |
| **Ortak liste ve geçmiş** | Her banı kimin, ne zaman ve neden attığı, banın hangi kanallarda uygulandığı; kullanıcı adına ya da sebebe göre arama. **Liste** kalıcı banları ve süren uzaklaştırmaları, **Geçmiş** kaldırılan banları ve süresi dolan uzaklaştırmaları gösterir; geçmişi yalnızca ekip sahibi onay vererek silebilir. |
| **Tekrar dene ve geri al** | Uygulanamadığı kanallarda banı yeniden dener; banı tek tıkla bütün kanallardan kaldırır. |
| **Adıyla ban kaldırma** | **Banla > Ban kaldır** ile kullanıcı adını yaz; ban ekibin bütün kanallarından kaldırılır. Kick'te elle ya da Magnetosphere'den önce atılmış, listede olmayan banlar da kaldırılır ve kaldırma işlemi listeye kaydedilir. 10'dan uzun listeler (dosyadan da yüklenebilir) toplu ban gibi sıraya alınır. |
| **Sağ tık kısayolu** | kick.com'da sohbette kullanıcının kartını aç, kartındaki adına sağ tıkla ve "Ekibin tüm kanallarında banla"yı seç. Panel o adla açılır. |
| **Tek başına ya da ekiple** | Giriş yapan herkes tek tıkla kendi kanal listesini kurar; isterse davet bağlantısı ya da koduyla başkalarını da ekibe alır. Bağlantıyı açan kişi eklentiyi kurup tek tıkla katılır. |
| **Roller** | Sahip, yönetici, moderatör ve izleyici. Davetle katılanların hangi rolle başlayacağı seçilebilir. |
| **Yayıncı yetkisi paylaşımı** | Ekipteki bir yayıncı isterse kendi kanalındaki ban yetkisini ekibin kullanımına açar; bu kararı yalnızca kendisi verir. |
| **Yanlış ban koruması** | Ekipte ban yetkisi olan üyeler ve ekipteki yayıncılar banlanamaz. |
| **Hesap ve ekip yönetimi** | Ekipten ayrılma, sahipliği devretme, ekibi ve hesabı silme; hepsi panelden. |
| **Otomatik çapraz ban** | Ekip kanallarından birinde Kick'te atılan ban, ekibin diğer kanallarına da uygulanabilir. Varsayılan olarak açıktır; banların taşınması için en az bir üyenin Ekip sekmesinden kendi yetkisini açması gerekir. Ekip sahibi kapatabilir. |
| **Tema seçimi** | Ayarlar'dan Sade ya da Aurora temasını seçebilirsin. |
| **9 dil** | Türkçe, İngilizce, Almanca, İspanyolca, Fransızca, Endonezce, Portekizce, Rusça ve Arapça. Panel tarayıcının diliyle açılır; tarayıcının dili bunlardan biri değilse İngilizce. Başlıktaki dişliyle açılan **Ayarlar**'dan değiştirilebilir; Arapçada panel sağdan sola dizilir. Sunucunun hata mesajları ve davet sayfası da seçilen dilde gelir. |

## Başlarken

<a href="https://chromewebstore.google.com/detail/magnetosphere/kjbbjooackbcfeeoolkfpmdbkomjiflh"><img src="store/tanitim-kucuk-440x280.png" alt="Magnetosphere'i Chrome Web Store'dan kur" width="300" align="right"></a>

1. **Kur.** Uzantıyı [Chrome Web Store'dan](https://chromewebstore.google.com/detail/magnetosphere/kjbbjooackbcfeeoolkfpmdbkomjiflh)
   ekle. Chrome, Edge ve Brave gibi Chromium tabanlı tarayıcılarda çalışır; Firefox sürümü [Firefox Eklentileri'nde](https://addons.mozilla.org/firefox/addon/magnetosphere/).
2. **Giriş yap.** Magnetosphere simgesine tıkla ve **Kick ile giriş yap**'a bas. Giriş Kick'in kendi
   sayfasında yapılır; uzantı şifreni görmez.
3. **Başla.** **Tek başıma başla**'ya bas; kendi kanalın listeye kendiliğinden eklenir. Bir ekibe davet
   edildiysen onun yerine davet kodunu yapıştır.
4. **Kanalları ekle.** **Ekip** sekmesinden moderatörü olduğun kanalları adıyla ya da `kick.com/kanal`
   bağlantısıyla ekle.
5. **Banla.** **Banla** sekmesine kullanıcı adlarını yaz ya da **Dosyadan yükle** ile liste seç. 10 addan
   uzun listeler sıraya alınır ve arka planda işlenir.
6. **Takip et.** **Liste** sekmesi aktif banların kanal kanal sonucunu gösterir; kaldırılan banlar ve süresi
   dolan uzaklaştırmalar **Geçmiş** sekmesine geçer. Banı buradan kaldırabilir ya da
   uygulanamadığı kanallarda yeniden deneyebilirsin.
7. **Eski banları kaldır.** Listede olmayan bir ban (Kick'te elle ya da Magnetosphere'den önce atılmış) için
   **Banla** sekmesinde **Ban kaldır**'ı seç ve kullanıcı adını yaz; ban ekibin bütün kanallarından kalkar.
   Uzun listeler burada da sıraya alınır.

Ekip kurmak istersen **Ekip** sekmesinde **Davet bağlantısını kopyala**'ya bas ve bağlantıyı modlarına
gönder. Açan kişi eklentiyi kurar, sayfadaki **Ekibe katıl**'a basar ve panelde ekibin adını ve sahibini görüp
onay verir. Bağlantı telefonda ya da Chrome ve Firefox dışında bir tarayıcıda açılırsa sayfa onu bilgisayardaki Chrome ya da
Firefox'ta açmayı söyler. Bağlantı yerine kodu da paylaşabilirsin. Katılanlar aynı kanal listesini ve ban listesini kullanır.

Davet kodu bağlantının `#` işaretinden sonraki kısmındadır; tarayıcı bu kısmı sunucuya göndermez, kod
sunucu ya da Cloudflare günlüklerine düşmez. Sayfa kodu eklentiye Chrome'un `externally_connectable`
özelliğiyle verir; bu özellik yeni bir izin istemez.
Firefox'ta bu özellik olmadığı için kodu, yalnızca davet sayfasında çalışan küçük bir betik eklentiye iletir. Firefox'ta sayfadaki kurulum düğmesi Firefox Eklentileri'ne gider.

<br clear="right">

## Roller ve yetkiler

| | İzleyici | Moderatör | Yönetici | Sahip |
|---|:-:|:-:|:-:|:-:|
| Ortak listeyi görme ve dışa aktarma | ✓ | ✓ | ✓ | ✓ |
| Ban atma, tekrar deneme, liste yükleme | | ✓ | ✓ | ✓ |
| Kendi attığı banı kaldırma | | ✓ | ✓ | ✓ |
| Listede olmayan (Kick'te elle atılmış) banı adıyla kaldırma | | ✓ | ✓ | ✓ |
| Başkasının attığı banı kaldırma | | | ✓ | ✓ |
| Kanal ekleme ve kaldırma | | | ✓ | ✓ |
| Geçmişi silme | | | | ✓ |
| Davet kodunu görme ve yenileme | | | ✓ | ✓ |
| Kendinden düşük yetkili üyeyi çıkarma | | | ✓ | ✓ |
| Rol verme, katılanların başlangıç rolü | | | | ✓ |
| Sahipliği devretme, ekibi silme | | | | ✓ |

Davetle katılanlar varsayılan olarak moderatör olur; sahip bunu "izleyici olarak başlar" yapabilir.
Sahip dışındaki herkes ekipten istediği an ayrılabilir.

**Ban kaldır** ile adı yazılan kullanıcının listede başka bir üyenin attığı aktif bir banı varsa, liste
kuralı geçerlidir: o banı yalnızca sahip ve yöneticiler kaldırabilir.

**Geçmişi sil**'i yalnızca ekip sahibi kullanabilir. Kaldırılan banları ve süresi dolan uzaklaştırmaları
ekibin herkesi için kalıcı olarak siler; Kick'teki banlara dokunmaz. Kaldırması Kick'in istek sınırı gibi
geçici bir sebeple bir kanalda yarım kalan ban Geçmiş'e düşmez: kişi o kanalda hâlâ banlı olduğu için Liste'de
**Kaldırma yarım kaldı** etiketiyle kalır. **Kaldırmayı tekrar dene** ile tamamlanınca Geçmiş'e geçer.

### Yayıncı yetkisi paylaşımı

Bir ban her kanalda önce banı atan kişinin **kendi moderatör yetkisiyle** denenir. Kanalın yayıncısı
ekipteyse ve **Ekip > Yayıncı yetkin** altındaki paylaşımı açtıysa, moderatörün yetkisi yetmediğinde ban
yayıncının yetkisiyle uygulanır.

- Paylaşım herkes için kapalı başlar; ekibi kuran da kendi kanalı için kendisi açar. (0.15.1 öncesinde
  kurulmuş ekiplerde kuranın paylaşımı açıktır; istersen kapat.)
- Yalnızca yayıncının kendisi açıp kapatabilir; davet koduyla bir ekibe katılmak tek başına bu yetkiyi vermez.
- Moderatörü olmadığın ve yayıncısı yetkisini paylaşmayan bir kanalda ban uygulanmaz; listede o kanal kırmızı görünür.
- Ekibe kanal eklemek için o kanalda Kick moderatörü olman, kanalın senin olması ya da yayıncısının ekipte
  olması gerekir (0.15.1). Yayıncının kanalını eklemek istiyorsan önce yayıncı ekibe katılsın.

## Nasıl çalışır

```
   Chrome uzantısı               Sunucu                    Kick
┌──────────────────┐      ┌──────────────────┐      ┌──────────────────┐
│ Moderatörün      │ ───▶ │ Ekipler, roller  │ ───▶ │ Resmi API        │
│ kullandığı       │      │ Ortak liste      │      │ (OAuth 2.1 ve    │
│ panel            │ ◀─── │ Sıra ve işçiler  │ ◀─── │  moderasyon)     │
└──────────────────┘      └──────────────────┘      └──────────────────┘
```

| Parça | Ne yapar |
|---|---|
| [`extension/`](extension) | Chrome ve Firefox uzantısı (Manifest V3). Kullanıcının gördüğü arayüz; kendi başına hiçbir Kick isteği atmaz ve Kick şifreni ya da token'ını görmez. |
| [`server/`](server) | Python sunucusu (3.10+). Ekipleri, rolleri, ortak listeyi, sırayı ve Kick oturumlarını tutar; banları Kick'in [resmi API'si](https://docs.kick.com/apis/moderation) üzerinden atar. |
| [`store/`](store) | Chrome Web Store ve Firefox Eklentileri metinleri ve görselleri. |
| [`tools/`](tools) | Mağaza paketlerini üreten betik ve sunucu bakım araçları. |
| [`docs/`](docs) | Gizlilik politikası. |

Kick'in OAuth akışı bir Client Secret istediği için sunucu şarttır; Secret uzantının içine konamaz.
Sunucu Python standart kütüphanesiyle çalışır; token şifrelemesi için `cryptography` paketi gerekir
(isteğe bağlı sohbet denetimi açıksa `anthropic` de). Veriler tek bir SQLite dosyasında durur.

Mağazadaki uzantı varsayılan olarak `magnetosphere.helyosfer.me` sunucusunu kullanır; giriş yapan herkes
orada ekip kurabilir. İstersen aşağıdaki adımlarla kendi sunucunu kurup uzantıyı ona bağlayabilirsin.

## Kendi sunucunu kurmak

Önce kendi bilgisayarında denemek için 1–3. adımlar yeterlidir; herkesin kullanacağı kalıcı kurulum için
[Sunucuyu internete açmak](#sunucuyu-internete-açmak) bölümüne geç.

### 1. Kick uygulaması

[kick.com/settings/developer](https://kick.com/settings/developer) adresinden bir uygulama oluştur
(hesapta iki adımlı doğrulama açık olmalı). Uygulama adında boşluk kullanılamaz.

| Alan | Değer |
|---|---|
| Redirect URL | `http://localhost:8787/auth/callback` (yerel deneme) ya da `https://<alan-adın>/auth/callback` |
| Scopes | Read user information, Read channel information, Execute moderation actions for moderators |

### 2. Sunucu

```bash
cd server
pip install -r requirements.txt
cp .env.example .env
```

`.env` dosyasını doldur:

- `KICK_CLIENT_ID` ve `KICK_CLIENT_SECRET`: Kick'in verdiği değerler.
- `TOKEN_ENCRYPTION_KEY`: aşağıdaki komutla üretilen anahtar.

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Sonra sunucuyu başlat:

```bash
python app.py
```

Sunucu `http://localhost:8787` adresinde dinler. Eksik bir güvenlik ayarı varsa açılışta uyarı yazar.
Çalıştığını `http://localhost:8787/health` adresinden görebilirsin.

### 3. Uzantı

1. Chrome'da `chrome://extensions` sayfasını aç ve **Geliştirici modu**'nu etkinleştir.
2. **Paketlenmemiş öğe yükle** ile `extension` klasörünü seç.
3. Magnetosphere simgesine tıkla, **Gelişmiş: kendi sunucunu kullan** alanına sunucunun adresini yaz
   (yerel deneme için `http://localhost:8787`) ve **Kick ile giriş yap**'a bas.

Ekibindeki herkesin adresi elle girmesini istemiyorsan `extension/server-url.js` içindeki `DEFAULT_SERVER`
değerini kendi adresinle değiştirip klasörü öyle dağıt. Davet bağlantılarının eklentiye ulaşması için
aynı adresi `manifest.json` içindeki `externally_connectable.matches` listesine ve `background.js` içindeki
`INVITE_ORIGINS` listesine de ekle. Eklemezsen panelde **Davet bağlantısını kopyala** düğmesi görünmez; kod
yine kopyalanıp paylaşılabilir. Düğme sunucu 0.12.0 ya da daha yeniyse görünür.

Elle yüklenen uzantının kimliği `manifest.json` içindeki anahtarla sabitlenmiştir
(`flmfmniipeobbaoahmbdkjnblbegalob`); her bilgisayarda aynı çıkar. Sunucu yalnızca
`ALLOWED_EXTENSION_IDS` listesindeki kimlikleri kabul eder. Mağazadan kurulan uzantının kimliği farklıdır
(`kjbbjooackbcfeeoolkfpmdbkomjiflh`); ikisini de kabul etmek için ikisini de listeye yaz. `PUBLIC_URL`
herkese açık bir adresse sunucu bu liste boşken açılmaz; her uzantıyı bilerek kabul etmek için
`ALLOW_ANY_EXTENSION=1` yaz.

### Sunucuyu internete açmak

Ekibin kullanacağı kurulumda sunucu sürekli çalışmalı ve HTTPS arkasında olmalıdır.

1. **Ayarlar.** `.env` içinde `PUBLIC_URL=https://<alan-adın>` yap ve Kick uygulamasındaki Redirect
   URL'i `https://<alan-adın>/auth/callback` olarak güncelle. `HOST=127.0.0.1` kalsın; sunucu dışarıya
   doğrudan açılmaz. Veritabanını kodun dışında tutmak için `DB_PATH` ver.
2. **Ters vekil.** HTTPS'i bir ters vekil sağlar. [Caddy](https://caddyserver.com) ile sertifika
   kendiliğinden alınır:

   ```
   <alan-adın> {
   	reverse_proxy 127.0.0.1:8787
   }
   ```

   Giriş sınırı gerçek istemci adresini `X-Forwarded-For` başlığının son değerinden okur. Caddy bu
   başlığı varsayılan ayarla doğru yazar. nginx yazmaz ve istemcinin gönderdiği başlığı olduğu gibi
   iletir; nginx kullanıyorsan `proxy_set_header X-Forwarded-For $remote_addr;` satırını ekle. Başlık
   hiç gelmezse bütün istemciler tek bir adres sayılır ve giriş sınırı herkes için ortak olur.

   Sunucu Cloudflare arkasındaysa ters vekil ziyaretçiyi değil Cloudflare'in adresini görür ve giriş
   sınırı aynı Cloudflare sunucusundan gelen herkes için ortak olur. Gerçek adres `CF-Connecting-IP`
   başlığındadır; başlığa yalnızca Cloudflare'den gelen istekte güvenilmelidir:

   ```
   @cloudflare remote_ip <https://www.cloudflare.com/ips/ adresindeki aralıklar>
   handle @cloudflare {
   	reverse_proxy 127.0.0.1:8787 {
   		header_up X-Forwarded-For {http.request.header.CF-Connecting-IP}
   	}
   }
   handle {
   	reverse_proxy 127.0.0.1:8787
   }
   ```
3. **Servis.** Sunucuyu yetkisiz bir sistem kullanıcısıyla, systemd servisi olarak çalıştır:

   ```ini
   [Service]
   User=magnetosphere
   WorkingDirectory=/opt/magnetosphere/app/server
   ExecStart=/opt/magnetosphere/venv/bin/python app.py
   Environment=PYTHONUNBUFFERED=1
   Restart=on-failure
   NoNewPrivileges=true
   ProtectSystem=strict
   ReadWritePaths=/opt/magnetosphere/data
   ```

4. **Kimler ekip açabilir.** Varsayılan olarak giriş yapan herkes ekip kurabilir. Sunucunu yalnızca
   kendi ekibin için açıyorsan `ALLOWED_TEAM_CREATORS` ile bunu kendi Kick kullanıcı kimliğinle sınırla;
   diğerleri davet koduyla katılır.
5. **Yedek.** Veritabanı çalışırken güvenle yedeklenebilir:

   ```bash
   sqlite3 /opt/magnetosphere/data/crossban.db ".backup '/opt/backups/crossban-$(date +%F).db'"
   ```

   Yedeğin bir kopyasını sunucu dışında tut (ör. [rclone](https://rclone.org) ile bir bulut klasörüne).
   `.env` dosyasını bu yedeğin yanına koyma; şifreleme anahtarı ile veritabanı ayrı durmalı.

Sunucu açılışta eski bir veritabanını kendiliğinden yeni şemaya geçirir; güncellemeden önce yedek almak
yeterlidir.

### Sunucuyu güncellemek

Yukarıdaki kurulumda (kod `/opt/magnetosphere/app`, veritabanı `/opt/magnetosphere/data`):

```bash
# 1. Yedek
sqlite3 /opt/magnetosphere/data/crossban.db ".backup '/opt/backups/crossban-$(date +%F)-guncelleme.db'"
# 2. Kod; klasörün sahibi olarak çekilir (başka kullanıcıyla git "dubious ownership" deyip reddeder)
sudo -u "$(stat -c %U /opt/magnetosphere/app)" git -C /opt/magnetosphere/app pull
grep '^VERSION' /opt/magnetosphere/app/server/app.py   # yeni sürümü görmeden devam etme
/opt/magnetosphere/venv/bin/pip install -r /opt/magnetosphere/app/server/requirements.txt
# 3. Yeniden başlat ve kontrol et
sudo systemctl restart magnetosphere
curl -s https://<alan-adın>/health          # {"ok": true, "version": "<yeni sürüm>"}
journalctl -u magnetosphere -n 30 --no-pager
```

`/health` hâlâ eski sürümü gösteriyorsa ya `git pull` hata vermiştir ya da servis başka bir klasörden
çalışıyordur; `systemctl cat magnetosphere` ile `WorkingDirectory` değerine bak.

Gizlilik sayfasını ters vekilde statik bir dosyadan sunuyorsan (ör. `/var/www/magnetosphere/privacy.html`)
`git pull` onu güncellemez; güncellemeden sonra `docs/privacy.html` dosyasını oraya kopyala ya da ters
vekili doğrudan depodaki `docs/` klasörünü gösterecek şekilde ayarla.

Oturumlar güncellemeden etkilenmez; kimsenin yeniden giriş yapması gerekmez. Uzantının yeni sürümü yeni bir
sunucu özelliği kullanıyorsa önce sunucuyu, sonra uzantıyı güncelle; eski uzantı yeni sunucuyla çalışmaya
devam eder. Bir önceki sürüme dönmek için `git log` ile o sürümün commit'ini bul, `git checkout <commit>`
yapıp servisi yeniden başlat. 0.6.0'dan bu yana veritabanı şeması değişmedi; 0.6.x ve 0.7.x sürümleri aynı
veritabanıyla çalışır. Yedeği yalnızca veri bozulduysa, servis durdurulmuşken geri koy.

### Ayarlar

`server/.env` dosyasından okunur.

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `KICK_CLIENT_ID` | — | Kick uygulamasının Client ID'si |
| `KICK_CLIENT_SECRET` | — | Kick uygulamasının Client Secret'ı |
| `TOKEN_ENCRYPTION_KEY` | boş | Kick tokenlarını veritabanında şifreleyen anahtar. Boşsa tokenlar düz metin kalır |
| `ALLOWED_EXTENSION_IDS` | boş (hepsi) | Giriş yapmasına ve API'yi çağırmasına izin verilen uzantı kimlikleri, virgülle ayrılmış. Herkese açık sunucuda boş bırakılırsa sunucu açılmaz |
| `ALLOW_ANY_EXTENSION` | boş | `1` ise herkese açık sunucu `ALLOWED_EXTENSION_IDS` boşken de açılır ve her uzantıyı kabul eder |
| `ALLOW_PLAINTEXT_TOKENS` | boş | `1` ise herkese açık sunucu `TOKEN_ENCRYPTION_KEY` olmadan da açılır; tokenlar düz metin kalır |
| `MAX_CONNECTIONS_PER_IP` | `40` | Bir adresten aynı anda sürebilecek istek sayısı. Ters vekil gerçek adresi `X-Forwarded-For` ile iletmelidir |
| `ALLOWED_TEAM_CREATORS` | boş (herkes) | Ekip oluşturabilecek Kick kullanıcı kimlikleri, virgülle ayrılmış. Davetle katılmak her durumda açıktır |
| `PUBLIC_URL` | `http://localhost:8787` | Sunucunun dışarıdan erişilen adresi. Kick'teki Redirect URL `{PUBLIC_URL}/auth/callback` olmalı |
| `HOST` | `127.0.0.1` | Dinlenecek arayüz |
| `PORT` | `8787` | Dinlenecek port |
| `DB_PATH` | `server/crossban.db` | SQLite veritabanının yolu |
| `QUEUE_WORKERS` | `4` | Sırayı aynı anda işleyen işçi sayısı |
| `KICK_REQUESTS_PER_SECOND` | `1` | Kick API'sine başlangıç istek hızı; Kick 429 dönerse kendiliğinden düşer, sorun yoksa yükselir |
| `KICK_REQUESTS_PER_SECOND_MAX` | `5` | İstek hızının üst sınırı |

## Güvenlik

### Neler korunuyor

- **Kick tokenları şifreli saklanır.** `TOKEN_ENCRYPTION_KEY` tanımlıyken veritabanındaki access ve
  refresh tokenlar Fernet (AES + HMAC) ile şifrelidir; veritabanı dosyası tek başına sızarsa tokenlar okunamaz.
- **Oturumlar.** Oturum anahtarı veritabanında yalnızca özet (SHA-256) olarak durur, 30 gün kullanılmazsa
  geçersiz olur. Çıkış yapmak kullanıcının tüm oturumlarını kapatır.
- **Yalnızca bu uzantı.** `ALLOWED_EXTENSION_IDS` tanımlıyken başka bir uzantı ne giriş akışını
  başlatabilir ne de tarayıcıdan API'yi çağırabilir (CORS yalnızca izinli kimliğe açılır).
- **Giriş akışı.** OAuth, PKCE ve tek kullanımlık `state` ile yapılır; oturum yalnızca tarayıcının uzantıya
  özel yönlendirme adresine (Chrome'da `chromiumapp.org`, Firefox'ta `extensions.allizom.org`) teslim edilir.
  Uzantı giriş isteğini yalnızca kendi sayfalarından kabul eder.
- **Oturum yalnızca şifreli bağlantıyla gider.** Uzantı, `localhost`, `127.0.0.1` ve `[::1]` dışındaki
  `http://` adreslere oturum anahtarı göndermez: girişi başlatmaz, kayıtlı adres şifresizse oturumu
  kullanmaz ve uyarı gösterir.
- **Metin alanları denetlenir.** Ekip adı, davet kodu ve ban sebebi metin değilse istek reddedilir;
  `null` ya da liste gibi değerler metne çevrilip kaydedilmez.
- **Ekipler birbirinden yalıtılmıştır.** Bir ekibin kanallarını, üyelerini ve listesini yalnızca o
  ekibin üyeleri görür.
- **Roller sunucuda denetlenir.** Her işlem sunucuda rol kontrolünden geçer; panelin düğmeyi gizlemesine
  güvenilmez. Bir uzaklaştırmayı ağırlaştırmak banın sahibini ve sebebini değiştirmez; moderatör
  başkasının banını bu yolla kaldıramaz.
- **Davet kodu.** Rastgele 72 bitliktir; yalnızca sahip ve yöneticiler görür ve yeniler, eski kod anında
  geçersiz olur. Veritabanında yalnızca özeti ve (anahtar tanımlıysa) şifreli hâli durur. Ekipten ayrılan
  üye aynı kodla son rolünden yükseğiyle dönemez; çıkarılan üye kod yenilenene kadar katılamaz.
- **Yayıncı yetkisi rızayla kullanılır.** Bir yayıncının token'ı, başkasının attığı ban için ancak o
  yayıncı paylaşımı kendisi açtıysa kullanılır.
- **Hesap silme.** Kullanıcı hesabını sildiğinde oturumları, üyelikleri ve tokenları silinir, Kick'teki
  erişim geri alınır. Başka ekiplerin listesinde attığı banlar adsız olarak kalır; Kick kimliği de
  kayıtlardan silinir. Kick'teki iptal başarısız olursa yanıt bunu bildirir (`kick_revoked: false`).
- **Asgari izin.** Kick'ten yalnızca kullanıcı bilgisi, kanal bilgisi ve ban yetkisi istenir. Uzantı
  yalnızca `identity`, `storage` ve `contextMenus` izinlerini kullanır. Chrome paketi hiçbir siteye içerik
  betiği eklemez; Firefox paketi yalnızca davet sayfasında (`/join`) davet kodunu ileten küçük bir betik çalıştırır.
- **Sınırlar.** İstek gövdesi 1 MB ile, tek seferde yüklenen liste 6.000 adla, bir ekibin sırada
  bekleyen kaydı 20.000 ile sınırlıdır. Aynı adresten 10 dakikada en fazla 30 giriş başlatılabilir.
  Bir hesap dakikada en fazla 300 istek atabilir, en fazla 10 ekip kurabilir ve 50 ekibe üye olabilir;
  bir ekipte en fazla 50 kanal ve 200 üye olur. Bir hesabın aynı anda Kick'e giden en fazla iki işlemi
  olabilir; böylece tek bir hesap ortak Kick hız sınırını doldurup diğerlerini bekletemez. Aynı adresten
  aynı anda en fazla 40 istek sürebilir; oturum gerektirmeyen uç noktalar gövdeli isteği okumadan reddeder.
- **Sağlam istek işleme.** Bozuk ya da yarım gönderilen istekler bağlantıyı askıda tutmaz (başlıklar için
  5, gövde için 30 saniye); beklenmeyen hatalar istemciye ayrıntı sızdırmadan 500 olarak döner. Sunucunun
  dışarıya attığı istekler yönlendirme izlemez ve yanıt boyutu sınırlıdır.
- **Yarıda kalan işler.** Sunucu yeniden başlarsa yarıda kalan sıra ve otomatik ban işleri kaldığı
  yerden sürer. Bir kanalda Kick'in hız sınırına takılan ban kaldırma Liste'de "Kaldırma yarım kaldı"
  etiketiyle kalır; yeniden denemeyi yalnızca banı atan moderatör ya da bir yönetici yapabilir.
- **Adil sıra.** Sıra ekipler arasında dönüşümlü işlenir; bir ekibin uzun listesi diğerlerini bekletmez.

### Şifrelemeyi doğrulamak

Sunucuyu işleten kişi, tokenların şifreli saklandığını anahtarı ya da hiçbir token'ı göstermeden
gösterebilir. [`tools/sifreleme_dogrula.py`](tools/sifreleme_dogrula.py) canlı veritabanına ve yedeklere
salt okunur bakar ve yalnızca sayılardan oluşan bir rapor yazar:

- anahtar tanımlı ve geçerli bir Fernet anahtarı mı,
- kaç token şifreli, kaç token düz metin, şifrelilerin kaçı anahtarla çözülebiliyor,
- sunucu son açılışında "anahtar tanımlı değil" uyarısı bastı mı,
- her veritabanı yedeğinde düz metin token var mı, yedek klasörlerinde anahtarın kopyası duruyor mu.

```bash
sudo /opt/magnetosphere/venv/bin/python /opt/magnetosphere/app/tools/sifreleme_dogrula.py \
    --sunucu /opt/magnetosphere/app/server --yedek /opt/backups
```

Düz metin token bulunursa ya da anahtar geçersizse çıkış kodu 1 olur. Raporun başındaki SHA-256 özeti,
çalışan betiğin depodaki sürümle aynı olduğunu kontrol etmek içindir. Rapor sunucuyu işletenin beyanıdır;
dışarıdan bağımsız bir kanıt değildir, ama neyin ölçüldüğü bu dosyada herkese açıktır.

### Sunucuyu işleten kişinin sorumlulukları

- `server/.env` (Client Secret, şifreleme anahtarı) ve `server/crossban.db` gizlidir; `.gitignore`
  ikisini de depo dışında tutar. Şifreleme anahtarı ile veritabanını aynı yedeğe koyma.
- Sunucuyu internete yalnızca HTTPS arkasında aç. `HOST` varsayılan olarak yalnızca yerel makineyi dinler.
- Şifreleme anahtarı kaybolursa veri kaybı olmaz; yalnızca herkesin Kick ile yeniden giriş yapması gerekir.

### Bilinen sınırlar

- Şifreleme, veritabanı dosyasının sızmasına karşı korur; sunucunun tamamını ele geçiren biri anahtarı da okuyabilir.
- Davet koduyla katılan kişi varsayılan olarak moderatör olur ve ekibin kanallarında ban atabilir; kodu
  yalnızca güvendiğin kişilerle paylaş ya da katılanları izleyici olarak başlat.
- İstek sınırları bellekte tutulur ve sunucu yeniden başlayınca sıfırlanır. Adres başına yalnızca aynı
  anda süren istek sayısı sınırlıdır; oturumsuz istek yağmuruna karşı ters vekilde ayrıca hız sınırı koy.
- `TOKEN_ENCRYPTION_KEY` boşsa yerel denemede sunucu yalnızca uyarı basar ve tokenları düz metin saklar.
  `PUBLIC_URL` bu bilgisayarın dışında bir adresse (localhost değilse) anahtar olmadan açılmaz; bilerek şifresiz çalıştırmak için
  `ALLOW_PLAINTEXT_TOKENS=1`.

### Bağımsız denetim (Ekim 2026)

Sunucu ve uzantı 15 Ekim 2026'da bağımsız olarak denetlendi. Bu depodaki testlerin yanında ayrı bir test
takımı kullanıldı:

- **Tarayıcıda uçtan uca testler (Playwright).** Panel, sahte Kick'e bağlı gerçek sunucuyla açıldı. Ekip
  adı, kullanıcı adı ve ban sebebindeki HTML'in çalışmadığı (XSS), sunucu 401 dönünce oturumun kapandığı,
  şifresiz sunucu adresinin reddedildiği ve erişilebilirlik (axe) denendi.
- **Saldırgan gözüyle sunucu testleri.**
  - Üyesi olunmayan ekibin bütün uç noktaları: hepsi 404 döndü.
  - Başka ekibin ban kaydına kendi ekibinin yolundan dokunma.
  - Sahte, süresi dolmuş ve çıkış yapılmış oturumlar.
  - `state`'in ikinci kez kullanılması ve açık yönlendirme denemeleri.
  - İzinli olmayan uzantı kimliği ve yenilenmiş eski davet kodu.
  - Yöneticinin kendini sahip yapması.
  - Hata yanıtlarında iç ayrıntı sızması.
- **Mutasyon kontrolü.** Şu savunmalar tek tek geçici olarak bozuldu; her birini en az bir test yakaladı:
  - ekip üyeliği denetimi
  - `state`'in tek kullanımlığı
  - yönlendirme adresi denetimi
  - oturum süresi
  - sahip yetkisi
  - panelde metnin HTML olarak yazılmaması
  - 401 alınınca oturumun silinmesi
- **Statik analiz.** Bandit'in 6 uyarısı (SQL'de f-string, `urlopen`) satır satır incelendi. Hiçbirinde
  kullanıcı girdisi SQL metnine ya da istek adresinin şemasına veya sunucusuna ulaşmıyor; değerler
  parametre olarak gidiyor.
- **Bulunan ve 0.5.1'de düzeltilenler.** Uzantının şifresiz (`http://`) sunucuya oturum anahtarı
  gönderebilmesi ve metin olmayan alanların metne çevrilip kaydedilmesi.

Sonuç: test edilen alanlarda başka açık bulunmadı. Bilinen sınırlar yukarıda.

### Kod denetimi (Aralık 2026)

Uzantı 0.22.2 ve sunucu 0.16.0, 8 Aralık 2026'da saldırgan gözüyle kod üzerinden yeniden denetlendi.
Bulunanlar sunucu 0.16.1 ve uzantı 0.22.2'de düzeltildi; her biri için `server/test_app.py`'ye test eklendi:

- Bir moderatörün, başkasının attığı banın yarım kalan kaldırmasını tamamlayabilmesi ve kaldırılmış bir
  banın ikinci kez kaldırılabilmesi.
- Geçersiz `Content-Length` başlığının istek işleyicide yakalanmayan bir hataya yol açması.
- Sunucu yeniden başlayınca otomatik ban işlerinin "çalışıyor" durumunda takılı kalması.
- Kaynak tüketimi: tek bir adresin bütün bağlantıları tutabilmesi, giriş başlatma tablosu dolunca yeni
  girişlerin reddedilmesi, dışarıya atılan isteklerin yönlendirme izlemesi ve yanıt boyutunun sınırsız olması.
- Aynı anda gelen isteklerde ekip ve kanal sayısı sınırlarının aşılabilmesi.
- Herkese açık sunucunun `ALLOWED_EXTENSION_IDS` boşken her uzantıyı kabul etmesi.
- Uzantının giriş isteğini kendi sayfaları dışındaki bağlamlardan da kabul etmesi.

### Açık bildirimi

Bir güvenlik açığı bulursan lütfen herkese açık bir issue açma; `destek@helyosfer.me` adresine yaz.
Kapsam, yanıt süreleri ve açıklama süreci için [SECURITY.md](SECURITY.md) dosyasına bak.

Gizlilik politikası: [magnetosphere.helyosfer.me/privacy](https://magnetosphere.helyosfer.me/privacy)
(kaynağı [`docs/privacy.html`](docs/privacy.html)).

## Geliştirme

### Test

```bash
cd server
python -m unittest test_app
```

Testler sahte bir Kick API'sine karşı uçtan uca çalışır; gerçek Kick'e istek atmaz. Giriş, yetki
düşüşü, sıra ve eşzamanlı işçiler, ekipler arası adil sıra, roller, yetki paylaşımı, adıyla ban kaldırma,
hesap silme, Liste ve Geçmiş ayrımı, beş dilde hata mesajları, süresi dolan uzaklaştırmadan sonra yeniden ban, eski veritabanından
geçiş ve güvenlik kuralları kapsanır.

Çevirilerin eksiksizliği (her dilde aynı metinler, mağaza kısa açıklamasının uzunluğu) ayrıca denetlenir:

```bash
node tools/ceviri_kontrol.js
```

GitHub'da her push ve PR'da sunucu testleri (Python 3.12 ve 3.14), çeviri denetimi ve bağımlılıklarda
bilinen açık taraması (`pip-audit`) kendiliğinden çalışır (`.github/workflows/test.yml`).

### Chrome Web Store

```bash
python tools/paketle.py
```

`dist/magnetosphere-<sürüm>.zip` dosyasını üretir. Mağaza manifest'teki `key` alanını kabul etmediği için
betik onu pakette çıkarır; depoda kalır, elle yüklenen uzantının kimliği değişmez.

Mağaza sayfasının metni [`store/aciklama.md`](store/aciklama.md) içindedir. Görseller:

| Alan | Dosya | Boyut |
|---|---|---|
| Ekran görüntüleri | [`ekran-1-banla.png`](store/ekran-1-banla.png), [`ekran-2-liste.png`](store/ekran-2-liste.png), [`ekran-3-sira.png`](store/ekran-3-sira.png), [`ekran-4-ekip.png`](store/ekran-4-ekip.png), [`ekran-5-sagtik.png`](store/ekran-5-sagtik.png) | 1280×800 |
| Küçük tanıtım kutusu | [`tanitim-kucuk-440x280.png`](store/tanitim-kucuk-440x280.png) | 440×280 |
| Büyük tanıtım kutusu | [`tanitim-buyuk-1400x560.png`](store/tanitim-buyuk-1400x560.png) | 1400×560 |
| Simge | [`extension/icons/icon128.png`](extension/icons/icon128.png) | 128×128 |

### Firefox Eklentileri

```bash
python tools/paketle.py --firefox
```

`dist/magnetosphere-<sürüm>-firefox.zip` dosyasını üretir. Dosyalar olduğu gibi kopyalanır; derleme ya da
küçültme yoktur. Betik Firefox manifest'ini yazar (`background.scripts`, kalıcı eklenti kimliği
`magnetosphere@helyosfer.me`, veri toplama beyanı), Firefox'ta olmayan `externally_connectable` yerine davet
sayfası köprüsünü ([`extension/davet-koprusu.js`](extension/davet-koprusu.js)) ekler ve `background.js`'teki
`importScripts` satırını çıkarır. Sunucunun Firefox'tan dönen girişi kabul etmesi için eklenti kimliğinin SHA-1
özeti `ALLOWED_EXTENSION_IDS`'e yazılır ([`server/.env.example`](server/.env.example)).

Mağaza metni, inceleyici notları ve kaynak kodu yükleme adımları [`store/firefox/amo.md`](store/firefox/amo.md)
içindedir.

## Yol haritası

Çalışan sürüm. Gerçek Kick üzerinde doğrulananlar: giriş, hem yayıncı hem moderatör yetkisiyle ban,
ban kaldırma ve iki kanalda binlerce hesaplık toplu içe aktarma.

- [x] Tokenların veritabanında şifrelenmesi, oturumlara süre
- [x] Uzantının sabit kimliğe bağlanması ve simgesi
- [x] Sunucunun internette HTTPS arkasında, servis olarak çalışması ve veritabanı yedeği
- [x] Ekip silme; açık sunucu için ekipler arası adil sıra ve giriş sınırı
- [x] [Chrome Web Store yayını](https://chromewebstore.google.com/detail/magnetosphere/kjbbjooackbcfeeoolkfpmdbkomjiflh)
- [x] Tek başına kullanım, ekip içi roller, yayıncı yetkisi için açık rıza, ekipten ayrılma ve hesap silme
- [x] Herkese açık kullanım için hesap başına sınırlar
- [x] Kullanıcı adıyla ban kaldırma; Kick'te elle atılmış banlar dahil
- [x] Liste ve Geçmiş ayrımı: süresi dolan uzaklaştırmalar ve kaldırılan banlar Geçmiş'e geçer
- [x] İngilizce arayüz
- [x] İspanyolca, Portekizce (Brezilya) ve Arapça arayüz (Arapçada sağdan sola düzen)
- [x] Almanca, Fransızca, Rusça ve Endonezce arayüz; dil, gizlilik ve hesap silme başlıktaki Ayarlar'da
- [ ] Sohbeti dinleyip spam botlarını şüpheli kuyruğuna alan otomatik yakalama

### Bilinen kısıtlar

- Kullanıcı adı, Kick'in kanal adresi kuralıyla aranır (küçük harf, `_` yerine `-`, en fazla 25 karakter).
- Kendi kanalın dışındaki kanallar elle eklenir; resmi API "moderatörü olduğum kanallar" listesini vermiyor.
- Resmi API bir kanaldaki mevcut banları listelemiyor; Magnetosphere'den önce atılmış banlar listede görünmez.
  Bu banlar **Ban kaldır** ile kullanıcı adı yazılarak kaldırılabilir. Kullanıcı bir kanalda zaten banlı
  değilse o kanal sonuçta "kaldırılamadı" görünebilir.
- Hız, Kick'in istek sınırıyla belirlenir: iki kanallı bir ekipte hesap başına yaklaşık bir saniye.

## Katkı

Hata bildirimi ve öneriler için [issue aç](https://github.com/Helyosfer/magnetosphere/issues).
Değişiklik göndermeden önce testlerin geçtiğinden emin ol; yeni davranışlar için `server/test_app.py`
dosyasına test ekle.

## Lisans

Copyright (C) 2026 Helyosfer

Magnetosphere özgür yazılımdır; [GNU Genel Kamu Lisansı sürüm 3](LICENSE) (GPL-3.0) koşulları altında
kullanabilir, değiştirebilir ve dağıtabilirsin. Değiştirilmiş sürümleri dağıtırsan kaynak kodunu da aynı
lisansla açman gerekir. Yazılım hiçbir garanti verilmeden sunulur.

Panelde kullanılan [Inter](https://github.com/rsms/inter) yazı tipi uzantıyla birlikte gelir ve
[SIL Open Font License 1.1](extension/fonts/LICENSE.txt) ile lisanslıdır.
