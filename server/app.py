"""Kick ortak ban listesi sunucusu. Yalnızca standart kütüphane kullanır.

Çalıştırma: python app.py   (ayarlar için .env.example dosyasına bakın)
"""
import base64
import contextlib
import hashlib
import html
import ipaddress
import json
import os
import queue
import re
import secrets
import signal
import socket
import sqlite3
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import davranis
import karma
import on_suzgec
from i18n import LANGS, localize, localize_payload, pick_lang

HERE = os.path.dirname(os.path.abspath(__file__))


def load_dotenv(path):
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


load_dotenv(os.path.join(HERE, ".env"))

CFG = {
    "client_id": os.environ.get("KICK_CLIENT_ID", ""),
    "client_secret": os.environ.get("KICK_CLIENT_SECRET", ""),
    # Kick uygulamasına kayıtlı redirect URL'i: {public_url}/auth/callback
    "public_url": os.environ.get("PUBLIC_URL", "http://localhost:8787").rstrip("/"),
    "host": os.environ.get("HOST", "127.0.0.1"),
    "port": int(os.environ.get("PORT", "8787")),
    "db": os.environ.get("DB_PATH", os.path.join(HERE, "crossban.db")),
    "kick_id": os.environ.get("KICK_ID_BASE", "https://id.kick.com").rstrip("/"),
    "kick_api": os.environ.get("KICK_API_BASE", "https://api.kick.com").rstrip("/"),
    # Boşsa her extension kimliği kabul edilir; doluysa virgülle ayrılmış kimlikler.
    "extension_ids": [x.strip() for x in os.environ.get("ALLOWED_EXTENSION_IDS", "").split(",") if x.strip()],
    # Boşsa giriş yapan herkes ekip oluşturabilir; doluysa yalnızca bu Kick kullanıcı kimlikleri.
    # Davet koduyla ekibe katılmak her durumda açıktır.
    "team_creators": {int(x) for x in os.environ.get("ALLOWED_TEAM_CREATORS", "").split(",") if x.strip()},
    # Kick tokenlarını veritabanında şifrelemek için anahtar (Fernet). Boşsa tokenlar düz metin kalır.
    "token_key": os.environ.get("TOKEN_ENCRYPTION_KEY", ""),
    # Sırayı aynı anda işleyen işçi sayısı; Kick istek sınırına takılırsa düşürün.
    "queue_workers": int(os.environ.get("QUEUE_WORKERS", "4")),
    # Kick API'sine saniyede atılacak istek sayısının başlangıç ve üst sınırı.
    # Kick 429 dönerse hız kendiliğinden düşer, sorun çıkmadıkça yavaşça yükselir.
    "kick_rps": float(os.environ.get("KICK_REQUESTS_PER_SECOND", "1")),
    "kick_rps_max": float(os.environ.get("KICK_REQUESTS_PER_SECOND_MAX", "5")),
    # 1: ekiplerin kanallarında Kick sohbet ve ban olaylarına abone olunur, gelenler kaydedilir.
    # Kick geliştirici ayarlarındaki webhook adresi {public_url}/kick/webhook olmalı.
    "collect_events": os.environ.get("COLLECT_EVENTS", "") == "1",
    # 1: ban olaylarının yanında sohbet mesajları da toplanır. Boşsa yalnızca ban olaylarına abone olunur,
    # gelen sohbet mesajı yazılmaz ve daha önce toplananlar saklama süresi dolunca silinir.
    "collect_chat": os.environ.get("COLLECT_CHAT", "") == "1",
    # Sohbet mesajlarının saklandığı gün sayısı; kullanıcı özetleri ve ban olayları kalır.
    "chat_retention_days": int(os.environ.get("CHAT_RETENTION_DAYS", "14")),
    # Karma moderasyon (kod ön süzgeci + Haiku 5.5). "golge": şüpheli mesajlar puanlanıp yalnızca kaydedilir,
    # kimse banlanmaz ve moderatöre bir şey gösterilmez. Boş: kapalı. Anahtar MAGNETOSPHERE_HAIKU_KEY'den okunur.
    "karma": os.environ.get("KARMA_MODU", ""),
    # Haiku'ya bir günde (UTC) harcanabilecek en fazla tutar; aşılırsa adaylar puanlanmadan atlanır.
    "karma_gunluk_dolar": float(os.environ.get("KARMA_GUNLUK_DOLAR", "0.50")),
    # Şüpheli mesajların gösterildiği ekipler (virgülle kimlikler). Diğer ekiplerde puanlama gölgede kalır.
    "karma_ekipler": {int(x) for x in os.environ.get("KARMA_EKIPLER", "").split(",") if x.strip().isdigit()},
}

VERSION = "0.16.2"
SCOPES = "user:read channel:read moderation:ban"
# Tarayıcının identity.getRedirectURL() adresi; yolda yalnızca güvenli karakterler (satır sonu ve boşluk yok).
# Chrome: extension kimliği alt alan adıdır. Firefox: alt alan adı, eklenti kimliğinin (gecko id) SHA-1 özetidir;
# ALLOWED_EXTENSION_IDS'e bu özet yazılır.
REDIRECT_RE = re.compile(r"https://(?:([a-p]{32})\.chromiumapp\.org|([0-9a-f]{40})\.extensions\.allizom\.org)/[A-Za-z0-9._~/-]*")
MAX_IMPORT = 6000
MAX_BODY_BYTES = 1_000_000
MAX_QUEUE_PER_TEAM = 20_000   # bir ekibin sırada bekleyebilecek en fazla kaydı
LOGIN_LIMIT = 30              # aynı adresten LOGIN_WINDOW saniyede başlatılabilecek giriş sayısı
LOGIN_WINDOW = 600
SESSION_TTL = 30 * 24 * 3600   # son kullanımdan sonra oturumun geçerli kaldığı süre
LOOKUP_BATCH = 50      # Kick tek sorguda en fazla 50 kanal döndürür
MAX_PARALLEL_CHANNELS = 8
# Herkese açık sunucuda tek bir hesabın kaynakları tüketmemesi için sınırlar.
MAX_TEAMS_OWNED = 10          # bir kullanıcının sahibi olabileceği ekip sayısı
MAX_TEAMS_JOINED = 50         # bir kullanıcının üyesi olabileceği ekip sayısı
MAX_CHANNELS_PER_TEAM = 50    # her ban, kanal sayısı kadar Kick isteğine dönüşür
MAX_MEMBERS_PER_TEAM = 200
MAX_KICK_CALLS_PER_USER = 2   # bir kullanıcının aynı anda Kick'e giden ban/kaldırma/kanal işlemi
REQUEST_LIMIT = 300           # bir kullanıcının REQUEST_WINDOW saniyede atabileceği istek sayısı
REQUEST_WINDOW = 60
HEADER_DEADLINE = 5           # istek satırı ve başlıkların tamamı için toplam süre (saniye)
BODY_DEADLINE = 30            # gövdenin tamamı için toplam süre (saniye)
MAX_CONNECTIONS = int(os.environ.get("MAX_CONNECTIONS", "200"))   # aynı anda açık bağlantı
MAX_OAUTH_STATES = 50_000     # aynı anda bekleyen giriş isteği; dolunca en eskiler atılır
MAX_CONNECTIONS_PER_IP = int(os.environ.get("MAX_CONNECTIONS_PER_IP", "40"))   # bir adresin aynı anda süren isteği
WEBHOOK_DEADLINE = 10         # Kick olayının gövdesi için toplam süre (saniye); Kick gövdeyi tek seferde yollar
MAX_RESPONSE_BYTES = 5_000_000   # Kick'ten okunacak en büyük yanıt
DRAIN_BYTES = 65536           # okunmadan reddedilen gövde bundan küçükse boşaltılır, büyükse bağlantı kapanır
DELETED_USER = 0              # silinen hesapların ban kayıtlarının bağlandığı ortak satır

# Ekip içi roller, yetkiye göre sıralı. Sahiplik teams.owner_id'den, diğerleri members.role'dan okunur.
#   viewer (izleyici): ortak listeyi görür
#   mod (moderatör):   ban atar, tekrar dener, kendi attığı banı kaldırır
#   admin (yönetici):  herkesin banını kaldırır, kanalları ve davet kodunu yönetir, üye çıkarır
#   owner (sahip):     rolleri ve ekip ayarlarını yönetir, sahipliği devreder, ekibi siler
ROLES = {"viewer": 0, "mod": 1, "admin": 2, "owner": 3}
ASSIGNABLE = ("viewer", "mod", "admin")
NEED_MESSAGE = {
    "mod": "İzleyici rolündesin; bunun için moderatör yetkisi gerekir",
    "admin": "Bunu yalnızca ekip sahibi ve yöneticiler yapabilir",
    "owner": "Bunu yalnızca ekip sahibi yapabilir",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,          -- Kick user_id
    name TEXT NOT NULL,
    access_token TEXT NOT NULL,
    refresh_token TEXT NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    created_at INTEGER NOT NULL,
    last_used INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS oauth_states (
    state TEXT PRIMARY KEY,
    verifier TEXT NOT NULL,
    redirect TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS oauth_states_time ON oauth_states (created_at);
CREATE TABLE IF NOT EXISTS teams (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    invite_code TEXT NOT NULL UNIQUE,          -- yalnızca gösterim için; anahtar tanımlıysa şifreli
    owner_id INTEGER NOT NULL REFERENCES users(id),
    join_role TEXT NOT NULL DEFAULT 'mod',     -- davet koduyla katılanın rolü: mod | viewer
    invite_hash TEXT                           -- sha256(kod); kod bununla aranır
);
-- Ayrılan ya da çıkarılan üyenin son rolü: aynı davet koduyla daha yüksek rolde dönemesin.
CREATE TABLE IF NOT EXISTS former_members (
    team_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    removed INTEGER NOT NULL DEFAULT 0,        -- 1: çıkarıldı; davet kodu yenilenene kadar katılamaz
    PRIMARY KEY (team_id, user_id)
);
CREATE TABLE IF NOT EXISTS members (
    team_id INTEGER NOT NULL REFERENCES teams(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    role TEXT NOT NULL DEFAULT 'mod',          -- viewer | mod | admin (sahip için yok sayılır)
    lend INTEGER NOT NULL DEFAULT 0,           -- 1: ekip, bu üyenin kanalında onun yayıncı yetkisini kullanabilir
    PRIMARY KEY (team_id, user_id)
);
CREATE TABLE IF NOT EXISTS channels (
    team_id INTEGER NOT NULL REFERENCES teams(id),
    broadcaster_id INTEGER NOT NULL,
    slug TEXT NOT NULL,
    PRIMARY KEY (team_id, broadcaster_id)
);
CREATE TABLE IF NOT EXISTS bans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    team_id INTEGER NOT NULL REFERENCES teams(id),
    target_id INTEGER NOT NULL,
    target_name TEXT NOT NULL,
    reason TEXT NOT NULL,
    duration INTEGER,                -- dakika; NULL = kalıcı
    created_by INTEGER NOT NULL REFERENCES users(id),
    created_at INTEGER NOT NULL,
    revoked_by INTEGER REFERENCES users(id),
    revoked_at INTEGER,
    external INTEGER NOT NULL DEFAULT 0,  -- 1: ban Kick'te Magnetosphere dışında atılmıştı, kayıt kaldırılırken açıldı
    scope TEXT                       -- JSON: banın uygulandığı kanalların kimlikleri; NULL = ekibin bütün kanalları
);
-- Liste sorguları ekibe, "aynı kişiye sonradan ban atıldı mı" denetimi ekip + kişiye göre arar.
CREATE INDEX IF NOT EXISTS bans_team_target ON bans (team_id, target_id, id);
CREATE TABLE IF NOT EXISTS ban_results (
    ban_id INTEGER NOT NULL REFERENCES bans(id),
    broadcaster_id INTEGER NOT NULL,
    status TEXT NOT NULL,            -- ok | failed | unbanned | unban_failed
    detail TEXT NOT NULL,
    via TEXT NOT NULL,               -- mod | broadcaster
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (ban_id, broadcaster_id)
);
CREATE TABLE IF NOT EXISTS queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    team_id INTEGER NOT NULL REFERENCES teams(id),
    target_name TEXT NOT NULL,
    reason TEXT NOT NULL,
    duration INTEGER,
    created_by INTEGER NOT NULL REFERENCES users(id),
    -- pending | done | partial | unbanned | unban_partial | notfound | rejected | error
    status TEXT NOT NULL DEFAULT 'pending',
    detail TEXT NOT NULL DEFAULT '',
    attempts INTEGER NOT NULL DEFAULT 0,
    retry_at INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL,
    action TEXT NOT NULL DEFAULT 'ban',  -- ban | unban
    channels TEXT,                   -- JSON: sıraya girerken ekibin kanalları; işçi yalnızca bunlara uygular
    scoped INTEGER NOT NULL DEFAULT 0  -- 1: kanalları kullanıcı seçti, ban kapsamı olarak kaydedilir
);
CREATE INDEX IF NOT EXISTS queue_pending ON queue (status, id);
-- Kick webhook olayları: yalnızca ekiplerin eklediği kanallardan gelir (bkz. collect_channels).
CREATE TABLE IF NOT EXISTS chat_users (
    user_id INTEGER PRIMARY KEY,     -- sohbete yazan Kick kullanıcısı
    username TEXT NOT NULL,
    first_seen INTEGER NOT NULL,     -- kanallarımızda ilk mesajı; Kick hesap açılış tarihini vermiyor
    last_seen INTEGER NOT NULL,
    messages INTEGER NOT NULL DEFAULT 0,
    verified INTEGER NOT NULL DEFAULT 0,
    badges TEXT NOT NULL DEFAULT '[]'  -- JSON: son mesajdaki rozet türleri
);
CREATE TABLE IF NOT EXISTS chat_user_channels (
    user_id INTEGER NOT NULL,
    broadcaster_id INTEGER NOT NULL,
    first_seen INTEGER NOT NULL,
    last_seen INTEGER NOT NULL,
    messages INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, broadcaster_id)
);
CREATE TABLE IF NOT EXISTS chat_messages (
    message_id TEXT PRIMARY KEY,
    broadcaster_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS chat_messages_user ON chat_messages (user_id, created_at);
CREATE INDEX IF NOT EXISTS chat_messages_time ON chat_messages (created_at);
CREATE INDEX IF NOT EXISTS chat_messages_channel ON chat_messages (broadcaster_id);
-- Kanallarda atılan banlar (Kick'in kendi ban düğmesiyle atılanlar dahil).
CREATE TABLE IF NOT EXISTS channel_bans (
    event_id TEXT PRIMARY KEY,       -- Kick-Event-Message-Id
    broadcaster_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    username TEXT NOT NULL,
    moderator_id INTEGER,
    moderator_name TEXT,
    reason TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    expires_at INTEGER               -- NULL = kalıcı
);
CREATE INDEX IF NOT EXISTS channel_bans_user ON channel_bans (user_id);
CREATE INDEX IF NOT EXISTS channel_bans_channel ON channel_bans (broadcaster_id);
-- Anonimleştirilmiş mesaj örnekleri: kişi kimliği, kullanıcı adı, kanal ve tam zaman yok; mesaj
-- metninden adlar, bahsetmeler, bağlantılar ve numaralar çıkarılmıştır. Süresiz tutulur (bkz. anonymize_events).
CREATE TABLE IF NOT EXISTS chat_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,               -- YYYY-AA-GG (UTC)
    hour INTEGER NOT NULL,           -- 0-23 (UTC)
    text TEXT NOT NULL,
    nth INTEGER NOT NULL,            -- yazanın o kanaldaki kaçıncı mesajı (en çok 50)
    minutes_seen INTEGER NOT NULL,   -- yazanın kanallarımızda ilk görülmesinden bu yana dakika (en çok 7 gün)
    badges TEXT NOT NULL,            -- JSON: rozet türleri
    verified INTEGER NOT NULL,
    id_bucket INTEGER NOT NULL,      -- Kick kimliğinin 10 milyonluk dilimi (hesap yaşının kaba göstergesi)
    banned INTEGER NOT NULL,         -- 1: yazan, mesajdan sonraki 48 saat içinde bir ekip kanalında banlandı
    ban_kind TEXT                    -- ban gerekçesinin türü (bkz. ban_kind); gerekçe metni tutulmaz
);
CREATE TABLE IF NOT EXISTS sample_state (
    key TEXT PRIMARY KEY,
    value INTEGER NOT NULL
);
-- Bir kez yapılan veri geçişlerinin işaretleri.
CREATE TABLE IF NOT EXISTS server_state (
    key TEXT PRIMARY KEY,
    value INTEGER NOT NULL
);
-- Günlük toplam sayılar (büyümeyi ölçmek için). Kişi, ekip ya da kanal bilgisi yok; ekip silinse de kalır.
-- Akış sayıları (ban, yeni_ekip ...) gün içinde artar; "durum_" ile başlayanlar o günün son anlık değeridir.
-- Otomatik çapraz ban: ekip kanallarından birinde Kick'te atılan ban, ekibin diğer kanallarına uygulanır.
CREATE TABLE IF NOT EXISTS autoban_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    team_id INTEGER NOT NULL REFERENCES teams(id),
    event_id TEXT NOT NULL,          -- Kick-Event-Message-Id
    broadcaster_id INTEGER NOT NULL, -- banın atıldığı kanal
    target_id INTEGER NOT NULL,
    target_name TEXT NOT NULL,
    moderator_id INTEGER,
    moderator_name TEXT,
    reason TEXT NOT NULL,
    duration INTEGER,                -- dakika; NULL = kalıcı
    created_at INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',  -- preview | pending | working | done | skipped | failed
    tool INTEGER NOT NULL DEFAULT 0, -- 1: banı bir bot ya da otomatik araç attı
    detail TEXT NOT NULL DEFAULT '',
    attempts INTEGER NOT NULL DEFAULT 0,
    retry_at INTEGER NOT NULL DEFAULT 0,
    UNIQUE (team_id, event_id)
);
CREATE INDEX IF NOT EXISTS autoban_pending ON autoban_jobs (status, retry_at);
-- Panelde gösterilen duyurular (tools/duyuru.py ile eklenir). kritik: panelin üstünde de çıkar; normal: yalnızca
-- bildirimler ekranında. Metinler dil koduna göre JSON; panel kendi dilini, yoksa İngilizceyi, yoksa Türkçeyi seçer.
CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    level TEXT NOT NULL DEFAULT 'normal',   -- normal | kritik
    texts TEXT NOT NULL,                     -- JSON: {"tr": "...", "en": "..."}
    link TEXT,
    starts_at INTEGER NOT NULL,
    ends_at INTEGER NOT NULL
);
-- Karma moderasyon gölge kaydı: ön süzgecin aday yaptığı mesajlar ve Haiku'nun etiketleri. Metin burada tutulmaz
-- (chat_messages'tan okunur); kayıt, mesajla aynı sürede silinir.
CREATE TABLE IF NOT EXISTS karma_kayit (
    message_id TEXT PRIMARY KEY,
    broadcaster_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    nth INTEGER NOT NULL,            -- kişinin o kanaldaki kaçıncı mesajı
    gruplar TEXT NOT NULL,           -- JSON: ön süzgecin bulduğu gruplar
    sinyaller TEXT NOT NULL,         -- JSON: davranış sinyalleri
    durum TEXT NOT NULL DEFAULT 'aday',   -- aday / tamam / atlandi
    etiketler TEXT,                  -- JSON: Haiku'nun süzgeçle eşleşen etiketleri
    seviyeler TEXT,                  -- JSON: {etiket: 1 hafif / 2 orta / 3 ağır}
    guven INTEGER,
    gerekce TEXT
);
CREATE INDEX IF NOT EXISTS karma_bekleyen ON karma_kayit (durum, created_at);
CREATE TABLE IF NOT EXISTS karma_harcama (
    day TEXT PRIMARY KEY,            -- YYYY-AA-GG (UTC)
    dolar REAL NOT NULL DEFAULT 0,
    istek INTEGER NOT NULL DEFAULT 0,
    mesaj INTEGER NOT NULL DEFAULT 0,
    girdi INTEGER NOT NULL DEFAULT 0,   -- gönderilen token (önbellek dahil)
    cikti INTEGER NOT NULL DEFAULT 0    -- üretilen token
);
CREATE TABLE IF NOT EXISTS daily_stats (
    day TEXT NOT NULL,               -- YYYY-AA-GG (UTC)
    metric TEXT NOT NULL,
    value INTEGER NOT NULL,
    PRIMARY KEY (day, metric)
);
"""


def connect(relaxed=False):
    db = sqlite3.connect(CFG["db"], isolation_level=None, timeout=30)
    db.row_factory = sqlite3.Row
    # WAL kipi dosyada kalıcıdır ve init_db'de bir kez açılır. Her bağlantıda yeniden istemek, disk
    # yoğunken isteği 30 saniyeye kadar bekletip "database is locked" ile düşürüyordu.
    # Günlüğü ana dosyaya checkpoint_worker aktarır; buradaki sınır yalnızca o iş parçacığı durursa devreye girer.
    db.execute(f"PRAGMA wal_autocheckpoint={WAL_FALLBACK_PAGES}")
    db.execute("PRAGMA foreign_keys=ON")
    if relaxed:
        # WAL'da NORMAL veritabanını bozmaz; elektrik kesilirse yalnızca son birkaç kayıt geri alınabilir.
        # Sohbet olayları ve arka plan işçileri için: her işlemde diski tam eşitlemek, disk yoğunken herkesi bekletir.
        db.execute("PRAGMA synchronous=NORMAL")
    return db


CHECKPOINT_INTERVAL = 300      # günlüğün (WAL) ana dosyaya aktarılma aralığı (saniye)
WAL_FALLBACK_PAGES = 60_000    # yaklaşık 240 MB; aktarma iş parçacığı çalışmazsa günlük bundan fazla büyümez


def checkpoint_worker():
    """Günlüğü (WAL) ana dosyaya seyrek ve yazan işlemlerin dışında aktarır.

    Sohbet kayıtları her mesajda birkaç dağınık sayfayı değiştirir. Sık aktarımda bu sayfalar diske tek tek
    yazılır ve yavaş diski kilitler; seyrek aktarımda aynı sayfalar bir kez ve sıralı yazılır. PASSIVE aktarım
    okuyanı da yazanı da bekletmez.

    Bağlantı açık tutulur: son bağlantı kapanırken SQLite günlüğün tamamını o anda aktarır; açık bir bağlantı
    kaldıkça bu iş bir API isteğinin ya da işçinin kapanışına denk gelmez.
    """
    db = None
    while True:
        try:
            db = db or connect(relaxed=True)
            time.sleep(CHECKPOINT_INTERVAL)
            began = time.monotonic()
            busy, log, done = db.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
            took = time.monotonic() - began
            if took > 30 or log - done > WAL_FALLBACK_PAGES // 2:
                print(f"Günlük aktarımı: {done}/{log} sayfa, {took:.1f} sn")
        except Exception as e:  # işçi hiçbir koşulda durmamalı
            print(f"Günlük aktarımı hatası: {e!r}")
            if db:
                db.close()
            db = None
            time.sleep(30)


def init_db():
    db = connect()
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    # Eski veritabanları: oturumlara son kullanım zamanı eklenir, açık oturumlar korunur.
    if "last_used" not in [c["name"] for c in db.execute("PRAGMA table_info(sessions)")]:
        db.execute("ALTER TABLE sessions ADD COLUMN last_used INTEGER NOT NULL DEFAULT 0")
    db.execute("UPDATE sessions SET last_used = ? WHERE last_used = 0", (int(time.time()),))
    # Roller ve yetki paylaşımı öncesi veritabanları. O sürümde ekipteki her yayıncının yetkisi
    # kendiliğinden kullanılıyordu; mevcut üyeliklerde bu davranış korunur, yeni katılanlar kendisi açar.
    if "role" not in [c["name"] for c in db.execute("PRAGMA table_info(members)")]:
        db.execute("ALTER TABLE members ADD COLUMN role TEXT NOT NULL DEFAULT 'mod'")
        db.execute("ALTER TABLE members ADD COLUMN lend INTEGER NOT NULL DEFAULT 0")
        db.execute("UPDATE members SET lend = 1")
    if "join_role" not in [c["name"] for c in db.execute("PRAGMA table_info(teams)")]:
        db.execute("ALTER TABLE teams ADD COLUMN join_role TEXT NOT NULL DEFAULT 'mod'")
    if "external" not in [c["name"] for c in db.execute("PRAGMA table_info(bans)")]:
        db.execute("ALTER TABLE bans ADD COLUMN external INTEGER NOT NULL DEFAULT 0")
    # Sıra eskiden yalnızca ban atardı; toplu ban kaldırma da sıraya girer.
    if "action" not in [c["name"] for c in db.execute("PRAGMA table_info(queue)")]:
        db.execute("ALTER TABLE queue ADD COLUMN action TEXT NOT NULL DEFAULT 'ban'")
    # Kanal seçimi öncesi veritabanları: boş kapsam "ekibin bütün kanalları" demektir, eski kayıtlar değişmez.
    if "scope" not in [c["name"] for c in db.execute("PRAGMA table_info(bans)")]:
        db.execute("ALTER TABLE bans ADD COLUMN scope TEXT")
    if "channels" not in [c["name"] for c in db.execute("PRAGMA table_info(queue)")]:
        db.execute("ALTER TABLE queue ADD COLUMN channels TEXT")
        db.execute("ALTER TABLE queue ADD COLUMN scoped INTEGER NOT NULL DEFAULT 0")
    # Karma etiket seviyeleri öncesi kayıtlar: seviyesi boş kalır.
    if "seviyeler" not in [c["name"] for c in db.execute("PRAGMA table_info(karma_kayit)")]:
        db.execute("ALTER TABLE karma_kayit ADD COLUMN seviyeler TEXT")
    # Davet kodları: arama özetle yapılır, kodun kendisi (anahtar varsa) şifreli durur.
    if "invite_hash" not in [c["name"] for c in db.execute("PRAGMA table_info(teams)")]:
        db.execute("ALTER TABLE teams ADD COLUMN invite_hash TEXT")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS teams_invite_hash ON teams (invite_hash)")
    # Sohbet olaylarının toplanması ekip başına kapatılabilir; açık başlar.
    if "collect" not in [c["name"] for c in db.execute("PRAGMA table_info(teams)")]:
        db.execute("ALTER TABLE teams ADD COLUMN collect INTEGER NOT NULL DEFAULT 1")
    # Otomatik çapraz ban: yeni ekiplerde açık başlar, sahip kapatabilir; üye kendi yetkisinin kullanılmasına izin verir.
    team_columns = [c["name"] for c in db.execute("PRAGMA table_info(teams)")]
    if "autoban" not in team_columns:
        db.execute("ALTER TABLE teams ADD COLUMN autoban INTEGER NOT NULL DEFAULT 0")   # 0 kapalı, 1 önizleme, 2 açık
        db.execute("ALTER TABLE teams ADD COLUMN autoban_timeouts INTEGER NOT NULL DEFAULT 0")
        db.execute("ALTER TABLE teams ADD COLUMN autoban_paused_at INTEGER")   # fren devreye girdi (önizlemeye dönüldü)
        db.execute("ALTER TABLE teams ADD COLUMN autoban_bots INTEGER NOT NULL DEFAULT 0")
        db.execute("ALTER TABLE teams ADD COLUMN autoban_sources TEXT")   # JSON kanal kimlikleri; NULL = hepsi
    if "autoban_outsiders" not in [c["name"] for c in db.execute("PRAGMA table_info(teams)")]:
        # 0: yalnızca ekip üyesi (izleyici olmayan) moderatörlerin banları yayılır; diğerleri önizleme listesine düşer.
        db.execute("ALTER TABLE teams ADD COLUMN autoban_outsiders INTEGER NOT NULL DEFAULT 0")
    if "autoban_lend" not in [c["name"] for c in db.execute("PRAGMA table_info(members)")]:
        db.execute("ALTER TABLE members ADD COLUMN autoban_lend INTEGER NOT NULL DEFAULT 0")
    # 0.16.2: otomatik çapraz ban varsayılan özellik oldu. Kapalı olan ekiplerde bir kez açılır; önizlemeyi seçen ya
    # da olay toplamayı kapatan ekiplere dokunulmaz. Sonradan kapatan sahibin seçimi korunur (işaret bir kez yazılır).
    if not db.execute("SELECT 1 FROM server_state WHERE key = 'autoban_default_on'").fetchone():
        opened = db.execute("UPDATE teams SET autoban = 2, autoban_paused_at = NULL "
                            "WHERE autoban = 0 AND collect = 1").rowcount
        db.execute("INSERT INTO server_state (key, value) VALUES ('autoban_default_on', ?)", (int(time.time()),))
        if opened:
            print(f"Otomatik çapraz ban {opened} ekipte açıldı (varsayılan özellik)")
    if "auto_source" not in [c["name"] for c in db.execute("PRAGMA table_info(bans)")]:
        db.execute("ALTER TABLE bans ADD COLUMN auto_source TEXT")
    # Kanal başına karma ayarı: seçilen sıkılık katmanı (boş = önerilen) ve etiket başına eşikler (JSON).
    if "girdi" not in [c["name"] for c in db.execute("PRAGMA table_info(karma_harcama)")]:
        db.execute("ALTER TABLE karma_harcama ADD COLUMN girdi INTEGER NOT NULL DEFAULT 0")
        db.execute("ALTER TABLE karma_harcama ADD COLUMN cikti INTEGER NOT NULL DEFAULT 0")
    if "karma_katman" not in [c["name"] for c in db.execute("PRAGMA table_info(channels)")]:
        db.execute("ALTER TABLE channels ADD COLUMN karma_katman INTEGER")
        db.execute("ALTER TABLE channels ADD COLUMN karma_esik TEXT")
    for team in db.execute("SELECT id, invite_code, invite_hash FROM teams").fetchall():
        code = unseal(team["invite_code"])
        if code and (not team["invite_hash"] or (fernet() and not team["invite_code"].startswith(SEALED))):
            db.execute("UPDATE teams SET invite_code = ?, invite_hash = ? WHERE id = ?",
                       (seal(code), invite_hash(code), team["id"]))
    # Eski sürümde silinen hesapların satırı adsız ama Kick kimliğiyle kalıyordu; kayıtları ortak satıra bağlanır.
    for user in db.execute(
            "SELECT id FROM users u WHERE id != ? AND name = 'silinmiş kullanıcı' AND access_token = '' "
            "AND refresh_token = '' AND expires_at = 0 "
            "AND NOT EXISTS (SELECT 1 FROM sessions s WHERE s.user_id = u.id) "
            "AND NOT EXISTS (SELECT 1 FROM members m WHERE m.user_id = u.id) "
            "AND NOT EXISTS (SELECT 1 FROM teams t WHERE t.owner_id = u.id)", (DELETED_USER,)).fetchall():
        with transaction(db):
            forget_user(db, user["id"])
    # Anahtar tanımlıysa düz metin kalmış tokenlar şifrelenir.
    if fernet():
        for user in db.execute("SELECT id, access_token, refresh_token FROM users").fetchall():
            if not user["access_token"].startswith(SEALED) or not user["refresh_token"].startswith(SEALED):
                db.execute("UPDATE users SET access_token = ?, refresh_token = ? WHERE id = ?",
                           (seal(unseal(user["access_token"])), seal(unseal(user["refresh_token"])), user["id"]))
    db.close()


SEALED = "enc:"
_FERNET = {}


def fernet():
    """TOKEN_ENCRYPTION_KEY tanımlıysa şifreleyici, değilse None."""
    key = CFG["token_key"]
    if not key:
        return None
    if key not in _FERNET:
        try:
            from cryptography.fernet import Fernet
        except ImportError:
            raise SystemExit("TOKEN_ENCRYPTION_KEY tanımlı ama 'cryptography' paketi yok: pip install cryptography")
        _FERNET[key] = Fernet(key.encode())
    return _FERNET[key]


def seal(value):
    """Token'ı veritabanına yazmadan önce şifreler."""
    cipher = fernet()
    if not cipher or not value or value.startswith(SEALED):
        return value
    return SEALED + cipher.encrypt(value.encode()).decode()


def unseal(value):
    """Veritabanındaki token'ı çözer; anahtar yanlışsa boş döner ve kullanıcı yeniden giriş yapar."""
    if not value.startswith(SEALED):
        return value
    cipher = fernet()
    if not cipher:
        return ""
    try:
        return cipher.decrypt(value[len(SEALED):].encode()).decode()
    except Exception:
        return ""


def invite_hash(code):
    return hashlib.sha256(code.encode()).hexdigest()


def new_invite(db, team_id):
    """Ekibe yeni davet kodu yazar ve kodu döndürür; eskisi o anda geçersiz olur."""
    code = secrets.token_urlsafe(9)
    db.execute("UPDATE teams SET invite_code = ?, invite_hash = ? WHERE id = ?",
               (seal(code), invite_hash(code), team_id))
    return code


def forget_user(db, user_id):
    """Kullanıcının satırını siler; attığı ve kaldırdığı banlar ortak "silinmiş kullanıcı" satırına bağlanır.

    Kick kimliği kayıtlarda kalmaz. İşlemi (transaction) çağıran açar.
    """
    db.execute("INSERT OR IGNORE INTO users (id, name, access_token, refresh_token, expires_at) "
               "VALUES (?, 'silinmiş kullanıcı', '', '', 0)", (DELETED_USER,))
    db.execute("UPDATE bans SET created_by = ? WHERE created_by = ?", (DELETED_USER, user_id))
    db.execute("UPDATE bans SET revoked_by = ? WHERE revoked_by = ?", (DELETED_USER, user_id))
    db.execute("DELETE FROM queue WHERE created_by = ?", (user_id,))
    forget_chatter(db, user_id)
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))


