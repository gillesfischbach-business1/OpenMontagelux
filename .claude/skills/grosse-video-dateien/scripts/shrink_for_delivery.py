#!/usr/bin/env python3
"""Verkleinert ein fertiges Video auf eine Ziel-Groesse (z. B. zum Zurueckschicken).

Aufruf:  python3 shrink_for_delivery.py EINGABE.mp4 [--max-mb 25] [--out AUSGABE.mp4]

Rechnet die noetige Bitrate aus der Dauer aus und kodiert in zwei Durchgaengen
(H.264 + AAC), damit die Zielgroesse sicher eingehalten wird. Wird die Bitrate
fuer die Aufloesung zu knapp, wird automatisch auf 1080/720/540 verkleinert.
"""
import argparse, json, os, subprocess, sys, tempfile


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--max-mb", type=float, default=25)
    ap.add_argument("--out")
    a = ap.parse_args()
    out = a.out or os.path.splitext(a.src)[0] + f"_klein{int(a.max_mb)}mb.mp4"
    d = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format",
         "-show_streams", a.src], capture_output=True, text=True, check=True).stdout)
    dur = float(d["format"]["duration"])
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    has_audio = any(s["codec_type"] == "audio" for s in d["streams"])
    short = min(v["width"], v["height"])
    audio_k = 96 if has_audio else 0
    total_k = a.max_mb * 8000 * 0.96 / dur          # 4 % Reserve fuer den Container
    video_k = int(total_k - audio_k)
    if video_k < 150:
        sys.exit(f"FEHLER: {a.max_mb} MB sind fuer {dur:.0f} s zu wenig. "
                 "Groesseres Limit waehlen oder das Video in Teile schneiden.")
    # Faustregel: genug Bitrate fuer die Aufloesung, sonst kleiner skalieren
    target = short
    for edge, need in ((1080, 2500), (720, 1200), (540, 600), (360, 0)):
        if short >= edge:
            target = edge
            if video_k >= need:
                break
    vf = f"scale=-2:{target}" if v["width"] >= v["height"] else f"scale={target}:-2"
    vf += ",format=yuv420p"
    log = os.path.join(tempfile.mkdtemp(), "pass")
    base = ["ffmpeg", "-y", "-v", "error", "-stats", "-i", a.src, "-vf", vf,
            "-c:v", "libx264", "-preset", "medium", "-b:v", f"{video_k}k",
            "-maxrate", f"{int(video_k*1.5)}k", "-bufsize", f"{video_k*2}k",
            "-passlogfile", log]
    subprocess.run(base + ["-pass", "1", "-an", "-f", "null", os.devnull], check=True)
    audio = ["-c:a", "aac", "-b:a", f"{audio_k}k"] if has_audio else ["-an"]
    subprocess.run(base + ["-pass", "2", *audio, "-movflags", "+faststart", out], check=True)
    print("ERGEBNIS: " + json.dumps({"datei": out,
          "groesse_mb": round(os.path.getsize(out) / 1e6, 1),
          "kurze_kante_px": target, "video_kbit": video_k}))


if __name__ == "__main__":
    main()
