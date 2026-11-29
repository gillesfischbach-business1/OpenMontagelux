#!/usr/bin/env python3
"""Holt eine grosse Video-Datei ueber einen Freigabe-Link in die Sitzung.

Aufruf:  python3 fetch_video.py "<LINK>" [--out ORDNER]

Unterstuetzt: Google Drive (Datei/Ordner), Dropbox, OneDrive/SharePoint,
WeTransfer, direkte Datei-Links und (als Rueckfall) alles, was yt-dlp kann.
Am Ende wird die Datei mit ffprobe geprueft und eine JSON-Zusammenfassung
ausgegeben (letzte Zeile beginnt mit "ERGEBNIS: ").
"""
import argparse, json, os, re, subprocess, sys, time, zipfile, urllib.parse as up

MEDIA_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mts", ".3gp",
             ".mp3", ".wav", ".m4a", ".aac", ".flac", ".zip"}


def log(msg):
    print(f"[fetch] {msg}", file=sys.stderr, flush=True)


def fail(msg, code=2):
    print(f"FEHLER: {msg}", flush=True)
    sys.exit(code)


def ensure(module, package=None):
    """Installiert ein Python-Paket bei Bedarf (Container sind fluechtig)."""
    try:
        __import__(module)
    except ImportError:
        log(f"installiere {package or module} ...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                        "--break-system-packages", package or module],
                       check=False)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                        package or module], check=False)


def curl_download(url, out_dir, name=None, extra=()):
    """Laedt per curl (Wiederaufnahme + Wiederholungen). Gibt den Pfad zurueck."""
    before = set(os.listdir(out_dir))
    cmd = ["curl", "-L", "--fail", "--retry", "5", "--retry-delay", "3",
           "--retry-all-errors", "--progress-bar",
           "-A", "Mozilla/5.0", *extra]
    if name:
        cmd += ["-C", "-", "-o", os.path.join(out_dir, name)]
    else:
        cmd += ["--remote-header-name", "--remote-name"]
    cmd.append(url)
    r = subprocess.run(cmd, cwd=out_dir)
    if r.returncode != 0:
        fail(f"Download fehlgeschlagen (curl-Code {r.returncode}). "
             "Ist der Link noch gueltig und fuer 'Jeder mit dem Link' freigegeben?")
    new = sorted(set(os.listdir(out_dir)) - before)
    if name:
        return os.path.join(out_dir, name)
    if not new:
        fail("Download lieferte keine Datei.")
    return os.path.join(out_dir, new[0])


def drive(url, out_dir):
    ensure("gdown")
    import gdown
    if "/folders/" in url:
        log("Google-Drive-Ordner erkannt")
        files = gdown.download_folder(url=url, output=out_dir, quiet=False)
        if not files:
            fail("Drive-Ordner leer oder nicht oeffentlich freigegeben.")
        return files
    log("Google-Drive-Datei erkannt")
    try:
        try:  # aeltere gdown-Versionen brauchen fuzzy=True fuer Freigabe-Links
            path = gdown.download(url=url, output=out_dir + os.sep, quiet=False, fuzzy=True)
        except TypeError:
            path = gdown.download(url=url, output=out_dir + os.sep, quiet=False)
    except Exception as e:  # neuere gdown-Versionen werfen statt None zurueckzugeben
        log(f"gdown: {str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__}")
        path = None
    if not path:
        fail("Google Drive hat den Download verweigert. In Drive: Teilen -> "
             "'Jeder, der ueber den Link verfuegt' -> Betrachter. "
             "Bei 'zu viele Zugriffe': eine Kopie der Datei anlegen und die Kopie teilen.")
    return [path]


def dropbox(url, out_dir):
    log("Dropbox erkannt")
    p = up.urlparse(url)
    q = dict(up.parse_qsl(p.query))
    q["dl"] = "1"
    return [curl_download(up.urlunparse(p._replace(query=up.urlencode(q))), out_dir)]


def onedrive(url, out_dir):
    log("OneDrive/SharePoint erkannt")
    sep = "&" if "?" in url else "?"
    return [curl_download(url + sep + "download=1", out_dir)]


def wetransfer(url, out_dir):
    log("WeTransfer erkannt")
    final = subprocess.run(["curl", "-Ls", "-o", os.devnull, "-w", "%{url_effective}",
                            "-A", "Mozilla/5.0", url],
                           capture_output=True, text=True).stdout.strip()
    m = re.search(r"/downloads/([0-9a-f]+)/(?:[0-9a-f]+/)?([0-9a-f]+)", final)
    if not m:
        fail("WeTransfer-Link nicht lesbar (abgelaufen?).")
    tid, sec = m.group(1), m.group(2)
    body = json.dumps({"intent": "entire_transfer", "security_hash": sec})
    r = subprocess.run(["curl", "-s", "-A", "Mozilla/5.0",
                        "-H", "Content-Type: application/json",
                        "-H", "x-requested-with: XMLHttpRequest",
                        "-d", body,
                        f"https://wetransfer.com/api/v4/transfers/{tid}/download"],
                       capture_output=True, text=True)
    try:
        link = json.loads(r.stdout)["direct_link"]
    except Exception:
        fail("WeTransfer gab keinen Download-Link zurueck (abgelaufen oder "
             f"passwortgeschuetzt?). Antwort: {r.stdout[:200]}")
    return [curl_download(link, out_dir)]