def forget_chatter(db, user_id):
    """Kick olaylarından bu kullanıcı hakkında tutulan her şeyi siler."""
    for table in ("chat_messages", "chat_user_channels", "chat_users", "channel_bans", "karma_kayit"):
        db.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
    # Banı bu kişi atmışsa kayıt kanalın geçmişi olarak kalır, ama banlayanın kimliği ve adı silinir.
    db.execute("UPDATE channel_bans SET moderator_id = NULL, moderator_name = NULL WHERE moderator_id = ?",
               (user_id,))
    db.execute("DELETE FROM autoban_jobs WHERE target_id = ?", (user_id,))
    db.execute("UPDATE autoban_jobs SET moderator_id = NULL, moderator_name = NULL WHERE moderator_id = ?",
               (user_id,))


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def text_field(body, key, label, default=""):
    """Gövdedeki metin alanı. null, liste, sayı gibi değerler str() ile "None", "[]" olmasın diye 400 döner."""
    value = body.get(key, default)
    if not isinstance(value, str):
        raise ApiError(400, f"{label} metin olmalı")
    return value.strip()


class Redirect(Exception):
    def __init__(self, url):
        super().__init__(url)
        self.url = url


SLOW_LOCK = 5      # yazma kilidi bundan uzun beklenir ya da tutulursa günlüğe yazılır (saniye)


@contextlib.contextmanager
def transaction(db):
    """Birden çok yazmayı tek adımda uygular; hata olursa hiçbiri kalmaz."""
    asked = time.monotonic()
    db.execute("BEGIN IMMEDIATE")
    began = time.monotonic()
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    finally:
        waited, held = began - asked, time.monotonic() - began
        if waited > SLOW_LOCK or held > SLOW_LOCK:
            where = " < ".join(f.name for f in reversed(traceback.extract_stack(limit=4)[:-2]))
            print(f"Veritabanı yavaş: yazma kilidi {waited:.1f} sn beklendi, {held:.1f} sn tutuldu ({where})")


def stat_day(now=None):
    return time.strftime("%Y-%m-%d", time.gmtime(now or time.time()))


def bump(db, metric, n=1):
    """Bugünün sayacını artırır."""
    if n:
        db.execute("INSERT INTO daily_stats (day, metric, value) VALUES (?,?,?) ON CONFLICT(day, metric) "
                   "DO UPDATE SET value = value + excluded.value", (stat_day(), metric, n))


def snapshot_stats(db, now=None):
    """Bugünün anlık durum değerlerini yazar (saatte bir; günün son değeri kalır)."""
    now = int(now or time.time())
    week = now - 7 * 86400
    values = {
        "durum_kullanici": "SELECT COUNT(*) FROM users WHERE id != 0",
        "durum_ekip": "SELECT COUNT(*) FROM teams",
        "durum_cok_uyeli_ekip": "SELECT COUNT(*) FROM (SELECT team_id FROM members GROUP BY team_id HAVING COUNT(*) > 1)",
        "durum_kanal": "SELECT COUNT(DISTINCT broadcaster_id) FROM channels",
        "durum_aktif_kullanici_7g": f"SELECT COUNT(DISTINCT user_id) FROM sessions WHERE last_used > {week}",
        "durum_ban_atan_ekip_7g": f"SELECT COUNT(DISTINCT team_id) FROM bans WHERE created_at > {week}",
        "durum_kayitli_ban": "SELECT COUNT(*) FROM bans",
    }
    day = stat_day(now)
    with transaction(db):
        for metric, sql in values.items():
            db.execute("INSERT INTO daily_stats (day, metric, value) VALUES (?,?,?) ON CONFLICT(day, metric) "
                       "DO UPDATE SET value = excluded.value", (day, metric, db.execute(sql).fetchone()[0]))


def stats_worker():
    while True:
        db = connect()
        try:
            snapshot_stats(db)
        except Exception as e:  # işçi hiçbir koşulda durmamalı
            print(f"İstatistik işçisi hatası: {e!r}")
        finally:
            db.close()
        time.sleep(3600)


# ---------------------------------------------------------------- Kick API

class RateLimiter:
    """Kick API isteklerini eşit aralıklarla dağıtır ve hızı Kick'in tepkisine göre ayarlar."""

    def __init__(self, rate, ceiling):
        self.rate, self.ceiling = rate, ceiling   # rate <= 0 ise sınırlama kapalıdır
        self.lock = threading.Lock()
        self.next_slot = 0.0
        self.streak = 0
        self.last_429 = 0.0
        self.known_limit = ceiling   # 429 alınan hızın biraz altı; bir süre bunun üstüne çıkılmaz
        self.limit_until = 0.0

    def acquire(self):
        if self.rate <= 0:
            return
        with self.lock:
            now = time.time()
            slot = max(now, self.next_slot)
            self.next_slot = slot + 1 / self.rate
        if slot > now:
            time.sleep(slot - now)

    def report(self, status):
        if self.rate <= 0:
            return
        with self.lock:
            now = time.time()
            if status == 429:
                self.streak = 0
                self.next_slot = max(self.next_slot, now + 5)
                # Aynı anda gelen 429'lar tek bir uyarı sayılır; yoksa hız bir anda dibe iner.
                if now - self.last_429 > 10:
                    self.known_limit, self.limit_until = self.rate * 0.85, now + 900
                    self.rate = max(0.4, self.rate * 0.7)
                    print(f"Kick istek sınırı: hız {self.rate:.2f} istek/sn'ye düşürüldü")
                self.last_429 = now
            else:
                self.streak += 1
                limit = self.known_limit if now < self.limit_until else self.ceiling
                if self.streak >= 40 and self.rate < limit:
                    self.streak = 0
                    self.rate = min(limit, self.rate * 1.2)
                    print(f"Kick istek hızı {self.rate:.2f} istek/sn'ye çıkarıldı")


LIMITER = RateLimiter(CFG["kick_rps"], CFG["kick_rps_max"])


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Yönlendirme izlenmez: Authorization başlığı (Kick tokenı) başka bir adrese taşınmasın. 3xx yanıt hata sayılır."""

    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def http(method, url, token=None, form=None, body=None):
    """(status, json) döndürür; ağ hatasında status 0 olur."""
    limited = url.startswith(CFG["kick_api"])
    if limited:
        LIMITER.acquire()
    headers = {"Accept": "application/json", "User-Agent": "kick-crossban/0.1"}
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with OPENER.open(req, timeout=15) as res:
            status, raw = res.status, res.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read(MAX_RESPONSE_BYTES + 1)
        if status == 429:
            hints = {k: v for k, v in e.headers.items() if "rate" in k.lower() or "retry" in k.lower()}
            if hints:
                print(f"Kick 429 başlıkları: {hints}")
    except OSError as e:   # URLError, zaman aşımı ve yanıt gelmeden kopan bağlantı
        return 0, {"message": str(e)}
    if limited:
        LIMITER.report(status)
    if len(raw) > MAX_RESPONSE_BYTES:      # beklenmedik büyüklükte yanıt belleğe alınmaz
        return 0, {"message": "yanıt çok büyük"}
    try:
        payload = json.loads(raw) if raw else {}
    except ValueError:
        payload = {"message": raw[:200].decode("utf-8", "replace")}
    return status, payload if isinstance(payload, dict) else {"data": payload}


def store_tokens(db, user_id, name, tokens):
    expires_at = int(time.time()) + int(tokens.get("expires_in", 3600))
    if not db.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone():
        bump(db, "yeni_kullanici")
    db.execute(
        "INSERT INTO users (id, name, access_token, refresh_token, expires_at) VALUES (?,?,?,?,?) "
        "ON CONFLICT(id) DO UPDATE SET name=excluded.name, access_token=excluded.access_token, "
        "refresh_token=excluded.refresh_token, expires_at=excluded.expires_at",
        (user_id, name, seal(tokens["access_token"]), seal(tokens.get("refresh_token", "")), expires_at),
    )


REFRESH_LOCKS = {}               # kullanıcı -> kilit
REFRESH_GUARD = threading.Lock()


def refresh_lock(user_id):
    """Kullanıcıya özel yenileme kilidi: birinin yavaş yenilemesi başka kullanıcıların işlemini bekletmez."""
    with REFRESH_GUARD:
        return REFRESH_LOCKS.setdefault(user_id, threading.Lock())


def fresh_token(db, user):
    """Kullanıcının geçerli access token'ı; yenilenemiyorsa None."""
    if user["expires_at"] - 60 > time.time():
        return unseal(user["access_token"])
    # Refresh token tek kullanımlık olabilir: aynı anda iki iş parçacığı yenilemesin,
    # bekleyen iş parçacığı diğerinin kaydettiği token'ı kullansın.
    with refresh_lock(user["id"]):
        user = db.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        if user is None:        # hesap bu arada silindi
            return None
        if user["expires_at"] - 60 > time.time():
            return unseal(user["access_token"])
        status, tokens = http("POST", CFG["kick_id"] + "/oauth/token", form={
            "grant_type": "refresh_token",
            "refresh_token": unseal(user["refresh_token"]),
            "client_id": CFG["client_id"],
            "client_secret": CFG["client_secret"],
        })
        if status != 200 or "access_token" not in tokens:
            return None
        tokens.setdefault("refresh_token", unseal(user["refresh_token"]))
        store_tokens(db, user["id"], user["name"], tokens)
        return tokens["access_token"]


def to_slug(value):
    """Kullanıcı adı, @ad, kick.com/ad ya da https://kick.com/ad -> kanal slug'ı."""
    value = value.strip() if isinstance(value, str) else ""
    value = re.sub(r"^(https?://)?(www\.)?kick\.com/", "", value, flags=re.I)
    value = value.split("/")[0].split("?")[0].lstrip("@").lower().replace("_", "-")
    if not re.fullmatch(r"[a-z0-9-]{1,25}", value):
        raise ApiError(400, "Geçersiz kullanıcı adı (Kick adları en fazla 25 karakterdir)")
    return value


def lookup_many(db, actor, slugs):
    """Tek istekte birden çok slug sorgular; {slug: user_id} döner, bulunamayanlar sözlükte olmaz.

    Kick'te her kullanıcının bir kanalı vardır; broadcaster_user_id = user_id.
    """
    token = fresh_token(db, actor)
    if not token:
        raise ApiError(401, "Kick oturumun yenilenemedi, yeniden giriş yap")
    status, payload = http("GET", CFG["kick_api"] + "/public/v1/channels?" +
                           urllib.parse.urlencode([("slug", slug) for slug in slugs]), token=token)
    if status == 429:
        raise ApiError(429, "Kick istek sınırına takıldı, biraz sonra tekrar dene")
    if status == 400:
        raise ApiError(400, "Kick bu kullanıcı adını geçersiz buldu")
    if status != 200:
        raise ApiError(502, f"Kick kullanıcı sorgusu başarısız ({status})")
    return {d["slug"]: int(d["broadcaster_user_id"]) for d in payload.get("data") or [] if d.get("slug")}


def lookup_channel(db, actor, name):
    slug = to_slug(name)
    found = lookup_many(db, actor, [slug])
    if slug not in found:
        raise ApiError(404, f"'{slug}' Kick'te bulunamadı")
    return found[slug], slug


def channel_candidates(db, team_id, actor, channel, helpers=None):
    """Bir kanalda denenecek (token, yetki türü, kullanıcı adı) listesi.

    Elle banda: önce işlemi yapan moderatör, olmazsa ekipte olan ve yetkisini ekiple paylaşmayı açmış yayıncı.
    Otomatik çapraz banda (helpers verilir): yalnızca otomatik banlarda yetkisinin kullanılmasına izin veren
    üyeler. Yayıncının elle ekip banları için verdiği izin otomatik banda kullanılmaz.
    """
    users = [(actor, "broadcaster" if actor["id"] == channel["broadcaster_id"] else "mod")]
    for helper in helpers or ():
        if helper["id"] not in {u["id"] for u, _ in users}:
            users.append((helper, "broadcaster" if helper["id"] == channel["broadcaster_id"] else "mod"))
    if helpers is None and channel["broadcaster_id"] not in {u["id"] for u, _ in users}:
        owner = db.execute(
            "SELECT u.* FROM users u JOIN members m ON m.user_id = u.id "
            "WHERE u.id = ? AND m.team_id = ? AND m.lend = 1", (channel["broadcaster_id"], team_id)).fetchone()
        if owner:
            users.append((owner, "broadcaster"))
    return [(fresh_token(db, user), via, user["name"]) for user, via in users]


KICK_ERRORS = {
    0: "Kick'e ulaşılamadı",
    401: "Kick oturumu geçersiz; çıkış yapıp yeniden giriş yap",
    403: "bu kanalda ban yetkin yok (moderatör değilsin)",
    404: "kullanıcı ya da kanal Kick'te bulunamadı",
    429: "Kick istek sınırı; biraz sonra tekrar dene",
}


def call_channel(candidates, body, unban):
    """Yalnızca ağ isteği yapar (iş parçacığında çalışır); (başarılı mı, ayrıntı, yetki türü) döner."""
    detail, via = "", candidates[0][1]
    for token, via, name in candidates:
        if not token:
            detail = f"{name}: Kick oturumu yenilenemedi"
            continue
        for attempt in range(2):
            status, payload = http("DELETE" if unban else "POST",
                                   CFG["kick_api"] + "/public/v1/moderation/bans", token=token, body=body)
            if status != 429 or attempt:
                break
            time.sleep(2)
        if 200 <= status < 300:
            return True, "", via
        detail = f"{status}: {KICK_ERRORS.get(status) or payload.get('message') or payload.get('error') or 'hata'}"
    return False, detail, via


def ban_scope(ban):
    """Banın kapsamı: kanal kimlikleri kümesi; None ise ekibin bütün kanalları."""
    raw = ban["scope"]
    return None if raw is None else set(json.loads(raw))


def team_channel_ids(db, team_id):
    return {r["broadcaster_id"] for r in db.execute(
        "SELECT broadcaster_id FROM channels WHERE team_id = ?", (team_id,))}


def apply_ban(db, ban, actor, unban=False, only_unfinished=False, everywhere=False, only=None, helpers=None):
    """everywhere: ban kaldırılırken kayıtta tutmamış kanallar da denenir (ban Kick'te elle atılmış olabilir).

    only: yalnızca bu kanal kimlikleri denenir. Kapsamı olan bir ban, kapsamı dışındaki kanallara uygulanmaz.
    """
    scope = ban_scope(ban)
    channels = db.execute("SELECT * FROM channels WHERE team_id = ? ORDER BY slug",
                          (ban["team_id"],)).fetchall()
    done = {r["broadcaster_id"]: r["status"] for r in db.execute(
        "SELECT broadcaster_id, status FROM ban_results WHERE ban_id = ?", (ban["id"],))}
    jobs = []
    for channel in channels:
        current = done.get(channel["broadcaster_id"])
        if only is not None and channel["broadcaster_id"] not in only:
            continue
        if scope is not None and not unban and channel["broadcaster_id"] not in scope:
            continue
        if unban and not everywhere and current not in ("ok", "unban_failed"):
            continue
        if only_unfinished and current == "ok":
            continue
        body = {"broadcaster_user_id": channel["broadcaster_id"], "user_id": ban["target_id"]}
        if not unban:
            if ban["duration"]:
                body["duration"] = ban["duration"]
            if ban["reason"]:
                body["reason"] = ban["reason"]
        jobs.append((channel, channel_candidates(db, ban["team_id"], actor, channel, helpers), body))
    if not jobs:
        return
    if not unban:
        # Kick, banı sonucu buraya yazılmadan önce geri bildirebilir; otomatik çapraz ban onu yeni bir ban sanmasın.
        mark_inflight(ban["target_id"], [job[0]["broadcaster_id"] for job in jobs])
    # Kanallara aynı anda istek atılır; veritabanına yalnızca bu iş parçacığı yazar.
    with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL_CHANNELS, len(jobs))) as pool:
        outcomes = list(pool.map(lambda job: call_channel(job[1], job[2], unban), jobs))
    for (channel, _, _), (ok, detail, via) in zip(jobs, outcomes):
        status = ("unbanned" if ok else "unban_failed") if unban else ("ok" if ok else "failed")
        try:
            db.execute(
                "INSERT INTO ban_results (ban_id, broadcaster_id, status, detail, via, updated_at) "
                "VALUES (?,?,?,?,?,?) ON CONFLICT(ban_id, broadcaster_id) DO UPDATE SET "
                "status=excluded.status, detail=excluded.detail, via=excluded.via, "
                "updated_at=excluded.updated_at",
                (ban["id"], channel["broadcaster_id"], status, detail, via, int(time.time())))
        except sqlite3.IntegrityError:
            return      # kayıt Kick istekleri sürerken silindi (ör. Geçmiş temizlendi); yazılacak yer kalmadı


