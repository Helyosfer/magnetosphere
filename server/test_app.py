"""Sahte bir Kick API'sine karşı uçtan uca testler: python -m unittest test_app"""
import base64
import email.message
import http.client
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import contextlib

import app
import i18n

REDIRECT = "https://" + "a" * 32 + ".chromiumapp.org/"

# Sahte Kick: kullanıcı kimliği N için token "tok-N", kanal slug'ı USERS[N].
USERS = {1: "yayinci-a", 2: "yayinci-b", 3: "yayinci-c", 10: "mod-ali", 11: "mod-veli",
         20: "sahip-s", 21: "yonetici-y", 22: "mod-m", 23: "izleyici-i", 24: "yeni-n", 99: "trol",
         30: "sahip-u", 31: "mod-u", 32: "izleyici-u", 97: "trol-iki", 98: "eski-trol",
         40: "sahip-k", 41: "yayinci-k", 42: "baska-ekip", 60: "sahip-d", 61: "mod-d", 62: "disari-d",
         63: "sahip-o", 64: "yeni-o", 65: "sahip-q", 66: "mod-q", 67: "sahip-t", 68: "sahip-r", 69: "sahip-v", 70: "sahip-w", 71: "sahip-x",
         72: "sahip-y", 73: "mod-y", 74: "sahip-s", 75: "sahip-e", 76: "sahip-kapali", 77: "sahip-kilit", 78: "sahip-sayac", 79: "uye-sayac", 80: "sahip-oto", 81: "kanal-bir", 82: "kanal-iki", 83: "kanal-uc", 84: "mod-oto", 85: "izleyici-oto", 86: "hedef-oto-1", 87: "hedef-oto-2", 88: "hedef-oto-3", 89: "hedef-oto-4",
         90: "sahip-z", 91: "mod-z1", 92: "mod-z2", 93: "izleyici-z", 94: "cikan-z", 95: "silinen-z",
         96: "hedef-z", 100: "sahip-yaris", 101: "uye-yaris", 102: "yeni-yaris",
         103: "sahip-yarim", 104: "yonetici-yarim", 105: "mod-yarim"}
# mod-ali yalnızca yayinci-a'da, mod-m yalnızca yayinci-c'de moderatör
MODS = {1: {10}, 2: set(), 3: {22}, 20: set(), 30: {31}, 40: set(), 41: {40}, 42: set(), 90: {91, 92},
        80: set(), 81: {80, 84}, 82: {80}, 83: {80}, 103: {104}}
BANNED = set()               # (broadcaster_id, user_id)
LOOKUPS = []                 # her kullanıcı sorgusunda istenen slug listesi
REVOKED = set()              # hesap silinince geri alınan tokenlar
PROBE = {"open": False}      # True iken kanal ekleme yoklaması (kişinin kendi banını kaldırması) geçer
THROTTLE = {"unban": 0}      # sıfırdan büyükken ban kaldırma istekleri 429 alır (her istekte bir azalır)
# Kick'in webhook imza anahtarı ve uygulama tokenıyla açılan olay abonelikleri.
SIGNER = rsa.generate_private_key(public_exponent=65537, key_size=2048)
SIGNER_PEM = SIGNER.public_key().public_bytes(serialization.Encoding.PEM,
                                              serialization.PublicFormat.SubjectPublicKeyInfo).decode()
SUBS = {}                    # abonelik kimliği -> {"broadcaster_user_id", "event"}
APP_TOKEN = "app-tok"


@contextlib.contextmanager
def as_channel_mod():
    """Kanal eklenirken ekleyen kişi o kanalda Kick moderatörüdür, sonrasında değildir.

    Sunucu, yetkisi olmayan kanalın eklenmesini reddeder; "ekipte, ama ban tutmayan kanal" durumunu
    sınayan testler kanalı böyle ekler (moderatörlüğü sonradan alınmış kişi).
    """
    PROBE["open"] = True
    try:
        yield
    finally:
        PROBE["open"] = False


