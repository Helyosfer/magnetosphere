"""Chrome Web Store görsellerini üretir: python tools/magaza_gorselleri.py [dil ...]

Diller: tr, en, es, pt, ar (varsayılan: en es pt ar). Panel, örnek veriyle (tools/magaza/mock.js)
yerel bir sunucudan açılır ve Chromium ile çekilir. Türkçeler store/ altına Türkçe adlarla,
diğer diller store/<dil>/ altına İngilizce adlarla yazılır. Chromium gerekir.
"""
import functools
import http.server
import pathlib
import shutil
import subprocess
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXT = ROOT / "extension"
MAGAZA = ROOT / "tools" / "magaza"

# (sahne, Türkçe dosya, İngilizce dosya, genişlik, yükseklik)
SHOTS = [
    ("banla", "ekran-1-banla.png", "screenshot-1-ban.png", 1280, 800),
    ("liste", "ekran-2-liste.png", "screenshot-2-list.png", 1280, 800),
    ("sira", "ekran-3-sira.png", "screenshot-3-queue.png", 1280, 800),
    ("ekip", "ekran-4-ekip.png", "screenshot-4-team.png", 1280, 800),
    ("sagtik", "ekran-5-sagtik.png", "screenshot-5-right-click.png", 1280, 800),
    ("capraz", "ekran-6-capraz-ban.png", "screenshot-6-cross-ban.png", 1280, 800),
    ("tema", "ekran-7-tema.png", "screenshot-7-theme.png", 1280, 800),
    ("kucuk", "tanitim-kucuk-440x280.png", "promo-small-440x280.png", 440, 280),
    ("buyuk", "tanitim-buyuk-1400x560.png", "promo-marquee-1400x560.png", 1400, 560),
]


class Handler(http.server.SimpleHTTPRequestHandler):
    """extension/ klasörünü sunar; /magaza/ altını tools/magaza/'dan verir, panel.html'e mock.js ekler."""

    def translate_path(self, path):
        clean = path.split("?", 1)[0]
        if clean.startswith("/magaza/"):
            return str(MAGAZA / clean.removeprefix("/magaza/"))
        return super().translate_path(path)

    def do_GET(self):
        if self.path.split("?", 1)[0] == "/panel.html":
            html = (EXT / "panel.html").read_text(encoding="utf-8")
            html = html.replace("<head>", '<head>\n  <script src="/magaza/mock.js"></script>', 1)
            data = html.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()

    def log_message(self, *args):
        pass


def chromium():
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome"):
        if path := shutil.which(name):
            return path
    # Windows'ta Chrome PATH'te olmaz; olağan kurulum yerlerine bakılır.
    for path in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                 r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"):
        if pathlib.Path(path).exists():
            return path
    sys.exit("Chromium bulunamadı.")


LANGS = ("tr", "en", "es", "pt", "ar")


def main():
    langs = sys.argv[1:] or ["en", "es", "pt", "ar"]
    if unknown := [lang for lang in langs if lang not in LANGS]:
        sys.exit(f"Bilinmeyen dil: {', '.join(unknown)} (kullanılabilir: {', '.join(LANGS)})")

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(EXT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    browser = chromium()

    for lang, (shot, tr_name, en_name, width, height) in ((lang, s) for lang in langs for s in SHOTS):
        out_dir = ROOT / "store" / ("" if lang == "tr" else lang)
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / (tr_name if lang == "tr" else en_name)
        subprocess.run([
            browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
            "--no-first-run", "--no-default-browser-check", f"--window-size={width},{height}",
            "--virtual-time-budget=6000", f"--screenshot={target}",
            f"{base}/magaza/sahne.html?shot={shot}&lang={lang}",
        ], check=True, capture_output=True)
        print(target.relative_to(ROOT))
    server.shutdown()


if __name__ == "__main__":
    main()