INFLIGHT = {}                    # (hedef, kanal) -> Magnetosphere'in o kanala ban isteğini yolladığı an


def mark_inflight(target_id, channels):
    now = time.time()
    with LOGIN_LOCK:
        for key in [k for k, at in INFLIGHT.items() if now - at > 600]:
            del INFLIGHT[key]
        for channel in channels:
            INFLIGHT[(target_id, channel)] = now


def ban_json(db, ban):
    results = {r["broadcaster_id"]: r for r in db.execute(
        "SELECT * FROM ban_results WHERE ban_id = ?", (ban["id"],))}
    scope = ban_scope(ban)
    # Kapsamı olan banda yalnızca seçilen kanallar (ve sonucu olanlar) görünür; diğerleri "uygulanmadı" sayılmaz.
    channels = [c for c in db.execute("SELECT * FROM channels WHERE team_id = ? ORDER BY slug",
                                      (ban["team_id"],)).fetchall()
                if scope is None or c["broadcaster_id"] in scope or c["broadcaster_id"] in results]
    creator = db.execute("SELECT name FROM users WHERE id = ?", (ban["created_by"],)).fetchone()
    # Süreli uzaklaştırma her kanalda uygulandığı andan itibaren işler; en son uygulanan kanal bitişi belirler.
    expires_at = None
    if ban["duration"]:
        applied = [r["updated_at"] for r in results.values() if r["status"] == "ok"]
        expires_at = max(applied or [ban["created_at"]]) + ban["duration"] * 60
    return {
        "id": ban["id"],
        "target_id": ban["target_id"],
        "target_name": ban["target_name"],
        "reason": ban["reason"],
        "duration": ban["duration"],
        "expires_at": expires_at,
        "created_by": creator["name"] if creator else "?",
        "created_by_id": ban["created_by"],
        "created_at": ban["created_at"],
        "revoked_at": ban["revoked_at"],
        # Liste sorgusu bunu kayıtla birlikte getirir (is_stalled); tek kayıtta ayrıca sorulur.
        "stalled": bool(ban["is_stalled"]) if "is_stalled" in ban.keys() else ban_stalled(db, ban),
        "external": bool(ban["external"]),
        "auto_source": ban["auto_source"],
        "results": [{
            "broadcaster_id": c["broadcaster_id"],
            "slug": c["slug"],
            "status": results[c["broadcaster_id"]]["status"] if c["broadcaster_id"] in results else "pending",
            "detail": results[c["broadcaster_id"]]["detail"] if c["broadcaster_id"] in results else "",
            "via": results[c["broadcaster_id"]]["via"] if c["broadcaster_id"] in results else "",
        } for c in channels],
    }


# ---------------------------------------------------------------- handlers

class Req:
    def __init__(self, db, query, body, user, ip=""):
        self.db, self.query, self.body, self.user, self.ip = db, query, body, user, ip
        self.role = None   # team_for doldurur: kullanıcının o ekipteki rolü


LOGIN_HITS = {}                  # adres -> son giriş denemelerinin zamanları
PRUNED = {"login": 0.0, "request": 0.0}   # sayaç sözlüklerinin en son ayıklandığı an
LOGIN_LOCK = threading.Lock()


def login_key(ip):
    """Giriş sınırının anahtarı: IPv6'da abonenin /64 öneki (tek abone 2^64 adres kullanabilir), IPv4'te adres."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if addr.version == 6 else ip


def throttle_login(ip):
    """Giriş başlatma oturum gerektirmez; aynı adresten art arda çağrılıp veritabanı şişirilemesin."""
    now = time.time()
    with LOGIN_LOCK:
        if len(LOGIN_HITS) > 10_000 and now - PRUNED["login"] > 30:
            # Sözlüğü topluca boşaltmak sınırı herkes için sıfırlardı (çok adresli biri bunu bilerek tetikleyebilir);
            # yalnızca penceresi dolmuş adresler atılır.
            PRUNED["login"] = now
            for key in [k for k, v in LOGIN_HITS.items() if not v or v[-1] <= now - LOGIN_WINDOW]:
                del LOGIN_HITS[key]
        hits = [t for t in LOGIN_HITS.get(ip, []) if t > now - LOGIN_WINDOW]
        LOGIN_HITS[ip] = hits
        if len(hits) >= LOGIN_LIMIT:
            raise ApiError(429, "Çok fazla giriş denemesi, birkaç dakika sonra tekrar dene")
        hits.append(now)


REQUEST_HITS = {}                # kullanıcı -> (pencere başlangıcı, istek sayısı)


def throttle_user(user_id):
    """Tek bir hesap sunucuyu istek yağmuruna tutamasın."""
    now = time.time()
    with LOGIN_LOCK:
        if len(REQUEST_HITS) > 50_000 and now - PRUNED["request"] > 30:
            PRUNED["request"] = now
            for key in [k for k, (at, _) in REQUEST_HITS.items() if now - at > REQUEST_WINDOW]:
                del REQUEST_HITS[key]
        start, count = REQUEST_HITS.get(user_id, (now, 0))
        if now - start > REQUEST_WINDOW:
            start, count = now, 0
        REQUEST_HITS[user_id] = (start, count + 1)
    if count >= REQUEST_LIMIT:
        raise ApiError(429, "Çok hızlı istek gönderiyorsun; bir dakika sonra tekrar dene")


KICK_CALLS = {}                  # kullanıcı -> Kick'e giden, sürmekte olan işlem sayısı


@contextlib.contextmanager
def kick_slot(user_id):
    """Bir kullanıcının aynı anda yürüttüğü Kick işlemlerini sınırlar.

    Kick isteklerinin hız sınırı tüm kullanıcılar için ortak; 50 kanallı bir ekipte art arda gelen
    banlar diğer herkesin işlemini bekletebilir.
    """
    with LOGIN_LOCK:
        if KICK_CALLS.get(user_id, 0) >= MAX_KICK_CALLS_PER_USER:
            raise ApiError(429, "Önceki işlemin bitmesini bekle, sonra tekrar dene")
        KICK_CALLS[user_id] = KICK_CALLS.get(user_id, 0) + 1
    try:
        yield
    finally:
        with LOGIN_LOCK:
            KICK_CALLS[user_id] -= 1
            if not KICK_CALLS[user_id]:
                del KICK_CALLS[user_id]


def role_of(team, user_id, role):
    if team["owner_id"] == user_id:
        return "owner"
    return role if role in ASSIGNABLE else "viewer"


def team_for(req, team_id, need="viewer"):
    """Kullanıcının üyesi olduğu ekibi döndürür; rolü `need`in altındaysa 403."""
    team = req.db.execute(
        "SELECT t.*, m.role, m.lend, m.autoban_lend FROM teams t JOIN members m ON m.team_id = t.id "
        "WHERE t.id = ? AND m.user_id = ?", (int(team_id), req.user["id"])).fetchone()
    if not team:
        raise ApiError(404, "Ekip bulunamadı")
    req.role = role_of(team, req.user["id"], team["role"])
    if ROLES[req.role] < ROLES[need]:
        raise ApiError(403, NEED_MESSAGE[need])
    return team


def ban_for(req, team, ban_id):
    ban = req.db.execute("SELECT * FROM bans WHERE id = ? AND team_id = ?",
                         (int(ban_id), team["id"])).fetchone()
    if not ban:
        raise ApiError(404, "Ban kaydı bulunamadı")
    return ban


def auth_login(req):
    redirect = req.query.get("redirect", "")
    match = REDIRECT_RE.fullmatch(redirect)
    if not match or (CFG["extension_ids"] and (match.group(1) or match.group(2)) not in CFG["extension_ids"]):
        # Tarayıcılar dönüş adresini farklı alanlarda üretebiliyor; reddedilenin yalnızca alanı yazılır.
        print(f"Giriş reddedildi: redirect alanı {urllib.parse.urlsplit(redirect).hostname or '-'!r}")
        raise ApiError(400, "Geçersiz redirect adresi")
    if not CFG["client_id"] or not CFG["client_secret"]:
        raise ApiError(500, "Sunucuda KICK_CLIENT_ID / KICK_CLIENT_SECRET ayarlı değil")
    throttle_login(login_key(req.ip))
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    # Giriş penceresi Kick'ten döndüğünde panelin dili bilinmez; dil, state'in sonuna eklenip geri gelir.
    if req.query.get("lang") in LANGS:
        state += "." + req.query["lang"]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    req.db.execute("DELETE FROM oauth_states WHERE created_at < ?", (int(time.time()) - 600,))
    # Tablo dolunca yeni giriş reddedilmez, en eski bekleyen istek atılır: reddetmek, tabloyu dolu tutan birinin
    # herkesin girişini kilitlemesine izin verirdi. Gerçek bir giriş saniyeler sürer; en eskiler çoktan terk edilmiştir.
    waiting = req.db.execute("SELECT COUNT(*) FROM oauth_states").fetchone()[0]
    if waiting >= MAX_OAUTH_STATES:
        req.db.execute("DELETE FROM oauth_states WHERE state IN (SELECT state FROM oauth_states "
                       "ORDER BY created_at LIMIT ?)", (waiting - MAX_OAUTH_STATES + 1,))
    req.db.execute("INSERT INTO oauth_states VALUES (?,?,?,?)",
                   (state, verifier, redirect, int(time.time())))
    raise Redirect(CFG["kick_id"] + "/oauth/authorize?" + urllib.parse.urlencode({
        "client_id": CFG["client_id"],
        "response_type": "code",
        "redirect_uri": CFG["public_url"] + "/auth/callback",
        "scope": SCOPES,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }))


def auth_callback(req):
    # Tek adımda okunup silinir: aynı state ile aynı anda gelen iki istekten yalnızca biri geçer.
    row = req.db.execute("DELETE FROM oauth_states WHERE state = ? RETURNING *",
                         (req.query.get("state", ""),)).fetchone()
    if not row or row["created_at"] < time.time() - 600:
        raise ApiError(400, "Giriş isteği geçersiz ya da süresi dolmuş")

    def fail(message):
        # Bu noktada pencere Kick'ten dönmüştür; ham JSON yerine extension'a dönülür, mesajı panel gösterir.
        suffix = row["state"].rpartition(".")[2]
        lang = suffix if suffix in LANGS else "tr"
        return Redirect(row["redirect"].split("#")[0] + "#error=" + urllib.parse.quote(localize(message, lang)))

    if "code" not in req.query:
        raise fail("Kick girişi onaylanmadı")
    status, tokens = http("POST", CFG["kick_id"] + "/oauth/token", form={
        "grant_type": "authorization_code",
        "code": req.query["code"],
        "client_id": CFG["client_id"],
        "client_secret": CFG["client_secret"],
        "redirect_uri": CFG["public_url"] + "/auth/callback",
        "code_verifier": row["verifier"],
    })
    if status != 200 or "access_token" not in tokens:
        raise fail("Kick girişi tamamlanamadı; biraz sonra tekrar dene")
    status, me = http("GET", CFG["kick_api"] + "/public/v1/users", token=tokens["access_token"])
    data = me.get("data") or []
    if status != 200 or not data:
        raise fail("Kick hesap bilgisi alınamadı; biraz sonra tekrar dene")
    user_id = int(data[0]["user_id"])
    store_tokens(req.db, user_id, data[0].get("name") or str(user_id), tokens)
    session = secrets.token_urlsafe(32)
    now = int(time.time())
    req.db.execute("DELETE FROM sessions WHERE last_used < ?", (now - SESSION_TTL,))
    req.db.execute("INSERT INTO sessions (token_hash, user_id, created_at, last_used) VALUES (?,?,?,?)",
                   (hashlib.sha256(session.encode()).hexdigest(), user_id, now, now))
    raise Redirect(row["redirect"].split("#")[0] + "#token=" + session)


def auth_logout(req):
    req.db.execute("DELETE FROM sessions WHERE user_id = ?", (req.user["id"],))
    return {}


def health(req):
    return {"ok": True, "version": VERSION}


ANNOUNCE_LEVELS = ("normal", "kritik")


def announcements(req):
    """Şu an geçerli duyurular (oturum gerekmez; kişiye özel bilgi içermez). En yeni önce."""
    now = int(time.time())
    rows = req.db.execute("SELECT id, level, texts, link, starts_at, ends_at FROM announcements "
                          "WHERE starts_at <= ? AND ends_at > ? ORDER BY starts_at DESC, id DESC LIMIT 20",
                          (now, now)).fetchall()
    return {"announcements": [{"id": r["id"], "level": r["level"], "texts": json.loads(r["texts"]),
                               "link": r["link"] if (r["link"] or "").startswith("https://") else None,
                               "starts_at": r["starts_at"], "ends_at": r["ends_at"]} for r in rows]}


def me(req):
    teams = req.db.execute(
        "SELECT t.id, t.name, t.owner_id, m.role FROM teams t JOIN members m ON m.team_id = t.id "
        "WHERE m.user_id = ? ORDER BY t.name", (req.user["id"],)).fetchall()
    return {
        "user": {"id": req.user["id"], "name": req.user["name"]},
        # Panel, ekip kuramayacak kullanıcıya "Yeni ekip" alanını hiç göstermez.
        "can_create_team": not CFG["team_creators"] or req.user["id"] in CFG["team_creators"],
        "teams": [{"id": t["id"], "name": t["name"], "owner": t["owner_id"] == req.user["id"],
                   "role": role_of(t, req.user["id"], t["role"])} for t in teams],
    }


def delete_team(db, team_id):
    """Ekibi ve ona bağlı her kaydı siler; Kick'teki banlara dokunmaz. İşlemi (transaction) çağıran açar."""
    bump(db, "silinen_ekip")
    bump(db, "silinen_ban", db.execute("SELECT COUNT(*) FROM bans WHERE team_id = ?", (team_id,)).fetchone()[0])
    db.execute("DELETE FROM ban_results WHERE ban_id IN (SELECT id FROM bans WHERE team_id = ?)", (team_id,))
    for table in ("bans", "queue", "autoban_jobs", "channels", "members", "former_members"):
        db.execute(f"DELETE FROM {table} WHERE team_id = ?", (team_id,))
    db.execute("DELETE FROM teams WHERE id = ?", (team_id,))


def account_delete(req):
    """Hesabı ve ona bağlı verileri siler, Kick'e verilen yetkiyi geri alır.

    Başkalarının da üyesi olduğu ekipler habersizce yok olmasın diye önce devir ya da silme istenir.
    """
    uid = req.user["id"]
    with transaction(req.db):
        # Kontrol silmeyle aynı işlemde: bu sırada ekibe katılan biri olursa ekip habersiz silinmez.
        shared = req.db.execute(
            "SELECT name FROM teams t WHERE owner_id = ? AND "
            "(SELECT COUNT(*) FROM members m WHERE m.team_id = t.id) > 1 ORDER BY name", (uid,)).fetchall()
        if shared:
            names = ", ".join(f'"{t["name"]}"' for t in shared)
            raise ApiError(409, f"Önce şu ekiplerin sahipliğini devret ya da ekipleri sil: {names}")
        for team in req.db.execute("SELECT id FROM teams WHERE owner_id = ?", (uid,)).fetchall():
            delete_team(req.db, team["id"])
        # Hesapla birlikte "rolü düşürüldü / çıkarıldı" kaydı da silinir. Kişi aynı Kick hesabıyla yeniden
        # giriş yapıp eski kodla daha yüksek rolde dönemesin diye o ekiplerin davet kodu yenilenir.
        restricted = req.db.execute(
            "SELECT t.id FROM teams t JOIN members m ON m.team_id = t.id WHERE m.user_id = ? "
            "AND m.role = 'viewer' AND t.join_role != 'viewer' UNION "
            "SELECT t.id FROM teams t JOIN former_members f ON f.team_id = t.id WHERE f.user_id = ? "
            "AND (f.removed = 1 OR (f.role = 'viewer' AND t.join_role != 'viewer'))", (uid, uid)).fetchall()
        for team in restricted:
            new_invite(req.db, team["id"])
        req.db.execute("DELETE FROM former_members WHERE user_id = ?", (uid,))
        req.db.execute("DELETE FROM members WHERE user_id = ?", (uid,))
        req.db.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
        # Başka ekiplerin listesinde bu kullanıcının attığı banlar kalır, ama Kick kimliği kalmaz.
        forget_user(req.db, uid)
    # Yetki, silme tamamlandıktan sonra geri alınır (tokenlar req.user'da). Başarısız olursa kullanıcı erişimi
    # Kick ayarlarından da iptal edebilir; yanıt bunu bildirir (kick_revoked).
    revoked = True
    for kind in ("access_token", "refresh_token"):
        token = unseal(req.user[kind])
        if token:
            params = {"token": token, "token_hint_type": kind}
            status, _ = http("POST", CFG["kick_id"] + "/oauth/revoke?" + urllib.parse.urlencode(params), form=params)
            revoked = revoked and 200 <= status < 300
    return {"kick_revoked": revoked}


def team_create(req):
    name = text_field(req.body, "name", "Ekip adı")[:60]
    if not name:
        raise ApiError(400, "Ekip adı gerekli")
    if CFG["team_creators"] and req.user["id"] not in CFG["team_creators"]:
        raise ApiError(403, "Bu sunucuda yeni ekip kurma kapalı. Ekibinden bir davet kodu isteyip katılabilirsin.")
    code = secrets.token_urlsafe(9)
    # Sayım ve kayıt aynı işlemde: aynı anda gelen istekler sınırı aşamaz.
    with transaction(req.db):
        owned = req.db.execute("SELECT COUNT(*) FROM teams WHERE owner_id = ?", (req.user["id"],)).fetchone()[0]
        if owned >= MAX_TEAMS_OWNED:
            raise ApiError(400, f"En fazla {MAX_TEAMS_OWNED} ekip kurabilirsin; kullanmadığın bir ekibi silip tekrar dene")
        bump(req.db, "yeni_ekip")
        # Otomatik çapraz ban açık başlar; banları yaymak için bir üyenin yetkisini açması yine gerekir.
        cur = req.db.execute("INSERT INTO teams (name, invite_code, invite_hash, owner_id, autoban) VALUES (?,?,?,?,2)",
                             (name, seal(code), invite_hash(code), req.user["id"]))
        # Yayıncı yetkisi paylaşımı kuran için de kapalı başlar; Ekip sekmesinden kendisi açar.
        req.db.execute("INSERT INTO members (team_id, user_id, role, lend) VALUES (?,?,'owner',0)",
                       (cur.lastrowid, req.user["id"]))
        # Kuranın kendi kanalı baştan listede olsun; Kick'te kanal kimliği kullanıcı kimliğiyle aynıdır.
        # Kick'e sormadan addan türetilir, slug yalnızca gösterim için. Sahip isterse kaldırabilir.
        try:
            slug = to_slug(req.user["name"])
        except ApiError:
            slug = None
        if slug:
            req.db.execute("INSERT INTO channels (team_id, broadcaster_id, slug) VALUES (?,?,?)",
                           (cur.lastrowid, req.user["id"], slug))
    return {"id": cur.lastrowid}


def invite_rotate(req, team_id):
    """Eski davet kodunu geçersiz kılar; kod yanlış ellere geçtiyse kullanılır."""
    team = team_for(req, team_id, need="admin")
    with transaction(req.db):
        code = new_invite(req.db, team["id"])
        # Yeni kod yeni bir davettir: çıkarılmış üye bu kodu alırsa katılabilir (son rolünü aşamaz).
        req.db.execute("UPDATE former_members SET removed = 0 WHERE team_id = ?", (team["id"],))
    return {"invite_code": code}


def team_update(req, team_id):
    """Ekip ayarları: ad, davet koduyla katılanların başlangıç rolü, sohbet olaylarının toplanması ve
    otomatik çapraz ban. Yalnızca ekip sahibi değiştirir."""
    team = team_for(req, team_id, need="owner")
    if "name" in req.body:
        name = text_field(req.body, "name", "Ekip adı")[:60]
        if not name:
            raise ApiError(400, "Ekip adı gerekli")
        req.db.execute("UPDATE teams SET name = ? WHERE id = ?", (name, team["id"]))
    if "join_role" in req.body:
        if req.body["join_role"] not in ("viewer", "mod"):
            raise ApiError(400, "Yeni katılanlar moderatör ya da izleyici olarak başlayabilir")
        req.db.execute("UPDATE teams SET join_role = ? WHERE id = ?", (req.body["join_role"], team["id"]))
    if "collect" in req.body:
        if not isinstance(req.body["collect"], bool):
            raise ApiError(400, "Geçersiz istek")
        req.db.execute("UPDATE teams SET collect = ? WHERE id = ?", (int(req.body["collect"]), team["id"]))
        if not req.body["collect"]:
            # Olaylar gelmezse otomatik çapraz ban çalışamaz; ikisi birlikte kapanır.
            req.db.execute("UPDATE teams SET autoban = 0 WHERE id = ?", (team["id"],))
    if "autoban_mode" in req.body:
        mode = AUTOBAN_MODES.get(req.body["autoban_mode"])
        if mode is None:
            raise ApiError(400, "Geçersiz istek")
        # Çalışması için kanal olaylarının toplanması gerekir. Açık ya da önizlemeye almak frenin uyarısını siler.
        req.db.execute("UPDATE teams SET autoban = ?, autoban_paused_at = NULL, collect = MAX(collect, ?) "
                       "WHERE id = ?", (mode, int(mode > 0), team["id"]))
        if mode == 2 and req.body.get("lend_self") is True:
            # Tek tıkla açma: sahip, onay penceresinde kendi yetkisinin kullanılmasına da izin verdi.
            req.db.execute("UPDATE members SET autoban_lend = 1 WHERE team_id = ? AND user_id = ?",
                           (team["id"], req.user["id"]))
    for key in ("autoban_timeouts", "autoban_bots", "autoban_outsiders"):
        if key in req.body:
            if not isinstance(req.body[key], bool):
                raise ApiError(400, "Geçersiz istek")
            req.db.execute(f"UPDATE teams SET {key} = ? WHERE id = ?", (int(req.body[key]), team["id"]))
    if "autoban_sources" in req.body:
        sources = req.body["autoban_sources"]
        if sources is not None and (not isinstance(sources, list) or len(sources) > MAX_CHANNELS_PER_TEAM
                                    or not all(isinstance(x, int) and not isinstance(x, bool) for x in sources)):
            raise ApiError(400, "Geçersiz istek")
        if sources is not None:      # yalnızca ekibin kanalları kaynak olabilir
            own = {r[0] for r in req.db.execute("SELECT broadcaster_id FROM channels WHERE team_id = ?", (team["id"],))}
            if not set(sources) <= own:
                raise ApiError(400, "Geçersiz istek")
        req.db.execute("UPDATE teams SET autoban_sources = ? WHERE id = ?",
                       (None if sources is None else json.dumps(sorted(set(sources))), team["id"]))
    return {}


def team_join(req):
    team = req.db.execute("SELECT * FROM teams WHERE invite_hash = ?",
                          (invite_hash(text_field(req.body, "invite_code", "Davet kodu")),)).fetchone()
    if not team:
        raise ApiError(404, "Davet kodu geçersiz")
    count = lambda where, arg: req.db.execute(f"SELECT COUNT(*) FROM members WHERE {where}", (arg,)).fetchone()[0]
    if not req.db.execute("SELECT 1 FROM members WHERE team_id = ? AND user_id = ?",
                          (team["id"], req.user["id"])).fetchone():
        if count("user_id = ?", req.user["id"]) >= MAX_TEAMS_JOINED:
            raise ApiError(400, f"En fazla {MAX_TEAMS_JOINED} ekibe üye olabilirsin")
        if count("team_id = ?", team["id"]) >= MAX_MEMBERS_PER_TEAM:
            raise ApiError(400, "Bu ekip dolu; ekip sahibine haber ver")
        # Daha önce ayrılan üye son rolünden yükseğiyle dönemez; çıkarılan üye için bu kod geçersizdir.
        former = req.db.execute("SELECT role, removed FROM former_members WHERE team_id = ? AND user_id = ?",
                                (team["id"], req.user["id"])).fetchone()
        if former and former["removed"]:
            raise ApiError(404, "Davet kodu geçersiz")
        role = team["join_role"]
        if former and ROLES.get(former["role"], 0) < ROLES[role]:
            role = former["role"]
        # Yayıncı yetkisi paylaşımı kapalı başlar: katılan kişi isterse Ekip sekmesinden kendisi açar.
        with transaction(req.db):
            # Bu arada ekip silindiyse ya da kod yenilendiyse katılım olmaz.
            if not req.db.execute("SELECT 1 FROM teams WHERE id = ? AND invite_hash = ?",
                                  (team["id"], team["invite_hash"])).fetchone():
                raise ApiError(404, "Davet kodu geçersiz")
            if req.db.execute("SELECT 1 FROM members WHERE team_id = ? AND user_id = ?",
                              (team["id"], req.user["id"])).fetchone():
                return {"id": team["id"], "name": team["name"], "already": True}
            # Sınırlar işlem içinde yeniden sayılır: aynı anda katılanlar sınırı aşamaz.
            if count("user_id = ?", req.user["id"]) >= MAX_TEAMS_JOINED:
                raise ApiError(400, f"En fazla {MAX_TEAMS_JOINED} ekibe üye olabilirsin")
            if count("team_id = ?", team["id"]) >= MAX_MEMBERS_PER_TEAM:
                raise ApiError(400, "Bu ekip dolu; ekip sahibine haber ver")
            req.db.execute("INSERT INTO members (team_id, user_id, role, lend) VALUES (?,?,?,0)",
                           (team["id"], req.user["id"], role))
            bump(req.db, "ekibe_katilim")
            req.db.execute("DELETE FROM former_members WHERE team_id = ? AND user_id = ?",
                           (team["id"], req.user["id"]))
        return {"id": team["id"], "name": team["name"], "already": False}
    return {"id": team["id"], "name": team["name"], "already": True}