class FakeKick(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, payload):
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def uid(self):
        return int(self.headers["Authorization"].removeprefix("Bearer tok-"))

    def body(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def subscriptions(self, method):
        if self.headers["Authorization"] != f"Bearer {APP_TOKEN}":
            return self.reply(401, {"message": "Unauthorized"})
        url = urllib.parse.urlsplit(self.path)
        if method == "GET":
            return self.reply(200, {"data": [dict(id=k, **v) for k, v in SUBS.items()]})
        if method == "DELETE":
            for sid in urllib.parse.parse_qs(url.query).get("id", []):
                SUBS.pop(sid, None)
            return self.reply(204, {})
        body = json.loads(self.body())
        data = []
        for event in body["events"]:
            sid = f"sub-{len(SUBS) + 1}-{body['broadcaster_user_id']}-{event['name']}"
            SUBS[sid] = {"broadcaster_user_id": body["broadcaster_user_id"], "event": event["name"]}
            data.append({"name": event["name"], "version": event["version"], "subscription_id": sid, "error": None})
        return self.reply(200, {"data": data})

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/public/v1/public-key":
            return self.reply(200, {"data": {"public_key": SIGNER_PEM}, "message": "OK"})
        if url.path == "/public/v1/events/subscriptions":
            return self.subscriptions("GET")
        if url.path == "/public/v1/users":
            return self.reply(200, {"data": [{"user_id": self.uid(), "name": USERS[self.uid()]}]})
        if url.path == "/public/v1/channels":
            slugs = urllib.parse.parse_qs(url.query)["slug"]
            LOOKUPS.append(slugs)
            if any(len(s) > 25 for s in slugs):
                return self.reply(400, {"message": "Invalid request"})
            data = [{"broadcaster_user_id": i, "slug": s} for i, s in USERS.items() if s in slugs]
            return self.reply(200, {"data": data})
        self.reply(404, {})

    def do_POST(self):
        if self.path == "/public/v1/events/subscriptions":
            return self.subscriptions("POST")
        if self.path == "/oauth/token":
            form = dict(urllib.parse.parse_qsl(self.body().decode()))
            if form["grant_type"] == "client_credentials":
                return self.reply(200, {"access_token": APP_TOKEN, "expires_in": 3600})
            return self.reply(200, {"access_token": "tok-" + form["code"],
                                    "refresh_token": "ref", "expires_in": 3600})
        if self.path.startswith("/oauth/revoke"):
            REVOKED.add(dict(urllib.parse.parse_qsl(self.body().decode()))["token"])
            return self.reply(200, {})
        self.moderate(banned=True)

    def do_DELETE(self):
        if self.path.startswith("/public/v1/events/subscriptions"):
            return self.subscriptions("DELETE")
        self.moderate(banned=False)

    def moderate(self, banned):
        body = json.loads(self.body())
        if not banned and THROTTLE["unban"] > 0:
            THROTTLE["unban"] -= 1
            return self.reply(429, {"message": "Too Many Requests"})
        channel = body["broadcaster_user_id"]
        if self.uid() != channel and self.uid() not in MODS[channel]:
            if not banned and body["user_id"] == self.uid() and PROBE["open"]:
                return self.reply(200, {"data": {}})
            return self.reply(403, {"message": "Forbidden"})
        key = (channel, body["user_id"])
        BANNED.add(key) if banned else BANNED.discard(key)
        self.reply(200, {"data": {}})


def serve(handler):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def call(base, method, path, token=None, body=None, origin=None, lang=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if origin:
        headers["Origin"] = origin
    if lang:
        headers["Accept-Language"] = lang
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    try:
        with OPENER.open(req) as res:
            return res.status, json.loads(res.read() or b"{}"), res.headers
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), e.headers


class CrossBanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kick, kick_url = serve(FakeKick)
        cls.tmp = tempfile.TemporaryDirectory()
        app.CFG.update(client_id="id", client_secret="secret", kick_id=kick_url, kick_api=kick_url,
                       db=os.path.join(cls.tmp.name, "test.db"),
                       token_key=Fernet.generate_key().decode(),
                       collect_chat=True,
                       extension_ids=[])   # yerel .env'deki kimlik kısıtı testi etkilemesin
        app.LIMITER.rate = 0   # sahte Kick'e karşı hız sınırı gereksiz
        app.REQUEST_LIMIT = 10 ** 6   # istek sınırı yalnızca kendi testinde denenir
        app.init_db()
        cls.server, cls.base = serve(app.Handler)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.kick.shutdown()
        cls.server.server_close()
        cls.kick.server_close()
        cls.tmp.cleanup()

    def login(self, uid):
        status, _, headers = call(self.base, "GET", "/auth/login?redirect=" + urllib.parse.quote(REDIRECT))
        self.assertEqual(status, 302)
        state = urllib.parse.parse_qs(urllib.parse.urlsplit(headers["Location"]).query)["state"][0]
        status, _, headers = call(self.base, "GET", f"/auth/callback?code={uid}&state={state}")
        self.assertEqual(status, 302)
        self.assertTrue(headers["Location"].startswith(REDIRECT + "#token="))
        return headers["Location"].split("#token=")[1]

    def test_flow(self):
        ali = self.login(10)
        veli = self.login(11)

        # Yabancı bir adrese yönlendirme reddedilir.
        self.assertEqual(call(self.base, "GET", "/auth/login?redirect=https://evil.example/")[0], 400)
        self.assertEqual(call(self.base, "GET", "/me", "yanlis")[0], 401)

        _, team, _ = call(self.base, "POST", "/teams", ali, {"name": "Ekip"})
        tid = team["id"]
        _, info, _ = call(self.base, "GET", f"/teams/{tid}", ali)
        # Kuranın kendi kanalı ekip kurulunca listeye kendiliğinden girer.
        self.assertEqual([(c["broadcaster_id"], c["slug"]) for c in info["channels"]], [(10, "mod-ali")])
        # Sahip istemezse kaldırabilir; akışın geri kalanı yalnızca elle eklenen kanallarla sürer.
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/channels/10", ali)[0], 200)

        # Üye olmayan ekibi göremez; davet koduyla katılır ama kanal ekleyemez.
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}", veli)[0], 404)
        self.assertEqual(call(self.base, "POST", "/teams/join", veli, {"invite_code": info["invite_code"]})[0], 200)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/channels", veli, {"slug": "yayinci-a"})[0], 403)

        for slug in ("yayinci-a", "Yayinci_B"):
            with as_channel_mod():
                self.assertEqual(call(self.base, "POST", f"/teams/{tid}/channels", ali, {"slug": slug})[0], 200)

        # Ekip üyesi ve ekipteki yayıncı banlanamaz.
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/bans", ali, {"username": "mod-veli"})[0], 400)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/bans", ali, {"username": "yayinci-b"})[0], 400)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/bans", ali, {"username": "yok-boyle-biri"})[0], 404)

        # mod-ali yalnızca yayinci-a'da moderatör: orada tutar, yayinci-b'de reddedilir.
        status, ban, _ = call(self.base, "POST", f"/teams/{tid}/bans", ali,
                              {"username": "@trol", "reason": "spam"})
        self.assertEqual(status, 200)
        by_slug = {r["slug"]: r for r in ban["results"]}
        self.assertEqual(by_slug["yayinci-a"]["status"], "ok")
        self.assertEqual(by_slug["yayinci-a"]["via"], "mod")
        self.assertEqual(by_slug["yayinci-b"]["status"], "failed")
        self.assertEqual(BANNED, {(1, 99)})

        # yayinci-b ekibe katılır; yetkisini paylaşmayı kendisi açmadıkça token'ı kullanılmaz.
        yayinci_b = self.login(2)
        call(self.base, "POST", "/teams/join", yayinci_b, {"invite_code": info["invite_code"]})
        _, ban, _ = call(self.base, "POST", f"/teams/{tid}/bans/{ban['id']}/retry", ali)
        self.assertEqual({r["slug"]: r["status"] for r in ban["results"]}["yayinci-b"], "failed")
        self.assertIn("moderatör değilsin", {r["slug"]: r["detail"] for r in ban["results"]}["yayinci-b"])
        channels = {c["slug"]: c for c in call(self.base, "GET", f"/teams/{tid}", ali)[1]["channels"]}
        self.assertEqual((channels["yayinci-b"]["broadcaster_member"], channels["yayinci-b"]["broadcaster_joined"]),
                         (True, False))
        # Yetkiyi başkası adına açmak mümkün değildir: uç yalnızca çağıranın kendi üyeliğini değiştirir.
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/lend", yayinci_b, {"lend": True})[0], 200)
        # Paylaşım açılınca tekrar deneme onun token'ına düşer.
        _, ban, _ = call(self.base, "POST", f"/teams/{tid}/bans/{ban['id']}/retry", ali)
        by_slug = {r["slug"]: r for r in ban["results"]}
        self.assertEqual(by_slug["yayinci-b"]["status"], "ok")
        self.assertEqual(by_slug["yayinci-b"]["via"], "broadcaster")
        self.assertEqual(BANNED, {(1, 99), (2, 99)})

        # Aynı kişiyi yeniden banlamak ikinci bir kayıt açmaz.
        call(self.base, "POST", f"/teams/{tid}/bans", veli, {"username": "trol"})
        _, listing, _ = call(self.base, "GET", f"/teams/{tid}/bans", veli)
        self.assertEqual(len(listing["bans"]), 1)
        self.assertEqual((listing["matched"], listing["active_total"]), (1, 1))
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}/bans?q=SPA", veli)[1]["matched"], 1)
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}/bans?q=yok", veli)[1]["matched"], 0)

        # Moderatör başkasının attığı banı kaldıramaz; sahip ve yöneticiler kaldırır.
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/bans/{ban['id']}", veli)[0], 403)
        # Ban kaldırma her kanalda geri alır.
        _, ban, _ = call(self.base, "DELETE", f"/teams/{tid}/bans/{ban['id']}", ali)
        self.assertIsNotNone(ban["revoked_at"])
        self.assertEqual({r["status"] for r in ban["results"]}, {"unbanned"})
        self.assertEqual(BANNED, set())
        # Kaldırılan kayıt varsayılan listede görünmez.
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}/bans", ali)[1]["bans"], [])
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}/bans?revoked=1", ali)[1]["matched"], 1)

        # Sıra: uzun listeler arka planda işlenir; bulunamayan ad diğerlerini durdurmaz.
        status, res, _ = call(self.base, "POST", f"/teams/{tid}/imports", ali,
                              {"usernames": ["trol", "@Trol", "yok-boyle-biri", "mod-veli", "x" * 32],
                               "reason": "liste"})
        self.assertEqual((status, res["added"], res["skipped"]), (200, 4, 1))
        _, st, _ = call(self.base, "GET", f"/teams/{tid}/imports", ali)
        self.assertEqual(st["counts"], {"pending": 4})
        LOOKUPS.clear()
        # Üç işçi aynı anda çalışır; hiçbir kayıt iki kez işlenmez ya da atlanmaz.
        workers = [threading.Thread(target=lambda: [None for _ in iter(app.process_next, False)])
                   for _ in range(3)]
        for w in workers:
            w.start()
        for w in workers:
            w.join()
        # Sıradaki adlar Kick'e tek tek değil, tek istekte sorulur.
        self.assertEqual(len(LOOKUPS), 1)
        self.assertEqual(sorted(LOOKUPS[0]), ["mod-veli", "trol", "yok-boyle-biri"])
        _, st, _ = call(self.base, "GET", f"/teams/{tid}/imports", ali)
        # Fazla uzun ad yalnızca kendisi reddedilir; aynı gruptaki diğerlerini düşürmez.
        self.assertEqual(st["counts"], {"done": 1, "notfound": 1, "rejected": 2})
        self.assertEqual({p["name"]: p["status"] for p in st["problems"]},
                         {"yok-boyle-biri": "notfound", "mod-veli": "rejected", "x" * 32: "rejected"})
        self.assertEqual(BANNED, {(1, 99), (2, 99)})
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/imports/finished", ali)[1]["removed"], 4)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/imports", ali, {"usernames": []})[0], 400)

        # Sıraya alan kişinin ban yetkisi sonradan alınırsa bekleyen kayıtları işlenmez.
        call(self.base, "POST", f"/teams/{tid}/imports", veli, {"usernames": ["trol"]})
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/members/11/role", ali, {"role": "viewer"})[0], 200)
        banned_now = set(BANNED)
        while app.process_next():
            pass
        self.assertEqual(BANNED, banned_now)
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}/imports", ali)[1]["counts"], {"error": 1})
        call(self.base, "DELETE", f"/teams/{tid}/imports/finished", ali)
        call(self.base, "POST", f"/teams/{tid}/members/11/role", ali, {"role": "mod"})
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}/imports", "yanlis")[0], 401)

        # Güvenlik: tokenlar veritabanında şifreli durur.
        db = sqlite3.connect(app.CFG["db"])
        for access, refresh in db.execute("SELECT access_token, refresh_token FROM users WHERE id != 0"):
            self.assertTrue(access.startswith("enc:") and refresh.startswith("enc:"))
            self.assertNotIn("tok-", access)

        # Davet kodu yenilenince eskisi geçersiz olur; bunu yalnızca sahip yapabilir.
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/invite", veli)[0], 403)
        _, fresh, _ = call(self.base, "POST", f"/teams/{tid}/invite", ali)
        self.assertNotEqual(fresh["invite_code"], info["invite_code"])
        stranger = self.login(99)
        self.assertEqual(call(self.base, "POST", "/teams/join", stranger, {"invite_code": info["invite_code"]})[0], 404)

        # Çok büyük istek gövdesi okunmadan reddedilir.
        # Sunucu gövdeyi okumadan yanıtlayıp bağlantıyı kapattığı için istemci 413'ü göremeden gönderim
        # sırasında kopabilir (BrokenPipe/ConnectionReset); bu da geçerli bir rettir.
        teams_before = len(call(self.base, "GET", "/me", ali)[1]["teams"])
        try:
            status = call(self.base, "POST", "/teams", ali, {"name": "x" * 1_100_000})[0]
        except (ConnectionError, urllib.error.URLError) as e:
            self.assertIsInstance(getattr(e, "reason", e), ConnectionError)
            status = 413
        self.assertEqual(status, 413)
        self.assertEqual(len(call(self.base, "GET", "/me", ali)[1]["teams"]), teams_before)

        # Extension kimliği sabitlenince yalnızca o extension'a CORS izni verilir ve yalnızca o giriş yapabilir.
        ours, other = "chrome-extension://" + "a" * 32, "chrome-extension://" + "b" * 32
        self.assertEqual(call(self.base, "GET", "/me", ali, origin=other)[2]["Access-Control-Allow-Origin"], "*")
        app.CFG["extension_ids"] = ["a" * 32]
        self.assertEqual(call(self.base, "GET", "/me", ali, origin=ours)[2]["Access-Control-Allow-Origin"], ours)
        self.assertIsNone(call(self.base, "GET", "/me", ali, origin=other)[2]["Access-Control-Allow-Origin"])
        bad = "https://" + "b" * 32 + ".chromiumapp.org/"
        self.assertEqual(call(self.base, "GET", "/auth/login?redirect=" + urllib.parse.quote(bad))[0], 400)
        # Firefox'ta dönüş adresinin alt alanı eklenti kimliğinin SHA-1 özetidir; izin listesine o yazılır.
        firefox = "https://" + "c" * 40 + ".extensions.allizom.org/"
        self.assertEqual(call(self.base, "GET", "/auth/login?redirect=" + urllib.parse.quote(firefox))[0], 400)
        app.CFG["extension_ids"] = ["a" * 32, "c" * 40]
        self.assertEqual(call(self.base, "GET", "/auth/login?redirect=" + urllib.parse.quote(firefox))[0], 302)
        for bad in ("https://" + "c" * 40 + ".extensions.allizom.org.evil.example/", "https://" + "C" * 40 + ".extensions.allizom.org/",
                    "https://" + "c" * 39 + ".extensions.allizom.org/"):
            self.assertEqual(call(self.base, "GET", "/auth/login?redirect=" + urllib.parse.quote(bad))[0], 400, bad)
        app.CFG["extension_ids"] = []

        # Uzun süre kullanılmayan oturum geçersiz olur.
        db.execute("UPDATE sessions SET last_used = last_used - ?", (app.SESSION_TTL + 60,))
        db.commit()
        db.close()
        status, res, _ = call(self.base, "GET", "/me", stranger)
        self.assertEqual((status, "süresi doldu" in res["error"]), (401, True))
        ali, veli = self.login(10), self.login(11)

        # Çıkarılan üye ekibe erişemez.
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/members/11", ali)[0], 200)
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}/bans", veli)[0], 404)

        # Ekibi yalnızca sahibi siler; liste, sıra ve üyelikler de gider, Kick'teki banlar kalır.
        banned_before = set(BANNED)
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}", self.login(2))[0], 403)
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}", veli)[0], 404)
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}", ali)[0], 200)
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}", ali)[0], 404)
        self.assertEqual(call(self.base, "GET", "/me", ali)[1]["teams"], [])
        db = sqlite3.connect(app.CFG["db"])
        for table in ("teams", "members", "channels", "bans", "ban_results", "queue", "former_members"):
            self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0, table)
        db.close()
        self.assertEqual(BANNED, banned_before)

        # Ekip oluşturma belirli hesaplarla sınırlanabilir; davetle katılmak açık kalır.
        app.CFG["team_creators"] = {10}
        self.assertTrue(call(self.base, "GET", "/me", ali)[1]["can_create_team"])
        self.assertFalse(call(self.base, "GET", "/me", veli)[1]["can_create_team"])
        self.assertEqual(call(self.base, "POST", "/teams", veli, {"name": "Yasak"})[0], 403)
        _, team_a, _ = call(self.base, "POST", "/teams", ali, {"name": "A"})
        app.CFG["team_creators"] = set()
        _, team_b, _ = call(self.base, "POST", "/teams", veli, {"name": "B"})
        a, b = team_a["id"], team_b["id"]
        _, info_a, _ = call(self.base, "GET", f"/teams/{a}", ali)
        self.assertEqual(call(self.base, "POST", "/teams/join", veli, {"invite_code": info_a["invite_code"]})[0], 200)

        # Sıra ekipler arasında dönüşümlüdür: A'nın uzun listesi B'nin tek kaydını bekletmez.
        call(self.base, "POST", f"/teams/{a}/channels", ali, {"slug": "yayinci-a"})
        with as_channel_mod():
            call(self.base, "POST", f"/teams/{b}/channels", veli, {"slug": "yayinci-a"})
        call(self.base, "POST", f"/teams/{a}/imports", ali, {"usernames": ["yok-1", "yok-2", "yok-3"]})
        call(self.base, "POST", f"/teams/{b}/imports", veli, {"usernames": ["yok-4"]})
        app.process_next()
        app.process_next()
        self.assertEqual(call(self.base, "GET", f"/teams/{b}/imports", veli)[1]["counts"], {"notfound": 1})
        self.assertEqual(call(self.base, "GET", f"/teams/{a}/imports", ali)[1]["counts"],
                         {"notfound": 1, "pending": 2})
        while app.process_next():
            pass

        # Bir ekibin sırada bekleyen kayıt sayısı sınırlıdır.
        app.MAX_QUEUE_PER_TEAM = 2
        _, res, _ = call(self.base, "POST", f"/teams/{a}/imports", ali, {"usernames": ["yok-5", "yok-6", "yok-7"]})
        self.assertEqual((res["added"], res["skipped"]), (2, 1))
        self.assertEqual(call(self.base, "POST", f"/teams/{a}/imports", ali, {"usernames": ["yok-8"]})[0], 400)
        app.MAX_QUEUE_PER_TEAM = 20_000
        call(self.base, "DELETE", f"/teams/{a}/imports/pending", ali)

        # Aynı adresten art arda çok fazla giriş başlatılamaz.
        app.LOGIN_HITS.clear()
        app.LOGIN_LIMIT = 2
        login = "/auth/login?redirect=" + urllib.parse.quote(REDIRECT)
        self.assertEqual([call(self.base, "GET", login)[0] for _ in range(3)], [302, 302, 429])
        app.LOGIN_LIMIT = 30
        app.LOGIN_HITS.clear()

    def test_migration(self):
        # Roller ve yetki paylaşımı öncesi veritabanı: sütunlar eklenir, üyeler moderatör olur ve
        # o sürümde örtük olan yayıncı yetkisi paylaşımı mevcut üyelikler için açık kalır.
        path, current = os.path.join(self.tmp.name, "eski.db"), app.CFG["db"]
        db = sqlite3.connect(path)
        db.executescript(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, access_token TEXT NOT NULL, "
            "refresh_token TEXT NOT NULL, expires_at INTEGER NOT NULL);"
            "CREATE TABLE teams (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
            "invite_code TEXT NOT NULL UNIQUE, owner_id INTEGER NOT NULL REFERENCES users(id));"
            "CREATE TABLE members (team_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY (team_id, user_id));"
            "CREATE TABLE bans (id INTEGER PRIMARY KEY AUTOINCREMENT, team_id INTEGER NOT NULL, "
            "target_id INTEGER NOT NULL, target_name TEXT NOT NULL, reason TEXT NOT NULL, duration INTEGER, "
            "created_by INTEGER NOT NULL, created_at INTEGER NOT NULL, revoked_by INTEGER, revoked_at INTEGER);"
            "INSERT INTO bans (team_id, target_id, target_name, reason, created_by, created_at) "
            "VALUES (1, 9, 'trol', '', 1, 0);"
            "INSERT INTO users VALUES (1, 'a', 'x', 'y', 0), (2, 'b', 'x', 'y', 0);"
            "INSERT INTO teams VALUES (1, 'Eski', 'kod', 1);"
            "INSERT INTO members VALUES (1, 1), (1, 2);")
        db.commit()
        db.close()
        app.CFG["db"] = path
        try:
            app.init_db()
            app.init_db()   # ikinci açılış hiçbir şeyi değiştirmez
        finally:
            app.CFG["db"] = current
        db = sqlite3.connect(path)
        self.assertEqual(db.execute("SELECT user_id, role, lend FROM members ORDER BY user_id").fetchall(),
                         [(1, "mod", 1), (2, "mod", 1)])
        self.assertEqual(db.execute("SELECT join_role FROM teams").fetchone(), ("mod",))
        self.assertEqual(db.execute("SELECT external FROM bans").fetchone(), (0,))
        db.close()

    def test_unban_by_name(self):
        sahip, mod, izleyici = (self.login(i) for i in (30, 31, 32))
        _, team, _ = call(self.base, "POST", "/teams", sahip, {"name": "Kaldırma"})
        tid = team["id"]
        code = call(self.base, "GET", f"/teams/{tid}", sahip)[1]["invite_code"]
        for token in (mod, izleyici):
            call(self.base, "POST", "/teams/join", token, {"invite_code": code})
        call(self.base, "POST", f"/teams/{tid}/members/32/role", sahip, {"role": "viewer"})
        with as_channel_mod():
            call(self.base, "POST", f"/teams/{tid}/channels", sahip, {"slug": "yayinci-b"})
        unban = lambda token, name: call(self.base, "POST", f"/teams/{tid}/unbans", token, {"username": name})

        # Magnetosphere'den önce Kick'te elle atılmış ban: listede yok ama adıyla kaldırılır.
        BANNED.add((30, 98))
        self.assertEqual(unban(izleyici, "eski-trol")[0], 403)
        self.assertEqual(unban(mod, "yok-boyle-biri")[0], 404)
        self.assertEqual(unban(mod, "geçersiz ad!")[0], 400)
        status, ban, _ = unban(mod, "eski-trol")
        self.assertEqual(status, 200)
        self.assertNotIn((30, 98), BANNED)
        self.assertEqual((ban["external"], ban["created_by_id"], bool(ban["revoked_at"])), (True, 31, True))
        # Moderatörün yetkisi olmayan kanal kayıtta "kaldırılamadı" olarak görünür.
        self.assertEqual({r["slug"]: r["status"] for r in ban["results"]},
                         {"sahip-u": "unbanned", "yayinci-b": "unban_failed"})
        # Kaldırma, aktif ban sayılmaz; kaldırılanlar arasında görünür.
        _, listing, _ = call(self.base, "GET", f"/teams/{tid}/bans", mod)
        self.assertEqual((listing["bans"], listing["active_total"]), ([], 0))
        _, listing, _ = call(self.base, "GET", f"/teams/{tid}/bans?revoked=1", mod)
        self.assertEqual([b["id"] for b in listing["bans"]], [ban["id"]])

        # Listede başkasının attığı ban varsa onun kuralı geçerli: moderatör kaldıramaz, sahip kaldırır.
        _, listed, _ = call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": "trol-iki"})
        self.assertIn((30, 97), BANNED)
        status, res, _ = unban(mod, "trol-iki")
        self.assertEqual((status, "sahip-u" in res["error"]), (403, True))
        status, ban, _ = unban(sahip, "trol-iki")
        self.assertEqual((status, ban["id"], ban["external"], bool(ban["revoked_at"])), (200, listed["id"], False, True))
        self.assertNotIn((30, 97), BANNED)

        # Moderatör kendi attığı banı adıyla kaldırabilir; yeniden ban yeni bir kayıt açar.
        _, again, _ = call(self.base, "POST", f"/teams/{tid}/bans", mod, {"username": "trol-iki"})
        self.assertNotEqual(again["id"], listed["id"])
        self.assertEqual(unban(mod, "trol-iki")[1]["id"], again["id"])
        self.assertNotIn((30, 97), BANNED)

    def test_unban_queue(self):
        """Uzun ban kaldırma listesi sıraya girer; tek tek kaldırmayla aynı yetki kuralları geçerlidir."""
        app.LOGIN_HITS.clear()
        sahip, mod = self.login(65), self.login(66)
        tid = call(self.base, "POST", "/teams", sahip, {"name": "Toplu kaldırma"})[1]["id"]
        code = call(self.base, "GET", f"/teams/{tid}", sahip)[1]["invite_code"]
        call(self.base, "POST", "/teams/join", mod, {"invite_code": code})
        queue = lambda token, names, **extra: call(self.base, "POST", f"/teams/{tid}/imports", token,
                                                   {"usernames": names, **extra})
        drain = lambda: [None for _ in iter(app.process_next, False)]
        status = lambda: call(self.base, "GET", f"/teams/{tid}/imports", sahip)[1]

        for name in ("trol", "eski-trol"):
            call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": name})
        # Kick'te elle atılmış, listede olmayan ban da kaldırılır.
        BANNED.add((65, 97))
        self.assertEqual(queue(sahip, ["x"], action="sil")[0], 400)
        res = queue(sahip, ["trol", "eski-trol", "trol-iki", "yok-boyle-biri"], action="unban", reason="yok sayılır")[1]
        self.assertEqual(res, {"added": 4, "skipped": 0})
        drain()
        self.assertEqual(status()["counts"], {"unbanned": 3, "notfound": 1})
        self.assertEqual([p["name"] for p in status()["problems"]], ["yok-boyle-biri"])
        self.assertEqual({b for b in BANNED if b[0] == 65}, set())
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}/bans", sahip)[1]["active_total"], 0)
        call(self.base, "DELETE", f"/teams/{tid}/imports/finished", sahip)

        # Moderatör sahibin attığı banı sırayla da kaldıramaz; kayıt reddedilir, ban yerinde kalır.
        call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": "trol"})
        queue(mod, ["trol"], action="unban")
        drain()
        self.assertEqual(status()["counts"], {"rejected": 1})
        self.assertIn("sahip-q", status()["problems"][0]["detail"])
        self.assertIn((65, 99), BANNED)
        call(self.base, "DELETE", f"/teams/{tid}/imports/finished", sahip)

        # Tek seferde en fazla 6000 ad; fazlası hiç sıraya alınmaz.
        names = [f"ad-{i}" for i in range(app.MAX_IMPORT + 1)]
        self.assertEqual(app.MAX_IMPORT, 6000)
        self.assertEqual(queue(sahip, names, action="unban")[0], 400)
        self.assertEqual(queue(sahip, names[:-1], action="unban")[1], {"added": 6000, "skipped": 0})
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/imports/pending", sahip)[1]["removed"], 6000)
        BANNED.difference_update({b for b in BANNED if b[0] == 65})
        app.LOGIN_HITS.clear()

    def test_unban_queue_rate_limited(self):
        """Kick istek sınırına takılan kaldırma, sıra yeniden denediğinde aynı kayıtta tamamlanır."""
        app.LOGIN_HITS.clear()
        sahip = self.login(74)
        tid = call(self.base, "POST", "/teams", sahip, {"name": "Sınırlı kaldırma"})[1]["id"]
        status = lambda: call(self.base, "GET", f"/teams/{tid}/imports", sahip)[1]
        history = lambda: call(self.base, "GET", f"/teams/{tid}/bans?view=history", sahip)[1]["bans"]

        def retry_now():
            # Sıranın bekleme süresini atla: kayıt hemen yeniden alınabilsin.
            app.PAUSE_UNTIL = 0
            db = sqlite3.connect(app.CFG["db"])
            db.execute("UPDATE queue SET retry_at = 0 WHERE team_id = ?", (tid,))
            db.commit()
            db.close()

        call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": "trol-iki"})
        BANNED.add((74, 98))   # Kick'te elle atılmış, listede olmayan ban
        self.assertIn((74, 97), BANNED)
        call(self.base, "POST", f"/teams/{tid}/imports", sahip,
             {"usernames": ["trol-iki", "eski-trol"], "action": "unban"})
        try:
            # Her ad için iki istek (ilk deneme ve kısa bekleyişten sonraki ikinci) 429 alır.
            THROTTLE["unban"] = 4
            self.assertTrue(app.process_next())
            app.PAUSE_UNTIL = 0   # 429 sonrası sıranın genel beklemesi; ikinci ad da hemen denensin
            self.assertTrue(app.process_next())
            self.assertEqual(status()["counts"], {"pending": 2})
            self.assertEqual({(74, 97), (74, 98)} & BANNED, {(74, 97), (74, 98)})
            retry_now()
            while app.process_next():
                pass
        finally:
            THROTTLE["unban"] = 0
            app.PAUSE_UNTIL = 0
        self.assertEqual(status()["counts"], {"unbanned": 2})
        self.assertEqual({(74, 97), (74, 98)} & BANNED, set())
        # Her ad için tek kayıt kalır; ikinci deneme yeni bir "dışarıda atılmış" kayıt açmaz.
        records = history()
        self.assertEqual(sorted(b["target_name"] for b in records), ["eski-trol", "trol-iki"])
        self.assertEqual({b["target_name"]: b["external"] for b in records}, {"trol-iki": False, "eski-trol": True})
        for b in records:
            self.assertEqual([r["status"] for r in b["results"]], ["unbanned"])
        app.LOGIN_HITS.clear()

    def test_hardening(self):
        """Güvenlik QA'sında bulunan sorunların regresyon testleri."""
        user = self.login(1)
        host, port = urllib.parse.urlsplit(self.base).netloc.split(":")

        def raw(method, path, headers, body=b""):
            conn = http.client.HTTPConnection(host, int(port), timeout=10)
            conn.putrequest(method, path)
            for key, value in headers.items():
                conn.putheader(key, value)
            conn.endheaders(body)
            res = conn.getresponse()
            res.read()
            conn.close()
            return res.status

        # Yönlendirme adresinde satır sonu ya da boşluk olamaz (yanıt başlığına sızmasın).
        for bad in (REDIRECT + "%0D%0AX-Test:%201", REDIRECT + "a%0Db", REDIRECT + "a%20b"):
            self.assertEqual(call(self.base, "GET", "/auth/login?redirect=" + bad)[0], 400, bad)
        self.assertEqual(call(self.base, "GET", "/auth/login?redirect=" + urllib.parse.quote(REDIRECT + "cb"))[0], 302)

        # Bozuk Content-Length beklemeye yol açmaz, hemen reddedilir.
        auth = {"Authorization": f"Bearer {user}"}
        self.assertEqual(raw("POST", "/teams", {**auth, "Content-Length": "-1"}), 400)
        self.assertEqual(raw("POST", "/teams", {**auth, "Content-Length": "abc"}), 400)

        # Çok derin iç içe JSON ve yanlış türler bağlantıyı koparmaz, 400 döner.
        deep = b"[" * 50_000 + b"]" * 50_000
        self.assertEqual(raw("POST", "/teams", {**auth, "Content-Length": str(len(deep))}, deep), 400)
        _, team, _ = call(self.base, "POST", "/teams", user, {"name": "Sertleştirme"})
        tid = team["id"]
        for slug in ({"a": 1}, ["yayinci-b"], 5, None):
            self.assertEqual(call(self.base, "POST", f"/teams/{tid}/channels", user, {"slug": slug})[0], 400, slug)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/bans", user,
                              {"username": "trol", "duration": True})[0], 400)
        # SQLite'a sığmayan kimlik 404 olur, sunucu hatası değil.
        self.assertEqual(call(self.base, "GET", "/teams/" + "9" * 30, user)[0], 404)

        # Beklenmeyen hata istemciye ayrıntı sızdırmadan 500 olarak döner.
        app.ROUTES.insert(0, ("GET", r"/patla", lambda req: 1 / 0, False))
        try:
            status, res, _ = call(self.base, "GET", "/patla")
            self.assertEqual((status, "ZeroDivision" in json.dumps(res)), (500, False))
        finally:
            app.ROUTES.pop(0)

        # İzleyici olarak katılan biri ekip üyeliğiyle bandan korunmaz; moderatör korunur.
        code = call(self.base, "GET", f"/teams/{tid}", user)[1]["invite_code"]
        call(self.base, "POST", f"/teams/{tid}/settings", user, {"join_role": "viewer"})
        call(self.base, "POST", "/teams/join", self.login(99), {"invite_code": code})
        MODS[1].add(1)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/bans", user, {"username": "trol"})[0], 200)
        call(self.base, "POST", f"/teams/{tid}/members/99/role", user, {"role": "mod"})
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/bans", user, {"username": "trol"})[0], 400)

        # Bir kullanıcının aynı anda Kick'e giden işlemleri sınırlıdır.
        app.MAX_KICK_CALLS_PER_USER = 0
        try:
            self.assertEqual(call(self.base, "POST", f"/teams/{tid}/bans", user, {"username": "mod-ali"})[0], 429)
        finally:
            app.MAX_KICK_CALLS_PER_USER = 2
        self.assertEqual(app.KICK_CALLS, {})
        call(self.base, "DELETE", f"/teams/{tid}", user)

    def test_limits(self):
        user = self.login(3)
        self.assertEqual(call(self.base, "GET", "/health")[1], {"ok": True, "version": app.VERSION})

        # Kick tarafında giriş onaylanmazsa ham hata yerine extension'a mesajla dönülür.
        _, _, headers = call(self.base, "GET", "/auth/login?redirect=" + urllib.parse.quote(REDIRECT))
        state = urllib.parse.parse_qs(urllib.parse.urlsplit(headers["Location"]).query)["state"][0]
        status, _, headers = call(self.base, "GET", f"/auth/callback?error=access_denied&state={state}")
        self.assertEqual((status, headers["Location"].startswith(REDIRECT + "#error=")), (302, True))

        # Bir hesabın kurabileceği ekip ve bir ekibe eklenebilecek kanal sayısı sınırlıdır.
        app.MAX_TEAMS_OWNED = 1
        _, team, _ = call(self.base, "POST", "/teams", user, {"name": "Tek"})
        self.assertEqual(call(self.base, "POST", "/teams", user, {"name": "İkinci"})[0], 400)
        app.MAX_TEAMS_OWNED = 10
        tid = team["id"]
        app.MAX_CHANNELS_PER_TEAM = 2   # kuranın kendi kanalı zaten listede
        # Kanal, adıyla da kick.com bağlantısıyla da eklenir.
        self.assertEqual([app.to_slug(v) for v in ("Yayinci_A", "@yayinci-a", "kick.com/yayinci-a",
                                                   "https://www.kick.com/Yayinci_A/videos?x=1")], ["yayinci-a"] * 4)
        with as_channel_mod():
            self.assertEqual(call(self.base, "POST", f"/teams/{tid}/channels", user, {"slug": "kick.com/Yayinci_A"})[0], 200)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/channels", user, {"slug": "yayinci-b"})[0], 400)
        app.MAX_CHANNELS_PER_TEAM = 50

        # Tek kişilik kullanım: ekip kuran kişi kimseyi davet etmeden kendi yetkisiyle banlar.
        MODS[1].add(3)
        _, ban, _ = call(self.base, "POST", f"/teams/{tid}/bans", user, {"username": "mod-veli"})
        self.assertEqual({r["slug"]: (r["status"], r["via"]) for r in ban["results"]},
                         {"yayinci-a": ("ok", "mod"), "yayinci-c": ("ok", "broadcaster")})
        call(self.base, "DELETE", f"/teams/{tid}/bans/{ban['id']}", user)
        MODS[1].discard(3)

        # Bir üyelik dolu ekibe eklenmez.
        app.MAX_MEMBERS_PER_TEAM = 1
        code = call(self.base, "GET", f"/teams/{tid}", user)[1]["invite_code"]
        other = self.login(24)
        self.assertEqual(call(self.base, "POST", "/teams/join", other, {"invite_code": code})[0], 400)
        app.MAX_MEMBERS_PER_TEAM = 200

        # Tek bir hesap sunucuyu istek yağmuruna tutamaz.
        app.REQUEST_HITS.clear()
        app.REQUEST_LIMIT = 3
        self.assertEqual([call(self.base, "GET", "/me", user)[0] for _ in range(4)], [200, 200, 200, 429])
        app.REQUEST_LIMIT = 10 ** 6
        app.REQUEST_HITS.clear()

        # Kimsenin kaydında izi olmayan hesap silinince satırı da gider; tek kişilik ekibi de silinir.
        self.assertEqual(call(self.base, "DELETE", "/me", user)[0], 200)
        self.assertEqual(call(self.base, "GET", "/me", user)[0], 401)
        db = sqlite3.connect(app.CFG["db"])
        self.assertIsNone(db.execute("SELECT 1 FROM users WHERE id = 3").fetchone())
        self.assertIsNone(db.execute("SELECT 1 FROM teams WHERE id = ?", (tid,)).fetchone())
        db.close()
        self.assertIn("tok-3", REVOKED)

    def test_history(self):
        """Liste: kalıcı banlar ve süren uzaklaştırmalar. Geçmiş: kaldırılanlar ve süresi dolanlar."""
        sahip = self.login(40)
        _, team, _ = call(self.base, "POST", "/teams", sahip, {"name": "Geçmiş"})
        tid = team["id"]
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/channels", sahip, {"slug": "yayinci-k"})[0], 200)

        def view(name=None, **params):
            query = urllib.parse.urlencode({**({"view": name} if name else {}), **params})
            status, data, _ = call(self.base, "GET", f"/teams/{tid}/bans?{query}", sahip)
            self.assertEqual(status, 200)
            return data

        def names(data):
            return sorted(b["target_name"] for b in data["bans"])

        _, perm, _ = call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": "trol-iki"})
        _, timed, _ = call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": "eski-trol", "duration": 10})
        self.assertIsNone(perm["expires_at"])
        self.assertAlmostEqual(timed["expires_at"], time.time() + 600, delta=5)
        self.assertEqual((names(view()), view()["active_total"]), (["eski-trol", "trol-iki"], 2))
        self.assertEqual(names(view("history")), [])

        # Süresi dolan uzaklaştırma geçmişe düşer.
        db = sqlite3.connect(app.CFG["db"])
        db.execute("UPDATE ban_results SET updated_at = updated_at - 601 WHERE ban_id = ?", (timed["id"],))
        db.commit()
        db.close()
        self.assertEqual((names(view()), view()["active_total"]), (["trol-iki"], 1))
        self.assertEqual(names(view("history")), ["eski-trol"])
        self.assertLess(view("history")["bans"][0]["expires_at"], time.time())
        # 0.7.1 ve öncesindeki panelin "Kaldırılanlar" isteği hepsini görür.
        self.assertEqual(names(view(revoked="1")), ["eski-trol", "trol-iki"])

        # Süre dolduktan sonra yeniden banlamak yeni kayıt açar ve Kick'e gerçekten gider.
        BANNED.discard((40, 98))
        BANNED.discard((41, 98))
        _, again, _ = call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": "eski-trol", "duration": 10})
        self.assertNotEqual(again["id"], timed["id"])
        self.assertTrue({(40, 98), (41, 98)} <= BANNED)
        self.assertEqual(names(view()), ["eski-trol", "trol-iki"])
        self.assertEqual([b["id"] for b in view("history")["bans"]], [timed["id"]])

        # Kaldırılan ban geçmişe geçer; adıyla kaldırma süresi dolmuş eski kaydı değil en yenisini kapatır.
        call(self.base, "DELETE", f"/teams/{tid}/bans/{perm['id']}", sahip)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/unbans", sahip, {"username": "eski-trol"})[0], 200)
        self.assertEqual((view()["bans"], view()["active_total"]), ([], 0))
        history = view("history")
        self.assertEqual([b["id"] for b in history["bans"]], [again["id"], timed["id"], perm["id"]])
        self.assertIsNotNone(history["bans"][0]["revoked_at"])
        self.assertIsNone(history["bans"][1]["revoked_at"])
        self.assertEqual(names(view("history", q="trol-iki")), ["trol-iki"])

        # Kullanıcı kartı sayacı kaldırıldı; eski uzantının isteği 404 alır ve kartta satır görünmez.
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}/users/trol-iki/bans", sahip)[0], 404)

    def test_history_clear(self):
        """Geçmişi yalnızca ekip sahibi siler; aktif banlar ve kaldırılması yarım kalmış kayıtlar kalır."""
        sahip, yonetici, mod = (self.login(i) for i in (20, 21, 22))
        _, team, _ = call(self.base, "POST", "/teams", sahip, {"name": "Geçmişi sil"})
        tid = team["id"]
        code = call(self.base, "GET", f"/teams/{tid}", sahip)[1]["invite_code"]
        for token in (yonetici, mod):
            call(self.base, "POST", "/teams/join", token, {"invite_code": code})
        call(self.base, "POST", f"/teams/{tid}/members/21/role", sahip, {"role": "admin"})
        ban = lambda name, **extra: call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": name, **extra})[1]
        history = lambda: sorted(b["target_name"] for b in
                                 call(self.base, "GET", f"/teams/{tid}/bans?view=history", sahip)[1]["bans"])

        active = ban("trol")
        revoked = ban("trol-iki")
        call(self.base, "DELETE", f"/teams/{tid}/bans/{revoked['id']}", sahip)
        expired = ban("eski-trol", duration=10)
        denied = ban("yeni-n")
        call(self.base, "DELETE", f"/teams/{tid}/bans/{denied['id']}", sahip)
        db = sqlite3.connect(app.CFG["db"])
        db.execute("UPDATE ban_results SET updated_at = updated_at - 601 WHERE ban_id = ?", (expired["id"],))
        # Yetki yüzünden kaldırılamamış kanal: yeniden denemek düzeltmez, kayıt Geçmiş'te kalır ve silinebilir.
        db.execute("UPDATE ban_results SET status = 'unban_failed', detail = '403: yetki yok' WHERE ban_id = ?",
                   (denied["id"],))
        db.commit()
        self.assertEqual(history(), ["eski-trol", "trol-iki", "yeni-n"])

        # Silmeyi moderatör de yönetici de yapamaz; yalnızca sahip.
        for token in (mod, yonetici):
            status, res, _ = call(self.base, "DELETE", f"/teams/{tid}/bans/history", token)
            self.assertEqual(status, 403)
        self.assertEqual(history(), ["eski-trol", "trol-iki", "yeni-n"])

        status, res, _ = call(self.base, "DELETE", f"/teams/{tid}/bans/history", sahip)
        self.assertEqual((status, res), (200, {"deleted": 3, "kept": 0}))
        self.assertEqual(history(), [])
        listing = call(self.base, "GET", f"/teams/{tid}/bans", sahip)[1]
        self.assertAlmostEqual(listing["now"], time.time(), delta=5)
        self.assertEqual([b["id"] for b in listing["bans"]], [active["id"]])
        # Kick'teki banlara dokunulmaz; silinen kayıtların kanal sonuçları da gider.
        self.assertIn((20, 99), BANNED)
        left = db.execute("SELECT COUNT(*) FROM ban_results WHERE ban_id IN (?, ?, ?)",
                          (revoked["id"], expired["id"], denied["id"])).fetchone()[0]
        db.close()
        self.assertEqual(left, 0)
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/bans/history", sahip)[1],
                         {"deleted": 0, "kept": 0})
        # Başka ekibin üyesi olmayan biri silemez.
        outsider = self.login(42)
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/bans/history", outsider)[0], 404)

    def test_stalled_unban(self):
        """Kick istek sınırına takılan kaldırma Liste'de kalır, yeniden denenir; tamamlanınca Geçmiş'e geçer."""
        sahip, yonetici, mod = (self.login(i) for i in (103, 104, 105))
        tid = call(self.base, "POST", "/teams", sahip, {"name": "Yarım kaldırma"})[1]["id"]
        code = call(self.base, "GET", f"/teams/{tid}", sahip)[1]["invite_code"]
        for token in (yonetici, mod):
            call(self.base, "POST", "/teams/join", token, {"invite_code": code})
        call(self.base, "POST", f"/teams/{tid}/members/104/role", sahip, {"role": "admin"})
        view = lambda name="active": call(self.base, "GET", f"/teams/{tid}/bans?view={name}", sahip)[1]

        ban = call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": "trol"})[1]
        self.assertIn((103, 99), BANNED)
        try:
            THROTTLE["unban"] = 2   # ilk deneme ve kısa bekleyişten sonraki ikinci deneme 429 alır
            revoked = call(self.base, "DELETE", f"/teams/{tid}/bans/{ban['id']}", sahip)[1]
        finally:
            THROTTLE["unban"] = 0
        self.assertIn((103, 99), BANNED)
        self.assertTrue(revoked["revoked_at"] and revoked["stalled"])
        self.assertEqual([r["status"] for r in revoked["results"]], ["unban_failed"])
        # Kayıt Geçmiş'e düşmez, Liste'de görünür ve sayıya girer; Geçmiş'i silmek ona dokunmaz.
        listing = view()
        self.assertEqual(([b["id"] for b in listing["bans"]], listing["active_total"]), ([ban["id"]], 1))
        self.assertEqual(view("history")["bans"], [])
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/bans/history", sahip)[1], {"deleted": 0, "kept": 0})

        # Yeniden denemeyi banı kaldırabilen kişi yapar: moderatör başkasının banında yapamaz, yönetici yapar.
        retry = lambda token: call(self.base, "POST", f"/teams/{tid}/bans/{ban['id']}/retry", token)
        self.assertEqual(retry(mod)[0], 403)
        status, done, _ = retry(yonetici)
        self.assertEqual((status, done["stalled"], [r["status"] for r in done["results"]]), (200, False, ["unbanned"]))
        self.assertNotIn((103, 99), BANNED)
        self.assertEqual(view()["bans"], [])
        self.assertEqual([b["id"] for b in view("history")["bans"]], [ban["id"]])
        # Tamamlanmış kayıt yeniden "ban" olarak denenmez.
        self.assertEqual(retry(sahip)[0], 400)

        # Aynı kişiye sonradan yeni ban atılırsa yarım kalan eski kaldırma geçersizleşir ve Geçmiş'e düşer.
        old = call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": "trol-iki"})[1]
        try:
            THROTTLE["unban"] = 2
            call(self.base, "DELETE", f"/teams/{tid}/bans/{old['id']}", sahip)
        finally:
            THROTTLE["unban"] = 0
        self.assertEqual([b["id"] for b in view()["bans"]], [old["id"]])
        new = call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": "trol-iki"})[1]
        self.assertEqual([b["id"] for b in view()["bans"]], [new["id"]])
        self.assertIn(old["id"], [b["id"] for b in view("history")["bans"]])
        self.assertIn((103, 97), BANNED)
        BANNED.difference_update({b for b in BANNED if b[0] == 103})

    def test_guvenlik_denetim_0222(self):
        """0.22.2 denetiminin düzeltmeleri: yarım kaldırmada yetki, yeniden kaldırma, Content-Length, yarım işler,
        abonelik sınırı dışındaki kanalın verisi."""
        sahip, yonetici, mod = (self.login(i) for i in (103, 104, 105))
        tid = call(self.base, "POST", "/teams", sahip, {"name": "Denetim 0.22.2"})[1]["id"]
        code = call(self.base, "GET", f"/teams/{tid}", sahip)[1]["invite_code"]
        for token in (yonetici, mod):
            call(self.base, "POST", "/teams/join", token, {"invite_code": code})
        call(self.base, "POST", f"/teams/{tid}/members/104/role", sahip, {"role": "admin"})
        active = lambda: [b["id"] for b in call(self.base, "GET", f"/teams/{tid}/bans", sahip)[1]["bans"]]

        # Yarım kalan kaldırmayı moderatör adla (POST /unbans) da yeniden deneyemez: "Tekrar dene" ile aynı yetki.
        # Denemesi Kick'e gitmez; kayıt "yetkin yok" yanıtıyla Geçmiş'e düşmez, Liste'de kalır.
        ban = call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": "trol"})[1]
        try:
            THROTTLE["unban"] = 2
            call(self.base, "DELETE", f"/teams/{tid}/bans/{ban['id']}", sahip)
        finally:
            THROTTLE["unban"] = 0
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/unbans", mod, {"username": "trol"})[0], 403)
        self.assertEqual(active(), [ban["id"]])
        listed = call(self.base, "GET", f"/teams/{tid}/bans", sahip)[1]["bans"][0]
        self.assertTrue(listed["stalled"])
        self.assertTrue(listed["results"][0]["detail"].startswith("429:"))
        self.assertIn((103, 99), BANNED)
        # Kaldırılmış (yarım da olsa) kayıt DELETE ile yeniden kaldırılmaz; kaldıran ve zamanı değişmez.
        db = sqlite3.connect(app.CFG["db"])
        revoked = lambda: db.execute("SELECT revoked_by, revoked_at FROM bans WHERE id = ?", (ban["id"],)).fetchone()
        before = revoked()
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/bans/{ban['id']}", yonetici)[0], 400)
        self.assertEqual(revoked(), before)
        # Yönetici adla yeniden denediğinde eski kayıt tamamlanır, yeni kayıt açılmaz.
        status, done, _ = call(self.base, "POST", f"/teams/{tid}/unbans", yonetici, {"username": "trol"})
        self.assertEqual((status, done["id"], done["stalled"], [r["status"] for r in done["results"]]),
                         (200, ban["id"], False, ["unbanned"]))
        self.assertNotIn((103, 99), BANNED)
        self.assertEqual(active(), [])

        # Content-Length'te ASCII olmayan rakam ("²"): hata dökümü yerine 400.
        host, port = urllib.parse.urlsplit(self.base).netloc.split(":")
        for verb, path in (("GET", "/health"), ("POST", "/kick/webhook")):
            with socket.create_connection((host, int(port)), timeout=5) as s:
                s.sendall(f"{verb} {path} HTTP/1.1\r\nHost: x\r\nContent-Length: \xb2\r\n\r\n".encode("latin-1"))
                self.assertIn(b" 400 ", s.recv(4096).split(b"\r\n")[0])
        self.assertEqual(app.body_length("12"), 12)
        self.assertEqual(app.body_length("+1"), -1)

        # Sunucu kapanırken "working" kalan otomatik çapraz ban işi açılışta sıraya döner.
        db.execute("INSERT INTO autoban_jobs (team_id, event_id, broadcaster_id, target_id, target_name, reason, "
                   "created_at, status) VALUES (?, 'denetim-yarim', 103, 99, 'trol', '', ?, 'working')",
                   (tid, int(time.time())))
        db.commit()
        app.recover_interrupted()
        self.assertEqual(db.execute("SELECT status FROM autoban_jobs WHERE event_id = 'denetim-yarim'").fetchone()[0],
                         "pending")
        db.execute("DELETE FROM autoban_jobs WHERE event_id = 'denetim-yarim'")

        # Abonelik sınırına sığmayan kanal hâlâ bir ekiptedir: temizlik verisini silmez. Hiçbir ekipte olmayan
        # kanalın verisi silinir.
        for event_id, channel in (("denetim-ekipte", 103), ("denetim-disarida", 987654)):
            db.execute("INSERT INTO channel_bans (event_id, broadcaster_id, user_id, username, reason, created_at) "
                       "VALUES (?,?,99,'trol','',?)", (event_id, channel, int(time.time())))
        db.commit()
        limit = app.MAX_CHAT_SUBSCRIPTIONS
        try:
            app.MAX_CHAT_SUBSCRIPTIONS = 0
            pruner = app.connect()
            self.assertEqual(app.collect_channels(pruner), set())
            app.prune_events(pruner)
            pruner.close()
        finally:
            app.MAX_CHAT_SUBSCRIPTIONS = limit
        left = [r[0] for r in db.execute("SELECT event_id FROM channel_bans WHERE event_id LIKE 'denetim-%'")]
        self.assertEqual(left, ["denetim-ekipte"])
        db.execute("DELETE FROM channel_bans WHERE event_id LIKE 'denetim-%'")
        db.commit()
        db.close()

    def test_guvenlik_denetim_0222_sertlestirme(self):
        """0.22.2 denetiminin sertleştirmeleri: giriş tablosu, oturumsuz gövde, adres başına istek, yönlendirme,
        sıra tekilleştirme, abonelik payı, eklenti kimliği kısıtı, karma grubunun bölünmesi."""
        app.LOGIN_HITS.clear()
        db = sqlite3.connect(app.CFG["db"])
        login = lambda: call(self.base, "GET", "/auth/login?redirect=" + urllib.parse.quote(REDIRECT))[0]

        # Bekleyen giriş tablosu dolunca giriş reddedilmez; en eski istek atılır.
        limit, now = app.MAX_OAUTH_STATES, int(time.time())
        try:
            app.MAX_OAUTH_STATES = 3
            db.execute("DELETE FROM oauth_states")
            db.executemany("INSERT INTO oauth_states VALUES (?,?,?,?)",
                           [(f"dolu-{i}", "v", REDIRECT, now - 30 + i) for i in range(3)])
            db.commit()
            self.assertEqual(login(), 302)
            states = [r[0] for r in db.execute("SELECT state FROM oauth_states ORDER BY created_at")]
            self.assertEqual((len(states), states[:2]), (3, ["dolu-1", "dolu-2"]))
        finally:
            app.MAX_OAUTH_STATES = limit
            db.execute("DELETE FROM oauth_states")
            db.commit()

        # Oturumsuz uç gövde beklemez: gövdesini hiç yollamayan istek hemen 400 alır.
        host, port = urllib.parse.urlsplit(self.base).netloc.split(":")
        with socket.create_connection((host, int(port)), timeout=3) as s:
            s.sendall(b"GET /health HTTP/1.1\r\nHost: x\r\nContent-Length: 5\r\n\r\n")
            self.assertIn(b" 400 ", s.recv(4096).split(b"\r\n")[0])

        # Bir adresin aynı anda süren istekleri sınırlıdır.
        per_ip = app.MAX_CONNECTIONS_PER_IP
        try:
            app.MAX_CONNECTIONS_PER_IP = 0
            self.assertEqual(call(self.base, "GET", "/health")[0], 429)
        finally:
            app.MAX_CONNECTIONS_PER_IP = per_ip
        self.assertEqual(call(self.base, "GET", "/health")[0], 200)
        for _ in range(100):       # sayaç, yanıt yazıldıktan hemen sonra düşer
            if not app.ACTIVE:
                break
            time.sleep(0.01)
        self.assertEqual(app.ACTIVE, {})

        # Kick'e giden istek yönlendirmeyi izlemez; token başka adrese taşınmaz.
        seen = []

        class Yonlendiren(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.path, self.headers.get("Authorization")))
                self.send_response(302 if self.path == "/git" else 200)
                self.send_header("Location", "/hedef")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        server, url = serve(Yonlendiren)
        try:
            self.assertEqual(app.http("GET", url + "/git", token="gizli")[0], 302)
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(seen, [("/git", "Bearer gizli")])

        # Sırada aynı kişi, işçinin çözümleyeceği adla tanınır.
        sahip = self.login(103)
        tid = call(self.base, "POST", "/teams", sahip, {"name": "Sertleştirme"})[1]["id"]
        res = call(self.base, "POST", f"/teams/{tid}/imports", sahip,
                   {"usernames": ["foo_bar", "foo-bar", "@Foo-Bar", "https://kick.com/foo-bar"]})[1]
        self.assertEqual(res, {"added": 1, "skipped": 3})
        call(self.base, "DELETE", f"/teams/{tid}/imports/pending", sahip)

        # Abonelik sınırı dolunca yerler ekip sahipleri arasında paylaşılır: çok kanallı tek sahip hepsini alamaz.
        mem = sqlite3.connect(":memory:")
        mem.executescript("CREATE TABLE teams (id INTEGER, owner_id INTEGER, collect INTEGER);"
                          "CREATE TABLE channels (team_id INTEGER, broadcaster_id INTEGER);"
                          "INSERT INTO teams VALUES (1, 10, 1), (2, 20, 1), (3, 30, 0);"
                          "INSERT INTO channels VALUES (1, 1), (1, 2), (1, 3), (1, 4), (2, 900), (3, 5);")
        cap = app.MAX_CHAT_SUBSCRIPTIONS
        try:
            app.MAX_CHAT_SUBSCRIPTIONS = 2
            self.assertEqual(app.collect_channels(mem), {1, 900})
        finally:
            app.MAX_CHAT_SUBSCRIPTIONS = cap
        mem.close()

        # Herkese açık sunucu eklenti kimliği kısıtı olmadan açılmaz.
        public, ids = app.CFG["public_url"], app.CFG["extension_ids"]
        try:
            app.CFG.update(public_url="https://ornek.example", extension_ids=[])
            os.environ.pop("ALLOW_ANY_EXTENSION", None)
            with self.assertRaises(SystemExit):
                app.check_extension_ids()
            os.environ["ALLOW_ANY_EXTENSION"] = "1"
            app.check_extension_ids()
            os.environ.pop("ALLOW_ANY_EXTENSION")
            app.CFG["extension_ids"] = ["a" * 32]
            app.check_extension_ids()
        finally:
            os.environ.pop("ALLOW_ANY_EXTENSION", None)
            app.CFG.update(public_url=public, extension_ids=ids)

        # Karma: modelin reddettirdiği tek mesaj grubun kalanını düşürmez; grup bölünerek yeniden sorulur.
        gelecek = int(time.time()) + 10 * 365 * 86400        # bu günün harcama tavanı başka testlerden etkilenmesin
        for i, metin in enumerate(("zehir mesaj", "temiz bir", "temiz iki")):
            db.execute("INSERT INTO chat_messages VALUES (?,?,?,?,?)", (f"bol-{i}", 103, 7000 + i, metin, gelecek - 5))
            db.execute("INSERT INTO chat_users (user_id, username, first_seen, last_seen) VALUES (?,?,?,?)",
                       (7000 + i, f"bolunen{i}", gelecek - 60, gelecek - 5))
            db.execute("INSERT INTO karma_kayit (message_id, broadcaster_id, user_id, created_at, nth, gruplar, sinyaller) "
                       "VALUES (?,?,?,?,1,'[\"kufur\"]','[]')", (f"bol-{i}", 103, 7000 + i, gelecek - 5))
        db.commit()
        istekler = []

        def sahte_sor(client, ogeler):
            istekler.append(len(ogeler))
            usage = {"girdi": 10, "cikti": 5, "onbellek_yaz": 0, "onbellek_oku": 0}
            if any("zehir" in o["metin"] for o in ogeler):
                return {}, usage, True
            return {o["i"]: {"i": o["i"], "etiketler": [], "seviyeler": [], "guven": 90, "gerekce": ""}
                    for o in ogeler}, usage, False

        gercek_sor, app.karma.sor = app.karma.sor, sahte_sor
        try:
            worker = app.connect()
            self.assertTrue(app.process_karma(worker, None, gelecek))
            worker.close()
        finally:
            app.karma.sor = gercek_sor
        durumlar = dict(db.execute("SELECT message_id, durum || ':' || COALESCE(gerekce, '') FROM karma_kayit "
                                   "WHERE message_id LIKE 'bol-%'"))
        self.assertEqual(durumlar, {"bol-0": "atlandi:reddedildi", "bol-1": "tamam:", "bol-2": "tamam:"})
        self.assertEqual(istekler, [3, 1, 2])
        for table in ("karma_kayit", "chat_messages"):
            db.execute(f"DELETE FROM {table} WHERE message_id LIKE 'bol-%'")
        db.execute("DELETE FROM chat_users WHERE user_id BETWEEN 7000 AND 7002")
        db.execute("DELETE FROM karma_harcama WHERE day = ?", (time.strftime("%Y-%m-%d", time.gmtime(gelecek)),))
        db.commit()
        db.close()

    def test_list_export(self):
        """Dışa aktarma yalnızca süren kalıcı banları verir; 200 kayıt sınırı yoktur, her üye alabilir."""
        # Testler aynı veritabanını ve giriş sayacını paylaşır; başka testin kullanıcılarına dokunulmaz.
        app.LOGIN_HITS.clear()
        sahip, mod, outsider = (self.login(i) for i in (60, 61, 62))
        _, team, _ = call(self.base, "POST", "/teams", sahip, {"name": "Dışa aktar"})
        tid = team["id"]
        code = call(self.base, "GET", f"/teams/{tid}", sahip)[1]["invite_code"]
        call(self.base, "POST", "/teams/join", mod, {"invite_code": code})
        ban = lambda name, **extra: call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": name, **extra})[1]
        ban("trol")
        ban("eski-trol", duration=10)
        revoked = ban("trol-iki")
        call(self.base, "DELETE", f"/teams/{tid}/bans/{revoked['id']}", sahip)
        db = sqlite3.connect(app.CFG["db"])
        # Listenin sınırını aşan bir ekip: doğrudan veritabanına 250 kalıcı ban.
        db.executemany("INSERT INTO bans (team_id, target_id, target_name, reason, created_by, created_at) "
                       "VALUES (?, ?, ?, '', 60, ?)",
                       [(tid, 5000 + i, f"bot{i}", int(time.time())) for i in range(250)])
        db.commit()
        db.close()

        status, res, _ = call(self.base, "GET", f"/teams/{tid}/bans/export", mod)
        self.assertEqual(status, 200)
        self.assertEqual(res["names"], ["trol"] + [f"bot{i}" for i in range(250)])
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}/bans/export", outsider)[0], 404)
        # Sahibin kendi kanalındaki banlar sahte Kick'te kalır; sonraki testler boş küme bekler.
        BANNED.difference_update({b for b in BANNED if b[0] == 60})
        app.LOGIN_HITS.clear()

    def test_join_page(self):
        """Davet sayfası oturumsuz açılır, izin verilen eklenti kimliklerini taşır ve sıkı CSP ile gelir."""
        app.CFG["extension_ids"] = ["a" * 32]
        try:
            with urllib.request.urlopen(self.base + "/join") as res:
                page, headers = res.read().decode(), res.headers
        finally:
            app.CFG["extension_ids"] = []
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn(f'data-ids="{"a" * 32}"', page)
        self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        with urllib.request.urlopen(self.base + "/join.js") as res:
            self.assertIn("javascript", res.headers["Content-Type"])
            self.assertIn(b"externally_connectable", res.read())
        # Kimlik tanımlı değilse alan boş kalır; sayfa mağazadaki kimliği dener.
        with urllib.request.urlopen(self.base + "/join") as res:
            self.assertIn(b'data-ids=""', res.read())
        # Bağlantı önizlemesi: dil başlığın ilk etiketinden, tanınmazsa İngilizce; resim adresi tam yol.
        self.assertIn('property="og:title" content="You&#x27;re invited to a Magnetosphere team"', page)
        self.assertIn(f'property="og:image" content="{app.CFG["public_url"]}/icon.png"', page)
        self.assertNotIn("__PREVIEW", page)
        for header, title in (("tr-TR,tr;q=0.9,en;q=0.8", "Magnetosphere ekibine davet edildin"),
                              ("pl-PL", "You&#x27;re invited"), ("es", "Te invitaron"),
                              ("de-DE,de;q=0.9", "Du wurdest"), ("fr-FR", "Tu es invité"), ("ru", "Тебя пригласили"),
                              ("id-ID", "Kamu diundang")):
            request = urllib.request.Request(self.base + "/join", headers={"Accept-Language": header})
            with urllib.request.urlopen(request) as res:
                self.assertIn(f'<title>{title}', res.read().decode())
        with urllib.request.urlopen(self.base + "/icon.png") as res:
            self.assertEqual((res.headers["Content-Type"], res.read()[:4]), ("image/png", b"\x89PNG"))
        # Yalnızca bu yollar statik; başka dosya adı istenemez.
        self.assertEqual(call(self.base, "GET", "/join.html")[0], 404)
        self.assertEqual(call(self.base, "GET", "/web/join.js")[0], 404)

    def test_head_and_client_disconnect(self):
        """HEAD, GET ile aynı başlıkları gövdesiz döner; yanıtı beklemeden ayrılan istemci hata sayılmaz."""
        head = lambda path: urllib.request.urlopen(urllib.request.Request(self.base + path, method="HEAD"))
        with urllib.request.urlopen(self.base + "/health") as res:
            body = res.read()
        self.assertEqual(json.loads(body), {"ok": True, "version": app.VERSION})
        with head("/health") as res:
            self.assertEqual((res.status, res.read(), int(res.headers["Content-Length"])), (200, b"", len(body)))
            self.assertIn("json", res.headers["Content-Type"])
        with head("/join") as res:
            self.assertEqual((res.status, res.read()), (200, b""))
            self.assertIn("script-src 'self'", res.headers["Content-Security-Policy"])
        # HEAD, oturum gerektiren ve olmayan yollarda GET gibi davranır.
        for path, status in (("/yok", 404), ("/me", 401)):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                head(path)
            self.assertEqual(caught.exception.code, status, path)

        # Panel kapanınca bağlantı kopar: yanıt yazılamaz ama istisna dışarı çıkmaz, günlüğe hata düşmez.
        class Gone:
            def write(self, data):
                raise BrokenPipeError

            def flush(self):
                pass

        handler = object.__new__(app.Handler)
        handler.wfile, handler.headers = Gone(), email.message.Message()
        handler.command, handler.path, handler.request_version = "POST", "/teams/1/bans", "HTTP/1.1"
        handler.requestline, handler.client_address = "POST /teams/1/bans HTTP/1.1", ("127.0.0.1", 1)
        handler.close_connection = False
        handler.send_json(200, {"ok": True})
        self.assertTrue(handler.close_connection)
        handler.send_page("join.js", "text/javascript")
        # Bağlantı kopması dışındaki yazma hataları yutulmaz.
        class Broken(Gone):
            def write(self, data):
                raise ValueError("beklenmeyen")

        handler.wfile = Broken()
        with self.assertRaises(ValueError):
            handler.send_json(200, {"ok": True})

    def test_invite_preview(self):
        """Bağlantıyla katılmadan önce ekip adı ve sahibi görünür; zaten üye olana 'already' döner."""
        app.LOGIN_HITS.clear()
        sahip, yeni = self.login(63), self.login(64)
        tid = call(self.base, "POST", "/teams", sahip, {"name": "Önizleme"})[1]["id"]
        code = call(self.base, "GET", f"/teams/{tid}", sahip)[1]["invite_code"]
        preview = lambda token, c: call(self.base, "POST", "/teams/join/preview", token, {"invite_code": c})
        self.assertEqual(preview(yeni, code)[1], {"id": tid, "name": "Önizleme", "owner": "sahip-o",
                                                  "join_role": "mod", "member": False})
        # Önizleme üye yapmaz.
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}", yeni)[0], 404)
        self.assertEqual(preview(yeni, "yok-boyle-kod")[0], 404)
        self.assertEqual(call(self.base, "POST", "/teams/join/preview", None, {"invite_code": code})[0], 401)
        join = lambda: call(self.base, "POST", "/teams/join", yeni, {"invite_code": code})[1]
        self.assertEqual(join(), {"id": tid, "name": "Önizleme", "already": False})
        self.assertEqual(join(), {"id": tid, "name": "Önizleme", "already": True})
        self.assertTrue(preview(yeni, code)[1]["member"])
        BANNED.difference_update({b for b in BANNED if b[0] == 63})
        app.LOGIN_HITS.clear()

    def test_retry_missing_channel(self):
        """Ban atıldıktan sonra eklenen kanal kartta "uygulanmadı" görünür; Tekrar dene yalnızca o kanala istek atar."""
        app.LOGIN_HITS.clear()
        BANNED.difference_update({b for b in BANNED if b[0] in (1, 68)})
        sahip = self.login(68)
        tid = call(self.base, "POST", "/teams", sahip, {"name": "Sonradan"})[1]["id"]
        ban = call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": "trol"})[1]
        self.assertEqual([(r["slug"], r["status"]) for r in ban["results"]], [("sahip-r", "ok")])

        # Arkadaşın kanalı ban atıldıktan sonra eklenir: eski ban orada denenmemiş (pending) görünür.
        MODS[1].add(68)
        call(self.base, "POST", f"/teams/{tid}/channels", sahip, {"slug": "yayinci-a"})
        listed = call(self.base, "GET", f"/teams/{tid}/bans", sahip)[1]["bans"][0]
        self.assertEqual([(r["slug"], r["status"]) for r in listed["results"]],
                         [("sahip-r", "ok"), ("yayinci-a", "pending")])
        self.assertEqual(BANNED & {(1, 99), (68, 99)}, {(68, 99)})

        # Tekrar dene, zaten banlı olan kendi kanalına yeniden istek atmaz; yalnızca eksik kanala gider.
        sent, real = [], app.call_channel
        app.call_channel = lambda candidates, body, unban: (sent.append(body["broadcaster_user_id"]),
                                                            real(candidates, body, unban))[1]
        try:
            retried = call(self.base, "POST", f"/teams/{tid}/bans/{ban['id']}/retry", sahip)[1]
        finally:
            app.call_channel = real
        self.assertEqual(sent, [1])
        self.assertEqual([(r["slug"], r["status"]) for r in retried["results"]],
                         [("sahip-r", "ok"), ("yayinci-a", "ok")])
        self.assertEqual(BANNED & {(1, 99), (68, 99)}, {(1, 99), (68, 99)})

        MODS[1].discard(68)
        BANNED.difference_update({b for b in BANNED if b[0] in (1, 68)})
        app.LOGIN_HITS.clear()

    def test_review_escalation(self):
        """Uzaklaştırılmış kişiye kalıcı ban (ya da daha uzun uzaklaştırma) Kick'e gerçekten gider; hafifletme gitmez."""
        app.LOGIN_HITS.clear()
        BANNED.difference_update({b for b in BANNED if b[0] == 70})
        sahip = self.login(70)
        tid = call(self.base, "POST", "/teams", sahip, {"name": "Ağırlaştırma"})[1]["id"]
        ban = lambda **body: call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": "trol", **body})[1]
        sent, real = [], app.call_channel
        app.call_channel = lambda candidates, body, unban: (sent.append(body.get("duration")),
                                                            real(candidates, body, unban))[1]
        try:
            first = ban(duration=10)
            self.assertEqual((first["duration"], sent), (10, [10]))
            # Kalıcı ban: kayıt kalıcı olur ve Kick'e süresiz istek gider.
            perm = ban()
            self.assertEqual((perm["id"], perm["duration"], sent), (first["id"], None, [10, None]))
            # Kalıcı banın üstüne uzaklaştırma hafifletme olur: Kick'e gitmez, kayıt kalıcı kalır.
            soft = ban(duration=60)
            self.assertEqual((soft["duration"], sent), (None, [10, None]))
        finally:
            app.call_channel = real

        # Uzaklaştırmadan daha uzun uzaklaştırmaya geçiş de uygulanır; kısa olan uygulanmaz.
        sent.clear()
        app.call_channel = lambda candidates, body, unban: (sent.append(body.get("duration")),
                                                            real(candidates, body, unban))[1]
        try:
            target = lambda **body: call(self.base, "POST", f"/teams/{tid}/bans", sahip,
                                         {"username": "trol-iki", **body})[1]
            self.assertEqual(target(duration=10)["duration"], 10)
            self.assertEqual(target(duration=1440)["duration"], 1440)
            self.assertEqual(target(duration=60)["duration"], 1440)
            self.assertEqual(sent, [10, 1440])
        finally:
            app.call_channel = real
        BANNED.difference_update({b for b in BANNED if b[0] == 70})
        app.LOGIN_HITS.clear()

    def test_review_edit(self):
        """Kart üzerinden düzenleme: sebebi banı atan ya da yönetici değiştirir; ceza yalnızca ağırlaşır."""
        app.LOGIN_HITS.clear()
        MODS[72] = {73}
        sahip, mod = self.login(72), self.login(73)
        tid = call(self.base, "POST", "/teams", sahip, {"name": "Düzenleme"})[1]["id"]
        code = call(self.base, "GET", f"/teams/{tid}", sahip)[1]["invite_code"]
        self.assertEqual(call(self.base, "POST", "/teams/join", mod, {"invite_code": code})[0], 200)
        bans = f"/teams/{tid}/bans"
        sent, real = [], app.call_channel
        app.call_channel = lambda candidates, body, unban: (sent.append(body.get("duration")),
                                                            real(candidates, body, unban))[1]
        try:
            ban = call(self.base, "POST", bans, sahip, {"username": "trol", "duration": 10})[1]
            # Sebepsiz bana tekrar banla verilen sebep kayda geçer; dolu sebebin üstüne yazılmaz.
            self.assertEqual(call(self.base, "POST", bans, mod, {"username": "trol", "duration": 10, "reason": "spam"})[1]["reason"], "spam")
            self.assertEqual(call(self.base, "POST", bans, mod, {"username": "trol", "duration": 10, "reason": "başka"})[1]["reason"], "spam")
            self.assertEqual(sent, [10])
            edit = lambda who, body: call(self.base, "PATCH", f"{bans}/{ban['id']}", who, body)
            self.assertEqual(edit(mod, {"reason": "x"})[0], 403)
            status, body, _ = edit(sahip, {"reason": "küfür"})
            self.assertEqual((status, body["reason"], body["duration"]), (200, "küfür", 10))
            self.assertEqual(edit(sahip, {})[0], 400)
            call(self.base, "DELETE", f"{bans}/{ban['id']}", sahip)
            self.assertEqual(edit(sahip, {"reason": "y"})[0], 400)         # kaldırılmış

            # Uzaklaştırmayı kartta kalıcı yapmak: Kick'e süresiz gider, kısaltmak reddedilir.
            sent.clear()
            ban = call(self.base, "POST", bans, sahip, {"username": "trol-iki", "duration": 60})[1]
            self.assertEqual(edit(mod, {"duration": 10})[0], 400)
            status, body, _ = edit(mod, {"duration": None})
            # Ağırlaştıran banın sahibi olmaz: ban ilk atanın kalır, moderatör onu kaldıramaz.
            self.assertEqual((status, body["duration"], body["created_by"]), (200, None, "sahip-y"))
            self.assertEqual(sent, [60, None])
            self.assertEqual(call(self.base, "DELETE", f"{bans}/{ban['id']}", mod)[0], 403)
            self.assertEqual(edit(mod, {"duration": None})[0], 400)        # zaten kalıcı
        finally:
            app.call_channel = real
            MODS.pop(72, None)
            BANNED.difference_update({b for b in BANNED if b[0] == 72})
            app.LOGIN_HITS.clear()

    def audit_team(self):
        """Denetim testleri için: 90'ın kurduğu ekip; (sahibin oturumu, ekip kimliği, davet kodu)."""
        app.LOGIN_HITS.clear()
        owner = self.login(90)
        tid = call(self.base, "POST", "/teams", owner, {"name": "Denetim"})[1]["id"]
        return owner, tid, call(self.base, "GET", f"/teams/{tid}", owner)[1]["invite_code"]

    def test_guvenlik_channel_add(self):
        """Kanalı, orada yetkisi olan ekler: kanalın moderatörü, yayıncının kendisi ya da yayıncı ekipteyse yönetici."""
        owner, tid, code = self.audit_team()
        add = lambda token, slug: call(self.base, "POST", f"/teams/{tid}/channels", token, {"slug": slug})
        status, res, _ = add(owner, "yayinci-b")          # 90, yayinci-b'de moderatör değil
        self.assertEqual((status, "moderatör değilsin" in res["error"]), (403, True))
        self.assertEqual(add(owner, "yayinci-b")[0], 403)
        self.assertEqual([c["slug"] for c in call(self.base, "GET", f"/teams/{tid}", owner)[1]["channels"]], ["sahip-z"])
        self.assertIn("not a moderator", call(self.base, "POST", f"/teams/{tid}/channels", owner,
                                              {"slug": "yayinci-b"}, lang="en")[1]["error"])
        # Yoklama kimsenin banını kaldırmaz.
        BANNED.add((2, 90))
        add(owner, "yayinci-b")
        self.assertIn((2, 90), BANNED)
        BANNED.discard((2, 90))
        MODS[2].add(90)
        try:
            self.assertEqual(add(owner, "yayinci-b")[0], 200)
        finally:
            MODS[2].discard(90)
        # Yayıncı ekipteyse yönetici kanalını ekleyebilir; kendi kanalını eklemek de sorulmaz.
        self.assertEqual(add(owner, "yayinci-c")[0], 403)
        call(self.base, "POST", "/teams/join", self.login(3), {"invite_code": code})
        self.assertEqual(add(owner, "yayinci-c")[0], 200)
        call(self.base, "DELETE", f"/teams/{tid}/channels/90", owner)
        self.assertEqual(add(owner, "sahip-z")[0], 200)
        app.LOGIN_HITS.clear()

    def test_guvenlik_ban_ownership(self):
        """Moderatör, başkasının uzaklaştırmasını ağırlaştırarak sahiplenemez; sebebini de ezemez."""
        owner, tid, code = self.audit_team()
        m1, m2 = self.login(91), self.login(92)
        for m in (m1, m2):
            call(self.base, "POST", "/teams/join", m, {"invite_code": code})
        bans = f"/teams/{tid}/bans"
        try:
            ban = call(self.base, "POST", bans, m1, {"username": "hedef-z", "duration": 10080, "reason": "asil sebep"})[1]
            self.assertEqual(call(self.base, "DELETE", f"{bans}/{ban['id']}", m2)[0], 403)
            self.assertEqual(call(self.base, "PATCH", f"{bans}/{ban['id']}", m2, {"duration": None})[0], 200)
            self.assertEqual(call(self.base, "DELETE", f"{bans}/{ban['id']}", m2)[0], 403)
            ban = call(self.base, "POST", bans, m1, {"username": "eski-trol", "duration": 60, "reason": "asil sebep"})[1]
            after = call(self.base, "POST", bans, m2, {"username": "eski-trol", "reason": "ezildi"})[1]
            self.assertEqual((after["duration"], after["reason"], after["created_by_id"]), (None, "asil sebep", 91))
            # Sebepsiz atılmış bana ağırlaştırırken verilen sebep kayda geçer.
            call(self.base, "POST", bans, m1, {"username": "trol", "duration": 60})
            after = call(self.base, "POST", bans, m2, {"username": "trol", "reason": "sonradan"})[1]
            self.assertEqual(after["reason"], "sonradan")
        finally:
            BANNED.difference_update({b for b in BANNED if b[0] == 90})
            app.LOGIN_HITS.clear()

    def test_guvenlik_rejoin(self):
        """Rolü düşürülen üye eski kodla yükselemez; çıkarılan üye kod yenilenene kadar dönemez."""
        owner, tid, code = self.audit_team()
        v, x = self.login(93), self.login(94)
        join = lambda token, c: call(self.base, "POST", "/teams/join", token, {"invite_code": c})[0]
        role_of = lambda token: call(self.base, "GET", f"/teams/{tid}", token)[1].get("role")
        self.assertEqual((join(v, code), join(x, code)), (200, 200))
        call(self.base, "POST", f"/teams/{tid}/members/93/role", owner, {"role": "viewer"})
        call(self.base, "POST", f"/teams/{tid}/leave", v)
        self.assertEqual((join(v, code), role_of(v)), (200, "viewer"))
        # Kendi isteğiyle ayrılan moderatör moderatör olarak döner.
        call(self.base, "POST", f"/teams/{tid}/leave", x)
        self.assertEqual((join(x, code), role_of(x)), (200, "mod"))
        # Çıkarılan üye için eski kod geçersizdir; önizleme de ekibi göstermeye devam etse katılamaz.
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/members/94", owner)[0], 200)
        self.assertEqual(join(x, code), 404)
        # Kod yenilenince eskisi kimse için çalışmaz; yenisini alan çıkarılmış üye katılabilir.
        fresh = call(self.base, "POST", f"/teams/{tid}/invite", owner)[1]["invite_code"]
        self.assertEqual((join(x, code), join(x, fresh), role_of(x)), (404, 200, "mod"))
        # Hesabını silip yeniden giriş yapan izleyici de eski kodla moderatör olamaz: kod yenilenir.
        self.assertEqual(call(self.base, "DELETE", "/me", v)[1], {"kick_revoked": True})
        self.assertEqual(join(self.login(93), fresh), 404)
        self.assertNotEqual(call(self.base, "GET", f"/teams/{tid}", owner)[1]["invite_code"], fresh)
        app.LOGIN_HITS.clear()

    def test_guvenlik_lend_default_and_invite_storage(self):
        """Kurucunun yayıncı yetkisi kendisi açmadan kullanılmaz; davet kodu veritabanında düz metin durmaz."""
        owner, tid, code = self.audit_team()
        self.assertFalse(call(self.base, "GET", f"/teams/{tid}", owner)[1]["lend"])
        x = self.login(94)                      # Kick'te 90'ın kanalında moderatör değil
        self.assertEqual(call(self.base, "POST", "/teams/join", x, {"invite_code": code})[0], 200)
        ban = call(self.base, "POST", f"/teams/{tid}/bans", x, {"username": "trol"})[1]
        self.assertEqual([r["status"] for r in ban["results"]], ["failed"])
        self.assertNotIn((90, 99), BANNED)
        db = sqlite3.connect(app.CFG["db"])
        row = db.execute("SELECT * FROM teams WHERE id = ?", (tid,)).fetchone()
        db.close()
        self.assertNotIn(code, [str(v) for v in row])
        # Eski veritabanı: düz metin kod açılışta özetlenir ve şifrelenir, aynı kodla katılmak sürer.
        db = sqlite3.connect(app.CFG["db"])
        db.execute("UPDATE teams SET invite_code = 'eski-duz-kod', invite_hash = NULL WHERE id = ?", (tid,))
        db.commit()
        db.close()
        app.init_db()
        db = sqlite3.connect(app.CFG["db"])
        stored = db.execute("SELECT invite_code FROM teams WHERE id = ?", (tid,)).fetchone()[0]
        db.close()
        self.assertTrue(stored.startswith(app.SEALED))
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}", owner)[1]["invite_code"], "eski-duz-kod")
        self.assertEqual(call(self.base, "POST", "/teams/join/preview", x, {"invite_code": "eski-duz-kod"})[0], 200)
        app.LOGIN_HITS.clear()

    def test_guvenlik_deleted_account_and_expired_retry(self):
        """Silinen hesabın Kick kimliği kayıtlarda kalmaz; süresi dolmuş uzaklaştırma yeniden denenemez."""
        owner, tid, code = self.audit_team()
        d = self.login(95)
        call(self.base, "POST", "/teams/join", d, {"invite_code": code})
        MODS[90].add(95)
        try:
            ban = call(self.base, "POST", f"/teams/{tid}/bans", d, {"username": "trol-iki", "duration": 1})[1]
            db = sqlite3.connect(app.CFG["db"])
            db.execute("UPDATE bans SET created_at = created_at - 7200 WHERE id = ?", (ban["id"],))
            db.execute("UPDATE ban_results SET updated_at = updated_at - 7200 WHERE ban_id = ?", (ban["id"],))
            db.commit()
            db.close()
            self.assertEqual(call(self.base, "POST", f"/teams/{tid}/bans/{ban['id']}/retry", d)[0], 400)
            self.assertEqual(call(self.base, "DELETE", "/me", d)[0], 200)
            listing = call(self.base, "GET", f"/teams/{tid}/bans?view=history", owner)[1]["bans"]
            self.assertEqual([(b["created_by"], b["created_by_id"]) for b in listing], [("silinmiş kullanıcı", 0)])
            db = sqlite3.connect(app.CFG["db"])
            self.assertIsNone(db.execute("SELECT 1 FROM users WHERE id = 95").fetchone())
            # Eski sürümün bıraktığı adsız satır açılışta ortak satıra taşınır.
            db.execute("INSERT INTO users VALUES (95, 'silinmiş kullanıcı', '', '', 0)")
            db.execute("UPDATE bans SET created_by = 95 WHERE id = ?", (ban["id"],))
            db.commit()
            app.init_db()
            self.assertEqual(db.execute("SELECT created_by FROM bans WHERE id = ?", (ban["id"],)).fetchone()[0], 0)
            self.assertIsNone(db.execute("SELECT 1 FROM users WHERE id = 95").fetchone())
            db.close()
        finally:
            MODS[90].discard(95)
            BANNED.difference_update({b for b in BANNED if b[0] == 90})
            app.LOGIN_HITS.clear()

    def test_guvenlik_http_hardening(self):
        """Gövde oturumdan önce okunmaz, yanıtlar önbelleğe alınmaz, damla damla başlık bağlantıyı tutamaz."""
        conn = http.client.HTTPConnection(*self.server.server_address)
        conn.request("POST", "/teams", body=b"{" * 1000, headers={"Content-Type": "application/json"})
        res = conn.getresponse()
        self.assertEqual((res.status, res.getheader("X-Content-Type-Options"), res.getheader("Cache-Control")),
                         (401, "nosniff", "no-store"))
        res.read()
        # Okunmayan gövde boşaltılır; aynı bağlantıdaki sonraki istek bozulmaz.
        conn.request("GET", "/health")
        self.assertEqual(conn.getresponse().status, 200)
        conn.close()
        _, _, headers = call(self.base, "GET", "/auth/login?redirect=" + urllib.parse.quote(REDIRECT))
        self.assertEqual(headers["Cache-Control"], "no-store")
        app.LOGIN_HITS.clear()

        self.assertEqual(app.login_key("2001:db8::1"), app.login_key("2001:db8::ffff:1"))
        self.assertNotEqual(app.login_key("2001:db8::1"), app.login_key("2001:db8:1::1"))
        self.assertEqual(app.login_key("203.0.113.7"), "203.0.113.7")

        app.HEADER_DEADLINE = 1
        try:
            s = socket.create_connection(self.server.server_address)
            s.sendall(b"GET /health HTTP/1.1\r\n")
            s.settimeout(5)
            started = time.time()
            try:
                closed = s.recv(1) == b""
            except ConnectionError:
                closed = True
            except socket.timeout:
                closed = False
            s.close()
            self.assertTrue(closed and time.time() - started < 4)
        finally:
            app.HEADER_DEADLINE = 5

        # Bağlantı sınırı dolunca yeni bağlantı iş parçacığı açılmadan kapatılır.
        limited = app.Server(("127.0.0.1", 0), app.Handler)
        limited.slots = threading.BoundedSemaphore(1)
        threading.Thread(target=limited.serve_forever, daemon=True).start()
        try:
            first = socket.create_connection(limited.server_address)
            first.sendall(b"GET /hea")
            time.sleep(0.3)
            second = socket.create_connection(limited.server_address)
            second.settimeout(5)
            try:
                refused = second.recv(1) == b""
            except ConnectionError:
                refused = True
            self.assertTrue(refused)
            second.close()
            first.close()
        finally:
            limited.shutdown()
            limited.server_close()

    def test_review_stale_lookup(self):
        """İptal edilen sıranın önceden sorgulanmış adları sonraki sırada eski Kick kimliğiyle kullanılmaz."""
        app.LOGIN_HITS.clear()
        BANNED.difference_update({b for b in BANNED if b[0] == 71})
        sahip = self.login(71)
        tid = call(self.base, "POST", "/teams", sahip, {"name": "Önbellek"})[1]["id"]
        queue = lambda names: call(self.base, "POST", f"/teams/{tid}/imports", sahip, {"usernames": names})
        queue(["trol-iki", "eski-trol"])
        self.assertTrue(app.process_next())          # ikisini birden sorgular, birini işler
        call(self.base, "DELETE", f"/teams/{tid}/imports/pending", sahip)
        # Kick'te ad el değiştirdi: "eski-trol" artık başka bir hesabın adı.
        old = USERS[98]
        USERS[98], USERS[300] = "eski-trol-x", "eski-trol"
        MODS.setdefault(300, set())
        try:
            queue(["eski-trol"])
            while app.process_next():
                pass
            self.assertIn((71, 300), BANNED)
            self.assertNotIn((71, 98), BANNED)
        finally:
            USERS[98] = old
            USERS.pop(300, None)
            BANNED.difference_update({b for b in BANNED if b[0] == 71})
            call(self.base, "DELETE", f"/teams/{tid}/imports/finished", sahip)
            app.LOGIN_HITS.clear()

    def test_roles(self):
        sahip, yonetici, mod, izleyici = (self.login(i) for i in (20, 21, 22, 23))
        _, team, _ = call(self.base, "POST", "/teams", sahip, {"name": "Roller"})
        tid = team["id"]
        role = lambda token, uid: f"/teams/{tid}/members/{uid}/role"
        _, info, _ = call(self.base, "GET", f"/teams/{tid}", sahip)
        self.assertEqual((info["role"], info["lend"], info["join_role"]), ("owner", False, "mod"))
        code = info["invite_code"]
        for token in (yonetici, mod, izleyici):
            self.assertEqual(call(self.base, "POST", "/teams/join", token, {"invite_code": code})[1]["name"], "Roller")

        # Rolleri yalnızca sahip değiştirir; geçersiz rol reddedilir.
        self.assertEqual(call(self.base, "POST", role(sahip, 21), sahip, {"role": "admin"})[0], 200)
        self.assertEqual(call(self.base, "POST", role(sahip, 23), sahip, {"role": "viewer"})[0], 200)
        self.assertEqual(call(self.base, "POST", role(yonetici, 22), yonetici, {"role": "admin"})[0], 403)
        self.assertEqual(call(self.base, "POST", role(sahip, 22), sahip, {"role": "kral"})[0], 400)
        self.assertEqual(call(self.base, "POST", role(sahip, 20), sahip, {"role": "mod"})[0], 400)
        self.assertEqual(call(self.base, "POST", role(sahip, 99), sahip, {"role": "mod"})[0], 404)
        _, info, _ = call(self.base, "GET", f"/teams/{tid}", mod)
        self.assertEqual({m["name"]: m["role"] for m in info["members"]},
                         {"sahip-s": "owner", "yonetici-y": "admin", "mod-m": "mod", "izleyici-i": "viewer"})
        self.assertEqual({t["id"]: t["role"] for t in call(self.base, "GET", "/me", izleyici)[1]["teams"]}[tid], "viewer")

        # Davet kodu ban yetkisi dağıttığı için yalnızca sahip ve yöneticiler görür ve yeniler.
        self.assertEqual(info["invite_code"], "")
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}", yonetici)[1]["invite_code"], code)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/invite", mod)[0], 403)

        # Kanalları sahip ve yöneticiler yönetir.
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/channels", mod, {"slug": "yayinci-c"})[0], 403)
        with as_channel_mod():
            self.assertEqual(call(self.base, "POST", f"/teams/{tid}/channels", yonetici, {"slug": "yayinci-c"})[0], 200)

        # Mesaj denetimi yalnızca seçilmiş ekipte görünür; diğer ekiplerde ayar ve liste kapalıdır.
        info = call(self.base, "GET", f"/teams/{tid}", mod)[1]
        self.assertFalse(info["karma"])
        self.assertNotIn("karma", info["channels"][0])
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}/karma", mod)[0], 403)
        bid = info["channels"][0]["broadcaster_id"]
        karma_yolu = f"/teams/{tid}/channels/{bid}/karma"
        self.assertEqual(call(self.base, "POST", karma_yolu, sahip, {"katman": 1})[0], 403)
        eski = app.CFG["karma"], app.CFG["karma_ekipler"]
        app.CFG["karma"], app.CFG["karma_ekipler"] = "golge", {tid}
        try:
            info = call(self.base, "GET", f"/teams/{tid}", izleyici)[1]
            self.assertTrue(info["karma"])
            self.assertEqual(info["channels"][0]["karma"], {"katman": 3, "esikler": {}})

            # Ayarı sahip ve yöneticiler değiştirir; 0 kapalıdır; kanalı yeniden eklemek ayarı silmez.
            self.assertEqual(call(self.base, "POST", karma_yolu, mod, {"katman": 4})[0], 403)
            for kotu in ({"katman": 6}, {"katman": -1}, {"katman": True}, {"katman": "3"},
                         {"katman": 3, "esikler": {"nefret": 4}}, {"katman": 3, "esikler": {"yok": 1}},
                         {"katman": 3, "esikler": []}, {}):
                self.assertEqual(call(self.base, "POST", karma_yolu, sahip, kotu)[0], 400, kotu)
            self.assertEqual(call(self.base, "POST", f"/teams/{tid}/channels/999/karma", sahip, {"katman": 3})[0], 404)
            self.assertEqual(call(self.base, "POST", karma_yolu, yonetici,
                                  {"katman": 4, "esikler": {"nefret": 2, "kufur_argo": 0}})[0], 200)
            with as_channel_mod():
                self.assertEqual(call(self.base, "POST", f"/teams/{tid}/channels", yonetici, {"slug": "yayinci-c"})[0], 200)
            self.assertEqual(call(self.base, "GET", f"/teams/{tid}", mod)[1]["channels"][0]["karma"],
                             {"katman": 4, "esikler": {"kufur_argo": 0, "nefret": 2}})

            # İşaretlenen mesajları ekibin her üyesi görür; her kanal kendi eşiğine göre süzülür.
            now = int(time.time())
            db = sqlite3.connect(app.CFG["db"])
            for i, (etiket, seviye) in enumerate((("nefret", 1), ("kufur_argo", 2), ("tehdit_siddet", 3), ("nefret", 3))):
                mid = f"karma-test-{i}"
                db.execute("INSERT INTO chat_messages VALUES (?,?,?,?,?)", (mid, bid, 500 + i, f"mesaj {i}", now - 60 + i))
                db.execute("INSERT INTO karma_kayit (message_id, broadcaster_id, user_id, created_at, nth, gruplar, sinyaller, "
                           "durum, etiketler, seviyeler) VALUES (?,?,?,?,1,'[]','[]','tamam',?,?)",
                           (mid, bid, 500 + i, now - 60 + i, json.dumps([etiket]), json.dumps({etiket: seviye})))
            db.execute("INSERT INTO chat_messages VALUES ('karma-eski', ?, 9, 'eski', ?)", (bid, now - 7 * 3600))
            db.execute("INSERT INTO karma_kayit (message_id, broadcaster_id, user_id, created_at, nth, gruplar, sinyaller, "
                       "durum, etiketler, seviyeler) VALUES ('karma-eski',?,9,?,1,'[]','[]','tamam','[\"nefret\"]','{\"nefret\": 3}')",
                       (bid, now - 7 * 3600))
            db.commit()
            db.close()
            liste = lambda: [(i["content"], i["labels"]) for i in call(self.base, "GET", f"/teams/{tid}/karma", izleyici)[1]["items"]]
            # Sıkı katman + özel eşikler: nefret 2'den, küfür hiç gösterilmez.
            self.assertEqual(liste(), [("mesaj 3", {"nefret": 3}), ("mesaj 2", {"tehdit_siddet": 3})])
            call(self.base, "POST", karma_yolu, sahip, {"katman": 3, "esikler": {}})
            kanal_slug = call(self.base, "GET", f"/teams/{tid}", mod)[1]["channels"][0]["slug"]
            self.assertEqual(len(call(self.base, "GET", f"/teams/{tid}/karma?channel={kanal_slug.upper()}", mod)[1]["items"]), 3)
            self.assertEqual(call(self.base, "GET", f"/teams/{tid}/karma?channel=baska", mod)[1]["items"], [])
            self.assertEqual(liste(), [("mesaj 3", {"nefret": 3}), ("mesaj 2", {"tehdit_siddet": 3}), ("mesaj 0", {"nefret": 1})])
            call(self.base, "POST", karma_yolu, sahip, {"katman": 0})
            self.assertEqual(liste(), [])
            self.assertEqual(call(self.base, "GET", f"/teams/{tid}/karma", izleyici)[0], 200)
        finally:
            app.CFG["karma"], app.CFG["karma_ekipler"] = eski
            db = sqlite3.connect(app.CFG["db"])
            db.execute("DELETE FROM karma_kayit WHERE message_id LIKE 'karma-%'")
            db.commit()
            db.close()

        # İzleyici listeyi görür ama ban atamaz, sıraya ekleyemez.
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}/bans", izleyici)[0], 200)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/bans", izleyici, {"username": "trol"})[0], 403)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/imports", izleyici, {"usernames": ["trol"]})[0], 403)

        # Moderatör banlar: kendi moderatör olduğu kanalda kendi yetkisiyle, ekibi kuranın kanalında
        # sahibin paylaştığı yayıncı yetkisiyle tutar. Paylaşım kuran için de kapalı başlar; kendisi açar.
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/lend", sahip, {"lend": True})[1], {"lend": True})
        _, ban, _ = call(self.base, "POST", f"/teams/{tid}/bans", mod, {"username": "trol"})
        self.assertEqual(ban["created_by_id"], 22)
        self.assertEqual({r["slug"]: (r["status"], r["via"]) for r in ban["results"]},
                         {"sahip-s": ("ok", "broadcaster"), "yayinci-c": ("ok", "mod")})

        # Sahip paylaşımı kapatınca moderatörün banı onun kanalında tutmaz.
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/lend", sahip, {"lend": False})[1], {"lend": False})
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/lend", sahip, {"lend": "evet"})[0], 400)
        _, ban2, _ = call(self.base, "POST", f"/teams/{tid}/bans", mod, {"username": "yayinci-a"})
        self.assertEqual({r["slug"]: r["status"] for r in ban2["results"]}, {"sahip-s": "failed", "yayinci-c": "ok"})

        # Moderatör yalnızca kendi banını kaldırır; yönetici herkesinkini.
        call(self.base, "POST", role(sahip, 23), sahip, {"role": "mod"})
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/bans/{ban['id']}", izleyici)[0], 403)
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/bans/{ban['id']}", mod)[0], 200)
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/bans/{ban2['id']}", yonetici)[0], 200)

        # Yönetici kendinden düşük yetkiliyi çıkarır; sahibi, başka yöneticiyi ve kendini çıkaramaz.
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/members/20", yonetici)[0], 400)
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/members/21", yonetici)[0], 403)
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/members/23", mod)[0], 403)
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}/members/23", yonetici)[0], 200)

        # Sahip, davetle katılanların izleyici olarak başlamasını seçebilir.
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/settings", yonetici, {"join_role": "viewer"})[0], 403)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/settings", sahip, {"join_role": "admin"})[0], 400)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/settings", sahip, {"join_role": "viewer"})[0], 200)
        yeni = self.login(24)
        call(self.base, "POST", "/teams/join", yeni, {"invite_code": code})
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}", yeni)[1]["role"], "viewer")

        # Üye ekipten kendisi ayrılabilir; sahip ayrılamaz.
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/leave", yeni)[0], 200)
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}", yeni)[0], 404)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/leave", sahip)[0], 400)

        # Başkalarının da üyesi olduğu ekibin sahibi hesabını silemez; önce sahipliği devreder.
        status, res, _ = call(self.base, "DELETE", "/me", sahip)
        self.assertEqual((status, '"Roller"' in res["error"]), (409, True))
        self.assertEqual(call(self.base, "POST", role(sahip, 21), sahip, {"role": "owner"})[0], 200)
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}", yonetici)[1]["role"], "owner")
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}", sahip)[1]["role"], "admin")
        self.assertEqual(call(self.base, "DELETE", f"/teams/{tid}", sahip)[0], 403)

        # Hesabı silinen üyenin oturumu ve üyeliği biter, Kick yetkisi geri alınır; ekibin kaydındaki
        # banları kalır ama adı görünmez.
        self.assertEqual(call(self.base, "DELETE", "/me", mod)[0], 200)
        self.assertEqual(call(self.base, "GET", "/me", mod)[0], 401)
        self.assertIn("tok-22", REVOKED)
        _, info, _ = call(self.base, "GET", f"/teams/{tid}", yonetici)
        self.assertEqual(sorted(m["name"] for m in info["members"]), ["sahip-s", "yonetici-y"])
        _, listing, _ = call(self.base, "GET", f"/teams/{tid}/bans?revoked=1", yonetici)
        self.assertEqual({b["created_by"] for b in listing["bans"]}, {"silinmiş kullanıcı"})
        db = sqlite3.connect(app.CFG["db"])
        # Satırı da silinir: Kick kimliği kayıtlarda kalmaz, banları ortak "silinmiş kullanıcı" satırına bağlanır.
        self.assertIsNone(db.execute("SELECT 1 FROM users WHERE id = 22").fetchone())
        self.assertEqual({b["created_by_id"] for b in listing["bans"]}, {0})
        db.close()
        # Yeniden giriş yapınca boş bir hesapla başlar.
        self.assertEqual(call(self.base, "GET", "/me", self.login(22))[1]["teams"], [])

    def test_english(self):
        L = app.localize
        # Sabit mesaj, kalıplı mesaj ve kayıtlı birleşik ayrıntılar çevrilir; bilinmeyen metin olduğu gibi kalır.
        self.assertEqual(L("Ekip bulunamadı", "en"), "Team not found")
        self.assertEqual(L("Ekip bulunamadı", "tr"), "Ekip bulunamadı")
        self.assertEqual(L("'ali' Kick'te bulunamadı", "en"), "'ali' was not found on Kick")
        self.assertEqual(L("Ekip adı metin olmalı", "en"), "Team name must be text")
        self.assertEqual(L("x listede başka bir üye tarafından banlanmış; başkasının attığı banı yalnızca sahip ve "
                           "yöneticiler kaldırabilir", "en"),
                         "x was banned by another member on the list; only the owner and admins can remove someone else's ban")
        self.assertEqual(L("403: bu kanalda ban yetkin yok (moderatör değilsin)", "en"),
                         "403: you can't ban on this channel (you're not a moderator)")
        self.assertEqual(L("kanal-a: 429: Kick istek sınırı; biraz sonra tekrar dene; kanal-b: ali: Kick oturumu yenilenemedi", "en"),
                         "kanal-a: 429: Kick rate limit; try again in a moment; kanal-b: ali: couldn't refresh the Kick session")
        self.assertEqual(L("500: Internal error", "en"), "500: Internal error")
        # Yalnızca yeni panelin tek başına gönderdiği "en" İngilizce sayılır; tarayıcının kendi başlığı Türkçe kalır.
        self.assertEqual([app.pick_lang(h) for h in ("en", "EN", "tr", "en-US,en;q=0.9", "", None)],
                         ["en", "en", "tr", "tr", "tr", "tr"])

        user = self.login(23)
        self.assertEqual(call(self.base, "GET", "/teams/999999", user, lang="en")[1], {"error": "Team not found"})
        self.assertEqual(call(self.base, "GET", "/teams/999999", user, lang="en-US,en;q=0.9")[1],
                         {"error": "Ekip bulunamadı"})
        self.assertEqual(call(self.base, "GET", "/nope", lang="en")[1], {"error": "Not found"})
        # Ad, sebep gibi kullanıcı verisi çevrilmez.
        _, team, _ = call(self.base, "POST", "/teams", user, {"name": "hata"}, lang="en")
        self.assertEqual(call(self.base, "GET", f"/teams/{team['id']}", user, lang="en")[1]["name"], "hata")

        # Giriş hatası, girişi başlatan panelin dilinde döner.
        for lang, text in (("en", "Kick login wasn't approved"), (None, "Kick girişi onaylanmadı")):
            path = "/auth/login?redirect=" + urllib.parse.quote(REDIRECT) + (f"&lang={lang}" if lang else "")
            _, _, headers = call(self.base, "GET", path)
            state = urllib.parse.parse_qs(urllib.parse.urlsplit(headers["Location"]).query)["state"][0]
            _, _, headers = call(self.base, "GET", f"/auth/callback?error=access_denied&state={state}")
            self.assertEqual(urllib.parse.unquote(headers["Location"].split("#error=")[1]), text)
        call(self.base, "DELETE", f"/teams/{team['id']}", user)

    def test_scope_channels(self):
        """Ban seçilen kanallara uygulanır, kapsam genişler ama daralmaz; kuyruk kanalları sıraya girerken sabitler."""
        app.LOGIN_HITS.clear()
        # Önceki testlerin sahte Kick'te bıraktığı banlar bu testin kanallarında kalmasın.
        BANNED.difference_update({b for b in BANNED if b[0] in (1, 2, 3, 67)})
        sahip = self.login(67)
        tid = call(self.base, "POST", "/teams", sahip, {"name": "Kapsam"})[1]["id"]
        for slug in ("yayinci-a", "yayinci-b"):
            with as_channel_mod():
                call(self.base, "POST", f"/teams/{tid}/channels", sahip, {"slug": slug})
        for channel in (1, 2, 3):
            MODS[channel].add(67)
        team = call(self.base, "GET", f"/teams/{tid}", sahip)[1]
        self.assertEqual({c["slug"]: c["broadcaster_id"] for c in team["channels"]},
                         {"sahip-t": 67, "yayinci-a": 1, "yayinci-b": 2})
        ban = lambda name, **extra: call(self.base, "POST", f"/teams/{tid}/bans", sahip, {"username": name, **extra})
        slugs = lambda b: [r["slug"] for r in b["results"]]
        banned = lambda user: {c for c, u in BANNED if u == user and c in (1, 2, 3, 67)}

        # Yalnızca kendi kanalında ban: öteki kanallar kartta "uygulanmadı" görünmez, Kick'e istek gitmez.
        status, first, _ = ban("trol", channels=[67])
        self.assertEqual((status, slugs(first), {r["status"] for r in first["results"]}), (200, ["sahip-t"], {"ok"}))
        self.assertEqual(banned(99), {67})
        retried = call(self.base, "POST", f"/teams/{tid}/bans/{first['id']}/retry", sahip)[1]
        self.assertEqual((slugs(retried), banned(99)), (["sahip-t"], {67}))

        # Aynı kişiyi başka kanalda banlamak aynı kaydı genişletir.
        wider = ban("trol", channels=[1])[1]
        self.assertEqual((wider["id"], slugs(wider), banned(99)), (first["id"], ["sahip-t", "yayinci-a"], {67, 1}))
        for bad in ([], [999], "x", [True], [1.5], [1, "2"]):
            self.assertEqual(ban("trol", channels=bad)[0], 400, bad)
        self.assertEqual(banned(99), {67, 1})
        # Seçim yapılmazsa ekibin bütün kanalları; kapsam kalkar.
        full = ban("trol")[1]
        self.assertEqual((full["id"], slugs(full), banned(99)), (first["id"], ["sahip-t", "yayinci-a", "yayinci-b"], {67, 1, 2}))
        revoked = call(self.base, "DELETE", f"/teams/{tid}/bans/{first['id']}", sahip)[1]
        self.assertEqual(({r["status"] for r in revoked["results"]}, banned(99)), ({"unbanned"}, set()))

        # Bütün kanalları elle seçmek "tümü" demektir: sonradan eklenen kanal için "uygulanmadı" görünür.
        self.assertEqual(slugs(ban("yeni-n", channels=[1, 2, 67])[1]), ["sahip-t", "yayinci-a", "yayinci-b"])

        # Kuyruk: liste sıraya girdikten sonra eklenen kanal kalan adlara uygulanmaz (asıl şikâyet).
        queue = lambda names, **extra: call(self.base, "POST", f"/teams/{tid}/imports", sahip, {"usernames": names, **extra})
        drain = lambda: [None for _ in iter(app.process_next, False)]
        counts = lambda: call(self.base, "GET", f"/teams/{tid}/imports", sahip)[1]
        self.assertEqual(queue(["trol-iki", "eski-trol"], reason="liste")[1], {"added": 2, "skipped": 0})
        with as_channel_mod():
            call(self.base, "POST", f"/teams/{tid}/channels", sahip, {"slug": "yayinci-c"})
        drain()
        self.assertEqual(counts()["counts"], {"done": 2})
        self.assertEqual((banned(97), banned(98)), ({1, 2, 67}, {1, 2, 67}))
        listed = {b["target_name"]: b for b in call(self.base, "GET", f"/teams/{tid}/bans", sahip)[1]["bans"]}
        pending = {"sahip-t": "ok", "yayinci-a": "ok", "yayinci-b": "ok", "yayinci-c": "pending"}
        self.assertEqual({r["slug"]: r["status"] for r in listed["trol-iki"]["results"]}, pending)
        self.assertEqual({r["slug"]: r["status"] for r in listed["yeni-n"]["results"]}, pending)
        call(self.base, "DELETE", f"/teams/{tid}/imports/finished", sahip)

        # Kuyrukta kanal seçimi: yalnızca seçilen kanalda ban, kayıt da yalnızca onu gösterir.
        self.assertEqual(queue(["trol"], channels=[67])[1]["added"], 1)
        drain()
        self.assertEqual((counts()["counts"], banned(99)), ({"done": 1}, {67}))
        listed = {b["target_name"]: b for b in call(self.base, "GET", f"/teams/{tid}/bans", sahip)[1]["bans"]}
        self.assertEqual(slugs(listed["trol"]), ["sahip-t"])
        self.assertEqual(queue(["x"], channels=[999])[0], 400)
        call(self.base, "DELETE", f"/teams/{tid}/imports/finished", sahip)

        # Seçilen kanal sıra işlenmeden ekipten çıkarılırsa kayıt reddedilir, başka kanala uygulanmaz.
        queue(["mod-veli"], channels=[3])
        call(self.base, "DELETE", f"/teams/{tid}/channels/3", sahip)
        drain()
        state = counts()
        self.assertEqual((state["counts"], state["problems"][0]["detail"], banned(11)),
                         ({"rejected": 1}, "Seçilen kanallar bu ekipte yok", set()))
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/bans", sahip,
                              {"username": "mod-veli", "channels": [3]}, lang="en")[1],
                         {"error": "The selected channels aren't on this team"})

        for channel in (1, 2, 3):
            MODS[channel].discard(67)
        BANNED.difference_update({b for b in BANNED if b[0] in (1, 2, 3, 67)})
        app.LOGIN_HITS.clear()

    def test_unban_scope(self):
        """Ban kaldırma da seçilen kanallarda yapılır: kısmi kaldırmada kayıt aktif kalır, kapsamı daralır."""
        app.LOGIN_HITS.clear()
        BANNED.difference_update({b for b in BANNED if b[0] in (1, 2, 3, 69)})
        sahip = self.login(69)
        tid = call(self.base, "POST", "/teams", sahip, {"name": "Kısmi kaldırma"})[1]["id"]
        for slug in ("yayinci-a", "yayinci-b"):
            with as_channel_mod():
                call(self.base, "POST", f"/teams/{tid}/channels", sahip, {"slug": slug})
        for channel in (1, 2, 3):
            MODS[channel].add(69)
        api = lambda method, path, body=None, **kw: call(self.base, method, f"/teams/{tid}{path}", sahip, body, **kw)
        states = lambda b: {r["slug"]: r["status"] for r in b["results"]}
        banned = lambda user: {c for c, u in BANNED if u == user and c in (1, 2, 3, 69)}
        unban = lambda name, **extra: api("POST", "/unbans", {"username": name, **extra})

        ban = api("POST", "/bans", {"username": "trol"})[1]
        self.assertEqual(banned(99), {1, 2, 69})
        # Yalnızca kendi kanalında kaldır: ban öteki kanallarda sürer, kayıt aktif kalır.
        status, part, _ = unban("trol", channels=[69])
        self.assertEqual((status, part["id"], part["revoked_at"]), (200, ban["id"], None))
        self.assertEqual(states(part), {"sahip-v": "unbanned", "yayinci-a": "ok", "yayinci-b": "ok"})
        self.assertEqual((banned(99), api("GET", "/bans")[1]["active_total"]), ({1, 2}, 1))
        # Tekrar dene, az önce kaldırılan kanalda yeniden ban atmaz.
        retried = api("POST", f"/bans/{ban['id']}/retry")[1]
        self.assertEqual((states(retried)["sahip-v"], banned(99)), ("unbanned", {1, 2}))
        # Aynı kişiyi bütün kanallarda yeniden banlamak kaldırılan kanala da ban atar.
        again = api("POST", "/bans", {"username": "trol"})[1]
        self.assertEqual((again["id"], set(states(again).values()), banned(99)), (ban["id"], {"ok"}, {1, 2, 69}))

        # Kanal kanal kaldır: ban sürdükçe kayıt aktif, son kanal kalkınca kaldırılmış olur.
        self.assertIsNone(unban("trol", channels=[1])[1]["revoked_at"])
        self.assertIsNone(unban("trol", channels=[2])[1]["revoked_at"])
        self.assertEqual(banned(99), {69})
        last = unban("trol", channels=[69])[1]
        self.assertEqual((bool(last["revoked_at"]), banned(99), states(last)),
                         (True, set(), {"sahip-v": "unbanned", "yayinci-a": "unbanned", "yayinci-b": "unbanned"}))
        self.assertEqual(api("GET", "/bans")[1]["active_total"], 0)

        # Listede olmayan (Kick'te elle atılmış) ban: yalnızca seçilen kanalda kaldırılır, kayıt yalnızca onu gösterir.
        BANNED.update({(1, 98), (69, 98)})
        status, external, _ = unban("eski-trol", channels=[69])
        self.assertEqual((status, external["external"], bool(external["revoked_at"]), states(external), banned(98)),
                         (200, True, True, {"sahip-v": "unbanned"}, {1}))
        BANNED.discard((1, 98))

        # Geçersiz seçimler.
        for bad in ([], [999], "x", [True], [1.5]):
            self.assertEqual(unban("trol", channels=bad)[0], 400, bad)
        self.assertEqual(unban("trol", channels=[999], )[1], {"error": "Seçilen kanallar bu ekipte yok"})

        # Kuyrukta kaldırma: kanallar sıraya girerken sabitlenir; sonradan eklenen kanal yüzünden kayıt "kısmen" sayılmaz.
        queue = lambda names, **extra: api("POST", "/imports", {"usernames": names, "action": "unban", **extra})
        drain = lambda: [None for _ in iter(app.process_next, False)]
        counts = lambda: api("GET", "/imports")[1]
        api("POST", "/bans", {"username": "trol-iki"})
        api("POST", "/bans", {"username": "yeni-n"})
        self.assertEqual(queue(["trol-iki"], channels=[69])[1], {"added": 1, "skipped": 0})
        self.assertEqual(queue(["yeni-n"])[1], {"added": 1, "skipped": 0})
        with as_channel_mod():
            api("POST", "/channels", {"slug": "yayinci-c"})
        drain()
        self.assertEqual(counts()["counts"], {"unbanned": 2})
        self.assertEqual((banned(97), banned(24)), ({1, 2}, set()))
        listed = {b["target_name"]: b for b in api("GET", "/bans")[1]["bans"]}
        self.assertEqual(list(listed), ["trol-iki"])
        # Sonradan eklenen kanal, banı "uygulanmadı" gösterir (bütün kanallara ait banlarda hep böyledir).
        self.assertEqual(states(listed["trol-iki"]),
                         {"sahip-v": "unbanned", "yayinci-a": "ok", "yayinci-b": "ok", "yayinci-c": "pending"})
        self.assertEqual(api("POST", "/imports", {"usernames": ["x"], "action": "unban", "channels": [999]})[0], 400)

        for channel in (1, 2, 3):
            MODS[channel].discard(69)
        BANNED.difference_update({b for b in BANNED if b[0] in (1, 2, 3, 69)})
        app.LOGIN_HITS.clear()

    def test_spanish_portuguese_arabic(self):
        L = app.localize
        # Her dil tablosu İngilizceyle aynı Türkçe kalıpları kapsar; eksik kalan mesaj Türkçe çıkmasın.
        for lang in ("es", "pt", "ar"):
            self.assertEqual(set(i18n.TABLES[lang]), set(i18n.EN), lang)
        self.assertEqual(L("Ekip bulunamadı", "es"), "Equipo no encontrado")
        self.assertEqual(L("Ekip bulunamadı", "ar"), "الفريق غير موجود")
        self.assertEqual(L("Ekip bulunamadı", "pt"), "Equipe não encontrada")
        self.assertEqual(L("'ali' Kick'te bulunamadı", "es"), "'ali' no existe en Kick")
        self.assertEqual(L("kanal-a: 429: Kick istek sınırı; biraz sonra tekrar dene", "ar"),
                         "kanal-a: 429: حد طلبات Kick؛ حاول مجددًا بعد قليل")
        self.assertEqual([app.pick_lang(h) for h in ("es", "pt", "AR", "es-ES,es;q=0.9", "pt-BR", "ar-SA", "pl")],
                         ["es", "pt", "ar", "tr", "tr", "tr", "tr"])

        user = self.login(24)
        self.assertEqual(call(self.base, "GET", "/teams/999999", user, lang="es")[1], {"error": "Equipo no encontrado"})
        self.assertEqual(call(self.base, "GET", "/teams/999999", user, lang="ar")[1], {"error": "الفريق غير موجود"})
        self.assertEqual(call(self.base, "GET", "/teams/999999", user, lang="pt")[1], {"error": "Equipe não encontrada"})

        # Giriş hatası İspanyolca, Portekizce ve Arapça panele de kendi dilinde döner; tanınmayan dil Türkçe kalır.
        for lang, text in (("es", "No se aprobó el inicio de sesión en Kick"),
                           ("pt", "O login na Kick não foi aprovado"),
                           ("ar", "لم تتم الموافقة على تسجيل الدخول عبر Kick"),
                           ("fr", "La connexion Kick n'a pas été approuvée"),
                           ("pl", "Kick girişi onaylanmadı")):
            path = "/auth/login?redirect=" + urllib.parse.quote(REDIRECT) + f"&lang={lang}"
            _, _, headers = call(self.base, "GET", path)
            state = urllib.parse.parse_qs(urllib.parse.urlsplit(headers["Location"]).query)["state"][0]
            _, _, headers = call(self.base, "GET", f"/auth/callback?error=access_denied&state={state}")
            self.assertEqual(urllib.parse.unquote(headers["Location"].split("#error=")[1]), text)

    def test_translation_tables(self):
        """Her dilin sunucu tablosu İngilizceyle aynı mesajları çevirir; kalıplardaki yer tutucular korunur."""

        self.assertEqual(set(i18n.LANGS), {"en", "es", "pt", "ar", "de", "fr", "ru", "id"})
        for lang, table in i18n.TABLES.items():
            self.assertEqual(set(table), set(i18n.EN), lang)
            for tr, out in table.items():
                self.assertEqual(sorted(re.findall(r"\{(\w+)\}", tr)), sorted(re.findall(r"\{(\w+)\}", out)),
                                 f"{lang}: {tr}")
        self.assertEqual(app.localize("'trol' Kick'te bulunamadı", "de"), "'trol' wurde auf Kick nicht gefunden")
        self.assertEqual(app.localize("kanal-a: Kick istek sınırı", "ru"), "kanal-a: Лимит запросов Kick")
        self.assertEqual([app.pick_lang(h) for h in ("de", "fr", "ru", "id", "pl")], ["de", "fr", "ru", "id", "tr"])

    def test_localize_robust(self):
        L = app.localize
        # Çok sayıda ": " içeren ya da aşırı uzun metin çeviriyi çökertmez ve yavaşlatmaz; olduğu gibi döner.
        start = time.perf_counter()
        for lang in i18n.LANGS:
            for text in (": " * 10000, " listede " * 1200 + " tarafından banlanmış", "x" * 50000):
                self.assertEqual(L(text, lang), text)
        self.assertLess(time.perf_counter() - start, 1)
        # Önekler döngüyle atlanır: derin önekli kısa mesaj yine çevrilir.
        self.assertEqual(L("a: " * 300 + "Kick istek sınırı", "es"), "a: " * 300 + "límite de solicitudes de Kick")
        # 50 kanallı birleşik ayrıntının her parçası çevrilir.
        detail = "; ".join(f"kanal-{i}: 429: Kick istek sınırı; biraz sonra tekrar dene" for i in range(50))
        self.assertEqual(L(detail, "pt").count("limite de solicitações da Kick; tente de novo daqui a pouco"), 50)


    def webhook(self, kind, event, message_id, sent=None, signature=None):
        """Kick'in imzalayıp gönderdiği gibi bir olay yollar; durum kodunu döndürür."""
        raw = json.dumps(event).encode()
        stamp = sent or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        sig = signature or base64.b64encode(SIGNER.sign(f"{message_id}.{stamp}.".encode() + raw,
                                                         padding.PKCS1v15(), hashes.SHA256())).decode()
        req = urllib.request.Request(self.base + "/kick/webhook", data=raw, method="POST", headers={
            "Content-Type": "application/json", "Kick-Event-Message-Id": message_id,
            "Kick-Event-Message-Timestamp": stamp, "Kick-Event-Signature": sig,
            "Kick-Event-Type": kind, "Kick-Event-Version": "1"})
        try:
            with OPENER.open(req) as res:
                return res.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_concurrent_membership_changes(self):
        """Eş zamanlı istekler: kontrol ile yazma arasına başka bir isteğin yazması girer (işlem başında taklit edilir)."""
        sahip, uye, yeni = self.login(100), self.login(101), self.login(102)
        _, team, _ = call(self.base, "POST", "/teams", sahip, {"name": "Yaris"})
        tid = team["id"]
        code = call(self.base, "GET", f"/teams/{tid}", sahip)[1]["invite_code"]
        self.assertEqual(call(self.base, "POST", "/teams/join", uye, {"invite_code": code})[0], 200)
        original = app.transaction

        @contextlib.contextmanager
        def araya_gir(sql, *args):
            """İlk işlem başlar başlamaz, sanki başka bir istek önce davranmış gibi sql'i uygular."""
            state = {"done": False}

            @contextlib.contextmanager
            def patched(db):
                with original(db):
                    if not state["done"]:
                        state["done"] = True
                        db.execute(sql, args)
                    yield
            app.transaction = patched
            try:
                yield
            finally:
                app.transaction = original

        def owner():
            db = app.connect()
            try:
                return db.execute("SELECT owner_id FROM teams WHERE id = ?", (tid,)).fetchone()[0]
            finally:
                db.close()

        try:
            # Devralacak üye bu sırada ayrıldı: devir olmaz, ekip sahipsiz kalmaz.
            with araya_gir("DELETE FROM members WHERE team_id = ? AND user_id = 101", tid):
                self.assertEqual(call(self.base, "POST", f"/teams/{tid}/members/101/role", sahip, {"role": "owner"})[0], 404)
            self.assertEqual(owner(), 100)
            self.assertEqual(call(self.base, "POST", "/teams/join", uye, {"invite_code": code})[0], 200)

            # Ayrılmak isteyen üyeye bu sırada sahiplik devredildi: ayrılamaz.
            with araya_gir("UPDATE teams SET owner_id = 101 WHERE id = ?", tid):
                self.assertEqual(call(self.base, "POST", f"/teams/{tid}/leave", uye)[0], 400)
            self.assertEqual(call(self.base, "GET", f"/teams/{tid}", uye)[0], 200)     # hâlâ üye
            db = app.connect()
            db.execute("UPDATE teams SET owner_id = 100 WHERE id = ?", (tid,))
            db.commit()
            db.close()

            # Hesap silinirken ekibe yeni biri katıldı: ekip habersiz silinmez, hesap da silinmez, yetki geri alınmaz.
            self.assertEqual(call(self.base, "POST", f"/teams/{tid}/leave", uye)[0], 200)
            revoked = set(REVOKED)
            with araya_gir("INSERT INTO members (team_id, user_id, role, lend) VALUES (?, 102, 'mod', 0)", tid):
                self.assertEqual(call(self.base, "DELETE", "/me", sahip)[0], 409)
            self.assertEqual(REVOKED, revoked)
            self.assertEqual(owner(), 100)
            self.assertEqual(call(self.base, "GET", "/me", sahip)[0], 200)        # hesap silinmedi
        finally:
            app.transaction = original
            call(self.base, "DELETE", f"/teams/{tid}", sahip)

    def test_announcements(self):
        """Duyurular oturumsuz okunur; yalnızca geçerli olanlar, en yeni önce. Ekleme aracı metin ve bağlantıyı denetler."""
        now = int(time.time())
        db = app.connect()
        try:
            db.execute("DELETE FROM announcements")
            rows = [("normal", {"tr": "eski"}, None, now - 7200, now - 3600),            # süresi doldu
                    ("kritik", {"tr": "gecikme", "en": "delay"}, "https://ornek.example", now - 60, now + 3600),
                    ("normal", {"en": "new"}, None, now - 30, now + 3600),
                    ("normal", {"tr": "gelecek"}, None, now + 3600, now + 7200)]       # henüz başlamadı
            for level, texts, link, start, end in rows:
                db.execute("INSERT INTO announcements (level, texts, link, starts_at, ends_at) VALUES (?,?,?,?,?)",
                           (level, json.dumps(texts), link, start, end))
            db.commit()
        finally:
            db.close()
        status, data, _ = call(self.base, "GET", "/announcements")
        self.assertEqual(status, 200)
        self.assertEqual([(a["level"], a["texts"]) for a in data["announcements"]],
                         [("normal", {"en": "new"}), ("kritik", {"tr": "gecikme", "en": "delay"})])
        self.assertEqual(data["announcements"][1]["link"], "https://ornek.example")

        tool = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "duyuru.py")

        def run(*args):
            out = subprocess.run([sys.executable, tool, app.CFG["db"], *args], capture_output=True, text=True,
                                 encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            return out.returncode, out.stdout + out.stderr

        self.assertNotEqual(run("ekle", "--de", "nur deutsch")[0], 0)                     # tr ya da en şart
        self.assertNotEqual(run("ekle", "--tr", "x", "--baglanti", "http://ornek")[0], 0)  # yalnızca https
        code, out = run("ekle", "--tr", "bakım var", "--kritik", "--saat", "1")
        self.assertEqual(code, 0, out)
        new_id = int(re.search(r"Duyuru (\d+)", out).group(1))
        self.assertEqual(call(self.base, "GET", "/announcements")[1]["announcements"][0]["texts"], {"tr": "bakım var"})
        self.assertEqual(run("bitir", str(new_id))[0], 0)
        self.assertNotIn(new_id, [a["id"] for a in call(self.base, "GET", "/announcements")[1]["announcements"]])

    def test_token_key_required_on_public_server(self):
        saved = dict(app.CFG)
        try:
            app.CFG.update(token_key="", public_url="https://ornek.example")
            os.environ.pop("ALLOW_PLAINTEXT_TOKENS", None)
            with self.assertRaises(SystemExit):
                app.check_token_key()
            app.CFG.update(public_url="http://ornek.example")      # TLS vekili arkasında http:// ile kurulmuş
            with self.assertRaises(SystemExit):
                app.check_token_key()
            os.environ["ALLOW_PLAINTEXT_TOKENS"] = "1"
            app.check_token_key()                          # bilerek şifresiz: yalnızca uyarı
            os.environ.pop("ALLOW_PLAINTEXT_TOKENS")
            app.CFG.update(public_url="http://localhost:8787")
            app.check_token_key()                          # yerel deneme: yalnızca uyarı
        finally:
            app.CFG.clear()
            app.CFG.update(saved)

    def test_karma_golge(self):
        """Karma moderasyon gölge modu: ön süzgeç aday seçer, Haiku (sahte) etiketler, sonuç yalnızca kaydedilir."""
        istekler = []

        class SahteHaiku:
            class messages:
                @staticmethod
                def create(**kw):
                    ogeler = json.loads(kw["messages"][0]["content"])
                    istekler.append(ogeler)
                    sonuc = [{"i": o["i"], "guven": 10 if "bonus" in o["metin"] else 70, "gerekce": "test",
                              # "hakaret" Haiku'dan gelse de süzgeç spam bulmadıysa reklam etiketi düşmeli
                              "etiketler": ["spam_reklam"] if "bonus" in o["metin"] or "amk" in o["metin"]
                              else ["kufur_argo"]} for o in ogeler]
                    return types.SimpleNamespace(
                        stop_reason="end_turn",
                        content=[types.SimpleNamespace(type="text", text=json.dumps({"sonuclar": sonuc}))],
                        usage=types.SimpleNamespace(input_tokens=1000, output_tokens=200,
                                                    cache_creation_input_tokens=0, cache_read_input_tokens=0))

        kanal, now = 9001, int(time.time())

        def mesaj(mid, uid, text, at, badges=(), name="izleyici"):
            return {"message_id": mid, "content": text, "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at)),
                    "broadcaster": {"user_id": kanal, "username": "kanal-karma", "channel_slug": "kanal-karma"},
                    "sender": {"user_id": uid, "username": name, "is_verified": False,
                               "identity": {"badges": [{"type": b} for b in badges]}}}

        app.CFG.update(karma="golge", karma_gunluk_dolar=0.5)
        app.KARMA_IZ = app.davranis.Izleyici()
        # Gerçek kelime listesi depoda yok: test, her ortamda aynı sonucu versin diye depodaki örnek listeyle çalışır.
        onceki_liste = app.on_suzgec.KAYNAK
        app.on_suzgec.kurallari_yukle(app.on_suzgec.ORNEK)
        db = app.connect()
        try:
            with app.transaction(db):
                for event in [
                    mesaj("k1", 9_100_001, "ѕuper bet 5000 TL deneme bonusu googleden aratın", now),
                    mesaj("k2", 9_100_002, "abi bu arabayı 5k ya sat kolay para", now + 1),          # süzgeç: aday değil
                    mesaj("k3", 9_100_003, "ornekbet bonus", now + 2, badges=("subscriber",)),     # güvenilir rozet
                    mesaj("k4", 9_100_004, "oha amk", now + 3),
                    mesaj("k5", 9_100_005, "ban me please mods", now + 4),
                    mesaj("k6", 9_100_005, "ban me please mods", now + 5),
                    mesaj("k7", 9_100_005, "ban me please mods", now + 6),                       # 3. tekrar: aday
                ]:
                    app.store_chat(db, event, now, {kanal})
            aday = dict(db.execute("SELECT message_id, sinyaller FROM karma_kayit WHERE broadcaster_id = ?", (kanal,)))
            self.assertEqual(sorted(aday), ["k1", "k4", "k7"])
            self.assertEqual(json.loads(aday["k7"]), ["tekrar"])

            # Günlük tavan dolmuşsa adaylar Haiku'ya gitmeden atlanır.
            day = time.strftime("%Y-%m-%d", time.gmtime(now))
            db.execute("INSERT INTO karma_harcama (day, dolar) VALUES (?, 0.6)", (day,))
            self.assertTrue(app.process_karma(db, SahteHaiku, now))
            self.assertEqual(istekler, [])
            self.assertEqual({r[0] for r in db.execute("SELECT durum FROM karma_kayit WHERE broadcaster_id = ?",
                                                        (kanal,))}, {"atlandi"})

            db.execute("DELETE FROM karma_harcama WHERE day = ?", (day,))
            db.execute("UPDATE karma_kayit SET durum = 'aday', gerekce = NULL WHERE broadcaster_id = ?", (kanal,))
            self.assertTrue(app.process_karma(db, SahteHaiku, now))
            self.assertFalse(app.process_karma(db, SahteHaiku, now))     # bekleyen kalmadı
            self.assertEqual(len(istekler), 1)
            gonderilen = {o["metin"]: o for o in istekler[0]}
            # Haiku'ya giden metin temizlenmiş, davranış sinyali eklenmiş; kişi kimliği gitmez.
            self.assertEqual(gonderilen["ban me please mods"]["davranis"], ["tekrar"])
            self.assertTrue(all("user_id" not in o for o in istekler[0]))
            sonuc = {m: json.loads(e) for m, e in db.execute(
                "SELECT message_id, etiketler FROM karma_kayit WHERE broadcaster_id = ? AND durum = 'tamam'", (kanal,))}
            self.assertEqual(sonuc["k1"], ["spam_reklam"])
            self.assertEqual(sonuc["k4"], [])            # süzgeç yalnız küfür buldu: "reklam" etiketi geçersiz
            harcama = db.execute("SELECT dolar, istek, mesaj FROM karma_harcama WHERE day = ?", (day,)).fetchone()
            self.assertEqual((harcama[1], harcama[2]), (1, 3))
            self.assertAlmostEqual(harcama[0], (1000 * 0.10 + 200 * 0.50) / 1e6)

            # Yanıt alınamayan istek de ücretlendirilmiş olabilir: tahmini tutar tavana sayılır, aday yeniden denenir.
            class Kopuk:
                class messages:
                    @staticmethod
                    def create(**kw):
                        raise TimeoutError("zaman aşımı")
            db.execute("UPDATE karma_kayit SET durum = 'aday' WHERE message_id = 'k4'")
            before = db.execute("SELECT dolar FROM karma_harcama WHERE day = ?", (day,)).fetchone()[0]
            with self.assertRaises(TimeoutError):
                app.process_karma(db, Kopuk, now)
            after = db.execute("SELECT dolar FROM karma_harcama WHERE day = ?", (day,)).fetchone()[0]
            self.assertGreater(after, before)
            self.assertEqual(db.execute("SELECT durum FROM karma_kayit WHERE message_id = 'k4'").fetchone()[0], "aday")
            db.execute("UPDATE karma_kayit SET durum = 'tamam' WHERE message_id = 'k4'")

            # Eski adaylar puanlanmaz; hesap silinince kayıt da gider.
            db.execute("UPDATE karma_kayit SET durum = 'aday', created_at = ? WHERE message_id = 'k1'", (now - 7200,))
            self.assertFalse(app.process_karma(db, SahteHaiku, now))
            self.assertEqual(db.execute("SELECT durum FROM karma_kayit WHERE message_id = 'k1'").fetchone()[0], "atlandi")
            db.execute("INSERT OR IGNORE INTO users (id, name, access_token, refresh_token, expires_at) "
                       "VALUES (9100900, 'karma-sahip', '', '', 0)")
            ekip = db.execute("INSERT INTO teams (name, invite_code, owner_id) VALUES ('karma', 'KARMA-TEST', 9100900) "
                              "RETURNING id").fetchone()[0]
            for eid, target, moderator in (("oj1", 9_100_005, 9_100_001), ("oj2", 9_100_001, 9_100_005)):
                db.execute("INSERT INTO autoban_jobs (team_id, event_id, broadcaster_id, target_id, target_name, "
                           "moderator_id, moderator_name, reason, created_at, status) VALUES (?,?,?,?,?,?,?,'',?,'preview')",
                           (ekip, eid, kanal, target, "hedef", moderator, "banlayan", now))
            app.forget_chatter(db, 9_100_005)
            self.assertIsNone(db.execute("SELECT 1 FROM karma_kayit WHERE message_id = 'k7'").fetchone())
            # Yasaklanan olarak geçtiği iş silinir; yasaklayan olarak geçtiği işte adı ve kimliği kalmaz.
            self.assertEqual([tuple(r) for r in db.execute(
                "SELECT event_id, moderator_id, moderator_name FROM autoban_jobs WHERE broadcaster_id = ?", (kanal,))],
                [("oj2", None, None)])
            db.execute("DELETE FROM autoban_jobs WHERE broadcaster_id = ?", (kanal,))
            db.execute("DELETE FROM teams WHERE id = ?", (ekip,))
            db.execute("DELETE FROM users WHERE id = 9100900")
        finally:
            app.CFG["karma"] = ""
            app.on_suzgec.kurallari_yukle(onceki_liste)
            for table in ("karma_kayit", "chat_messages", "chat_user_channels"):
                db.execute(f"DELETE FROM {table} WHERE broadcaster_id = ?", (kanal,))
            db.execute("DELETE FROM chat_users WHERE user_id BETWEEN 9100000 AND 9100999")
            db.execute("DELETE FROM karma_harcama")
            db.close()

    def test_autoban_default_on(self):
        """Varsayılan özellik geçişi: kapalı ekiplerde bir kez açılır; önizleme, olay toplamayı kapatan ekip ve
        geçişten sonra kapatan sahibin seçimi korunur."""
        db = app.connect()
        try:
            ids = []
            db.execute("INSERT OR IGNORE INTO users (id, name, access_token, refresh_token, expires_at) "
                       "VALUES (9101, 'gecis-sahibi', '', '', 0)")
            for name, autoban, collect in (("gecis-kapali", 0, 1), ("gecis-onizleme", 1, 1), ("gecis-toplamasiz", 0, 0)):
                ids.append(db.execute("INSERT INTO teams (name, invite_code, owner_id, autoban, collect) "
                                      "VALUES (?, ?, 9101, ?, ?)", (name, name, autoban, collect)).lastrowid)
            db.execute("DELETE FROM server_state WHERE key = 'autoban_default_on'")
            app.init_db()
            modes = lambda: [db.execute("SELECT autoban FROM teams WHERE id = ?", (i,)).fetchone()[0] for i in ids]
            self.assertEqual(modes(), [2, 1, 0])
            db.execute("UPDATE teams SET autoban = 0 WHERE id = ?", (ids[0],))   # sahip sonradan kapattı
            app.init_db()
            self.assertEqual(modes(), [0, 1, 0])
        finally:
            db.execute(f"DELETE FROM teams WHERE id IN ({','.join('?' * len(ids))})", ids)
            db.execute("DELETE FROM users WHERE id = 9101")
            db.close()

    def test_batched_cleanup(self):
        """Arka plan silmesi ve örnekleme kısa parçalarla yapılır; parça aynı saniyedeki mesajları bölmez."""
        saved = app.BATCH_ROWS, app.BATCH_PAUSE
        app.BATCH_ROWS, app.BATCH_PAUSE = 3, 0
        row = lambda at: {"created_at": at}
        at = lambda parts: [([r["created_at"] for r in chunk], until) for chunk, until in parts]
        self.assertEqual(at(app.chunks_by_time([row(x) for x in (1, 1, 2, 2, 2, 3, 4, 5)], 9)),
                         [([1, 1, 2, 2, 2], 2), ([3, 4, 5], 9)])
        self.assertEqual(at(app.chunks_by_time([], 9)), [([], 9)])

        t = 1_900_000_000
        db = app.connect()
        try:
            db.execute("DELETE FROM chat_samples")
            db.execute("DELETE FROM sample_state")
            db.execute("INSERT INTO chat_users (user_id, username, first_seen, last_seen, messages, verified, badges) "
                       "VALUES (41000009, 'parcaci', ?, ?, 1, 0, '[]')", (t, t))
            times = [t, t + 1, t + 1, t + 1, t + 2, t + 3, t + 4]
            for i, when in enumerate(times):
                db.execute("INSERT INTO chat_messages (message_id, broadcaster_id, user_id, content, created_at) "
                           "VALUES (?,?,?,?,?)", (f"p{i}", 998, 41000009, f"mesaj {i}", when))
            cutoff = t + 4 * 86400 - app.SAMPLE_DELAY
            self.assertEqual(app.anonymize_events(db, now=t + 4 * 86400), len(times))
            self.assertEqual(db.execute("SELECT value FROM sample_state WHERE key = 'done_until'").fetchone()[0], cutoff)
            self.assertEqual(app.anonymize_events(db, now=t + 4 * 86400), 0)
            # 7 satır, 3'lük parçalarla silinir.
            self.assertEqual(app.delete_in_batches(db, "chat_messages", "broadcaster_id = ?", (998,)), len(times))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM chat_messages WHERE broadcaster_id = 998").fetchone()[0], 0)
        finally:
            app.BATCH_ROWS, app.BATCH_PAUSE = saved
            for sql in ("DELETE FROM chat_samples", "DELETE FROM sample_state",
                        "DELETE FROM chat_messages WHERE broadcaster_id = 998",
                        "DELETE FROM chat_users WHERE user_id = 41000009"):
                db.execute(sql)
            db.close()

    def test_anonymize_events(self):
        # Metin temizliği: bağlantı, e-posta, bahsetme, telefon, bilinen ad ve kanal adı çıkar; emote kimliği atılır.
        self.assertEqual(
            app.scrub("ornekbet @ali77 www.ornek.bet a@b.com 0532 123 45 67 SpamBot99 yayinci-a [emote:41:Sadge]",
                      {"spambot99"}, {"yayinci-a"}),
            "ornekbet @kullanici <link> <eposta> <numara> <kullanici> <kanal> [emote:Sadge]")
        self.assertEqual(app.ban_kind("Auto Ban: First 10 Messages / High-Risk Bot Ad"), "spam")
        self.assertEqual(app.ban_kind(""), "gerekcesiz")
        self.assertEqual(app.ban_kind("Cross-Ban. Automated by Mo'Kick."), "capraz_ban")

        t = 1_900_000_000
        db = app.connect()
        try:
            db.execute("DELETE FROM chat_samples")
            db.execute("DELETE FROM sample_state")
            users = [(30_000_123, "SpamBot99", "[]"), (41_000_001, "normalci", '["subscriber"]'),
                     (41_000_002, "kanalbotu", '["bot"]')]
            for uid, name, badges in users:
                db.execute("INSERT INTO chat_users (user_id, username, first_seen, last_seen, messages, verified, badges) "
                           "VALUES (?,?,?,?,1,0,?)", (uid, name, t, t, badges))
            msgs = [("a1", 30_000_123, "ornekbet 5000 TL bonus googleden aratın 0532 123 45 67", t),
                    ("a2", 41_000_001, "selam SpamBot99 hoş geldin", t + 10),
                    ("a3", 41_000_001, "[emote:1:KEKW] [emote:2:KEKW]", t + 20),    # yalnız emote: alınmaz
                    ("a4", 41_000_002, "!komutlar", t + 30),                         # bot rozetli: alınmaz
                    ("a5", 41_000_001, "henüz iki gün geçmedi", t + 3 * 86400)]      # erken: sonraki tura kalır
            for mid, uid, text, at in msgs:
                db.execute("INSERT INTO chat_messages (message_id, broadcaster_id, user_id, content, created_at) "
                           "VALUES (?,?,?,?,?)", (mid, 999, uid, text, at))
            db.execute("INSERT INTO channel_bans (event_id, broadcaster_id, user_id, username, moderator_id, "
                       "moderator_name, reason, created_at) VALUES ('ab1', 999, 30000123, 'SpamBot99', 1, 'mod', "
                       "'Auto Ban: High-Risk Bot Ad', ?)", (t + 60,))

            self.assertEqual(app.anonymize_events(db, now=t + 4 * 86400), 2)
            self.assertEqual(app.anonymize_events(db, now=t + 4 * 86400), 0)   # her mesaj bir kez işlenir
            rows = [tuple(r) for r in db.execute(
                "SELECT text, nth, minutes_seen, badges, id_bucket, banned, ban_kind FROM chat_samples ORDER BY id")]
            self.assertEqual(rows, [
                ("ornekbet 5000 TL bonus googleden aratın <numara>", 1, 0, "[]", 3, 1, "spam"),
                ("selam <kullanici> hoş geldin", 1, 0, '["subscriber"]', 4, 0, None)])
            # Örnek tablosunda kişiyi ya da kanalı gösteren sütun yok.
            columns = {c[1] for c in db.execute("PRAGMA table_info(chat_samples)")}
            self.assertFalse(columns & {"user_id", "username", "broadcaster_id", "message_id", "created_at"})
            self.assertEqual(app.anonymize_events(db, now=t + 6 * 86400), 1)   # iki gün dolan mesaj da alınır
        finally:
            for sql in ("DELETE FROM chat_samples", "DELETE FROM sample_state", "DELETE FROM channel_bans WHERE event_id = 'ab1'",
                        "DELETE FROM chat_messages WHERE broadcaster_id = 999",
                        "DELETE FROM chat_users WHERE user_id IN (30000123, 41000001, 41000002)"):
                db.execute(sql)
            db.close()

    def test_stats_counters(self):
        """Günlük sayaçlar artar, ekip silinse de kalır; rapor aracı dönemleri ve değişimi hesaplar."""
        def stat(metric):
            db = app.connect()
            try:
                row = db.execute("SELECT value FROM daily_stats WHERE day = ? AND metric = ?",
                                 (app.stat_day(), metric)).fetchone()
                return row[0] if row else 0
            finally:
                db.close()

        before = {m: stat(m) for m in ("yeni_kullanici", "yeni_ekip", "ban", "ban_kaldirma", "silinen_ekip",
                                       "silinen_ban", "ekibe_katilim")}
        sahip = self.login(78)
        self.login(78)                                    # ikinci giriş yeni kullanıcı sayılmaz
        uye = self.login(79)
        _, team, _ = call(self.base, "POST", "/teams", sahip, {"name": "Sayac"})
        _, info, _ = call(self.base, "GET", f"/teams/{team['id']}", sahip)
        self.assertEqual(call(self.base, "POST", "/teams/join", uye, {"invite_code": info["invite_code"]})[0], 200)
        _, ban, _ = call(self.base, "POST", f"/teams/{team['id']}/bans", sahip, {"username": "trol"})
        self.assertEqual(call(self.base, "DELETE", f"/teams/{team['id']}/bans/{ban['id']}", sahip)[0], 200)
        self.assertEqual(call(self.base, "DELETE", f"/teams/{team['id']}", sahip)[0], 200)
        after = {m: stat(m) - v for m, v in before.items()}
        self.assertEqual(after, {"yeni_kullanici": 2, "yeni_ekip": 1, "ban": 1, "ban_kaldirma": 1,
                                 "silinen_ekip": 1, "silinen_ban": 1, "ekibe_katilim": 1})

        db = app.connect()
        try:
            app.snapshot_stats(db)
            self.assertEqual(db.execute("SELECT value FROM daily_stats WHERE day = ? AND metric = 'durum_ekip'",
                                        (app.stat_day(),)).fetchone()[0],
                             db.execute("SELECT COUNT(*) FROM teams").fetchone()[0])
        finally:
            db.close()

        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "istatistik", os.path.join(os.path.dirname(__file__), "..", "tools", "istatistik.py"))
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        import datetime as dt
        rows = {dt.date(2026, 11, 2): {"ban": 10, "durum_ekip": 20}, dt.date(2026, 11, 8): {"ban": 10, "durum_ekip": 21},
                dt.date(2026, 11, 9): {"ban": 30, "durum_ekip": 21}, dt.date(2026, 11, 15): {"durum_ekip": 25}}
        weeks = tool.summarize(rows, "hafta", 4, dt.date(2026, 11, 30))
        self.assertEqual([(w["toplam"]["ban"], w["durum"]["durum_ekip"]) for w in weeks], [(20, 21), (30, 25)])
        self.assertEqual(weeks[1]["degisim"]["ban"], 50.0)
        self.assertEqual(weeks[1]["degisim"]["durum_ekip"], 19.0)

    def test_autoban(self):
        """Kick'te bir kanalda atılan ban, ekibin diğer kanallarına izin veren üyenin yetkisiyle yayılır.

        Kapalı / önizleme / açık; bot banları, kaynak kanal seçimi, süreli banlar, döngü engeli ve fren.
        """
        sahip, mod, izleyici = self.login(80), self.login(84), self.login(85)
        _, team, _ = call(self.base, "POST", "/teams", sahip, {"name": "Oto"})
        tid = team["id"]
        for slug in ("kanal-bir", "kanal-iki", "kanal-uc"):
            self.assertEqual(call(self.base, "POST", f"/teams/{tid}/channels", sahip, {"slug": slug})[0], 200)
        code = call(self.base, "GET", f"/teams/{tid}", sahip)[1]["invite_code"]
        call(self.base, "POST", "/teams/join", mod, {"invite_code": code})
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/settings", sahip, {"join_role": "viewer"})[0], 200)
        call(self.base, "POST", f"/teams/{tid}/invite", sahip)
        code = call(self.base, "GET", f"/teams/{tid}", sahip)[1]["invite_code"]
        call(self.base, "POST", "/teams/join", izleyici, {"invite_code": code})
        settings = lambda token, body: call(self.base, "POST", f"/teams/{tid}/settings", token, body)[0]
        info = lambda: call(self.base, "GET", f"/teams/{tid}", sahip)[1]

        def ban_event(channel, target, eid, moderator=(555, "dis-mod"), expires=None, reason="spam", bot=False):
            mod_obj = {"user_id": moderator[0], "username": moderator[1]}
            if bot:
                mod_obj["identity"] = {"badges": [{"text": "Bot", "type": "bot"}]}
            return self.webhook("moderation.banned", {
                "broadcaster": {"user_id": channel, "username": USERS[channel]},
                "moderator": mod_obj,
                "banned_user": {"user_id": target, "username": USERS[target]},
                "metadata": {"reason": reason, "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                             "expires_at": expires}}, eid)

        def drain():
            self.assertTrue(app.flush_events())
            while app.process_autoban():
                pass

        def jobs(status=None):
            db = app.connect()
            try:
                sql = "SELECT target_id, status, detail FROM autoban_jobs WHERE team_id = ?"
                args = [tid]
                if status:
                    sql += " AND status = ?"
                    args.append(status)
                return [tuple(r) for r in db.execute(sql + " ORDER BY id", args)]
            finally:
                db.close()

        # Yetkiler: yalnızca sahip ayar değiştirir; izleyici izin veremez; geçersiz değerler reddedilir.
        self.assertEqual(settings(mod, {"autoban_mode": "on"}), 403)
        self.assertEqual(settings(sahip, {"autoban_mode": "acik"}), 400)
        self.assertEqual(settings(sahip, {"autoban_sources": ["kanal-bir"]}), 400)
        self.assertEqual(call(self.base, "POST", f"/teams/{tid}/autoban-lend", izleyici, {"lend": True})[0], 403)
        self.assertEqual(call(self.base, "GET", f"/teams/{tid}/autoban/preview", izleyici)[0], 403)
        # Yeni ekipte açık başlar; yetkisini açan üye yokken hiçbir ban yayılmaz.
        self.assertEqual((info()["autoban_mode"], info()["autoban_helpers"]), ("on", 0))
        self.assertEqual(settings(sahip, {"autoban_mode": "off"}), 200)
        self.assertEqual(info()["autoban_mode"], "off")

        app.PUBLIC_KEY.update(key=None, fetched=0)
        app.CFG["collect_events"] = True
        try:
            # Kapalıyken hiçbir şey kaydedilmez.
            self.assertEqual(ban_event(81, 86, "o0"), 200)
            drain()
            self.assertEqual(jobs(), [])

            # Önizleme: kaydedilir, Kick'e hiçbir istek gitmez; listede hangi kanallara yayılacağı görünür.
            self.assertEqual(settings(sahip, {"autoban_mode": "preview"}), 200)
            self.assertEqual(ban_event(81, 86, "o1"), 200)
            drain()
            self.assertEqual(jobs(), [(86, "preview", "")])
            self.assertFalse({(80, 86), (82, 86), (83, 86)} & BANNED)
            self.assertEqual(info()["autoban_preview_7d"], 1)
            item = call(self.base, "GET", f"/teams/{tid}/autoban/preview", mod)[1]["items"][0]
            self.assertEqual((item["target_name"], item["source"], item["moderator"], item["channels"]),
                             ("hedef-oto-1", "kanal-bir", "dis-mod", ["kanal-iki", "kanal-uc", "sahip-oto"]))

            # Bot ve araç banları varsayılan olarak yayılmaz (Kick bot rozeti ya da bilinen araç gerekçesi).
            self.assertEqual(ban_event(81, 89, "o2", bot=True), 200)
            self.assertEqual(ban_event(81, 89, "o3", moderator=(556, "MissXss")), 200)
            self.assertEqual(ban_event(81, 89, "o4", reason="Cross-Ban. Automated by Mo'Kick."), 200)
            drain()
            self.assertEqual(len(jobs()), 1)

            # Tek tıkla açma: sahip açarken kendi yetkisinin kullanılmasına da izin verir.
            self.assertEqual(settings(sahip, {"autoban_mode": "on", "lend_self": True}), 200)
            self.assertEqual((info()["autoban_mode"], info()["autoban_lend"], info()["autoban_helpers"]), ("on", True, 1))

            # Ekipte olmayan bir moderatörün (dis-mod) banı varsayılan olarak yayılmaz, yalnızca listelenir.
            # Ayarı yalnızca sahip açabilir; açılınca yayılır.
            self.assertFalse(info()["autoban_outsiders"])
            self.assertEqual(ban_event(81, 87, "o5a"), 200)
            drain()
            self.assertEqual(jobs()[-1][:2], (87, "preview"))
            self.assertFalse({(80, 87), (82, 87), (83, 87)} & BANNED)
            self.assertEqual(settings(mod, {"autoban_outsiders": True}), 403)
            self.assertEqual(settings(sahip, {"autoban_outsiders": "evet"}), 400)
            self.assertEqual(settings(sahip, {"autoban_outsiders": True}), 200)
            self.assertTrue(info()["autoban_outsiders"])
            self.assertEqual(ban_event(81, 87, "o5"), 200)
            drain()
            self.assertEqual(jobs()[-1][:2], (87, "done"))
            self.assertTrue({(80, 87), (82, 87), (83, 87)} <= BANNED)
            self.assertNotIn((81, 87), BANNED)     # kaynakta Kick zaten banladı; yeniden istek gitmez
            ban = next(b for b in call(self.base, "GET", f"/teams/{tid}/bans", sahip)[1]["bans"]
                       if b["target_name"] == "hedef-oto-2")
            self.assertEqual(ban["auto_source"], "kanal-bir")
            self.assertTrue(ban["reason"].startswith("Çapraz ban (kanal-bir, dis-mod): spam"))
            self.assertEqual({r["slug"]: r["status"] for r in ban["results"]},
                             {"sahip-oto": "ok", "kanal-bir": "ok", "kanal-iki": "ok", "kanal-uc": "ok"})

            # Döngü engeli: Magnetosphere'in attığı ban Kick'ten geri gelir, yeniden yayılmaz.
            count = len(jobs())
            self.assertEqual(ban_event(82, 87, "o6", moderator=(80, "sahip-oto")), 200)
            drain()
            self.assertEqual(len(jobs()), count)

            # Süreli uzaklaştırma varsayılan olarak yayılmaz; ayar açılınca süresiyle yayılır.
            later = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 600))
            self.assertEqual(ban_event(81, 88, "o7", expires=later), 200)
            drain()
            self.assertEqual(len(jobs()), count)
            self.assertEqual(settings(sahip, {"autoban_timeouts": True}), 200)
            self.assertEqual(ban_event(81, 88, "o8", expires=later), 200)
            drain()
            self.assertEqual(jobs()[-1][:2], (88, "done"))
            timed = next(b for b in call(self.base, "GET", f"/teams/{tid}/bans", sahip)[1]["bans"]
                         if b["target_name"] == "hedef-oto-3")
            self.assertEqual(timed["duration"], 10)

            # Kaynak kanal seçimi: yalnızca seçilen kanallardaki banlar yayılır.
            self.assertEqual(settings(sahip, {"autoban_sources": [82]}), 200)
            self.assertEqual(info()["autoban_sources"], [82])
            count = len(jobs())
            self.assertEqual(ban_event(81, 89, "o9"), 200)
            drain()
            self.assertEqual(len(jobs()), count)
            self.assertEqual(settings(sahip, {"autoban_sources": None}), 200)

            # Banı ekipteki bir mod attı ama otomatik banlarda yetkisini açmadı: onun adına iş yapılmaz,
            # yayma yalnızca izin veren üyenin (sahip) yetkisiyle olur ve kayıt onun adına düşer.
            self.assertEqual(ban_event(81, 89, "o9b", moderator=(84, "mod-oto")), 200)
            drain()
            self.assertEqual(jobs()[-1][:2], (89, "done"))
            by_mod = next(b for b in call(self.base, "GET", f"/teams/{tid}/bans", sahip)[1]["bans"]
                          if b["target_name"] == "hedef-oto-4")
            self.assertEqual(by_mod["created_by_id"], 80)

            # Ekip üyesi banlanamaz (korunur).
            self.assertEqual(ban_event(81, 84, "o10"), 200)
            drain()
            self.assertEqual(jobs()[-1][:2], (84, "skipped"))

            # Fren: tek bir moderatörden kısa sürede çok ban gelirse yayma önizlemeye döner, uyarı görünür.
            limit = app.AUTOBAN_MOD_BURST
            db = app.connect()     # fren aynı moderatörün (dis-mod) son 5 dakikadaki işlerini sayar
            from_mod = db.execute("SELECT COUNT(*) FROM autoban_jobs WHERE team_id = ? AND moderator_id = 555 "
                                  "AND status != 'preview'", (tid,)).fetchone()[0]
            db.close()
            app.AUTOBAN_MOD_BURST = from_mod + 1
            try:
                self.assertEqual(ban_event(81, 89, "o11"), 200)
                self.assertEqual(ban_event(81, 95, "o12"), 200)
                drain()
            finally:
                app.AUTOBAN_MOD_BURST = limit
            state = info()
            self.assertEqual(state["autoban_mode"], "preview")
            self.assertTrue(state["autoban_paused_at"])
            self.assertEqual(jobs()[-1][:2], (95, "preview"))
            self.assertNotIn((82, 95), BANNED)
            self.assertEqual(settings(sahip, {"autoban_mode": "on"}), 200)
            self.assertIsNone(info()["autoban_paused_at"])

            # Olay toplamayı kapatmak otomatik çapraz banı da kapatır.
            self.assertEqual(settings(sahip, {"collect": False}), 200)
            self.assertEqual(info()["autoban_mode"], "off")
        finally:
            app.CFG["collect_events"] = False
            call(self.base, "DELETE", f"/teams/{tid}", sahip)
            app.flush_events()
            db = app.connect()
            db.execute("DELETE FROM channel_bans WHERE broadcaster_id IN (80, 81, 82, 83)")
            db.close()
            for key in [k for k in BANNED if k[0] in (80, 81, 82, 83)]:
                BANNED.discard(key)

    def test_karma_bicim_ve_katmanlar(self):
        """Biçim spamı kodla bulunur; katmanlar etiket başına eşikle çalışır."""
        k = app.karma
        self.assertEqual(k.bicim_seviyesi("abi bu maç çok iyi gidiyor"), 0)
        self.assertEqual(k.bicim_seviyesi("GOL GOL GOL HARIKA OYNADIN KANKA"), 1)
        self.assertEqual(k.bicim_seviyesi("GG"), 0)                                   # kısa büyük harf sorun değil
        self.assertEqual(k.bicim_seviyesi("basmayinnnnnnnnnnnnn"), 1)
        self.assertEqual(k.bicim_seviyesi("[emote:1:a] " * 8), 1)
        self.assertEqual(k.bicim_seviyesi("[emote:1:a] " * 3 + "güzel"), 0)
        self.assertEqual(k.bicim_seviyesi("z̶̷a̸̹l̺̻go"), 2)
        self.assertEqual(k.bicim_seviyesi("!!!!!!!!!!????????........"), 1)
        # Trol yalnızca koddan gelir: Haiku'nun trol etiketi düşer, tekrar seli ve sembol resmi trol 1 olur.
        self.assertEqual(k.kod_etiketleri("BASMAYIN BASMAYIN BASMAYIN", ["trol_provokasyon"], {"trol_provokasyon": 2}),
                         (["bicim_spami"], {"bicim_spami": 1}))
        self.assertEqual(k.kod_etiketleri("sakin mesaj", ["nefret"], {"nefret": 1}), (["nefret"], {"nefret": 1}))
        self.assertTrue(k.tekrar_seli("havuza atla " * 10))
        self.assertTrue(k.tekrar_seli("⣿⣀" * 8))
        self.assertFalse(k.tekrar_seli("gol gol gol"))
        self.assertFalse(k.tekrar_seli("abi" + "i" * 60))                       # harf uzatma sel değil
        self.assertFalse(k.tekrar_seli("ha" * 30))
        self.assertTrue(k.tekrar_seli("zıpla" * 10))
        self.assertFalse(k.tekrar_seli("abi bu araba çok hızlı gidiyor ama virajda biraz zorlanıyor sanki"))
        self.assertEqual(k.kod_etiketleri("uyu " * 9, [], {})[1], {"trol_provokasyon": 1})
        # Hedefli hakaret yoksa nefret/cinsel hafif kalır; birine yönelikse seviyesi korunur.
        self.assertEqual(k.kod_etiketleri("x", [], {"nefret": 2, "cinsel": 3})[1], {"nefret": 1, "cinsel": 1})
        sev = {"nefret": 2, "hedefli_hakaret": 2}
        self.assertEqual(k.kod_etiketleri("x", list(sev), sev)[1], sev)
        # Sohbette olmayan bilinen ada yönelik hedefli hakaret düşer; birine seslenilen mesajda kalır.
        eski = (k.on_suzgec.HEDEF_DISI, k.on_suzgec.TROL_KOPYA)
        try:
            k.on_suzgec.HEDEF_DISI = k.on_suzgec._k("oyuncux")
            k.on_suzgec.TROL_KOPYA = k.on_suzgec._k("tek izleyicin")
            sev = {"hedefli_hakaret": 1, "kufur_argo": 1}
            self.assertEqual(k.kod_etiketleri("oyuncux çöpsün aq", list(sev), sev)[1], {"kufur_argo": 1})
            self.assertEqual(k.kod_etiketleri("@ali oyuncux gibisin aq", list(sev), sev)[1], sev)
            self.assertEqual(k.kod_etiketleri("ben senin tek izleyicinim", [], {})[1], {"trol_provokasyon": 1})
        finally:
            k.on_suzgec.HEDEF_DISI, k.on_suzgec.TROL_KOPYA = eski
        # Katmanlar: aynı etiket seviyesine göre bir katmanda görünür, ötekinde görünmez.
        self.assertFalse(k.katmanda(["cinsel"], 2, {"cinsel": 1}))
        self.assertTrue(k.katmanda(["cinsel"], 4, {"cinsel": 1}))
        self.assertTrue(k.katmanda(["nefret"], 3, {"nefret": 1}))
        self.assertFalse(k.katmanda(["kufur_argo"], 4, {"kufur_argo": 2}))
        self.assertTrue(k.katmanda(["kufur_argo"], 5, {"kufur_argo": 1}))
        self.assertTrue(k.katmanda(["spam_reklam"], 1))                           # seviyesiz eski kayıt
        self.assertFalse(any(k.katmanda(["bicim_spami"], n, {"bicim_spami": 2}) for n in k.KATMANLAR))
        self.assertEqual(k.isaretli({"nefret": 2, "cinsel": 1}, {"nefret": 1, "cinsel": 2}), ["nefret"])
        self.assertEqual(k.esikleri_dogrula({"nefret": 1, "cinsel": 5, "yok": 1, "spam_reklam": True, "kufur_argo": 2}),
                         {"nefret": 1, "kufur_argo": 2})
        self.assertEqual(k.esikleri_dogrula("bozuk"), {})
        # Kanal ayarı: katman + etiket başına eşik; 0 o etiketi hiç göstermez.
        self.assertEqual(k.esikleri_dogrula({"nefret": 0}), {"nefret": 0})
        self.assertEqual(k.kanal_esikleri(), k.KATMANLAR[3][1])
        self.assertEqual(k.kanal_esikleri(9), k.KATMANLAR[3][1])
        self.assertEqual(k.kanal_esikleri(0), {})
        esik = k.kanal_esikleri(3, {"nefret": 2, "cinsel": 0, "kufur_argo": 1})
        self.assertEqual((esik["nefret"], "cinsel" in esik, esik["kufur_argo"]), (2, False, 1))
        self.assertEqual(k.isaretli({"nefret": 1, "cinsel": 3, "kufur_argo": 1}, esik), ["kufur_argo"])
        self.assertEqual(k.KATMANLAR[3][1]["nefret"], 1)                             # katmanın kendisi değişmez

        # Aday olmayan biçim spamı Haiku'ya gitmeden etiketli kaydedilir.
        kanal, now = 9002, int(time.time())
        app.CFG.update(karma="golge")
        app.KARMA_IZ = app.davranis.Izleyici()
        db = app.connect()
        try:
            with app.transaction(db):
                for mid, text in (("b1", "GEEELLLL HARİKA OYNADIN KANKAAA"), ("b2", "harika oynadın kanka"),
                                  ("b3", "zıpla zıpla " * 6)):
                    app.store_chat(db, {"message_id": mid, "content": text,
                                        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
                                        "broadcaster": {"user_id": kanal, "username": "kanal-bicim",
                                                        "channel_slug": "kanal-bicim"},
                                        "sender": {"user_id": 9_200_001, "username": "izleyici", "is_verified": False,
                                                   "identity": {"badges": []}}}, now, {kanal})
            kayit = db.execute("SELECT message_id, durum, etiketler, seviyeler FROM karma_kayit WHERE broadcaster_id = ? "
                               "ORDER BY message_id", (kanal,)).fetchall()
            self.assertEqual([tuple(r) for r in kayit],
                             [("b1", "tamam", '["bicim_spami"]', '{"bicim_spami": 1}'),
                              ("b3", "tamam", '["trol_provokasyon"]', '{"trol_provokasyon": 1}')])
            app.forget_chatter(db, 9_200_001)
            self.assertIsNone(db.execute("SELECT 1 FROM karma_kayit WHERE broadcaster_id = ?", (kanal,)).fetchone())

            # Denetimi kapatılmış kanalın mesajı saklanır ama incelenmez; açık kanal etkilenmez.
            with app.transaction(db):
                db.execute("INSERT INTO teams (id, name, owner_id, invite_code) SELECT 9100, 'k', MIN(id), 'k-9100' FROM users")
                db.execute("INSERT INTO channels (team_id, broadcaster_id, slug, karma_katman) VALUES (9100, ?, 'kapali', 0)",
                           (kanal,))
                db.execute("INSERT INTO channels (team_id, broadcaster_id, slug) VALUES (9100, 9003, 'acik')")
            app.CFG["karma_ekipler"] = {9100}
            self.assertEqual(app.karma_kapali(db), {kanal})
            with app.transaction(db):
                app.store_chat(db, {"message_id": "b4", "content": "zıpla zıpla " * 6,
                                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
                                    "broadcaster": {"user_id": kanal, "username": "kanal-bicim", "channel_slug": "kanal-bicim"},
                                    "sender": {"user_id": 9_200_002, "username": "izleyici2", "is_verified": False,
                                               "identity": {"badges": []}}}, now, {kanal}, app.karma_kapali(db))
            self.assertIsNotNone(db.execute("SELECT 1 FROM chat_messages WHERE message_id = 'b4'").fetchone())
            self.assertIsNone(db.execute("SELECT 1 FROM karma_kayit WHERE message_id = 'b4'").fetchone())
            app.CFG["karma_ekipler"] = set()
            self.assertEqual(app.karma_kapali(db), set())
            with app.transaction(db):
                db.execute("DELETE FROM channels WHERE team_id = 9100")
                db.execute("DELETE FROM teams WHERE id = 9100")
                app.forget_chatter(db, 9_200_002)
        finally:
            app.CFG["karma"] = ""
            app.CFG["karma_ekipler"] = set()
            db.close()

    def test_karma_yanlis_alarm_kurallari(self):
        """Orta güvenli reklam tahmini düşer, düşük güvenli kalır; tek kelimelik komut spam adayı olmaz."""
        self.assertEqual(app.karma.etiketle(["spam_reklam"], "deneme", {"spam"}, 10), ["spam_reklam"])
        self.assertEqual(app.karma.etiketle(["spam_reklam", "dolandiricilik", "kufur_argo"], "deneme",
                                            {"spam", "kufur"}, 45), ["kufur_argo"])
        self.assertEqual(app.karma.etiketle(["dolandiricilik"], "deneme", {"spam"}), ["dolandiricilik"])
        # Seviyeler: etiketle aynı sırada gelir; eksik olan orta sayılır, sınır dışı olan kırpılır.
        self.assertEqual(app.karma.seviyele(["cinsel", "kufur_argo"], [1, 3], ["cinsel", "kufur_argo"]),
                         {"cinsel": 1, "kufur_argo": 2})
        self.assertEqual(app.karma.seviyele(["dolandiricilik", "nefret"], [1], ["dolandiricilik", "nefret"]),
                         {"dolandiricilik": 3, "nefret": 2})
        self.assertEqual(app.karma.seviyele(["hedefli_hakaret"], "bozuk", ["hedefli_hakaret"]), {"hedefli_hakaret": 2})
        self.assertEqual(app.karma.seviyele(["spam_reklam"], [3], []), {})
        self.assertEqual(app.karma.seviyele(["cinsel", "nefret"], [2, 3], ["cinsel", "nefret"], {"cinsel", "nefret"}),
                         {"cinsel": 1, "nefret": 1})
        self.assertEqual(app.karma.seviyele(["cinsel"], [2], ["cinsel"], {"cinsel", "hedef"}), {"cinsel": 2})
        # Kick'in yıldızla gizlediği küfür, kelime listesine takılmasa da küfür adayıdır.
        self.assertIn("kufur", app.on_suzgec.aday_gruplari("bu lavuk senin soyunu ***** ne boka"))
        self.assertNotIn("kufur", app.on_suzgec.aday_gruplari("puan ** verdim"))
        self.assertIn("hedef", app.on_suzgec.aday_gruplari("@ali ***** oyna"))
        self.assertEqual(app.on_suzgec.aday_gruplari("@ali naber"), set())
        self.assertTrue(app.on_suzgec.KOMUT.fullmatch("!followage"))
        self.assertTrue(app.on_suzgec.KOMUT.fullmatch(" !youtube "))
        self.assertFalse(app.on_suzgec.KOMUT.fullmatch("!followage bonus"))
        self.assertNotIn("spam", app.on_suzgec.aday_gruplari("!bonus"))

    def test_locked_database_keeps_events(self):
        """Veritabanı kilitliyken gelen olaylar hemen kabul edilir ve kilit kalkınca eksiksiz yazılır."""
        sahip = self.login(77)
        _, team, _ = call(self.base, "POST", "/teams", sahip, {"name": "Kilit"})
        app.PUBLIC_KEY.update(key=None, fetched=0)
        app.CFG["collect_events"] = True
        blocker = sqlite3.connect(app.CFG["db"], isolation_level=None)
        try:
            self.assertEqual(self.webhook("chat.message.sent", self.chat_event(77, "k-isin", "isinma"), "k-isin"), 200)
            self.assertTrue(app.flush_events())
            blocker.execute("BEGIN IMMEDIATE")          # başka bir yazıcı kilidi tutuyor (ör. disk takıldı)
            total, results, slowest = 300, [], []

            def send(start):
                for i in range(start, start + 50):
                    began = time.monotonic()
                    results.append(self.webhook("chat.message.sent", self.chat_event(77, f"k{i}", f"mesaj {i}",
                                                                                       sender=9000 + i % 40), f"k{i}"))
                    slowest.append(time.monotonic() - began)
            threads = [threading.Thread(target=send, args=(n,)) for n in range(0, total, 50)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            # Kilit sürerken bütün istekler kabul edildi ve hiçbiri veritabanını beklemedi.
            self.assertEqual(results.count(200), total)
            self.assertLess(max(slowest), 5)
            self.assertFalse(app.flush_events(timeout=0.5))     # hâlâ kilitli: olaylar bellekte bekliyor
            blocker.execute("ROLLBACK")
            self.assertTrue(app.flush_events(timeout=60))
            db = app.connect()
            try:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM chat_messages WHERE message_id LIKE 'k%' "
                                            "AND broadcaster_id = 77").fetchone()[0], total + 1)
                self.assertEqual(db.execute("SELECT SUM(messages) FROM chat_user_channels WHERE broadcaster_id = 77")
                                 .fetchone()[0], total + 1)
            finally:
                db.close()
        finally:
            app.CFG["collect_events"] = False
            blocker.close()
            call(self.base, "POST", f"/teams/{team['id']}/settings", sahip, {"collect": False})
            db = app.connect()
            app.prune_events(db)
            db.close()

    @staticmethod
    def chat_event(channel, message_id, content, sender=555, when="2026-11-29T20:15:02Z"):
        return {"message_id": message_id, "content": content, "created_at": when,
                "broadcaster": {"user_id": channel, "username": USERS.get(channel, "x"), "channel_slug": "x"},
                "sender": {"user_id": sender, "username": f"yazan{sender}", "is_verified": False,
                           "identity": {"username_color": "#fff", "badges": []}}}

    def test_kick_events(self):
        sahip = self.login(75)
        kapali = self.login(76)
        _, team, _ = call(self.base, "POST", "/teams", sahip, {"name": "Olaylar"})
        _, off, _ = call(self.base, "POST", "/teams", kapali, {"name": "Toplamasin"})
        self.assertTrue(call(self.base, "GET", f"/teams/{team['id']}", sahip)[1]["collect"])
        # Toplamayı ekip sahibi kapatabilir; kapalı ekibin kanalı (76) abone listesine girmez.
        self.assertEqual(call(self.base, "POST", f"/teams/{off['id']}/settings", kapali, {"collect": "hayir"})[0], 400)
        self.assertEqual(call(self.base, "POST", f"/teams/{off['id']}/settings", kapali, {"collect": False})[0], 200)
        self.assertFalse(call(self.base, "GET", f"/teams/{off['id']}", kapali)[1]["collect"])

        def chat(channel, message_id, content, sender=555, when="2026-11-29T20:15:02Z"):
            return {"message_id": message_id, "content": content, "created_at": when,
                    "broadcaster": {"user_id": channel, "username": USERS.get(channel, "x"), "channel_slug": "x"},
                    "sender": {"user_id": sender, "username": "trol123", "is_verified": False,
                               "identity": {"username_color": "#fff",
                                            "badges": [{"text": "Abone", "type": "subscriber"}]}}}

        def rows(sql, *args):
            self.assertTrue(app.flush_events())    # olaylar arka planda yazılır; önce bitmesi beklenir
            db = app.connect()
            try:
                return [tuple(r) for r in db.execute(sql, args)]
            finally:
                db.close()

        def run(*steps):
            db = app.connect()
            try:
                for step in steps:
                    step(db)
            finally:
                db.close()

        def mine():
            """Bu testin kanallarına (75, 76 ve listede olmayan 999) ait abonelikler."""
            return sorted((v["broadcaster_user_id"], v["event"]) for v in SUBS.values()
                          if v["broadcaster_user_id"] in (75, 76, 999))

        app.PUBLIC_KEY.update(key=None, fetched=0)
        app.APP_TOKEN.update(token="", expires=0)
        SUBS.clear()
        SUBS["eski"] = {"broadcaster_user_id": 999, "event": "chat.message.sent"}
        try:
            # Toplama kapalıyken Kick'e 200 dönülür ama hiçbir şey yazılmaz.
            self.assertEqual(self.webhook("chat.message.sent", chat(75, "m0", "selam"), "e0"), 200)
            self.assertEqual(rows("SELECT COUNT(*) FROM chat_messages"), [(0,)])
            app.CFG["collect_events"] = True

            # Abonelikler ekiplerin kanallarına eşitlenir: listede olmayan kanalın aboneliği kapanır.
            run(app.sync_subscriptions)
            self.assertEqual(mine(), [(75, "chat.message.sent"), (75, "moderation.banned")])
            count = len(SUBS)
            run(app.sync_subscriptions)    # ikinci eşitleme bir şey değiştirmez
            self.assertEqual(len(SUBS), count)

            self.assertEqual(self.webhook("chat.message.sent", chat(75, "m1", "bedava coin link.xyz"), "e1"), 200)
            # Aynı mesaj tekrar gelirse sayılmaz; imzası tutmayan, eski ya da toplanmayan kanaldan gelen yazılmaz.
            self.assertEqual(self.webhook("chat.message.sent", chat(75, "m1", "bedava coin link.xyz"), "e1"), 200)
            self.assertEqual(self.webhook("chat.message.sent", chat(75, "m2", "sahte"), "e2",
                                          signature=base64.b64encode(b"x" * 256).decode()), 401)
            self.assertEqual(self.webhook("chat.message.sent", chat(75, "m3", "eski"), "e3",
                                          sent="2020-01-01T00:00:00Z"), 400)
            self.assertEqual(self.webhook("chat.message.sent", chat(76, "m4", "kapali ekip"), "e4"), 200)
            self.assertEqual(self.webhook("chat.message.sent",
                                          chat(75, "m5", "ikinci", when="2026-11-29T20:16:00Z"), "e5"), 200)
            self.assertEqual(rows("SELECT message_id, broadcaster_id, user_id FROM chat_messages ORDER BY message_id"),
                             [("m1", 75, 555), ("m5", 75, 555)])
            first = app.parse_time("2026-11-29T20:15:02Z")
            self.assertEqual(rows("SELECT username, first_seen, messages, badges FROM chat_users"),
                             [("trol123", first, 2, '["subscriber"]')])
            self.assertEqual(rows("SELECT broadcaster_id, messages FROM chat_user_channels"), [(75, 2)])

            ban = {"broadcaster": {"user_id": 75, "username": "sahip-e"},
                   "moderator": {"user_id": 75, "username": "sahip-e"},
                   "banned_user": {"user_id": 555, "username": "trol123"},
                   "metadata": {"reason": "spam", "created_at": "2026-11-29T20:17:00Z", "expires_at": None}}
            self.assertEqual(self.webhook("moderation.banned", ban, "b1"), 200)
            self.assertEqual(self.webhook("moderation.banned", ban, "b1"), 200)
            self.assertEqual(rows("SELECT broadcaster_id, user_id, moderator_name, reason, expires_at FROM channel_bans"),
                             [(75, 555, "sahip-e", "spam", None)])
            # Banlayan moderatör hesabını silerse ban kanalın geçmişinde kalır, kimliği ve adı silinir.
            run(lambda db: app.forget_chatter(db, 75))
            self.assertEqual(rows("SELECT user_id, moderator_id, moderator_name FROM channel_bans"), [(555, None, None)])

            # Süresi dolan mesaj silinir, kullanıcı özeti kalır.
            run(lambda db: app.prune_events(db, now=first + app.CFG["chat_retention_days"] * 86400 + 30))
            self.assertEqual(rows("SELECT message_id FROM chat_messages"), [("m5",)])
            self.assertEqual(rows("SELECT COUNT(*) FROM chat_users"), [(1,)])

            # Sohbet toplama kapalıyken: sohbet aboneliği kapanır, gelen mesaj yazılmaz, ban olayı yazılır;
            # daha önce toplanan mesaj ve kullanıcı özeti saklama süresi dolunca silinir.
            app.CFG["collect_chat"] = False
            run(app.sync_subscriptions)
            self.assertEqual(mine(), [(75, "moderation.banned")])
            self.assertEqual(self.webhook("chat.message.sent", chat(75, "m6", "yazilmaz"), "e6"), 200)
            self.assertEqual(rows("SELECT message_id FROM chat_messages"), [("m5",)])
            ban2 = dict(ban, banned_user={"user_id": 556, "username": "baska"})
            self.assertEqual(self.webhook("moderation.banned", ban2, "b2"), 200)
            self.assertEqual(rows("SELECT COUNT(*) FROM channel_bans"), [(2,)])
            run(lambda db: app.prune_events(db, now=first + app.CFG["chat_retention_days"] * 86400 + 90))
            for table in ("chat_messages", "chat_user_channels", "chat_users"):
                self.assertEqual(rows(f"SELECT COUNT(*) FROM {table}"), [(0,)], table)
            self.assertEqual(rows("SELECT COUNT(*) FROM channel_bans"), [(2,)])
            app.CFG["collect_chat"] = True
            run(app.sync_subscriptions)
            self.assertEqual(mine(), [(75, "chat.message.sent"), (75, "moderation.banned")])

            # Ekip toplamayı kapatınca kanalın bütün verisi silinir ve aboneliği kapanır.
            self.assertEqual(call(self.base, "POST", f"/teams/{team['id']}/settings", sahip, {"collect": False})[0], 200)
            run(app.prune_events, app.sync_subscriptions)
            for table in ("chat_messages", "chat_user_channels", "chat_users", "channel_bans"):
                self.assertEqual(rows(f"SELECT COUNT(*) FROM {table}"), [(0,)], table)
            self.assertEqual(mine(), [])
        finally:
            app.CFG["collect_events"] = False
            app.CFG["collect_chat"] = True
            SUBS.clear()