def generic(url, out_dir):
    head = subprocess.run(["curl", "-sIL", "-A", "Mozilla/5.0", url],
                          capture_output=True, text=True).stdout.lower()
    ctypes = re.findall(r"content-type:\s*([^\s;]+)", head)
    ext = os.path.splitext(up.urlparse(url).path)[1].lower()
    is_file = ext in MEDIA_EXT or (ctypes and not ctypes[-1].startswith("text/"))
    if is_file:
        log("direkter Datei-Link erkannt")
        return [curl_download(url, out_dir)]
    log("kein direkter Datei-Link -> versuche yt-dlp")
    ensure("yt_dlp", "yt-dlp")
    before = set(os.listdir(out_dir))
    r = subprocess.run([sys.executable, "-m", "yt_dlp", url, "--no-playlist",
                        "--merge-output-format", "mp4",
                        "-o", os.path.join(out_dir, "%(title).80s.%(ext)s")])
    new = sorted(set(os.listdir(out_dir)) - before)
    if r.returncode != 0 or not new:
        fail("Dieser Link liess sich nicht herunterladen. Am zuverlaessigsten: "
             "Datei in Google Drive hochladen und per 'Jeder mit dem Link' teilen.")
    return [os.path.join(out_dir, n) for n in new]


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json",
                        "-show_format", "-show_streams", path],
                       capture_output=True, text=True)
    info = {"datei": path, "groesse_mb": round(os.path.getsize(path) / 1e6, 1)}
    try:
        d = json.loads(r.stdout)
    except Exception:
        d = {}
    if not d.get("streams"):
        with open(path, "rb") as f:
            start = f.read(300).lower()
        info["ok"] = False
        info["hinweis"] = ("Das ist eine Webseite statt einer Video-Datei - der Link ist "
                           "vermutlich nicht oeffentlich freigegeben."
                           if b"<html" in start or b"<!doctype" in start
                           else "Keine lesbare Medien-Datei (evtl. ZIP? dann entpacken).")
        return info
    info["ok"] = True
    info["dauer_s"] = round(float(d["format"].get("duration", 0)), 1)
    for s in d["streams"]:
        if s["codec_type"] == "video" and "video" not in info:
            rot = 0
            for sd in s.get("side_data_list", []):
                rot = sd.get("rotation", rot)
            w, h = s.get("width"), s.get("height")
            if abs(int(rot)) in (90, 270):
                w, h = h, w
            num, _, den = s.get("avg_frame_rate", "0/1").partition("/")
            info["video"] = {"codec": s.get("codec_name"), "breite": w, "hoehe": h,
                             "format": "hochkant" if (h or 0) > (w or 0) else "quer",
                             "fps": round(float(num) / float(den or 1), 2) if float(den or 1) else None,
                             "pix_fmt": s.get("pix_fmt"),
                             "hdr": s.get("color_transfer") in ("smpte2084", "arib-std-b67")}
        if s["codec_type"] == "audio" and "audio" not in info:
            info["audio"] = {"codec": s.get("codec_name"), "kanaele": s.get("channels"),
                             "hz": s.get("sample_rate")}
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--out", default=None, help="Zielordner (Standard: ~/video-eingang/<Zeitstempel>)")
    a = ap.parse_args()
    url = a.url.strip()
    out = a.out or os.path.expanduser(f"~/video-eingang/{time.strftime('%Y%m%d-%H%M%S')}")
    os.makedirs(out, exist_ok=True)
    host = up.urlparse(url).netloc.lower()
    if "drive.google.com" in host or "docs.google.com" in host:
        files = drive(url, out)
    elif "dropbox.com" in host:
        files = dropbox(url, out)
    elif any(h in host for h in ("1drv.ms", "onedrive.live.com", "sharepoint.com")):
        files = onedrive(url, out)
    elif "wetransfer.com" in host or host == "we.tl":
        files = wetransfer(url, out)
    else:
        files = generic(url, out)
    unpacked = []
    for f in files:  # ZIP (z. B. WeTransfer mit mehreren Dateien) auspacken
        if os.path.isfile(f) and zipfile.is_zipfile(f) and not f.lower().endswith((".mp4", ".mov", ".m4v")):
            dest = f + "_entpackt"
            with zipfile.ZipFile(f) as z:
                z.extractall(dest)
            for root, _, names in os.walk(dest):
                unpacked += [os.path.join(root, n) for n in names
                             if os.path.splitext(n)[1].lower() in MEDIA_EXT - {".zip"}]
        else:
            unpacked.append(f)
    results = [probe(f) for f in unpacked if os.path.isfile(f)]
    print("ERGEBNIS: " + json.dumps(results, ensure_ascii=False))
    if not any(r.get("ok") for r in results):
        sys.exit(3)


if __name__ == "__main__":
    main()