def invite_preview(req):
    """Davet bağlantısıyla katılmadan önce panelde gösterilir: kişi kimin, hangi ekibine katıldığını görür."""
    team = req.db.execute(
        "SELECT t.id, t.name, t.join_role, u.name AS owner FROM teams t LEFT JOIN users u ON u.id = t.owner_id "
        "WHERE t.invite_hash = ?", (invite_hash(text_field(req.body, "invite_code", "Davet kodu")),)).fetchone()
    if not team:
        raise ApiError(404, "Davet kodu geçersiz")
    member = req.db.execute("SELECT 1 FROM members WHERE team_id = ? AND user_id = ?",
                            (team["id"], req.user["id"])).fetchone()
    return {"id": team["id"], "name": team["name"], "owner": team["owner"] or "",
            "join_role": team["join_role"], "member": bool(member)}


def team_get(req, team_id):
    team = team_for(req, team_id)
    members = req.db.execute(
        "SELECT u.id, u.name, m.role, m.lend, m.autoban_lend FROM users u JOIN members m ON m.user_id = u.id "
        "WHERE m.team_id = ? ORDER BY u.name", (team["id"],)).fetchall()
    member_ids = {m["id"] for m in members}
    lenders = {m["id"] for m in members if m["lend"]}
    channels = req.db.execute("SELECT * FROM channels WHERE team_id = ? ORDER BY slug",
                              (team["id"],)).fetchall()
    karma_on = karma_acik(team["id"])
    return {
        "id": team["id"],
        "name": team["name"],
        "owner": team["owner_id"] == req.user["id"],
        "role": req.role,
        "lend": bool(team["lend"]),
        "join_role": team["join_role"],
        "collect": bool(team["collect"]),
        "autoban_mode": AUTOBAN_MODE_NAMES[team["autoban"]],
        "autoban_timeouts": bool(team["autoban_timeouts"]),
        "autoban_bots": bool(team["autoban_bots"]),
        "autoban_outsiders": bool(team["autoban_outsiders"]),
        "autoban_sources": json.loads(team["autoban_sources"]) if team["autoban_sources"] else None,
        "autoban_paused_at": team["autoban_paused_at"],
        "autoban_preview_7d": req.db.execute(
            "SELECT COUNT(*) FROM autoban_jobs WHERE team_id = ? AND status = 'preview' AND created_at > ?",
            (team["id"], int(time.time()) - 7 * 86400)).fetchone()[0],
        "autoban_lend": bool(team["autoban_lend"]),
        "karma": karma_on,
        # Yetkisinin otomatik çapraz banda kullanılmasına izin veren üye sayısı (kimler olduğu üye listesinde).
        "autoban_helpers": sum(1 for m in members if m["autoban_lend"]),
        # Davet kodu ban yetkisi dağıtır; yalnızca onu yönetebilenler görür.
        "invite_code": unseal(team["invite_code"]) if ROLES[req.role] >= ROLES["admin"] else "",
        "members": [{"id": m["id"], "name": m["name"], "owner": m["id"] == team["owner_id"],
                     "role": role_of(team, m["id"], m["role"]), "autoban": bool(m["autoban_lend"])}
                    for m in members],
        # broadcaster_joined: kanalın yayıncısı ekipte ve yetkisini paylaşıyor (ban onun yetkisiyle de tutar).
        "channels": [{"broadcaster_id": c["broadcaster_id"], "slug": c["slug"],
                      "broadcaster_joined": c["broadcaster_id"] in lenders,
                      "broadcaster_member": c["broadcaster_id"] in member_ids,
                      **({"karma": kanal_karma(c)} if karma_on else {})} for c in channels],
    }


def member_lend(req, team_id):
    """Üyenin, kendi kanalında yayıncı yetkisini ekibe açıp kapatması. Yalnızca kendisi değiştirebilir."""
    team = team_for(req, team_id)
    lend = req.body.get("lend")
    if not isinstance(lend, bool):
        raise ApiError(400, "Geçersiz istek")
    req.db.execute("UPDATE members SET lend = ? WHERE team_id = ? AND user_id = ?",
                   (int(lend), team["id"], req.user["id"]))
    return {"lend": lend}


def autoban_preview(req, team_id):
    """Önizlemede kaydedilenler: açık olsaydı hangi ban hangi kanallara yayılacaktı (son 7 gün, en yeni önce)."""
    team = team_for(req, team_id, need="mod")
    slugs = {r["broadcaster_id"]: r["slug"] for r in req.db.execute(
        "SELECT broadcaster_id, slug FROM channels WHERE team_id = ?", (team["id"],))}
    rows = req.db.execute(
        "SELECT * FROM autoban_jobs WHERE team_id = ? AND status = 'preview' AND created_at > ? "
        "ORDER BY id DESC LIMIT 100", (team["id"], int(time.time()) - 7 * 86400)).fetchall()
    return {"items": [{
        "target_name": r["target_name"],
        "source": slugs.get(r["broadcaster_id"], ""),
        "moderator": r["moderator_name"] or "",
        "reason": r["reason"],
        "duration": r["duration"],
        "created_at": r["created_at"],
        "channels": sorted(v for k, v in slugs.items() if k != r["broadcaster_id"]),
    } for r in rows]}


def member_autoban(req, team_id):
    """Üyenin, otomatik çapraz banlarda kendi Kick moderatör yetkisinin kullanılmasına izin vermesi.

    Yalnızca kendisi değiştirebilir; izleyiciler ban atamadığı için açamaz.
    """
    team = team_for(req, team_id, need="mod")
    lend = req.body.get("lend")
    if not isinstance(lend, bool):
        raise ApiError(400, "Geçersiz istek")
    req.db.execute("UPDATE members SET autoban_lend = ? WHERE team_id = ? AND user_id = ?",
                   (int(lend), team["id"], req.user["id"]))
    return {"lend": lend}


def member_role(req, team_id, user_id):
    """Üyenin rolünü değiştirir; rol "owner" ise sahipliği ona devreder (eski sahip yönetici olur)."""
    team = team_for(req, team_id, need="owner")
    user_id, role = int(user_id), req.body.get("role")
    if user_id == team["owner_id"]:
        raise ApiError(400, "Ekip sahibinin rolü değiştirilemez; sahipliği başka bir üyeye devredebilirsin")
    if not req.db.execute("SELECT 1 FROM members WHERE team_id = ? AND user_id = ?",
                          (team["id"], user_id)).fetchone():
        raise ApiError(404, "Üye bulunamadı")
    if role == "owner":
        with transaction(req.db):
            # Kontroller devirle aynı işlemde: devralacak üye bu arada ayrıldıysa ekip sahipsiz kalmaz.
            if not req.db.execute("SELECT 1 FROM members WHERE team_id = ? AND user_id = ?",
                                  (team["id"], user_id)).fetchone():
                raise ApiError(404, "Üye bulunamadı")
            if req.db.execute("SELECT owner_id FROM teams WHERE id = ?", (team["id"],)).fetchone()[0] != req.user["id"]:
                raise ApiError(403, "Bunu yalnızca ekip sahibi yapabilir")
            owned = req.db.execute("SELECT COUNT(*) FROM teams WHERE owner_id = ?", (user_id,)).fetchone()[0]
            if owned >= MAX_TEAMS_OWNED:
                raise ApiError(400, "Bu üye daha fazla ekibin sahibi olamaz")
            req.db.execute("UPDATE teams SET owner_id = ? WHERE id = ?", (user_id, team["id"]))
            req.db.execute("UPDATE members SET role = 'owner' WHERE team_id = ? AND user_id = ?",
                           (team["id"], user_id))
            req.db.execute("UPDATE members SET role = 'admin' WHERE team_id = ? AND user_id = ?",
                           (team["id"], req.user["id"]))
    elif role in ASSIGNABLE:
        req.db.execute("UPDATE members SET role = ?, autoban_lend = CASE WHEN role = ? THEN autoban_lend ELSE 0 END "
                       "WHERE team_id = ? AND user_id = ?", (role, role, team["id"], user_id))
    else:
        raise ApiError(400, "Geçersiz rol")
    return {}


def owner_now(db, team_id):
    """Ekibin işlem içindeki güncel sahibi (istek başında okunan kayıt bu arada değişmiş olabilir)."""
    row = db.execute("SELECT owner_id FROM teams WHERE id = ?", (team_id,)).fetchone()
    return row[0] if row else None


def leave_team(db, team, user_id, role, removed):
    """Üyeliği siler ve son rolü saklar: aynı davet koduyla daha yüksek rolde dönülemez."""
    db.execute("INSERT OR REPLACE INTO former_members (team_id, user_id, role, removed) VALUES (?,?,?,?)",
               (team["id"], user_id, role_of(team, user_id, role), int(removed)))
    db.execute("DELETE FROM members WHERE team_id = ? AND user_id = ?", (team["id"], user_id))


def team_leave(req, team_id):
    team = team_for(req, team_id)
    if req.role == "owner":
        raise ApiError(400, "Ekip sahibi ayrılamaz; önce sahipliği başka bir üyeye devret ya da ekibi sil")
    with transaction(req.db):
        if owner_now(req.db, team["id"]) == req.user["id"]:     # sahiplik bu arada ona devredildiyse
            raise ApiError(400, "Ekip sahibi ayrılamaz; önce sahipliği başka bir üyeye devret ya da ekibi sil")
        leave_team(req.db, team, req.user["id"], team["role"], removed=False)
    return {}


def member_remove(req, team_id, user_id):
    team = team_for(req, team_id, need="admin")
    user_id = int(user_id)
    if user_id == team["owner_id"]:
        raise ApiError(400, "Ekip sahibi çıkarılamaz")
    target = req.db.execute("SELECT role FROM members WHERE team_id = ? AND user_id = ?",
                            (team["id"], user_id)).fetchone()
    if not target:
        raise ApiError(404, "Üye bulunamadı")
    # Yönetici başka bir yöneticiyi ya da kendini çıkaramaz; kendisi için "ekipten ayrıl" vardır.
    if ROLES[role_of(team, user_id, target["role"])] >= ROLES[req.role]:
        raise ApiError(403, "Yalnızca kendinden düşük yetkili üyeleri çıkarabilirsin")
    with transaction(req.db):
        if owner_now(req.db, team["id"]) == user_id:            # sahiplik bu arada ona devredildiyse
            raise ApiError(400, "Ekip sahibi çıkarılamaz")
        leave_team(req.db, team, user_id, target["role"], removed=True)
    return {}


def team_delete(req, team_id):
    """Ekibi ve ona bağlı her kaydı siler. Kick'teki banlara dokunmaz."""
    team = team_for(req, team_id, need="owner")
    with transaction(req.db):
        delete_team(req.db, team["id"])
    return {}


def can_moderate(db, team_id, actor, broadcaster_id):
    """Ekleyen kişinin kanalda yetkisi var mı? Yoksa herkes ekibine yabancı kanallar ekleyip her banda
    Kick'e boşa istek attırabilirdi (ortak istek hızını diğer ekiplerin aleyhine tüketir).

    Kanal kendisininse ya da yayıncısı ekipteyse sorulmaz. Değilse Kick'e zararsız bir istekle sorulur:
    kişi o kanalda kendi banını kaldırmayı dener. Kick'te moderatörlüğü soran bir uç yok; yalnızca açık bir
    403 "yetkin yok" sayılır, başka her yanıt (2xx, 400, 404) ekleme lehine yorumlanır.
    """
    if actor["id"] == broadcaster_id or db.execute(
            "SELECT 1 FROM members WHERE team_id = ? AND user_id = ?", (team_id, broadcaster_id)).fetchone():
        return True
    token = fresh_token(db, actor)
    if not token:
        raise ApiError(401, "Kick oturumun yenilenemedi, yeniden giriş yap")
    status, _ = http("DELETE", CFG["kick_api"] + "/public/v1/moderation/bans", token=token,
                     body={"broadcaster_user_id": broadcaster_id, "user_id": actor["id"]})
    if status == 429:
        raise ApiError(429, "Kick istek sınırına takıldı, biraz sonra tekrar dene")
    if status in (0, 401) or status >= 500:
        raise ApiError(502, f"Kick kullanıcı sorgusu başarısız ({status})")
    return status != 403


def channel_add(req, team_id):
    team = team_for(req, team_id, need="admin")
    if req.db.execute("SELECT COUNT(*) FROM channels WHERE team_id = ?",
                      (team["id"],)).fetchone()[0] >= MAX_CHANNELS_PER_TEAM:
        raise ApiError(400, f"Bir ekibe en fazla {MAX_CHANNELS_PER_TEAM} kanal eklenebilir")
    with kick_slot(req.user["id"]):
        broadcaster_id, slug = lookup_channel(req.db, req.user, req.body.get("slug"))
        if not can_moderate(req.db, team["id"], req.user, broadcaster_id):
            raise ApiError(403, "Bu kanalı ekleyemezsin: kanalda moderatör değilsin ve yayıncısı ekipte değil")
    with transaction(req.db):
        if not req.db.execute("SELECT 1 FROM channels WHERE team_id = ? AND broadcaster_id = ?",
                              (team["id"], broadcaster_id)).fetchone():
            # Kick'e sorulurken başka bir istek kanal eklemiş olabilir; sınır kayıtla aynı işlemde yeniden sayılır.
            if req.db.execute("SELECT COUNT(*) FROM channels WHERE team_id = ?",
                              (team["id"],)).fetchone()[0] >= MAX_CHANNELS_PER_TEAM:
                raise ApiError(400, f"Bir ekibe en fazla {MAX_CHANNELS_PER_TEAM} kanal eklenebilir")
            bump(req.db, "eklenen_kanal")
        # Yeniden eklemede kanalın karma ayarı korunur; yalnızca adı güncellenir.
        req.db.execute("INSERT INTO channels (team_id, broadcaster_id, slug) VALUES (?,?,?) "
                       "ON CONFLICT (team_id, broadcaster_id) DO UPDATE SET slug = excluded.slug",
                       (team["id"], broadcaster_id, slug))
    return {"broadcaster_id": broadcaster_id, "slug": slug}


def karma_acik(team_id):
    """Ekipte şüpheli mesajlar gösteriliyor mu (puanlama açık ve ekip seçilmiş)."""
    return bool(CFG["karma"]) and team_id in CFG["karma_ekipler"]


def kanal_karma(c):
    """Kanalın kayıtlı karma ayarı: katman (0 kapalı, 1-5) ve etiket başına eşikler (0 = gösterme)."""
    try:
        esik = karma.esikleri_dogrula(json.loads(c["karma_esik"])) if c["karma_esik"] else {}
    except ValueError:
        esik = {}
    katman = c["karma_katman"]
    if katman != 0 and katman not in karma.KATMANLAR:
        katman = karma.VARSAYILAN_KATMAN
    return {"katman": katman, "esikler": esik}


KARMA_PENCERE = 6 * 3600     # şüpheli mesaj listesinin geriye baktığı süre
KARMA_LISTE = 100            # bir yanıttaki en fazla şüpheli mesaj
KARMA_TARAMA = 20000        # bir yanıtta taranan en fazla etiketli kayıt (çoğu kanal eşiğine takılıp elenir)


def team_karma(req, team_id):
    """Ekibin kanallarında son saatlerde işaretlenen mesajlar, her kanalın kendi eşiğine göre (en yeni önce).

    after: yalnızca bundan sonra işaretlenenler. channel: yalnızca bu kanal (Kick sohbetindeki rozetler için).
    """
    team = team_for(req, team_id)
    if not karma_acik(team["id"]):
        raise ApiError(403, "Bu ekipte mesaj denetimi açık değil")
    only = req.query.get("channel", "").lower()
    esikler, slugs = {}, {}
    for c in req.db.execute("SELECT * FROM channels WHERE team_id = ?", (team["id"],)):
        ayar = kanal_karma(c)
        if ayar["katman"] and (not only or c["slug"].lower() == only):
            esikler[c["broadcaster_id"]] = karma.kanal_esikleri(ayar["katman"], ayar["esikler"])
            slugs[c["broadcaster_id"]] = c["slug"]
    after = req.query.get("after", "")
    since = max(int(time.time()) - KARMA_PENCERE, int(after) if after.isdigit() else 0)
    items = []
    if esikler:
        rows = req.db.execute(
            "SELECT k.message_id, k.broadcaster_id, k.user_id, k.created_at, k.etiketler, k.seviyeler, m.content, "
            "u.username FROM karma_kayit k JOIN chat_messages m ON m.message_id = k.message_id "
            "LEFT JOIN chat_users u ON u.user_id = k.user_id WHERE k.durum = 'tamam' AND k.created_at > ? "
            f"AND k.broadcaster_id IN ({','.join('?' * len(esikler))}) AND k.etiketler NOT IN ('[]', '') "
            "ORDER BY k.created_at DESC LIMIT ?", (since, *esikler, KARMA_TARAMA)).fetchall()
        for r in rows:
            etiketler = json.loads(r["etiketler"] or "[]")
            seviyeler = json.loads(r["seviyeler"] or "null") or {e: karma.SEVIYE_SINIR.get(e, (1, 3))[1] for e in etiketler}
            seviyeler = {e: v for e, v in seviyeler.items() if e in etiketler}
            isaret = karma.isaretli(seviyeler, esikler[r["broadcaster_id"]])
            if not isaret:
                continue
            items.append({"id": r["message_id"], "channel": slugs[r["broadcaster_id"]], "user_id": r["user_id"],
                          "username": r["username"] or "", "content": r["content"], "created_at": r["created_at"],
                          "labels": {e: seviyeler[e] for e in isaret}})
            if len(items) >= KARMA_LISTE:
                break
    return {"items": items, "now": int(time.time())}


def channel_karma(req, team_id, broadcaster_id):
    """Kanalın karma ayarı: hangi sıkılık katmanı ve hangi etiketin hangi seviyeden itibaren gösterileceği.

    Gövde: {"katman": 0 (kapalı) ya da 1-5, "esikler": {etiket: 0-3}}. Bilinmeyen etiket ya da değer reddedilir.
    """
    team = team_for(req, team_id, need="admin")
    if not karma_acik(team["id"]):
        raise ApiError(403, "Bu ekipte mesaj denetimi açık değil")
    katman, esikler = req.body.get("katman"), req.body.get("esikler", {})
    if (not isinstance(katman, int) or isinstance(katman, bool) or (katman != 0 and katman not in karma.KATMANLAR)
            or not isinstance(esikler, dict) or karma.esikleri_dogrula(esikler) != esikler):
        raise ApiError(400, "Geçersiz istek")
    cur = req.db.execute("UPDATE channels SET karma_katman = ?, karma_esik = ? WHERE team_id = ? AND broadcaster_id = ?",
                         (katman, json.dumps(esikler, sort_keys=True) if esikler else None,
                          team["id"], int(broadcaster_id)))
    if not cur.rowcount:
        raise ApiError(404, "Kanal bulunamadı")
    return {"katman": katman, "esikler": esikler}


def channel_remove(req, team_id, broadcaster_id):
    team = team_for(req, team_id, need="admin")
    req.db.execute("DELETE FROM channels WHERE team_id = ? AND broadcaster_id = ?",
                   (team["id"], int(broadcaster_id)))
    return {}


# Banın hâlâ geçerli olduğu koşul (tek "?" = şimdiki zaman). Süreli uzaklaştırma, en son uygulandığı
# kanaldan itibaren süresi dolunca biter; kaldırılmış ya da bitmiş kayıtlar geçmişe düşer.
ACTIVE_SQL = (
    "({t}.revoked_at IS NULL AND ({t}.duration IS NULL OR COALESCE("
    "(SELECT MAX(r.updated_at) FROM ban_results r WHERE r.ban_id = {t}.id AND r.status = 'ok'), "
    "{t}.created_at) + {t}.duration * 60 > ?))"
)


def active_sql(table="bans"):
    return ACTIVE_SQL.format(t=table)


# Kaldırılması yarım kalmış ban: kayıt kaldırılmış ama ekipte hâlâ duran bir kanalda kaldırma geçici bir
# sebeple olmamış (Kick istek sınırı, Kick'e ulaşılamaması ya da Kick tarafında hata). Kişi orada hâlâ banlı
# olduğu ve yeniden denemek işe yarayacağı için kayıt Liste'de kalır. Yetki eksikliği gibi kalıcı bir ret
# yeniden denemeyle düzelmez; o kayıt Geçmiş'e düşer. Aynı kişiye sonradan yeni ban atıldıysa eski
# kaldırma geçersizdir; kayıt yine Geçmiş'e düşer.
STALLED_SQL = (
    "({t}.revoked_at IS NOT NULL AND EXISTS (SELECT 1 FROM ban_results r JOIN channels c "
    "ON c.team_id = {t}.team_id AND c.broadcaster_id = r.broadcaster_id "
    "WHERE r.ban_id = {t}.id AND r.status = 'unban_failed' "
    "AND (r.detail LIKE '429:%' OR r.detail LIKE '0:%' OR r.detail LIKE '5__:%')) "
    "AND NOT EXISTS (SELECT 1 FROM bans n "
    "WHERE n.team_id = {t}.team_id AND n.target_id = {t}.target_id AND n.id > {t}.id))"
)


def stalled_sql(table="bans"):
    return STALLED_SQL.format(t=table)


def ban_stalled(db, ban):
    return bool(ban["revoked_at"]) and db.execute(
        f"SELECT 1 FROM bans WHERE id = ? AND {stalled_sql()}", (ban["id"],)).fetchone() is not None


def ban_list(req, team_id):
    """En yeni 200 kaydı döndürür; ?q= ad ya da sebepte arar.

    ?view=history kaldırılmış banları ve süresi dolmuş uzaklaştırmaları, varsayılan görünüm kalıcı banları,
    süren uzaklaştırmaları ve kaldırılması yarım kalmış banları döndürür. 0.7.1 ve öncesindeki panelin
    ?revoked=1 isteği hepsini döndürür.
    """
    team = team_for(req, team_id)
    now = int(time.time())
    where, args = "team_id = ?", [team["id"]]
    view = req.query.get("view", "active")
    if view == "history":
        where += f" AND NOT {active_sql()} AND NOT {stalled_sql()}"
        args.append(now)
    elif req.query.get("revoked") != "1":
        where += f" AND ({active_sql()} OR {stalled_sql()})"
        args.append(now)
    query = req.query.get("q", "").strip().lower()
    if query:
        where += " AND (instr(lower(target_name), ?) > 0 OR instr(lower(reason), ?) > 0)"
        args += [query, query]
    bans = req.db.execute(f"SELECT *, {stalled_sql()} AS is_stalled FROM bans WHERE {where} "
                          "ORDER BY id DESC LIMIT 200", args).fetchall()
    return {
        "bans": [ban_json(req.db, b) for b in bans],
        "matched": req.db.execute(f"SELECT COUNT(*) FROM bans WHERE {where}", args).fetchone()[0],
        "active_total": req.db.execute(
            f"SELECT COUNT(*) FROM bans WHERE team_id = ? AND ({active_sql()} OR {stalled_sql()})",
            (team["id"], now)).fetchone()[0],
        # Panel, yeni atılmış ve Kick'e gitmekte olan banları ayırt ederken saat farkını buna göre düzeltir.
        "now": now,
    }


def history_clear(req, team_id):
    """Geçmişi siler: kaldırılmış banlar ve süresi dolmuş uzaklaştırmalar. Kick'teki banlara dokunmaz.

    Yalnızca ekip sahibi silebilir; geçmiş ekibin ortak kaydıdır. Kaldırılması geçici bir sebeple yarım kalmış
    ban Geçmiş'te değil Liste'dedir ve silinmez: kaldırma yeniden denenebilmeli.
    """
    team = team_for(req, team_id, need="owner")
    where = f"team_id = ? AND NOT {active_sql()} AND NOT {stalled_sql()}"
    args = (team["id"], int(time.time()))
    with transaction(req.db):
        if owner_now(req.db, team["id"]) != req.user["id"]:     # sahiplik bu arada devredildiyse
            raise ApiError(403, NEED_MESSAGE["owner"])
        ids = [r["id"] for r in req.db.execute(f"SELECT id FROM bans WHERE {where}", args)]
        for start in range(0, len(ids), 500):
            chunk = ids[start:start + 500]
            marks = ",".join("?" * len(chunk))
            req.db.execute(f"DELETE FROM ban_results WHERE ban_id IN ({marks})", chunk)
            req.db.execute(f"DELETE FROM bans WHERE id IN ({marks})", chunk)
        bump(req.db, "silinen_ban", len(ids))
        kept = req.db.execute(f"SELECT COUNT(*) FROM bans WHERE {where}", args).fetchone()[0]
    return {"deleted": len(ids), "kept": kept}