class VerifyToolTest(unittest.TestCase):
    """tools/sifreleme_dogrula.py: düz metin tokenı, yedekteki kopyayı ve anahtarın sızmasını yakalar."""

    def run_tool(self, server, *extra):
        import contextlib
        import importlib.util
        import io
        spec = importlib.util.spec_from_file_location(
            "sifreleme_dogrula", os.path.join(os.path.dirname(__file__), "..", "tools", "sifreleme_dogrula.py"))
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tool.main(["--sunucu", server, "--servis", "", *extra])
        return code, out.getvalue()

    def test_verify_tool(self):
        import gzip
        key = Fernet.generate_key().decode()
        seal = lambda value: "enc:" + Fernet(key.encode()).encrypt(value.encode()).decode()
        with tempfile.TemporaryDirectory() as tmp:
            server, backups = os.path.join(tmp, "server"), os.path.join(tmp, "backups")
            os.makedirs(server)
            os.makedirs(backups)
            with open(os.path.join(server, ".env"), "w", encoding="utf-8") as f:
                f.write(f"# yorum\nTOKEN_ENCRYPTION_KEY={key}\n")
            with open(os.path.join(server, "app.py"), "w", encoding="utf-8") as f:
                f.write('VERSION = "9.9.9"\n')

            def make_db(path, rows):
                db = sqlite3.connect(path)
                db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT, access_token TEXT, "
                           "refresh_token TEXT, expires_at INTEGER)")
                db.executemany("INSERT INTO users (access_token, refresh_token) VALUES (?, ?)", rows)
                db.commit()
                db.close()

            make_db(os.path.join(server, "crossban.db"), [(seal("gizli-a"), seal("gizli-r")), ("", "")])
            old = os.path.join(backups, "crossban-eski.db")
            make_db(old, [(seal("x"), seal("y"))])
            with open(old, "rb") as src, gzip.open(old + ".gz", "wb") as dst:
                dst.write(src.read())
            os.remove(old)

            # Her şey şifreli: başarılı, çıktıda hiçbir gizli değer yok.
            env = {k: os.environ.pop(k) for k in ("TOKEN_ENCRYPTION_KEY", "DB_PATH") if k in os.environ}
            try:
                code, out = self.run_tool(server, "--yedek", backups)
                self.assertEqual(code, 0, out)
                self.assertIn("Anahtarla çözülebilen:         1/1", out)
                self.assertIn("1 şifreli, 0 düz metin", out)
                for secret in (key, "gizli-a", "gizli-r"):
                    self.assertNotIn(secret, out)
                _, raw = self.run_tool(server, "--yedek", backups, "--json")
                report = json.loads(raw)
                self.assertEqual(report["sunucu_surumu"], "9.9.9")
                columns = report["canli_veritabani"].pop("sutunlar")
                self.assertEqual(report["canli_veritabani"],
                                 {"kullanici": 2, "sifreli": 1, "duz_metin": 0, "bos": 1, "cozulebilen": 1})
                # access_token ve refresh_token ayrı ayrı sayılır ve ayrı ayrı çözülür.
                self.assertEqual(columns, {c: {"sifreli": 1, "duz_metin": 0, "bos": 1, "cozulebilen": 1}
                                           for c in ("access_token", "refresh_token")})

                # Yedekte düz metin token ve anahtarın kopyası yakalanır.
                make_db(os.path.join(backups, "crossban-duz.db"), [("duz-access", "duz-refresh")])
                with open(os.path.join(backups, "env-yedegi.gz"), "wb") as f:
                    f.write(gzip.compress(f"TOKEN_ENCRYPTION_KEY={key}".encode()))
                code, out = self.run_tool(server, "--yedek", backups, "--json")
                report = json.loads(out)
                self.assertEqual(code, 1)
                self.assertEqual({y["dosya"]: y["duz_metin"] for y in report["yedekler"]},
                                 {"crossban-eski.db.gz": 0, "crossban-duz.db": 1})
                self.assertEqual(report["yedeklerde_anahtar_kopyasi"], 1)
                self.assertNotIn("duz-access", out)

                # Yalnızca refresh_token düz metin kalmışsa da yakalanır.
                make_db(os.path.join(server, "crossban.db.yeni"), [(seal("a"), "duz-refresh")])
                os.replace(os.path.join(server, "crossban.db.yeni"), os.path.join(server, "crossban.db"))
                code, out = self.run_tool(server, "--json")
                columns = json.loads(out)["canli_veritabani"]["sutunlar"]
                self.assertEqual(code, 1)
                self.assertEqual((columns["access_token"]["duz_metin"], columns["refresh_token"]["duz_metin"]), (0, 1))
                make_db(os.path.join(server, "crossban.db.yeni"), [(seal("gizli-a"), seal("gizli-r"))])
                os.replace(os.path.join(server, "crossban.db.yeni"), os.path.join(server, "crossban.db"))

                # Başka anahtarla şifrelenmiş token çözülemez; anahtarsız sunucu başarısız sayılır.
                with open(os.path.join(server, ".env"), "w", encoding="utf-8") as f:
                    f.write(f"TOKEN_ENCRYPTION_KEY={Fernet.generate_key().decode()}\n")
                code, out = self.run_tool(server)
                self.assertEqual(code, 1)
                self.assertIn("Anahtarla çözülebilen:         0/1", out)
                self.assertRegex(out, r"access_token:\s+1 / 0 / 0 / 0")
                with open(os.path.join(server, ".env"), "w", encoding="utf-8") as f:
                    f.write("TOKEN_ENCRYPTION_KEY=\n")
                code, out = self.run_tool(server)
                self.assertEqual(code, 1)
                self.assertIn("Geçerli Fernet anahtarı:         HAYIR", out)
            finally:
                os.environ.update(env)


if __name__ == "__main__":
    unittest.main()