def ban_export(req, team_id):
    """Ekibin kalıcı banlarının kullanıcı adlarını, en eski ban önce olmak üzere döndürür.

    Listedeki 200 kayıt sınırı burada yok; ekibin her üyesi alabilir. Aynı kişi birden çok kez
    banlandıysa bir kez, en son banlandığı adla yazılır.
    """
    team = team_for(req, team_id)
    rows = req.db.execute(
        "SELECT target_name, MAX(id) FROM bans WHERE team_id = ? AND revoked_at IS NULL AND duration IS NULL "
        "GROUP BY target_id ORDER BY MIN(id)", (team["id"],)).fetchall()
    return {"names": [r["target_name"] for r in rows]}


def parse_ban_options(body):
    # Sebep isteğe bağlı: hiç gönderilmemesi ya da null olması boş sebep demektir.
    reason = "" if body.get("reason") is None else text_field(body, "reason", "Ban sebebi")[:100]
    duration = body.get("duration")
    if duration is not None and (type(duration) is not int or not 1 <= duration <= 10080):
        raise ApiError(400, "Süre 1 ile 10080 dakika arasında olmalı")
    return reason, duration


def parse_channels(db, team, body):
    """İstekteki kanal seçimi (kanal kimlikleri listesi); seçim yoksa None: ekibin bütün kanalları."""
    raw = body.get("channels")
    if raw is None:
        return None
    if (not isinstance(raw, list) or not raw or len(raw) > MAX_CHANNELS_PER_TEAM
            or any(type(c) is not int for c in raw)):
        raise ApiError(400, "Kanal seçimi geçersiz")
    if not set(raw) <= team_channel_ids(db, team["id"]):
        raise ApiError(400, "Seçilen kanallar bu ekipte yok")
    return sorted(set(raw))


def heavier(db, ban, duration, now):
    """Yeni ceza, aktif banın kalanından ağır mı? Kalıcı ban en ağırıdır; uzaklaştırmalar kalan süreyle karşılaştırılır.

    Hafifletme (kalıcının üstüne uzaklaştırma, uzun uzaklaştırmanın üstüne kısa) yapılmaz: Kick'te kısa uzaklaştırma
    kalıcı banın yerini alıp kişiyi erkenden geri getirebilir.
    """
    if ban["duration"] is None:
        return False
    if duration is None:
        return True
    applied = db.execute("SELECT MAX(updated_at) FROM ban_results WHERE ban_id = ? AND status = 'ok'",
                         (ban["id"],)).fetchone()[0]
    remaining = (applied or ban["created_at"]) + ban["duration"] * 60 - now
    # Bir dakikadan az kazandıran tekrar ağırlaştırma sayılmaz: iki moderatör aynı cezayı art arda verince
    # Kick'e ikinci kez gidilmez.
    return duration * 60 > remaining + 60


def create_ban(db, team, actor, username, reason, duration, resolved=None, channels=None, scoped=False, helpers=None):
    """Kullanıcıyı ekibin tüm kanallarında banlar; aktif kaydı varsa eksik kanalları tamamlar.

    resolved: (user_id, slug) önceden sorgulandıysa Kick'e yeniden sorulmaz.
    channels: bu seferde uygulanacak kanal kimlikleri (None: ekibin bütün kanalları). Ekipten çıkarılmış
    kanallar atlanır. scoped: seçim banın kapsamı olarak kaydedilir; değilse ban ekibin bütün kanallarına
    aittir ve sonradan eklenen kanallar için "Tekrar dene" çıkar.
    """
    target_id, slug = resolved or lookup_channel(db, actor, username)
    # Sızan bir davet koduyla izleyici olarak katılan biri kendini bandan korumasın diye
    # yalnızca ban yetkisi olan üyeler ve ekibin kanallarının yayıncıları korunur.
    protected = db.execute(
        "SELECT 1 FROM members m JOIN teams t ON t.id = m.team_id WHERE m.team_id = ? AND m.user_id = ? "
        "AND (m.role IN ('mod', 'admin', 'owner') OR t.owner_id = m.user_id) UNION "
        "SELECT 1 FROM channels WHERE team_id = ? AND broadcaster_id = ?",
        (team["id"], target_id, team["id"], target_id)).fetchone()
    if protected:
        raise ApiError(400, "Ekip üyeleri ve ekipteki yayıncılar banlanamaz")
    team_channels = team_channel_ids(db, team["id"])
    if not team_channels:
        raise ApiError(400, "Önce ekibe en az bir kanal ekle")
    chosen = team_channels if channels is None else team_channels & set(channels)
    if not chosen:
        raise ApiError(400, "Seçilen kanallar bu ekipte yok")
    # Hepsi seçildiyse ban ekibin bütün kanallarına aittir.
    scoped = scoped and chosen != team_channels
    # Süresi dolmuş uzaklaştırma aktif sayılmaz: yeniden banlamak yeni kayıt açar ve Kick'e gerçekten gider.
    ban = db.execute(
        f"SELECT * FROM bans WHERE team_id = ? AND target_id = ? AND {active_sql()} ORDER BY id DESC",
        (team["id"], target_id, int(time.time()))).fetchone()
    if not ban:
        cur = db.execute(
            "INSERT INTO bans (team_id, target_id, target_name, reason, duration, created_by, created_at, scope) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (team["id"], target_id, slug, reason, duration, actor["id"], int(time.time()),
             json.dumps(sorted(chosen)) if scoped else None))
        ban = db.execute("SELECT * FROM bans WHERE id = ?", (cur.lastrowid,)).fetchone()
        bump(db, "ban")
    escalate = False
    if ban:
        # Var olan banın kapsamı genişler, daralmaz: kapsamsız ban ya da "tümü" isteği kapsamı kaldırır.
        old = ban_scope(ban)
        new = None if not scoped or old is None else old | chosen
        if new != old:
            db.execute("UPDATE bans SET scope = ? WHERE id = ?",
                       (None if new is None else json.dumps(sorted(new)), ban["id"]))
        # Uzaklaştırılmış kişiye kalıcı ban (ya da daha uzun uzaklaştırma): kayıt yeni cezaya döner ve
        # Kick'e yeniden gider. Yoksa eski kısa uzaklaştırma bitince kişi geri gelirdi.
        now = int(time.time())
        escalate = heavier(db, ban, duration, now)
        if escalate:
            # Ağırlaştırma banın sahibini ve var olan sebebini değiştirmez; yoksa bir moderatör başkasının
            # banını ağırlaştırıp sahiplenir, sonra kaldırabilirdi.
            db.execute("UPDATE bans SET duration = ?, reason = ?, created_at = ? WHERE id = ?",
                       (duration, ban["reason"] or reason, now, ban["id"]))
        elif reason and not ban["reason"]:
            # Sebepsiz atılmış bana sonradan verilen sebep kayda geçer; var olan sebebin üstüne yazılmaz.
            db.execute("UPDATE bans SET reason = ? WHERE id = ?", (reason, ban["id"]))
        ban = db.execute("SELECT * FROM bans WHERE id = ?", (ban["id"],)).fetchone()
    if escalate:
        # Ağır ceza banın bütün kanallarına uygulanır; yoksa bazı kanallarda eski uzaklaştırma kalırdı.
        apply_ban(db, ban, actor, helpers=helpers)
    else:
        apply_ban(db, ban, actor, only_unfinished=True, only=chosen, helpers=helpers)
    return ban


def ban_create(req, team_id):
    team = team_for(req, team_id, need="mod")
    reason, duration = parse_ban_options(req.body)
    channels = parse_channels(req.db, team, req.body)
    with kick_slot(req.user["id"]):
        ban = create_ban(req.db, team, req.user, req.body.get("username"), reason, duration,
                         channels=channels, scoped=channels is not None)
    return ban_json(req.db, ban)


def ban_edit(req, team_id, ban_id):
    """Aktif banı düzenler: `reason` sebebi değiştirir, `duration` cezayı ağırlaştırır (null: kalıcı).

    Sebebi banı atan ya da yönetici değiştirir. Ceza yalnızca ağırlaşır (her moderatör ban atabildiği için
    herkes yapabilir); ağırlaşan ban bütün kanallarına yeniden gider, ama banı ilk atanın kalır.
    """
    team = team_for(req, team_id, need="mod")
    ban = ban_for(req, team, ban_id)
    now = int(time.time())
    if ban["revoked_at"] or not req.db.execute(
            f"SELECT 1 FROM bans WHERE id = ? AND {active_sql()}", (ban["id"], now)).fetchone():
        raise ApiError(400, "Bu ban kaldırılmış")
    if "reason" not in req.body and "duration" not in req.body:
        raise ApiError(400, "Değiştirilecek bir şey yok")
    reason, duration = parse_ban_options(req.body)
    if "reason" in req.body:
        if ban["created_by"] != req.user["id"] and ROLES[req.role] < ROLES["admin"]:
            raise ApiError(403, "Yalnızca kendi attığın banın sebebini değiştirebilirsin; diğerleri için yönetici gerekir")
        req.db.execute("UPDATE bans SET reason = ? WHERE id = ?", (reason, ban["id"]))
    if "duration" in req.body:
        if not heavier(req.db, ban, duration, now):
            raise ApiError(400, "Ceza yalnızca uzatılabilir ya da kalıcı yapılabilir")
        req.db.execute("UPDATE bans SET duration = ?, created_at = ? WHERE id = ?", (duration, now, ban["id"]))
        with kick_slot(req.user["id"]):
            apply_ban(req.db, ban_for(req, team, ban_id), req.user)
    return ban_json(req.db, ban_for(req, team, ban_id))


def ban_retry(req, team_id, ban_id):
    """Başarısız olan ve bandan sonra eklenen kanallara yeniden uygular.

    Kaldırılması yarım kalmış banda ise kaldırmayı, Kick'in reddettiği kanallarda yeniden dener; bunu banı
    kaldırabilecek kişi (banı atan ya da sahip ve yöneticiler) yapabilir.
    """
    team = team_for(req, team_id, need="mod")
    ban = ban_for(req, team, ban_id)
    if ban_stalled(req.db, ban):
        if ban["created_by"] != req.user["id"] and ROLES[req.role] < ROLES["admin"]:
            raise ApiError(403, "Yalnızca kendi attığın banı kaldırabilirsin; diğerleri için yönetici gerekir")
        failed = {r["broadcaster_id"] for r in req.db.execute(
            "SELECT broadcaster_id FROM ban_results WHERE ban_id = ? AND status = 'unban_failed'", (ban["id"],))}
        with kick_slot(req.user["id"]):
            apply_ban(req.db, ban, req.user, unban=True, only=failed)
        return ban_json(req.db, ban)
    # Süresi dolmuş uzaklaştırma da geçmiştedir; yeniden denemek onu tam süresiyle baştan başlatırdı.
    if ban["revoked_at"] or not req.db.execute(
            f"SELECT 1 FROM bans WHERE id = ? AND {active_sql()}", (ban["id"], int(time.time()))).fetchone():
        raise ApiError(400, "Bu ban kaldırılmış")
    with kick_slot(req.user["id"]):
        apply_ban(req.db, ban, req.user, only_unfinished=True)
    return ban_json(req.db, ban)


def ban_revoke(req, team_id, ban_id):
    team = team_for(req, team_id, need="mod")
    ban = ban_for(req, team, ban_id)
    if ban["created_by"] != req.user["id"] and ROLES[req.role] < ROLES["admin"]:
        raise ApiError(403, "Yalnızca kendi attığın banı kaldırabilirsin; diğerleri için yönetici gerekir")
    # Kaldırılmış kayıt yeniden kaldırılmaz: yoksa kimin, ne zaman kaldırdığı sonradan değiştirilebilirdi.
    # Yarım kalan kaldırma "Tekrar dene" (ban_retry) ile tamamlanır.
    if ban["revoked_at"]:
        raise ApiError(400, "Bu ban kaldırılmış")
    with kick_slot(req.user["id"]):
        apply_ban(req.db, ban, req.user, unban=True)
    req.db.execute("UPDATE bans SET revoked_by = ?, revoked_at = ? WHERE id = ?",
                   (req.user["id"], int(time.time()), ban["id"]))
    bump(req.db, "ban_kaldirma")
    return ban_json(req.db, ban_for(req, team, ban_id))


def unban_create(req, team_id):
    """Kullanıcı adıyla banı kaldırır: varsayılan ekibin bütün kanallarında, `channels` varsa yalnızca onlarda.

    Resmi API kanaldaki banları listelemediği için ban listede olmayabilir (Magnetosphere'den önce ya da
    Kick'te elle atılmış); o durumda kaldırma işlemi listeye "dışarıda atılmış" bir kayıt olarak girer.
    """
    team = team_for(req, team_id, need="mod")
    if not req.db.execute("SELECT 1 FROM channels WHERE team_id = ?", (team["id"],)).fetchone():
        raise ApiError(400, "Önce ekibe en az bir kanal ekle")
    channels = parse_channels(req.db, team, req.body)
    with kick_slot(req.user["id"]):
        ban = create_unban(req.db, team, req.user, req.role, req.body.get("username"), channels=channels)
    return ban_json(req.db, ban_for(req, team, ban["id"]))


def create_unban(db, team, actor, role, username, resolved=None, channels=None):
    """Banı kaldırır; listede yoksa "dışarıda atılmış" kaydı açar.

    role: kaldıran kişinin ekipteki rolü. resolved: (user_id, slug) önceden sorgulandıysa Kick'e yeniden sorulmaz.
    channels: yalnızca bu kanal kimlikleri denenir (None: ekibin bütün kanalları); ekipten çıkarılmışlar atlanır.
    Seçim banın yalnızca bir kısmını kaldırırsa kayıt aktif kalır ve kapsamı kaldırılan kanallar kadar daralır;
    böylece "Tekrar dene" az önce kaldırılan kanalda yeniden ban atmaz.
    """
    target_id, slug = resolved or lookup_channel(db, actor, username)
    team_channels = team_channel_ids(db, team["id"])
    chosen = team_channels if channels is None else team_channels & set(channels)
    if not chosen:
        raise ApiError(400, "Seçilen kanallar bu ekipte yok")
    full = chosen == team_channels
    now = int(time.time())
    ban = db.execute(
        "SELECT b.*, u.name AS creator FROM bans b LEFT JOIN users u ON u.id = b.created_by "
        "WHERE b.team_id = ? AND b.target_id = ? AND b.revoked_at IS NULL ORDER BY b.id DESC",
        (team["id"], target_id)).fetchone()
    if ban and ban["created_by"] != actor["id"] and ROLES[role] < ROLES["admin"]:
        raise ApiError(403, f"{slug} listede {ban['creator'] or 'başka bir üye'} tarafından banlanmış; "
                            "başkasının attığı banı yalnızca sahip ve yöneticiler kaldırabilir")
    if not ban:
        # Kick istek sınırı yüzünden yarım kalmış bir kaldırma: kayıt kaldırılmış görünür ama bazı kanallarda
        # kişi hâlâ banlıdır. Sıra aynı adı yeniden denediğinde (ya da ad elle yeniden yazıldığında) yeni bir
        # "dışarıda atılmış" kayıt açılmaz; eski kayıt kaldığı yerden tamamlanır.
        # Koşul Liste'dekiyle aynıdır (STALLED_SQL): Liste'de "yarım kaldı" görünen kayıt burada da öyle sayılır.
        stalled = db.execute(
            f"SELECT b.* FROM bans b WHERE b.team_id = ? AND b.target_id = ? AND {stalled_sql('b')} "
            "ORDER BY b.id DESC", (team["id"], target_id)).fetchone()
        if stalled:
            # "Tekrar dene" (ban_retry) ile aynı yetki: banı atan ya da sahip ve yöneticiler. Yoksa kanalda yetkisi
            # olmayan bir moderatör kaldırmayı adla yeniden deneyip Kick'in "yetkin yok" yanıtıyla kaydı Geçmiş'e
            # düşürebilirdi; kişi o kanalda banlı kalırdı.
            if stalled["created_by"] != actor["id"] and ROLES[role] < ROLES["admin"]:
                raise ApiError(403, "Yalnızca kendi attığın banı kaldırabilirsin; diğerleri için yönetici gerekir")
            status = {r["broadcaster_id"]: r["status"] for r in db.execute(
                "SELECT broadcaster_id, status FROM ban_results WHERE ban_id = ?", (stalled["id"],))}
            # Zaten kaldırılan kanal yeniden denenmez; Kick orada "banlı değil" diye hata verir.
            pending = {c for c in chosen if status.get(c) != "unbanned"}
            if pending:
                apply_ban(db, stalled, actor, unban=True, everywhere=True, only=pending)
            return db.execute("SELECT * FROM bans WHERE id = ?", (stalled["id"],)).fetchone()
    created = not ban
    if created:
        # Kayıt baştan kaldırılmış açılır; Kick isteği yarıda kalsa da listede aktif ban gibi görünmez.
        cur = db.execute(
            "INSERT INTO bans (team_id, target_id, target_name, reason, created_by, created_at, "
            "revoked_by, revoked_at, external, scope) VALUES (?,?,?,?,?,?,?,?,1,?)",
            (team["id"], target_id, slug, "", actor["id"], now, actor["id"], now,
             None if full else json.dumps(sorted(chosen))))
        ban = db.execute("SELECT * FROM bans WHERE id = ?", (cur.lastrowid,)).fetchone()
    apply_ban(db, ban, actor, unban=True, everywhere=True, only=chosen)
    revoke = True
    if not created and not full:
        # Kısmi kaldırma: ban başka kanallarda sürüyorsa kayıt aktif kalır, kapsamdan kaldırılanlar düşer.
        status = {r["broadcaster_id"]: r["status"] for r in db.execute(
            "SELECT broadcaster_id, status FROM ban_results WHERE ban_id = ?", (ban["id"],))}
        lifted = {c for c in chosen if status.get(c) == "unbanned"}
        remaining = (ban_scope(ban) or team_channels) - lifted
        if any(status.get(c) == "ok" for c in remaining):
            revoke = False
            if lifted:
                db.execute("UPDATE bans SET scope = ? WHERE id = ?", (json.dumps(sorted(remaining)), ban["id"]))
    if revoke:
        db.execute("UPDATE bans SET revoked_by = ?, revoked_at = ? WHERE id = ?", (actor["id"], now, ban["id"]))
        bump(db, "ban_kaldirma")
    row = db.execute("SELECT * FROM bans WHERE id = ?", (ban["id"],)).fetchone()
    if row is None:     # Kick istekleri sürerken kayıt silindi (Geçmiş temizlendi)
        raise ApiError(404, "Ban kaydı bulunamadı")
    return row


def import_create(req, team_id):
    """Uzun listeleri sıraya alır; arka plandaki işçi banları atar ya da kaldırır (action: ban | unban)."""
    team = team_for(req, team_id, need="mod")
    action = req.body.get("action") or "ban"
    if action not in ("ban", "unban"):
        raise ApiError(400, "Geçersiz işlem")
    # Ban kaldırmada sebep ve süre yoktur; kanal seçimi iki işlemde de olur.
    reason, duration = parse_ban_options(req.body) if action == "ban" else ("", None)
    selected = parse_channels(req.db, team, req.body)
    usernames = req.body.get("usernames")
    if not isinstance(usernames, list) or not usernames:
        raise ApiError(400, "Kullanıcı listesi boş")
    if len(usernames) > MAX_IMPORT:
        raise ApiError(400, f"Tek seferde en fazla {MAX_IMPORT} kullanıcı sıraya alınabilir")
    if not req.db.execute("SELECT 1 FROM channels WHERE team_id = ?", (team["id"],)).fetchone():
        raise ApiError(400, "Önce ekibe en az bir kanal ekle")
    # Kanallar sıraya girerken sabitlenir: liste işlenirken ekibe eklenen kanal kalan adlara uygulanmaz.
    snapshot = json.dumps(selected if selected is not None else sorted(team_channel_ids(req.db, team["id"])))
    now, added = int(time.time()), 0
    # Sayım ve kayıtlar tek işlemde: eşzamanlı yüklemeler sınırı aşamaz, binlerce satır tek seferde diske yazılır.
    with transaction(req.db):
        waiting = {queue_key(r["target_name"]) for r in req.db.execute(
            "SELECT target_name FROM queue WHERE team_id = ? AND status IN ('pending', 'working')", (team["id"],))}
        room = MAX_QUEUE_PER_TEAM - len(waiting)
        if room <= 0:
            raise ApiError(400, "Sıra dolu; bekleyen kayıtlar işlenince tekrar dene")
        for name in usernames:
            # Metin olmayan öğe atlanır; str() ile null "None" adlı bir Kick kullanıcısına dönüşüp banlanmasın.
            if not isinstance(name, str):
                continue
            name = name.strip().lstrip("@")[:60]
            if not name or queue_key(name) in waiting or added == room:
                continue
            waiting.add(queue_key(name))
            req.db.execute(
                "INSERT INTO queue (team_id, target_name, reason, duration, created_by, created_at, action, "
                "channels, scoped) VALUES (?,?,?,?,?,?,?,?,?)",
                (team["id"], name, reason, duration, req.user["id"], now, action, snapshot, int(selected is not None)))
            added += 1
        if added:
            bump(req.db, "toplu_yukleme")
            bump(req.db, "siraya_eklenen", added)
    return {"added": added, "skipped": len(usernames) - added}


def queue_key(name):
    """Sırada aynı kişiyi tanımak için ad: işçinin Kick'e soracağı biçim ("foo_bar", "@Foo-Bar" ve
    "kick.com/foo-bar" aynı kişidir). Geçersiz ad olduğu gibi (küçük harfle) karşılaştırılır."""
    try:
        return to_slug(name)
    except ApiError:
        return name.lower()


def import_status(req, team_id):
    team = team_for(req, team_id)
    counts = {r["status"]: r["n"] for r in req.db.execute(
        "SELECT status, COUNT(*) AS n FROM queue WHERE team_id = ? GROUP BY status", (team["id"],))}
    working = counts.pop("working", 0)
    if working:
        counts["pending"] = counts.get("pending", 0) + working
    problems = req.db.execute(
        "SELECT target_name, status, detail FROM queue WHERE team_id = ? "
        "AND status NOT IN ('pending', 'working', 'done', 'unbanned') ORDER BY id LIMIT 500", (team["id"],)).fetchall()
    return {
        "counts": counts,
        "total": sum(counts.values()),
        "problems": [{"name": p["target_name"], "status": p["status"], "detail": p["detail"]}
                     for p in problems],
    }


def import_clear(req, team_id, which):
    """pending: bekleyenleri iptal eder; finished: biten kayıtları özetten temizler."""
    team = team_for(req, team_id, need="mod")
    # İşlenmekte olan kayıtlara dokunulmaz; onlar birkaç saniyede biter.
    where = "status = 'pending'" if which == "pending" else "status NOT IN ('pending', 'working')"
    cur = req.db.execute(f"DELETE FROM queue WHERE team_id = ? AND {where}", (team["id"],))
    if which == "pending":
        forget_resolved(team["id"])
    return {"removed": cur.rowcount}


RESOLVED = {}                    # (team_id, slug) -> (user_id ya da None (Kick'te yok), sorgu zamanı)
RESOLVE_LOCK = threading.Lock()
# Önceden sorgulanan adın Kick kimliği bu kadar saniye geçerli. Kick'te ad el değiştirebilir; iptal edilen
# sıranın kalıntısı günler sonra aynı ad sıraya girince eski hesabı banlatmasın.
RESOLVE_TTL = 300


def forget_resolved(team_id):
    """Ekibin önceden sorgulanmış adlarını unutur (sıra iptal edilince)."""
    with RESOLVE_LOCK:
        for key in [k for k in RESOLVED if k[0] == team_id]:
            del RESOLVED[key]
PAUSE_UNTIL = 0.0                # Kick istek sınırına takılınca tüm işçiler bu ana kadar bekler
LAST_TEAM = 0                    # sırası en son gelen ekip; bir sonraki kayıt başka ekipten seçilir


def resolve_queued(db, row, actor):
    """Sıradaki kaydın Kick kimliğini bulur; sıradaki sonraki adları da aynı istekte sorgular."""
    slug = to_slug(row["target_name"])
    key = (row["team_id"], slug)
    now = time.time()
    with RESOLVE_LOCK:
        for stale in [k for k, (_, at) in RESOLVED.items() if now - at > RESOLVE_TTL]:
            del RESOLVED[stale]
        if key not in RESOLVED:
            slugs = [slug]
            for r in db.execute("SELECT target_name FROM queue WHERE team_id = ? AND status = 'pending' "
                                "ORDER BY id LIMIT ?", (row["team_id"], LOOKUP_BATCH * 2)):
                try:
                    other = to_slug(r["target_name"])
                except ApiError:
                    continue
                if other not in slugs and (row["team_id"], other) not in RESOLVED:
                    slugs.append(other)
                if len(slugs) == LOOKUP_BATCH:
                    break
            try:
                found = lookup_many(db, actor, slugs)
            except ApiError as e:
                if e.status != 400 or len(slugs) == 1:
                    raise
                # Gruptaki tek bir ad Kick'e geçersiz gelirse tüm sorgu düşer; yalnızca bu kaydı sor.
                slugs = [slug]
                found = lookup_many(db, actor, slugs)
            for item in slugs:
                RESOLVED[(row["team_id"], item)] = (found.get(item), now)
        user_id = RESOLVED.pop(key)[0]
    if user_id is None:
        raise ApiError(404, f"'{slug}' Kick'te bulunamadı")
    return user_id, slug


def process_next():
    """Sıradaki bir kaydı işler; işlenecek kayıt yoksa False döner."""
    global PAUSE_UNTIL, LAST_TEAM
    if time.time() < PAUSE_UNTIL:
        return False
    db = connect()
    try:
        # Sıra çoğu zaman boştur: önce yalnızca okunur, iş yokken yazma kilidi hiç alınmaz.
        if not db.execute("SELECT 1 FROM queue WHERE status = 'pending' AND retry_at <= ? LIMIT 1",
                          (int(time.time()),)).fetchone():
            return False
        # Birden çok işçi aynı kaydı almasın diye kayıt tek adımda "working" yapılır.
        # Ekipler sırayla işlenir; bir ekibin uzun listesi diğerlerini bekletmez.
        row = db.execute(
            "UPDATE queue SET status = 'working' WHERE id = (SELECT id FROM queue "
            "WHERE status = 'pending' AND retry_at <= ? ORDER BY team_id <= ?, team_id, id LIMIT 1) RETURNING *",
            (int(time.time()), LAST_TEAM)).fetchone()
        if not row:
            return False
        LAST_TEAM = row["team_id"]

        def finish(status, detail=""):
            db.execute("UPDATE queue SET status = ?, detail = ? WHERE id = ?", (status, detail, row["id"]))

        def retry_later(message):
            # Kick yavaşlattıysa kaydı sıraya geri koy ve tüm işçileri giderek artan süreyle beklet.
            global PAUSE_UNTIL
            print(f"Sıra: {row['target_name']!r} ertelendi ({row['attempts'] + 1}. deneme): {message}")
            if row["attempts"] >= 12:
                return finish("error", message)
            wait = 20 * (row["attempts"] + 1)
            PAUSE_UNTIL = max(PAUSE_UNTIL, time.time() + 15)
            db.execute("UPDATE queue SET status = 'pending', attempts = attempts + 1, retry_at = ? WHERE id = ?",
                       (int(time.time()) + wait, row["id"]))

        team = db.execute("SELECT * FROM teams WHERE id = ?", (row["team_id"],)).fetchone()
        actor = db.execute(
            "SELECT u.*, m.role FROM users u JOIN members m ON m.user_id = u.id WHERE u.id = ? AND m.team_id = ?",
            (row["created_by"], row["team_id"])).fetchone()
        role = role_of(team, actor["id"], actor["role"]) if team and actor else "viewer"
        if not team or not actor or ROLES[role] < ROLES["mod"]:
            finish("error", "Listeyi yükleyen kişi artık ekipte değil ya da ban yetkisi yok")
            return True
        unban = row["action"] == "unban"
        snapshot = json.loads(row["channels"]) if row["channels"] else None
        try:
            resolved = resolve_queued(db, row, actor)
            if unban:
                ban = create_unban(db, team, actor, role, row["target_name"], resolved, channels=snapshot)
            else:
                ban = create_ban(db, team, actor, row["target_name"], row["reason"], row["duration"], resolved,
                                 channels=snapshot, scoped=bool(row["scoped"]))
        except ApiError as e:
            if e.status == 404:
                finish("notfound")
            elif e.status in (400, 403):
                # 403: moderatör başkasının attığı banı kaldıramaz.
                finish("rejected", e.message)
            elif e.status in (429, 502):
                retry_later(e.message)
            else:
                finish("error", e.message)
            return True
        except Exception as e:
            # Ayrıntı günlüğe yazılır (queue_worker); ekip üyelerine iç hata metni dönmez.
            finish("error", "Sunucuda beklenmeyen bir hata oluştu")
            raise
        expected = "unbanned" if unban else "ok"
        # Sonradan eklenen kanallar bu kayıtta denenmedi; "uygulanmadı" diye hata sayılmaz.
        failed = [r for r in ban_json(db, ban)["results"] if r["status"] != expected
                  and (snapshot is None or r["broadcaster_id"] in snapshot)]
        if any(r["detail"].startswith("429") for r in failed):
            retry_later("Kick istek sınırı")
        elif failed:
            finish("unban_partial" if unban else "partial",
                   "; ".join(f"{r['slug']}: {r['detail']}" for r in failed))
        else:
            finish("unbanned" if unban else "done")
        return True
    finally:
        db.close()


def queue_worker():
    while True:
        try:
            worked = process_next()
        except Exception as e:  # işçi hiçbir koşulda durmamalı
            print(f"Sıra işçisi hatası: {e!r}")
            worked = False
        if not worked:
            time.sleep(1)


# Kick olayları (webhook). Yalnızca ekiplerin eklediği ve toplamayı kapatmamış ekiplerin kanallarına
# abone olunur; Kick olayı bize kendisi gönderir, hiçbir sayfa okunmaz.
EVENTS = ("chat.message.sent", "moderation.banned")
MAX_CHAT_SUBSCRIPTIONS = 1000      # doğrulanmamış Kick uygulaması için chat.message.sent sınırı


def wanted_events():
    """Abone olunan ve kabul edilen olaylar: sohbet toplama kapalıysa yalnızca ban olayları."""
    return EVENTS if CFG["collect_chat"] else ("moderation.banned",)


SYNC_INTERVAL = 600                # abonelik eşitleme ve eski kayıt temizliği aralığı (saniye)
EVENT_MAX_AGE = 24 * 3600          # imzası doğru ama bundan eski olay yeniden gönderim sayılır, atılır
KEY_REFRESH = 600                  # imza tutmazsa Kick'in açık anahtarı en sık bu aralıkla yeniden alınır
KEY_RETRY = 15                     # anahtar hiç alınamadıysa en sık bu aralıkla yeniden denenir
PUBLIC_KEY = {"key": None, "fetched": 0.0}
PUBLIC_KEY_LOCK = threading.Lock()
APP_TOKEN = {"token": "", "expires": 0.0}


def fetch_public_key():
    """Kick'in webhook imza anahtarı. Belge yanıtı JSON (data.public_key) gösteriyor; düz PEM de kabul edilir."""
    from cryptography.hazmat.primitives import serialization
    req = urllib.request.Request(CFG["kick_api"] + "/public/v1/public-key",
                                 headers={"Accept": "application/json", "User-Agent": "kick-crossban/0.1"})
    with OPENER.open(req, timeout=5) as res:
        raw = res.read(65536)
    if raw.lstrip().startswith(b"{"):
        raw = json.loads(raw)["data"]["public_key"].encode()
    return serialization.load_pem_public_key(raw)


def public_key(refresh=False):
    with PUBLIC_KEY_LOCK:
        age = time.time() - PUBLIC_KEY["fetched"]
        stale = refresh and PUBLIC_KEY["key"] is not None and age > KEY_REFRESH
        if PUBLIC_KEY["key"] is None and age > KEY_RETRY:
            # Anahtar hiç yokken diğer olaylar da onu bekler; yoksa açılıştaki ilk olaylar boşuna reddedilirdi.
            try:
                PUBLIC_KEY["key"] = fetch_public_key()
            except Exception as e:
                print(f"Kick açık anahtarı alınamadı: {e!r}")
            PUBLIC_KEY["fetched"] = time.time()
        if not stale:
            return PUBLIC_KEY["key"]
        PUBLIC_KEY["fetched"] = time.time()     # bu arada başka iş parçacığı yeniden istemesin
    # Yenileme kilidin dışında: imzası tutmayan (sahte) bir istek, eldeki anahtarla doğrulanan olayları bekletmez.
    try:
        key = fetch_public_key()
    except Exception as e:
        print(f"Kick açık anahtarı alınamadı: {e!r}")
        return PUBLIC_KEY["key"]
    with PUBLIC_KEY_LOCK:
        PUBLIC_KEY["key"] = key
    return key


def signature_ok(message_id, timestamp, raw, signature):
    """Kick-Event-Signature: "{id}.{zaman}.{gövde}" üzerine RSA PKCS#1 v1.5 + SHA-256, base64."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    try:
        sig = base64.b64decode(signature, validate=True)
    except ValueError:
        return False
    signed = f"{message_id}.{timestamp}.".encode() + raw
    for refresh in (False, True):    # anahtar değişmiş olabilir: bir kez yenisi alınıp tekrar denenir
        key = public_key(refresh)
        if key is None:
            return False
        try:
            key.verify(sig, signed, padding.PKCS1v15(), hashes.SHA256())
            return True
        except InvalidSignature:
            continue
    return False


def parse_time(value):
    """RFC 3339 zamanı Unix saniyesine çevirir; geçersizse None."""
    from datetime import datetime
    if not isinstance(value, str) or not value:
        return None
    # Saniye kesri atılır: Kick nanosaniye yazabilir, fromisoformat en çok altı hane kabul eder.
    value = re.sub(r"\.\d+", "", value.strip()).replace("Z", "+00:00").replace("z", "+00:00")
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        return None
    return int(stamp.timestamp())


def collect_channels(db):
    """Olaylarına abone olunacak kanallar: toplamayı kapatmamış en az bir ekipte bulunanlar."""
    # Sınır dolarsa yerler ekip sahipleri arasında sırayla paylaşılır: önce her sahibin ilk kanalı, sonra ikincisi...
    # Kanal kimliğine göre sıralansaydı, çok sayıda eski (düşük kimlikli) kanal ekleyen tek bir hesap başka
    # ekiplerin kanallarını dışarıda bırakabilirdi.
    return {r[0] for r in db.execute(
        "SELECT broadcaster_id FROM (SELECT c.broadcaster_id, ROW_NUMBER() OVER (PARTITION BY t.owner_id "
        "ORDER BY c.team_id, c.broadcaster_id) AS sira FROM channels c JOIN teams t ON t.id = c.team_id "
        "WHERE t.collect = 1) GROUP BY broadcaster_id ORDER BY MIN(sira), broadcaster_id LIMIT ?",
        (MAX_CHAT_SUBSCRIPTIONS,))}


def karma_kapali(db):
    """Mesaj denetimi kapatılmış kanallar: denetimi açık ekiplerin hepsinde "kapalı" (0) seçilmiş olanlar.

    Bu kanalların mesajları ön süzgece de Haiku'ya da gitmez; kapalı kanal harcama yapmaz.
    """
    teams = sorted(CFG["karma_ekipler"])
    if not CFG["karma"] or not teams:
        return set()
    return {r[0] for r in db.execute(
        f"SELECT broadcaster_id FROM channels WHERE team_id IN ({','.join('?' * len(teams))}) "
        "GROUP BY broadcaster_id HAVING MAX(COALESCE(karma_katman, ?)) = 0", (*teams, karma.VARSAYILAN_KATMAN))}


def kick_user(value):
    """Olaydaki kullanıcı nesnesinden (kimlik, ad); eksikse None."""
    if not isinstance(value, dict):
        return None
    uid, name = value.get("user_id"), value.get("username")
    if not isinstance(uid, int) or isinstance(uid, bool) or not isinstance(name, str):
        return None
    return uid, name[:64]


def store_chat(db, event, now, wanted, kapali=frozenset()):
    """Bir sohbet mesajını yazar; işlemi (transaction) çağıran açar."""
    channel, sender = kick_user(event.get("broadcaster")), kick_user(event.get("sender"))
    message_id, content = event.get("message_id"), event.get("content")
    if not channel or not sender or not isinstance(message_id, str) or not isinstance(content, str):
        return
    if channel[0] not in wanted:
        return
    sent_at = parse_time(event.get("created_at")) or now
    raw = event["sender"]
    identity = raw.get("identity") if isinstance(raw.get("identity"), dict) else {}
    badges = sorted({b["type"] for b in identity.get("badges") or []
                     if isinstance(b, dict) and isinstance(b.get("type"), str)})
    uid, name = sender
    if db.execute("INSERT OR IGNORE INTO chat_messages (message_id, broadcaster_id, user_id, content, created_at) "
                  "VALUES (?,?,?,?,?)", (message_id[:64], channel[0], uid, content[:500], sent_at)).rowcount == 0:
        return
    bump(db, "sohbet_mesaji")
    db.execute(
        "INSERT INTO chat_users (user_id, username, first_seen, last_seen, messages, verified, badges) "
        "VALUES (?,?,?,?,1,?,?) ON CONFLICT(user_id) DO UPDATE SET username = excluded.username, "
        "first_seen = MIN(first_seen, excluded.first_seen), last_seen = MAX(last_seen, excluded.last_seen), "
        "messages = messages + 1, verified = excluded.verified, badges = excluded.badges",
        (uid, name, sent_at, sent_at, int(raw.get("is_verified") is True), json.dumps(badges)))
    db.execute(
        "INSERT INTO chat_user_channels (user_id, broadcaster_id, first_seen, last_seen, messages) "
        "VALUES (?,?,?,?,1) ON CONFLICT(user_id, broadcaster_id) DO UPDATE SET "
        "first_seen = MIN(first_seen, excluded.first_seen), last_seen = MAX(last_seen, excluded.last_seen), "
        "messages = messages + 1", (uid, channel[0], sent_at, sent_at))
    if CFG["karma"] and channel[0] not in kapali:
        karma_aday(db, message_id[:64], channel[0], uid, content[:500], sent_at, badges)


KARMA_IZ = davranis.Izleyici()     # yalnızca olay yazıcısı iş parçacığından kullanılır


def karma_aday(db, message_id, channel, uid, content, sent_at, badges):
    """Güvenilir rozeti olmayan mesajı ön süzgeçten geçirir; aday ise Haiku'ya sıraya koyar."""
    if karma.guvenilir(badges):
        return
    bump(db, "karma_incelenen")
    sinyaller = KARMA_IZ.ekle(uid, channel, sent_at, content)
    gruplar = on_suzgec.aday_gruplari(content, sinyaller)
    if not gruplar:
        # Biçim spamı ve tekrar seli kodla bulunur; Haiku'ya gitmeden etiketlenmiş olarak kaydedilir.
        etiketler, seviyeler = karma.kod_etiketleri(content, [], {})
        if etiketler:
            db.execute("INSERT OR IGNORE INTO karma_kayit (message_id, broadcaster_id, user_id, created_at, nth, gruplar, "
                       "sinyaller, durum, etiketler, seviyeler, gerekce) VALUES (?,?,?,?,0,'[]',?,'tamam',?,?,'kod')",
                       (message_id, channel, uid, sent_at, json.dumps(sorted(sinyaller)), json.dumps(etiketler),
                        json.dumps(seviyeler)))
            bump(db, "karma_bicim")
        return
    nth = db.execute("SELECT messages FROM chat_user_channels WHERE user_id = ? AND broadcaster_id = ?",
                     (uid, channel)).fetchone()
    db.execute("INSERT OR IGNORE INTO karma_kayit (message_id, broadcaster_id, user_id, created_at, nth, gruplar, "
               "sinyaller) VALUES (?,?,?,?,?,?,?)", (message_id, channel, uid, sent_at, nth[0] if nth else 1,
                                                    json.dumps(sorted(gruplar)), json.dumps(sorted(sinyaller))))
    bump(db, "karma_aday")


def store_channel_ban(db, event, event_id, now, wanted):
    channel, target = kick_user(event.get("broadcaster")), kick_user(event.get("banned_user"))
    if not channel or not target or channel[0] not in wanted:
        return
    moderator = kick_user(event.get("moderator")) or (None, None)
    meta = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
    reason = meta.get("reason") if isinstance(meta.get("reason"), str) else ""
    cur = db.execute(
        "INSERT OR IGNORE INTO channel_bans (event_id, broadcaster_id, user_id, username, moderator_id, "
        "moderator_name, reason, created_at, expires_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (event_id, channel[0], target[0], target[1], moderator[0], moderator[1], reason[:200],
         parse_time(meta.get("created_at")) or now, parse_time(meta.get("expires_at"))))
    bump(db, "kick_bani", cur.rowcount)    # ekip kanallarında Kick'in kendi düğmesiyle atılanlar dahil
    if cur.rowcount:
        queue_autoban(db, event_id, channel[0], target, moderator, reason,
                      parse_time(meta.get("created_at")) or now, parse_time(meta.get("expires_at")),
                      is_tool_ban(event.get("moderator"), reason))


AUTOBAN_BURST = 30            # bir ekipte AUTOBAN_WINDOW içinde bundan çok ban gelirse yayma önizlemeye döner
AUTOBAN_MOD_BURST = 20        # tek bir moderatörden AUTOBAN_WINDOW içinde bundan çok ban gelirse de (ele geçirilmiş hesap)
AUTOBAN_WINDOW = 300
AUTOBAN_MODES = {"off": 0, "preview": 1, "on": 2}
AUTOBAN_MODE_NAMES = {v: k for k, v in AUTOBAN_MODES.items()}
# Bot ve otomatik araçların banları (insan kararı değil): varsayılan olarak yayılmaz.
TOOL_BAN_RE = re.compile(r"missxss|mo'?kick|auto\s*-?ban|automated|botrix|nightbot|kickbot|streamelements|"
                         r"fossabot|çapraz ban|cross-?ban", re.I)


def is_tool_ban(moderator, reason):
    """Banı bir bot ya da araç mı attı? Kick'in bot rozeti, bilinen araç adları ve gerekçe kalıpları."""
    moderator = moderator if isinstance(moderator, dict) else {}
    identity = moderator.get("identity") if isinstance(moderator.get("identity"), dict) else {}
    badges = {b.get("type") for b in identity.get("badges") or [] if isinstance(b, dict)}
    name = moderator.get("username") if isinstance(moderator.get("username"), str) else ""
    return "bot" in badges or bool(TOOL_BAN_RE.search(name)) or bool(TOOL_BAN_RE.search(reason or ""))
AUTOBAN_OWN_ECHO = 180        # Magnetosphere'in kendi attığı ban bu süre içinde Kick'ten geri bildirilir; yayılmaz
AUTOBAN_MAX_ATTEMPTS = 6


def queue_autoban(db, event_id, broadcaster_id, target, moderator, reason, banned_at, expires_at, tool=False):
    """Kanalda atılan banı, otomatik çapraz banı açık ya da önizlemede olan ekiplerin işlerine ekler.

    Önizlemede iş yalnızca kaydedilir, uygulanmaz. İşlemi çağıran açar.
    """
    # Döngü engeli: Magnetosphere'in kendi attığı ban Kick'ten geri gelir; o yeniden yayılmaz.
    if db.execute("SELECT 1 FROM ban_results r JOIN bans b ON b.id = r.ban_id WHERE b.target_id = ? "
                  "AND r.broadcaster_id = ? AND r.status = 'ok' AND r.via != 'kick' AND r.updated_at >= ?",
                  (target[0], broadcaster_id, banned_at - AUTOBAN_OWN_ECHO)).fetchone():
        return
    with LOGIN_LOCK:
        sent = INFLIGHT.get((target[0], broadcaster_id))
    if sent and sent >= banned_at - AUTOBAN_OWN_ECHO:     # isteği yollanmış, sonucu henüz yazılmamış ban
        return
    duration = None
    if expires_at:
        duration = max(1, min(10080, round((expires_at - banned_at) / 60)))
    teams = db.execute("SELECT t.* FROM teams t JOIN channels c ON c.team_id = t.id WHERE c.broadcaster_id = ? "
                       "AND t.autoban > 0", (broadcaster_id,)).fetchall()
    now = int(time.time())
    for team in teams:
        if duration and not team["autoban_timeouts"]:
            continue
        if tool and not team["autoban_bots"]:
            continue
        sources = json.loads(team["autoban_sources"]) if team["autoban_sources"] else None
        if sources is not None and broadcaster_id not in sources:
            continue
        mode = team["autoban"]
        # Ekip kanalında moderatör olan ama ekipte bulunmayan (ya da izleyici olan) birinin banı, sahip açıkça
        # izin vermedikçe yayılmaz: yalnızca listede görünür. Böylece ekibin tanımadığı ya da ele geçirilmiş bir
        # moderatör hesabı, tek kanaldaki yetkisiyle bütün ekip kanallarında ban attıramaz.
        trusted = moderator[0] is not None and db.execute(
            "SELECT 1 FROM members WHERE team_id = ? AND user_id = ? AND (role != 'viewer' OR user_id = ?)",
            (team["id"], moderator[0], team["owner_id"])).fetchone()
        if mode == 2 and not trusted and not team["autoban_outsiders"]:
            mode = 1
        if mode == 2:
            since = now - AUTOBAN_WINDOW
            recent = db.execute("SELECT COUNT(*) FROM autoban_jobs WHERE team_id = ? AND created_at > ? "
                                "AND status != 'preview'", (team["id"], since)).fetchone()[0]
            by_mod = db.execute("SELECT COUNT(*) FROM autoban_jobs WHERE team_id = ? AND created_at > ? "
                                "AND status != 'preview' AND moderator_id IS ?",
                                (team["id"], since, moderator[0])).fetchone()[0]
            if recent >= AUTOBAN_BURST or by_mod >= AUTOBAN_MOD_BURST:
                # Ani ban dalgası (ör. ele geçirilmiş bir mod hesabı): yayma önizlemeye döner, sahip kontrol edip
                # yeniden açar. Bekleyen işler de önizlemeye alınır.
                db.execute("UPDATE teams SET autoban = 1, autoban_paused_at = ? WHERE id = ?", (now, team["id"]))
                db.execute("UPDATE autoban_jobs SET status = 'preview' WHERE team_id = ? AND status = 'pending'",
                           (team["id"],))
                print(f"Otomatik çapraz ban önizlemeye alındı (ekip {team['id']}): {AUTOBAN_WINDOW // 60} dakikada "
                      f"{recent} ban, aynı moderatörden {by_mod}")
                bump(db, "otoban_fren")
                mode = 1
        db.execute("INSERT OR IGNORE INTO autoban_jobs (team_id, event_id, broadcaster_id, target_id, target_name, "
                   "moderator_id, moderator_name, reason, duration, created_at, status, tool) "
                   "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   (team["id"], event_id, broadcaster_id, target[0], target[1], moderator[0], moderator[1],
                    (reason or "")[:200], duration, now, "pending" if mode == 2 else "preview", int(tool)))
        if mode == 1:
            bump(db, "otoban_onizleme")


def autoban_reason(source, moderator, reason):
    """Kick'e giden sebep (en çok 100 karakter): kaynağı ve banlayanı gösterir."""
    text = f"Çapraz ban ({source}{', ' + moderator if moderator else ''})"
    return (f"{text}: {reason}" if reason else text)[:100]


def process_autoban():
    """Sıradaki bir otomatik çapraz ban işini uygular; iş yoksa False."""
    db = connect()
    try:
        now = int(time.time())
        if not db.execute("SELECT 1 FROM autoban_jobs WHERE status = 'pending' AND retry_at <= ? LIMIT 1",
                          (now,)).fetchone():
            return False
        job = db.execute("UPDATE autoban_jobs SET status = 'working' WHERE id = (SELECT id FROM autoban_jobs "
                         "WHERE status = 'pending' AND retry_at <= ? ORDER BY id LIMIT 1) RETURNING *",
                         (now,)).fetchone()
        if not job:
            return False

        def finish(status, detail=""):
            db.execute("UPDATE autoban_jobs SET status = ?, detail = ? WHERE id = ?", (status, detail[:300], job["id"]))
            if status in ("done", "failed"):
                bump(db, "otoban_" + ("uygulanan" if status == "done" else "basarisiz"))

        team = db.execute("SELECT * FROM teams WHERE id = ?", (job["team_id"],)).fetchone()
        if not team or team["autoban"] != 2:
            finish("skipped", "otomatik çapraz ban açık değil")
            return True
        source = db.execute("SELECT slug FROM channels WHERE team_id = ? AND broadcaster_id = ?",
                            (team["id"], job["broadcaster_id"])).fetchone()
        others = team_channel_ids(db, team["id"]) - {job["broadcaster_id"]}
        if not source or not others:
            finish("skipped", "yayılacak başka kanal yok")
            return True
        # Yetki: yalnızca otomatik banlarda yetkisinin kullanılmasına izin veren üyeler. Banı atan mod ekipteyse
        # ve izin verdiyse önce onun yetkisi denenir; izin vermediyse onun adına hiçbir şey yapılmaz.
        helpers = db.execute(
            "SELECT u.* FROM users u JOIN members m ON m.user_id = u.id WHERE m.team_id = ? AND m.autoban_lend = 1 "
            "AND (m.role != 'viewer' OR u.id = ?) ORDER BY u.id", (team["id"], team["owner_id"])).fetchall()
        actor = next((u for u in helpers if u["id"] == job["moderator_id"]), None)
        if not actor and not helpers:
            finish("skipped", "otomatik banlarda yetkisini açmış üye yok")
            return True
        actor = actor or helpers[0]
        try:
            ban = create_ban(db, team, actor, job["target_name"],
                             autoban_reason(source["slug"], job["moderator_name"], job["reason"]), job["duration"],
                             resolved=(job["target_id"], job["target_name"]), channels=others, helpers=helpers)
        except ApiError as e:
            finish("skipped", e.message)    # ör. hedef ekip üyesi ya da ekipteki bir yayıncı
            return True
        except Exception:
            # İş "working" kalıp unutulmasın. Ayrıntı günlüğe yazılır (autoban_worker).
            finish("failed", "Sunucuda beklenmeyen bir hata oluştu")
            raise
        # Kaynak kanalda ban zaten Kick'te atıldı: kayıtta orası da "tuttu" görünür.
        db.execute("INSERT OR IGNORE INTO ban_results (ban_id, broadcaster_id, status, detail, via, updated_at) "
                   "VALUES (?,?,'ok','','kick',?)", (ban["id"], job["broadcaster_id"], now))
        db.execute("UPDATE bans SET auto_source = ? WHERE id = ? AND auto_source IS NULL AND created_at >= ?",
                   (source["slug"], ban["id"], job["created_at"]))
        failed = [r for r in ban_json(db, ban)["results"]
                  if r["broadcaster_id"] in others and r["status"] != "ok"]
        if any(r["detail"].startswith("429") for r in failed) and job["attempts"] + 1 < AUTOBAN_MAX_ATTEMPTS:
            db.execute("UPDATE autoban_jobs SET status = 'pending', attempts = attempts + 1, retry_at = ? WHERE id = ?",
                       (now + 30 * (job["attempts"] + 1), job["id"]))
            return True
        finish("failed" if failed and len(failed) == len(others) else "done",
               "; ".join(f"{r['slug']}: {r['detail']}" for r in failed))
        return True
    finally:
        db.close()


def autoban_worker():
    while True:
        try:
            worked = process_autoban()
        except Exception as e:  # işçi hiçbir koşulda durmamalı
            print(f"Otomatik çapraz ban işçisi hatası: {e!r}")
            worked = False
        if not worked:
            time.sleep(1)


def receive_event(headers, raw):
    """Kick'ten gelen bir webhook isteğini işler, HTTP durum kodunu döndürür."""
    if not CFG["collect_events"]:
        return 200     # toplama kapalı: eski abonelikten gelen olay sessizce atılır
    message_id = headers.get("Kick-Event-Message-Id") or ""
    timestamp = headers.get("Kick-Event-Message-Timestamp") or ""
    if not message_id or len(message_id) > 64 or not timestamp:
        return 400
    if not signature_ok(message_id, timestamp, raw, headers.get("Kick-Event-Signature") or ""):
        return 401
    now = int(time.time())
    sent = parse_time(timestamp)
    if sent is None or now - sent > EVENT_MAX_AGE:
        return 400
    try:
        event = json.loads(raw)
    except (ValueError, RecursionError):
        return 400
    if not isinstance(event, dict):
        return 400
    kind = headers.get("Kick-Event-Type")
    if kind not in wanted_events():
        return 200
    # Olay belleğe alınır ve Kick'e hemen yanıt verilir; veritabanı meşgulse bile istek beklemez.
    # Bellek dolduysa 503 dönülür, Kick olayı sonra yeniden gönderir.
    start_event_writer()
    try:
        EVENT_BUFFER.put_nowait((kind, event, message_id, now))
    except queue.Full:
        return 503
    return 200


EVENT_BUFFER = queue.Queue(maxsize=50_000)   # yazılmayı bekleyen olaylar (yaklaşık 50-100 MB üst sınır)
EVENT_BATCH = 200                            # tek işlemde (transaction) yazılan en fazla olay
# İlk olaydan sonra grubun dolması için en fazla bu kadar beklenir. Her birkaç mesajı ayrı işlemde yazmak, aynı
# dizin sayfalarını saniyede defalarca diske yazdırır; yoğun sohbette disk tıkanır ve yazma kilidi uzun tutulur.
EVENT_BATCH_WAIT = 1.0
WRITER_LOCK = threading.Lock()
WRITER = {"thread": None}


def start_event_writer():
    """Olay yazıcısını bir kez başlatır."""
    if WRITER["thread"] is None:
        with WRITER_LOCK:
            if WRITER["thread"] is None:
                WRITER["thread"] = threading.Thread(target=event_writer, daemon=True)
                WRITER["thread"].start()


def write_events(db, batch):
    """Bir grup olayı tek işlemde yazar. Aynı olay iki kez gelirse ikincisi yok sayılır:
    mesajlar ve banlar Kick kimlikleriyle saklanır."""
    with transaction(db):
        wanted, kapali = collect_channels(db), karma_kapali(db)
        for kind, event, message_id, now in batch:
            if kind == "chat.message.sent":
                store_chat(db, event, now, wanted, kapali)
            else:
                store_channel_ban(db, event, message_id, now, wanted)


def event_writer():
    """Bellekteki olayları sırayla, gruplar halinde veritabanına yazan tek iş parçacığı.

    Veritabanı kilitliyse grup bellekte kalır ve yazılana kadar yeniden denenir; olay kaybolmaz.
    Bozuk bir olay grubun tamamını düşürmesin diye hata veren grup tek tek yazılır.
    """
    db = None
    while True:
        batch = [EVENT_BUFFER.get()]
        deadline = time.monotonic() + EVENT_BATCH_WAIT
        while len(batch) < EVENT_BATCH:
            try:
                batch.append(EVENT_BUFFER.get(timeout=max(0, deadline - time.monotonic())))
            except queue.Empty:
                break
        wait = 1
        while True:
            try:
                db = db or connect(relaxed=True)
                try:
                    write_events(db, batch)
                except sqlite3.OperationalError:
                    raise
                except Exception:
                    for item in batch:      # bir olay bozuksa yalnızca o atlanır
                        try:
                            write_events(db, [item])
                        except sqlite3.OperationalError:
                            raise
                        except Exception:
                            print(f"Kick olayı yazılamadı, atlandı:\n{traceback.format_exc()}")
                break
            except sqlite3.OperationalError as e:
                print(f"Kick olayları yazılamadı ({e}); {len(batch)} olay bellekte, {wait} sn sonra yeniden denenecek "
                      f"(bekleyen: {EVENT_BUFFER.qsize()})")
                with contextlib.suppress(Exception):
                    db and db.close()
                db = None
                time.sleep(wait)
                wait = min(wait * 2, 30)
        if EVENT_BUFFER.empty() and db:     # boştayken bağlantı açık tutulmaz
            db.close()
            db = None
        for _ in batch:
            EVENT_BUFFER.task_done()


def flush_events(timeout=20):
    """Bellekteki olaylar yazılana kadar bekler (kapanışta ve testlerde); hepsi yazıldıysa True."""
    deadline = time.monotonic() + timeout
    while EVENT_BUFFER.unfinished_tasks and time.monotonic() < deadline:
        time.sleep(0.05)
    return not EVENT_BUFFER.unfinished_tasks


def app_token():
    """Uygulamanın kendi erişim tokenı (client credentials); abonelikler bununla yönetilir."""
    if APP_TOKEN["token"] and APP_TOKEN["expires"] - 60 > time.time():
        return APP_TOKEN["token"]
    status, tokens = http("POST", CFG["kick_id"] + "/oauth/token", form={
        "grant_type": "client_credentials", "client_id": CFG["client_id"], "client_secret": CFG["client_secret"]})
    if status != 200 or "access_token" not in tokens:
        print(f"Kick uygulama tokenı alınamadı: {status}")
        return ""
    APP_TOKEN.update(token=tokens["access_token"], expires=time.time() + int(tokens.get("expires_in", 3600)))
    return APP_TOKEN["token"]


def sync_subscriptions(db):
    """Kick'teki abonelikleri ekiplerin kanal listesine eşitler."""
    wanted = collect_channels(db)
    total = db.execute("SELECT COUNT(DISTINCT c.broadcaster_id) FROM channels c JOIN teams t ON t.id = c.team_id "
                       "WHERE t.collect = 1").fetchone()[0]
    if total > len(wanted):
        print(f"Kick abonelik sınırı doldu: {total} kanaldan {len(wanted)} tanesine abone olunuyor; "
              "kalanların olayları gelmiyor, otomatik çapraz ban o kanallarda çalışmıyor")
    token = app_token()
    if not token:
        return
    status, payload = http("GET", CFG["kick_api"] + "/public/v1/events/subscriptions", token=token)
    if status != 200:
        print(f"Kick abonelik listesi alınamadı: {status} {payload.get('message', '')}")
        return
    current = {}       # kanal -> {olay: abonelik kimliği}
    for sub in payload.get("data") or []:
        if isinstance(sub, dict) and sub.get("event") in EVENTS and isinstance(sub.get("broadcaster_user_id"), int):
            current.setdefault(sub["broadcaster_user_id"], {})[sub["event"]] = str(sub.get("id"))
    events = wanted_events()
    stale = [sid for channel, subs in current.items() for event, sid in subs.items()
             if channel not in wanted or event not in events]
    for i in range(0, len(stale), 50):
        query = urllib.parse.urlencode([("id", sid) for sid in stale[i:i + 50]])
        status, payload = http("DELETE", CFG["kick_api"] + "/public/v1/events/subscriptions?" + query, token=token)
        if status not in (200, 204):
            print(f"Kick aboneliği kapatılamadı: {status} {payload.get('message', '')}")
    for channel in sorted(wanted):
        missing = [e for e in events if e not in current.get(channel, {})]
        if not missing:
            continue
        status, payload = http("POST", CFG["kick_api"] + "/public/v1/events/subscriptions", token=token, body={
            "broadcaster_user_id": channel, "method": "webhook",
            "events": [{"name": e, "version": 1} for e in missing]})
        errors = [r.get("error") for r in payload.get("data") or [] if isinstance(r, dict) and r.get("error")]
        if status != 200 or errors:
            print(f"Kick aboneliği açılamadı (kanal {channel}): {status} {errors or payload.get('message', '')}")


# Arka plan silmesi ve örnekleme küçük parçalarla yapılır. Tek işlemde on binlerce satır silmek yazma kilidini
# dakikaya yakın tutuyor, o arada gelen ban ve ayar istekleri 30 saniye bekleyip "database is locked" ile düşüyordu.
BATCH_ROWS = 1000      # bir işlemde silinen ya da örneğe alınan en fazla satır
BATCH_PAUSE = 0.05     # parçalar arasında kilit bırakılır; bekleyen istekler araya girer (saniye)


def delete_in_batches(db, table, where, args=()):
    """`where` koşulunu tutan satırları parça parça siler; silinen satır sayısını döndürür."""
    total = 0
    while True:
        with transaction(db):
            n = db.execute(f"DELETE FROM {table} WHERE rowid IN "
                           f"(SELECT rowid FROM {table} WHERE {where} LIMIT {BATCH_ROWS})", args).rowcount
        total += n
        if n < BATCH_ROWS:
            return total
        time.sleep(BATCH_PAUSE)


def prune_events(db, now=None):
    """Süresi dolan mesajları ve artık toplanmayan kanalların bütün verisini siler.

    Her silme ayrı ve kısa işlemlerdir; yarıda kesilirse kalan satırlar bir sonraki turda silinir.
    Türetilmiş kayıtlar (kullanıcı özetleri) en sonda silinir ki kaynağı silinmemiş özet gitmesin.
    """
    now = int(now or time.time())
    expired = now - CFG["chat_retention_days"] * 86400
    # Abonelik sınırına (MAX_CHAT_SUBSCRIPTIONS) sığmayan kanal "artık toplanmayan" kanal değildir: hâlâ toplamayı
    # kapatmamış bir ekiptedir ve verisi silinmez. Yoksa sınırı dolduran biri başka ekiplerin kayıtlarını sildirirdi.
    gone = ("broadcaster_id NOT IN (SELECT c.broadcaster_id FROM channels c JOIN teams t ON t.id = c.team_id "
            "WHERE t.collect = 1)")
    delete_in_batches(db, "chat_messages", "created_at < ?", (expired,))
    delete_in_batches(db, "karma_kayit", "created_at < ?", (expired,))
    delete_in_batches(db, "autoban_jobs", "(status = 'preview' AND created_at < ?) OR created_at < ?",
                      (now - 7 * 86400, now - 30 * 86400))
    for table in ("chat_messages", "chat_user_channels", "channel_bans", "karma_kayit"):
        delete_in_batches(db, table, gone)
    if not CFG["collect_chat"]:
        # Sohbet toplanmıyorsa kullanıcı özetleri de son mesajla birlikte, saklama süresi dolunca silinir.
        delete_in_batches(db, "chat_user_channels", "last_seen < ?", (expired,))
    delete_in_batches(db, "chat_users", "user_id NOT IN (SELECT user_id FROM chat_user_channels)")
    # Ekipten çıkarılan kanalın otomatik ban kayıtları (yasaklanan ve yasaklayan adları) da kalmaz.
    delete_in_batches(db, "autoban_jobs", "NOT EXISTS (SELECT 1 FROM channels c WHERE "
                      "c.team_id = autoban_jobs.team_id AND c.broadcaster_id = autoban_jobs.broadcaster_id)")


SAMPLE_DELAY = 2 * 86400       # mesaj, bandan haberdar olmak için bu kadar bekledikten sonra örneğe alınır
BAN_WINDOW = 2 * 86400         # mesajdan sonra bu süre içinde gelen ban, örneği "banlandı" diye işaretler
LINK_RE = re.compile(r"(https?://|www\.)\S+|\b[\w-]+(\.[\w-]+)*\.(com|net|org|tv|gg|io|me|xyz|bet|tr|co|app|link|live)\b\S*",
                     re.I)
MAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
MENTION_RE = re.compile(r"@[\w.]+")
NUMBER_RE = re.compile(r"\+?\d[\d\s().-]{6,}\d")
EMOTE_RE = re.compile(r"\[emote:\d+:([^\]]*)\]")
WORD_RE = re.compile(r"[\w.-]+")    # Kick kullanıcı ve kanal adları tire ve alt çizgi içerebilir


def ban_kind(reason):
    """Ban gerekçesinin türü; gerekçe metni ad içerebileceği için örneğe yalnızca tür yazılır."""
    r = (reason or "").lower()
    if not r or r == "no reason provided":
        return "gerekcesiz"
    if any(k in r for k in ("bot ad", "spam", "bet", "reklam")):
        return "spam"
    if "cross-ban" in r or "crossban" in r:
        return "capraz_ban"
    if "dangerous" in r:
        return "tehlikeli_kullanici"
    if any(k in r for k in ("küfür", "kufur", "hakaret", "taciz", "insult")):
        return "kufur_hakaret"
    return "diger"


def scrub(text, names, channels):
    """Mesaj metninden kişiyi ya da kanalı gösterebilecek parçaları çıkarır."""
    text = EMOTE_RE.sub(lambda m: f"[emote:{m.group(1)}]", text)
    text = MAIL_RE.sub("<eposta>", text)
    text = LINK_RE.sub("<link>", text)
    text = MENTION_RE.sub("@kullanici", text)
    text = NUMBER_RE.sub("<numara>", text)

    def word(m):
        if m.start() and m.string[m.start() - 1] == "<":   # <link>, <numara> gibi yer tutucular olduğu gibi kalır
            return m.group(0)
        w = m.group(0).strip(".-").lower()
        if len(w) >= 3 and w in channels:
            return "<kanal>"
        if len(w) >= 3 and w in names:
            return "<kullanici>"
        return m.group(0)
    return WORD_RE.sub(word, text)[:500]


def anonymize_events(db, now=None):
    """Silinmeden önce mesajlardan anonim örnekler çıkarır; her mesaj bir kez işlenir.

    Örnekte kişi kimliği, kullanıcı adı, kanal ve tam zaman bulunmaz; yalnızca temizlenmiş metin,
    kaba özellikler ve "sonradan banlandı mı" etiketi kalır. Bot rozetli hesaplar ve yalnızca
    emote'tan oluşan mesajlar alınmaz.
    """
    now = int(now or time.time())
    row = db.execute("SELECT value FROM sample_state WHERE key = 'done_until'").fetchone()
    start, cutoff = (row[0] if row else 0), now - SAMPLE_DELAY
    if cutoff <= start:
        return 0
    names = {r[0].lower() for r in db.execute("SELECT username FROM chat_users")}
    names |= {r[0].lower() for r in db.execute("SELECT username FROM channel_bans")}
    channels = {r[0].lower() for r in db.execute("SELECT slug FROM channels")}
    rows = db.execute(
        "SELECT m.*, u.first_seen, u.badges, u.verified FROM chat_messages m JOIN chat_users u USING (user_id) "
        "WHERE m.created_at > ? AND m.created_at <= ? ORDER BY m.created_at", (start, cutoff)).fetchall()
    added = 0
    # Mesajlar BATCH_ROWS'luk parçalarla işlenir; her parça kendi işlemindedir ve ilerleme (done_until) parçayla
    # birlikte yazılır. Parça aynı saniyedeki mesajların arasında bitmez: done_until'den sonrası ">" ile seçildiği
    # için yarıda kalan saniyenin geri kalanı bir daha alınmazdı.
    for chunk, until in chunks_by_time(rows, cutoff):
        with transaction(db):
            added += sample_messages(db, chunk, names, channels)
            db.execute("INSERT INTO sample_state (key, value) VALUES ('done_until', ?) "
                       "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (until,))
        if until < cutoff:
            time.sleep(BATCH_PAUSE)
    return added


def chunks_by_time(rows, cutoff):
    """Zamana göre sıralı satırları (parça, parçanın vardığı zaman) olarak böler; son parça cutoff'a varır.

    Aynı created_at'li satırlar hiçbir zaman iki parçaya ayrılmaz. Satır yoksa bile tek (boş) parça döner
    ki ilerleme cutoff'a taşınsın.
    """
    chunk = []
    for i, row in enumerate(rows):
        chunk.append(row)
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        if len(chunk) >= BATCH_ROWS and nxt is not None and nxt["created_at"] != row["created_at"]:
            yield chunk, row["created_at"]
            chunk = []
    yield chunk, cutoff


def sample_messages(db, rows, names, channels):
    """Mesajlardan anonim örnekleri yazar (açık bir işlemin içinde çağrılır); yazılan örnek sayısını döndürür."""
    added = 0
    for m in rows:
        badges = json.loads(m["badges"])
        if "bot" in badges or not EMOTE_RE.sub("", m["content"]).strip():
            continue
        nth = db.execute("SELECT COUNT(*) FROM chat_messages WHERE user_id = ? AND broadcaster_id = ? "
                         "AND created_at <= ?", (m["user_id"], m["broadcaster_id"], m["created_at"])).fetchone()[0]
        ban = db.execute("SELECT reason FROM channel_bans WHERE user_id = ? AND created_at >= ? AND created_at <= ? "
                         "ORDER BY created_at LIMIT 1",
                         (m["user_id"], m["created_at"], m["created_at"] + BAN_WINDOW)).fetchone()
        stamp = time.gmtime(m["created_at"])
        db.execute(
            "INSERT INTO chat_samples (day, hour, text, nth, minutes_seen, badges, verified, id_bucket, banned, ban_kind) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (time.strftime("%Y-%m-%d", stamp), stamp.tm_hour, scrub(m["content"], names, channels), min(nth, 50),
             max(0, min((m["created_at"] - m["first_seen"]) // 60, 7 * 1440)), json.dumps(badges),
             m["verified"], m["user_id"] // 10_000_000, int(ban is not None), ban_kind(ban[0]) if ban else None))
        added += 1
    return added


KARMA_BOLME = 9                # reddedilen bir grup bölünerek yeniden sorulurken atılacak en fazla istek
KARMA_BAYAT = 3600             # bu kadar eski aday puanlanmaz (Haiku'ya ulaşılamadıysa birikmesin)
KARMA_ADLAR = {"at": 0, "names": set(), "channels": set()}


def karma_adlar(db, now):
    """Metin temizliği için kullanıcı ve kanal adları; 10 dakikada bir yenilenir."""
    if now - KARMA_ADLAR["at"] > 600:
        names = {r[0].lower() for r in db.execute("SELECT username FROM chat_users")}
        names |= {r[0].lower() for r in db.execute("SELECT username FROM channel_bans")}
        KARMA_ADLAR.update(at=now, names=names,
                           channels={r[0].lower() for r in db.execute("SELECT slug FROM channels")})
    return KARMA_ADLAR["names"], KARMA_ADLAR["channels"]


def process_karma(db, client, now=None):
    """Bekleyen bir grup adayı Haiku'ya sorar ve sonucu yazar. İş yaptıysa True döndürür.

    Gölge modda sonuç yalnızca kaydedilir. Haiku'ya giden metin, anonim örneklerdeki gibi temizlenir
    (kullanıcı ve kanal adları, bağlantılar, numaralar çıkarılır)."""
    now = int(now or time.time())
    with transaction(db):
        db.execute("UPDATE karma_kayit SET durum = 'atlandi', gerekce = 'bayat' WHERE durum = 'aday' AND created_at < ?",
                   (now - KARMA_BAYAT,))
    rows = db.execute(
        # Adaylar kanallar arasında sırayla alınır: tek bir kanaldaki aday seli diğer kanalları bekletmez.
        "SELECT k.*, m.content, u.first_seen, u.verified, u.badges FROM karma_kayit k "
        "JOIN chat_messages m ON m.message_id = k.message_id JOIN chat_users u ON u.user_id = k.user_id "
        "JOIN (SELECT message_id, ROW_NUMBER() OVER (PARTITION BY broadcaster_id ORDER BY created_at) AS sira "
        "FROM karma_kayit WHERE durum = 'aday') s ON s.message_id = k.message_id "
        "WHERE k.durum = 'aday' ORDER BY s.sira, k.created_at LIMIT ?", (karma.GRUP,)).fetchall()
    if not rows:
        return False
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    spent = db.execute("SELECT dolar FROM karma_harcama WHERE day = ?", (day,)).fetchone()
    if spent and spent[0] >= CFG["karma_gunluk_dolar"]:
        with transaction(db):
            db.executemany("UPDATE karma_kayit SET durum = 'atlandi', gerekce = 'günlük tavan' WHERE message_id = ?",
                           [(r["message_id"],) for r in rows])
        return True
    names, channels = karma_adlar(db, now)
    ogeler = []
    for i, r in enumerate(rows):
        ogeler.append({"i": i, "metin": scrub(r["content"], names, channels), "kanaldaki_kacinci_mesaj": min(r["nth"], 50),
                       "ilk_gorulmeden_dakika": max(0, min((r["created_at"] - r["first_seen"]) // 60, 7 * 1440)),
                       "rozetler": json.loads(r["badges"]), "dogrulanmis": bool(r["verified"]),
                       "hesap_dilimi": r["user_id"] // 10_000_000, "davranis": json.loads(r["sinyaller"])})
    def harca(dolar, mesaj, usage=None):
        # girdi: önbellekten okunan ve önbelleğe yazılan token'lar dahil gönderilen her şey.
        girdi = sum((usage or {}).get(k, 0) for k in ("girdi", "onbellek_yaz", "onbellek_oku"))
        db.execute("INSERT INTO karma_harcama (day, dolar, istek, mesaj, girdi, cikti) VALUES (?,?,1,?,?,?) "
                   "ON CONFLICT(day) DO UPDATE SET dolar = dolar + excluded.dolar, istek = istek + 1, "
                   "mesaj = mesaj + excluded.mesaj, girdi = girdi + excluded.girdi, cikti = cikti + excluded.cikti",
                   (day, dolar, mesaj, girdi, (usage or {}).get("cikti", 0)))

    kullanimlar, reddedilen = [], set()

    def sor(parca):
        # Tek bir mesaj yüzünden model yanıtı reddederse ya da yanıt okunamazsa grubun tamamı düşmesin: grup ikiye
        # bölünüp yeniden sorulur, böylece yalnızca sorunlu mesaj atlanır. İstek sayısı KARMA_BOLME ile sınırlıdır.
        sonuc, usage, red = karma.sor(client, parca)     # ağ isteği: işlem (transaction) dışında
        kullanimlar.append(usage)
        if (red or not sonuc) and len(parca) > 1 and len(kullanimlar) < KARMA_BOLME:
            orta = len(parca) // 2
            return {**sor(parca[:orta]), **sor(parca[orta:])}
        if red:
            reddedilen.update(o["i"] for o in parca)
        return sonuc

    try:
        sonuclar = sor(ogeler)
    except Exception:
        # Zaman aşımı ya da kopan bağlantıda istek yine de ücretlendirilmiş olabilir: tahmini tutar tavana
        # sayılır ki art arda başarısız denemeler tavanı fark ettirmeden aşmasın. Adaylar sonra yeniden denenir.
        with transaction(db):
            for usage in kullanimlar:
                harca(karma.maliyet(usage), 0, usage)
            harca(karma.tahmini_maliyet(ogeler), 0)
        raise
    with transaction(db):
        for o, r in zip(ogeler, rows):
            s = sonuclar.get(o["i"])
            if s is None:
                db.execute("UPDATE karma_kayit SET durum = 'atlandi', gerekce = ? WHERE message_id = ?",
                           ("reddedildi" if o["i"] in reddedilen else "yanıt yok", r["message_id"]))
                continue
            guven = s.get("guven") if isinstance(s.get("guven"), int) else 50
            gruplar = set(json.loads(r["gruplar"]))
            etiketler = karma.etiketle(s.get("etiketler"), o["metin"], gruplar, guven)
            seviyeler = karma.seviyele(s.get("etiketler"), s.get("seviyeler"), etiketler, gruplar)
            etiketler, seviyeler = karma.kod_etiketleri(r["content"], etiketler, seviyeler)
            db.execute("UPDATE karma_kayit SET durum = 'tamam', etiketler = ?, seviyeler = ?, guven = ?, gerekce = ? "
                       "WHERE message_id = ?",
                       (json.dumps(etiketler), json.dumps(seviyeler), max(0, min(100, guven)),
                        str(s.get("gerekce", ""))[:200], r["message_id"]))
        for sira, usage in enumerate(kullanimlar):
            harca(karma.maliyet(usage), 0 if sira else len(rows), usage)
    return True


def karma_client():
    """Haiku istemcisi; anahtar ya da anthropic paketi yoksa None."""
    key = os.environ.get("MAGNETOSPHERE_HAIKU_KEY", "")
    if not key:
        print("Karma moderasyon: MAGNETOSPHERE_HAIKU_KEY tanımlı değil, adaylar puanlanmayacak.")
        return None
    try:
        import anthropic
    except ImportError:
        print("Karma moderasyon: anthropic paketi kurulu değil (pip install anthropic), adaylar puanlanmayacak.")
        return None
    return anthropic.Anthropic(api_key=key, max_retries=2, timeout=60)


def karma_worker():
    client = karma_client()
    if client is None:
        return
    print(f"Karma moderasyon gölge modda; günlük tavan ${CFG['karma_gunluk_dolar']:.2f}")
    while True:
        db = None
        try:
            db = connect(relaxed=True)
            worked = process_karma(db, client)
        except sqlite3.OperationalError as e:  # disk yoğunken kilit beklemesi aşılabilir; adaylar sırada kalır
            print(f"Karma moderasyon: veritabanı meşgul ({e}), 15 sn sonra yeniden denenecek")
            worked = False
        except Exception as e:  # işçi hiçbir koşulda durmamalı; Haiku'ya ulaşılamazsa adaylar bayatlar
            print(f"Karma moderasyon işçisi hatası: {e!r}")
            worked = False
            time.sleep(30)
        finally:
            if db:
                db.close()
        if not worked:
            time.sleep(15)     # adaylar birikip gruplar halinde sorulsun


def event_worker():
    while True:
        db = connect(relaxed=True)
        try:
            sync_subscriptions(db)
            anonymize_events(db)   # 14 günlük silmeden önce: mesajlar 2 gün sonra anonim örneğe alınır
            prune_events(db)
        except Exception as e:  # işçi hiçbir koşulda durmamalı
            print(f"Olay işçisi hatası: {e!r}")
        finally:
            db.close()
        time.sleep(SYNC_INTERVAL)


# (metot, yol deseni, handler, oturum gerekli mi)
ROUTES = [
    ("GET", r"/auth/login", auth_login, False),
    ("GET", r"/auth/callback", auth_callback, False),
    ("POST", r"/auth/logout", auth_logout, True),
    ("GET", r"/health", health, False),
    ("GET", r"/announcements", announcements, False),
    ("GET", r"/me", me, True),
    ("DELETE", r"/me", account_delete, True),
    ("POST", r"/teams", team_create, True),
    ("POST", r"/teams/join", team_join, True),
    ("POST", r"/teams/join/preview", invite_preview, True),
    ("POST", r"/teams/(\d{1,18})/invite", invite_rotate, True),
    ("POST", r"/teams/(\d{1,18})/settings", team_update, True),
    ("POST", r"/teams/(\d{1,18})/leave", team_leave, True),
    ("POST", r"/teams/(\d{1,18})/lend", member_lend, True),
    ("POST", r"/teams/(\d{1,18})/autoban-lend", member_autoban, True),
    ("GET", r"/teams/(\d{1,18})/autoban/preview", autoban_preview, True),
    ("POST", r"/teams/(\d{1,18})/members/(\d{1,18})/role", member_role, True),
    ("GET", r"/teams/(\d{1,18})", team_get, True),
    ("DELETE", r"/teams/(\d{1,18})", team_delete, True),
    ("DELETE", r"/teams/(\d{1,18})/members/(\d{1,18})", member_remove, True),
    ("POST", r"/teams/(\d{1,18})/channels", channel_add, True),
    ("DELETE", r"/teams/(\d{1,18})/channels/(\d{1,18})", channel_remove, True),
    ("POST", r"/teams/(\d{1,18})/channels/(\d{1,18})/karma", channel_karma, True),
    ("GET", r"/teams/(\d{1,18})/karma", team_karma, True),
    ("GET", r"/teams/(\d{1,18})/bans", ban_list, True),
    ("DELETE", r"/teams/(\d{1,18})/bans/history", history_clear, True),
    ("GET", r"/teams/(\d{1,18})/bans/export", ban_export, True),
    ("POST", r"/teams/(\d{1,18})/bans", ban_create, True),
    ("POST", r"/teams/(\d{1,18})/bans/(\d{1,18})/retry", ban_retry, True),
    ("DELETE", r"/teams/(\d{1,18})/bans/(\d{1,18})", ban_revoke, True),
    ("PATCH", r"/teams/(\d{1,18})/bans/(\d{1,18})", ban_edit, True),
    ("POST", r"/teams/(\d{1,18})/unbans", unban_create, True),
    ("GET", r"/teams/(\d{1,18})/imports", import_status, True),
    ("POST", r"/teams/(\d{1,18})/imports", import_create, True),
    ("DELETE", r"/teams/(\d{1,18})/imports/(pending|finished)", import_clear, True),
]


# Davet sayfası: kod adresin # kısmında taşınır, sunucuya hiç gelmez.
WEB_PAGES = {
    "/join": ("join.html", "text/html; charset=utf-8"),
    "/join.js": ("join.js", "text/javascript; charset=utf-8"),
    "/icon.png": ("icon.png", "image/png"),
}

# Discord, WhatsApp gibi uygulamaların bağlantı önizlemesi. Bu uygulamalar sayfadaki betiği çalıştırmaz,
# metin sunucuda yazılır; dil Accept-Language'ın ilk etiketinden seçilir, tanınmazsa İngilizce.
JOIN_PREVIEW = {
    "tr": ("Magnetosphere ekibine davet edildin",
           "Ekibe katıl: bir kanalda atılan ban ekibin bütün Kick kanallarında uygulanır."),
    "en": ("You're invited to a Magnetosphere team",
           "Join the team: a ban on one channel is applied on all of the team's Kick channels."),
    "es": ("Te invitaron a un equipo de Magnetosphere",
           "Únete al equipo: un baneo en un canal se aplica en todos los canales de Kick del equipo."),
    "pt": ("Você foi convidado para uma equipe do Magnetosphere",
           "Entre na equipe: um ban em um canal é aplicado em todos os canais da Kick da equipe."),
    "ar": ("تمت دعوتك إلى فريق في Magnetosphere",
           "انضم إلى الفريق: يُطبَّق الحظر في قناة واحدة على جميع قنوات Kick الخاصة بالفريق."),
    "de": ("Du wurdest in ein Magnetosphere-Team eingeladen",
           "Tritt dem Team bei: Ein Bann in einem Kanal gilt in allen Kick-Kanälen des Teams."),
    "fr": ("Tu es invité dans une équipe Magnetosphere",
           "Rejoins l'équipe : un ban sur une chaîne s'applique sur toutes les chaînes Kick de l'équipe."),
    "ru": ("Тебя пригласили в команду Magnetosphere",
           "Вступай в команду: бан на одном канале действует на всех Kick-каналах команды."),
    "id": ("Kamu diundang ke tim Magnetosphere",
           "Gabung ke tim: ban di satu channel berlaku di semua channel Kick milik tim."),
}


def preview_lang(header):
    first = (header or "").split(",")[0].strip()[:2].lower()
    return first if first in JOIN_PREVIEW else "en"


def log_path(path):
    """Günlüğe yazılacak yol: sorgu dizgesi (OAuth kodu) ve kullanıcı kartından sorulan ad çıkarılır."""
    return log_safe(re.sub(r"/users/[^/]+/", "/users/*/", path.split("?")[0]))


def log_safe(text):
    """İstemcinin yazdığı metin günlüğe sahte satır ya da uçbirim kaçış dizisi sokamasın."""
    return re.sub(r"[^\x21-\x7e]", "?", text)[:200]


def body_length(value):
    """Content-Length başlığının değeri; geçersizse -1.

    Yalnızca ASCII rakamlar: str.isdigit() "²" gibi karakterleri de rakam sayar ama int() onları çeviremez;
    istek yanıtsız kalıp günlüğe hata dökümü düşerdi.
    """
    return int(value) if value.isascii() and value.isdigit() else -1


class Deadlines:
    """Bir soketteki okumaya toplam süre sınırı koyar.

    Soket zaman aşımı her okuma içindir; baytları damla damla yollayan bağlantı onu hiç tetiklemez.
    Tek bir bekçi iş parçacığı süresi dolan soketi kapatır, bekleyen okuma o anda biter.
    """

    def __init__(self):
        self.lock = threading.Lock()
        self.items = {}              # soket -> [bitiş anı, kapatıldı mı]
        self.started = False

    def arm(self, sock, seconds):
        with self.lock:
            self.items[sock] = [time.monotonic() + seconds, False]
            if not self.started:
                self.started = True
                threading.Thread(target=self.watch, daemon=True).start()

    def disarm(self, sock):
        """Süre sınırını kaldırır; bağlantı süre dolduğu için kapatıldıysa True döner."""
        with self.lock:
            entry = self.items.pop(sock, None)
        return bool(entry and entry[1])

    def watch(self):
        while True:
            time.sleep(0.5)
            now = time.monotonic()
            with self.lock:
                for sock, entry in self.items.items():
                    if not entry[1] and now > entry[0]:
                        entry[1] = True
                        try:
                            sock.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass


DEADLINES = Deadlines()


ACTIVE = {}                      # adres -> o adresin sürmekte olan istek sayısı


class Server(ThreadingHTTPServer):
    """Aynı anda açık bağlantı sayısı sınırlı sunucu: her bağlantı bir iş parçacığı ve bir SQLite bağlantısıdır."""
    daemon_threads = True
    slots = threading.BoundedSemaphore(MAX_CONNECTIONS)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    server_version = "KickCrossban/0.1"
    # Gövdesini yavaş yollayan ya da hiç yollamayan bağlantı bir iş parçacığını süresiz tutmasın.
    timeout = 30

    def handle_one_request(self):
        # Açık bağlantıda yeni istek beklemek 30 saniyelik soket zaman aşımına tabidir; ilk bayt gelince
        # istek satırı ve başlıkların tamamı HEADER_DEADLINE içinde bitmelidir.
        # İlk bayt da HEADER_DEADLINE içinde gelmelidir: bağlantılar tek isteklidir (HTTP/1.0), hiçbir şey
        # yollamadan bekleyen bağlantı 30 saniye boyunca bir yuva tutmasın.
        try:
            self.connection.settimeout(HEADER_DEADLINE)
            started = self.rfile.peek(1)
            self.connection.settimeout(self.timeout)
        except OSError:
            started = b""
        if not started:
            self.close_connection = True
            return
        DEADLINES.arm(self.connection, HEADER_DEADLINE)
        try:
            super().handle_one_request()
        finally:
            DEADLINES.disarm(self.connection)

    def parse_request(self):
        try:
            ok = super().parse_request()
        except OSError:
            # Bekçinin kapattığı sokette okuma bazı sistemlerde (Windows) boş dönmek yerine hata verir.
            if not DEADLINES.disarm(self.connection):
                raise
            ok = False
        if not ok or DEADLINES.disarm(self.connection):
            self.close_connection = True
            return False
        return True

    def read_body(self, length, deadline=BODY_DEADLINE):
        DEADLINES.arm(self.connection, deadline)
        try:
            raw = self.rfile.read(length)
        except OSError:
            raw = b""
        finally:
            late = DEADLINES.disarm(self.connection)
        if late or len(raw) < length:
            self.close_connection = True
            raise ApiError(400, "Geçersiz istek")
        return raw

    def log_message(self, fmt, *args):
        # Sorgu dizgesinde OAuth kodu taşındığı için yalnızca yolu yaz.
        print(f"{log_safe(self.command or '-')} {log_path(self.path)} -> {args[1] if len(args) > 1 else ''}")

    def send_json(self, status, payload=None, location=None):
        payload = localize_payload(payload, pick_lang(self.headers.get("Accept-Language")))
        raw = b"" if payload is None else json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        # Kimlik doğrulama çerezle değil Bearer token ile yapıldığı için her origin'e açık.
        # Extension kimlikleri tanımlıysa tarayıcıdan yalnızca o extension'lar API'yi çağırabilir.
        origin = self.headers.get("Origin") or ""
        allowed = {f"chrome-extension://{i}" for i in CFG["extension_ids"]}
        if not allowed:
            self.send_header("Access-Control-Allow-Origin", "*")
        elif origin in allowed:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
        # Yanıtlar oturum anahtarı (giriş yönlendirmesi) ve kişisel veri taşır; aradaki önbellekler saklamasın.
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if location:
            self.send_header("Location", location)
        if raw:
            self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_response(raw)

    def end_response(self, raw):
        """Başlıkları bitirir ve gövdeyi yazar; HEAD isteğinde gövde yazılmaz.

        İstemci yanıtı beklemeden ayrıldıysa (ör. Chrome'un başka yere tıklanınca kapanan eklenti paneli)
        yazacak kimse kalmamıştır. İş zaten yapılmıştır, bu bir hata değil; günlüğe tek satır düşer.
        """
        try:
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True
            print(f"{self.command} {log_path(self.path)} istemci yanıtı beklemeden ayrıldı")

    def client_ip(self):
        # Ters vekilin arkasında gerçek adres X-Forwarded-For'un son değeridir; öncekileri istemci uydurabilir.
        forwarded = self.headers.get("X-Forwarded-For") or ""
        if forwarded and self.client_address[0] in ("127.0.0.1", "::1"):
            return forwarded.split(",")[-1].strip()
        return self.client_address[0]

    def send_page(self, name, content_type):
        """web/ altındaki statik sayfayı gönderir; HTML'e eklenti kimlikleri ve önizleme metni yazılır."""
        with open(os.path.join(HERE, "web", name), "rb") as f:
            raw = f.read()
        if name.endswith(".html"):
            lang = preview_lang(self.headers.get("Accept-Language"))
            title, description = JOIN_PREVIEW[lang]
            for key, value in (("EXTENSION_IDS", ",".join(CFG["extension_ids"])), ("PREVIEW_LANG", lang),
                               ("PREVIEW_TITLE", title), ("PREVIEW_DESCRIPTION", description),
                               ("PREVIEW_IMAGE", CFG["public_url"] + "/icon.png")):
                raw = raw.replace(f"__{key}__".encode(), html.escape(value).encode())
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
                         "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_response(raw)

    def dispatch(self):
        """Bir adresin aynı anda süren istek sayısını sınırlar, sonra isteği işler.

        Sınır olmadan tek bir adres, gövdesini yavaş yollayan bağlantılarla bütün yuvaları (MAX_CONNECTIONS) tutabilir.
        Kick olayları az sayıda adresten yoğun gelebildiği için webhook'un payı daha geniştir, ama yuvaların
        yarısını aşamaz; API'ye her zaman yer kalır.
        """
        ip = self.client_ip()
        webhook = self.command == "POST" and self.path.split("?")[0] == "/kick/webhook"
        limit = max(MAX_CONNECTIONS_PER_IP, MAX_CONNECTIONS // 2) if webhook else MAX_CONNECTIONS_PER_IP
        with LOGIN_LOCK:
            busy = ACTIVE.get(ip, 0) >= limit
            if not busy:
                ACTIVE[ip] = ACTIVE.get(ip, 0) + 1
        if busy:
            self.close_connection = True     # gövde okunmaz
            return self.send_json(429, {"error": "Çok hızlı istek gönderiyorsun; bir dakika sonra tekrar dene"})
        try:
            return self.route()
        finally:
            with LOGIN_LOCK:
                ACTIVE[ip] -= 1
                if not ACTIVE[ip]:
                    del ACTIVE[ip]

    def route(self):
        url = urllib.parse.urlsplit(self.path)
        # HEAD, GET ile aynı yoldan geçer, yalnızca gövdesiz döner (izleme servisleri /health'i böyle yoklar).
        verb = "GET" if self.command == "HEAD" else self.command
        if verb == "GET" and url.path in WEB_PAGES:
            return self.send_page(*WEB_PAGES[url.path])
        if verb == "POST" and url.path == "/kick/webhook":
            return self.kick_webhook()
        query = dict(urllib.parse.parse_qsl(url.query))
        db = connect()
        unread = body_length(self.headers.get("Content-Length") or "0")   # gövdenin henüz okunmamış baytları
        try:
            for method, pattern, fn, needs_auth in ROUTES:
                match = re.fullmatch(pattern, url.path)
                if method != verb or not match:
                    continue
                # Önce oturum: oturumsuz ya da sınırı aşmış istemcinin gövdesi okunmaz ve ayrıştırılmaz.
                user = None
                if needs_auth:
                    token = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
                    token_hash = hashlib.sha256(token.encode()).hexdigest()
                    user = db.execute(
                        "SELECT u.*, s.last_used FROM users u JOIN sessions s ON s.user_id = u.id "
                        "WHERE s.token_hash = ?", (token_hash,)).fetchone()
                    if not user:
                        raise ApiError(401, "Oturum geçersiz")
                    now = int(time.time())
                    if user["last_used"] < now - SESSION_TTL:
                        db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
                        raise ApiError(401, "Oturumun süresi doldu, yeniden giriş yap")
                    if now - user["last_used"] > 3600:
                        db.execute("UPDATE sessions SET last_used = ? WHERE token_hash = ?", (now, token_hash))
                    throttle_user(user["id"])
                body = {}
                if unread < 0:
                    raise ApiError(400, "Geçersiz istek")
                if unread > MAX_BODY_BYTES:
                    raise ApiError(413, "İstek çok büyük")
                if unread and not needs_auth:
                    # Oturumsuz uçların hiçbiri gövde almaz; yavaş yollanan bir gövde beklenmez.
                    unread = 0
                    self.close_connection = True
                    raise ApiError(400, "Geçersiz istek")
                if unread:
                    length, unread = unread, 0
                    try:
                        body = json.loads(self.read_body(length))
                    except (ValueError, RecursionError):
                        raise ApiError(400, "Geçersiz JSON")
                    if not isinstance(body, dict):
                        raise ApiError(400, "Geçersiz JSON")
                return self.send_json(200, fn(Req(db, query, body, user, self.client_ip()), *match.groups()))
            self.send_json(404, {"error": "Bulunamadı"})
        except Redirect as r:
            self.send_json(302, location=r.url)
        except ApiError as e:
            self.send_json(e.status, {"error": e.message})
        except Exception:
            # Ayrıntı yalnızca sunucu günlüğüne; istemci bağlantı kopması yerine sade bir yanıt alır.
            print(f"{self.command} {log_path(self.path)} beklenmeyen hata:\n{traceback.format_exc()}")
            self.send_json(500, {"error": "Sunucuda beklenmeyen bir hata oluştu"})
        finally:
            db.close()
            self.discard_body(unread)

    def kick_webhook(self):
        """Kick olay bildirimi: oturum yok, imza gövdenin ham baytları üzerinden doğrulanır."""
        length = body_length(self.headers.get("Content-Length") or "")
        if length < 0 or length > MAX_BODY_BYTES:
            self.close_connection = True
            return self.send_json(400 if length < 0 else 413)
        try:
            raw = self.read_body(length, WEBHOOK_DEADLINE)
        except ApiError:
            return self.send_json(400)
        try:
            status = receive_event(self.headers, raw)
        except Exception:
            print(f"Kick olayı işlenemedi:\n{traceback.format_exc()}")
            status = 500
        self.send_json(status)

    def discard_body(self, unread):
        """Okunmadan reddedilen gövde akışta kalıp sonraki isteği bozmasın: küçükse boşaltılır, değilse bağlantı kapanır."""
        if not unread:
            return
        if 0 < unread <= DRAIN_BYTES:
            try:
                self.read_body(unread)
                return
            except (ApiError, OSError):
                pass
        self.close_connection = True

    def do_OPTIONS(self):
        self.send_json(204)

    do_GET = do_HEAD = do_POST = do_PATCH = do_DELETE = dispatch


def local_server():
    """PUBLIC_URL bu bilgisayarı mı gösteriyor (yerel deneme)?"""
    host = urllib.parse.urlsplit(CFG["public_url"]).hostname or ""
    return host in ("localhost", "127.0.0.1", "::1") or host.endswith(".localhost")


def check_extension_ids():
    """Herkese açık sunucu, hangi eklentilerin giriş başlatabileceği belirtilmeden açılmaz.

    Kısıt yokken herhangi bir tarayıcı eklentisi kendi dönüş adresiyle giriş başlatıp oturum anahtarını alabilir;
    kullanıcı Kick'te gerçek Magnetosphere onayını görür. Yerel denemede yalnızca uyarı verilir."""
    if CFG["extension_ids"]:
        return
    if not local_server() and os.environ.get("ALLOW_ANY_EXTENSION") != "1":
        raise SystemExit("HATA: PUBLIC_URL bu bilgisayarın dışında bir adres ama ALLOWED_EXTENSION_IDS tanımlı değil; "
                         "her eklenti giriş başlatıp oturum anahtarı alabilirdi. İzin verilen eklenti kimliklerini "
                         ".env'ye yazın (bkz. .env.example). Bilerek kısıtsız çalıştırmak için ALLOW_ANY_EXTENSION=1.")
    print("UYARI: ALLOWED_EXTENSION_IDS tanımlı değil, her extension kimliğinden giriş kabul ediliyor.")


def check_token_key():
    """Herkese açık sunucu tokenları düz metin saklayarak açılmaz; bu bilgisayardaki denemede yalnızca uyarı.

    Adresin şeması değil ana makinesi belirleyicidir: TLS vekilinin arkasında http:// ile kurulmuş bir sunucu da
    herkese açıktır."""
    if CFG["token_key"]:
        return
    if not local_server() and os.environ.get("ALLOW_PLAINTEXT_TOKENS") != "1":
        raise SystemExit("HATA: PUBLIC_URL bu bilgisayarın dışında bir adres ama TOKEN_ENCRYPTION_KEY tanımlı değil; Kick "
                         "tokenları düz metin saklanırdı. Anahtar üretip .env'ye yazın (bkz. .env.example). "
                         "Bilerek şifresiz çalıştırmak için ALLOW_PLAINTEXT_TOKENS=1.")
    print("UYARI: TOKEN_ENCRYPTION_KEY tanımlı değil, Kick tokenları veritabanında düz metin duruyor.")


def recover_interrupted():
    """Sunucu iş sürerken kapandıysa yarım kalan kayıtlar sıraya geri döner.

    Otomatik çapraz ban işleri de: yoksa o an uygulanmakta olan ban diğer kanallara hiç yayılmaz ve kimse fark
    etmez. Yeniden uygulamak zararsızdır; ban zaten tutmuş kanallara ikinci kez gitmez.
    """
    db = connect()
    db.execute("UPDATE queue SET status = 'pending' WHERE status = 'working'")
    db.execute("UPDATE autoban_jobs SET status = 'pending' WHERE status = 'working'")
    db.close()


def main():
    check_token_key()
    check_extension_ids()
    init_db()
    recover_interrupted()
    for _ in range(CFG["queue_workers"]):
        threading.Thread(target=queue_worker, daemon=True).start()
    threading.Thread(target=stats_worker, daemon=True).start()
    threading.Thread(target=checkpoint_worker, daemon=True).start()
    if CFG["collect_events"]:
        threading.Thread(target=event_worker, daemon=True).start()
        threading.Thread(target=autoban_worker, daemon=True).start()
        if CFG["karma"] == "golge":
            threading.Thread(target=karma_worker, daemon=True).start()
        print(f"Kick olayları toplanıyor; webhook adresi: {CFG['public_url']}/kick/webhook")
    server = Server((CFG["host"], CFG["port"]), Handler)
    print(f"Dinleniyor: http://{CFG['host']}:{CFG['port']}  (callback: {CFG['public_url']}/auth/callback)")

    def stop(signum, frame):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, stop)
    try:
        server.serve_forever()
    finally:
        # Yeniden başlatmada bellekte bekleyen Kick olayları kaybolmasın.
        if EVENT_BUFFER.unfinished_tasks and not flush_events():
            print(f"Kapanırken {EVENT_BUFFER.unfinished_tasks} Kick olayı yazılamadı")


if __name__ == "__main__":
    main()
