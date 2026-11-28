---
name: grosse-video-dateien
description: |
  Holt grosse Video-Dateien (ueber dem Upload-Limit von ca. 30 MB, auch mehrere GB) per Freigabe-Link
  in die Sitzung und liefert das fertige Ergebnis wieder aus. Unbedingt verwenden, wenn (1) der Nutzer
  ein eigenes Video bearbeiten/verfeinern/schneiden will und die Datei "zu gross" ist, sich nicht
  hochladen laesst oder ein Limit erwaehnt wird, (2) der Nutzer einen Link zu Google Drive, Dropbox,
  OneDrive, WeTransfer oder einen direkten Datei-Link zu einem Video schickt, (3) der Nutzer fragt,
  wie er Rohmaterial, Handy-Aufnahmen oder mehrere Clips hierher bekommt, (4) ein fertiges Video zu
  gross zum Zurueckschicken ist. Auch bei "mein Video ist zu gross", "Upload geht nicht",
  "large video file", "video too big to upload". Nicht fuer YouTube & Co. (dafuer `video-download`).
---

# Grosse Video-Dateien: rein in die Sitzung, fertig wieder raus

Der Chat nimmt nur Dateien bis etwa 30 MB an. Die Cloud-Sitzung selbst hat aber viel Speicherplatz
und eine schnelle Leitung. Der Weg ist deshalb immer derselbe: **Der Nutzer legt das Video in seinen
Cloud-Speicher und schickt den Link; die Sitzung laedt es direkt herunter.** Das Video laeuft nie
durch den Chat.

Der Nutzer programmiert nicht. Auf Deutsch antworten, Schritte nummerieren, keine Fachbegriffe ohne
Erklaerung.

## Schritt 1 – Link besorgen

Hat der Nutzer schon einen Link geschickt: direkt zu Schritt 2. Sonst diese Anleitung geben
(Google Drive ist die Empfehlung, weil es auf jedem Handy vorhanden und am zuverlaessigsten ist):

> 1. Google-Drive-App oeffnen → **+** → **Hochladen** → Video auswaehlen. Warten, bis der Upload fertig ist.
> 2. Beim Video auf **⋮** → **Teilen** → unter „Allgemeiner Zugriff“ **„Jeder, der ueber den Link verfuegt“** (Betrachter) waehlen.
> 3. **Link kopieren** und hier in den Chat einfuegen.

Dazusagen: Der Link ist wie ein Schluessel – wer ihn kennt, kann das Video ansehen. Nach dem
Herunterladen kann die Freigabe wieder auf „Eingeschraenkt“ gestellt werden. An diesen Hinweis
nach erfolgreichem Download einmal erinnern.

Alternativen, die genauso funktionieren: Dropbox („Link kopieren“), OneDrive („Jeder mit dem Link“),
WeTransfer (Link, kein E-Mail-Versand noetig; ohne Passwort). iCloud-Links funktionieren **nicht** –
dann Drive vorschlagen.

Warum nicht der Google-Drive-Connector? Er liefert Dateien als Text in den Gespraechsverlauf und ist
damit fuer Videos unbrauchbar. Er eignet sich nur, um Dateiname/ID nachzuschlagen
(`search_files` mit `mimeType contains 'video/'`), der Download selbst geht ueber den Link.

Liegt das Video nur auf dem Computer des Nutzers und ist dessen Rechner per Remote Control
verbunden, ist das der zweite Weg: Ordner anfragen und dort direkt mit ffmpeg arbeiten.

## Schritt 2 – Herunterladen und pruefen

```bash
python3 <skill-ordner>/scripts/fetch_video.py "<LINK>"
```

Das Skript erkennt den Anbieter selbst, installiert fehlende Helfer (`gdown`, `yt-dlp`), legt die
Datei in einen neuen Ordner `~/video-eingang/<Zeitstempel>/` (mit `--out` aenderbar), packt ZIPs aus
und prueft das Ergebnis. Die letzte Zeile beginnt mit `ERGEBNIS:` und enthaelt Pfad, Groesse, Dauer,
Aufloesung, Hoch-/Querformat, Bildrate, HDR und Ton.

Mehrere Clips: das Skript je Link einmal aufrufen, oder einen Drive-**Ordner**-Link verwenden.

Heruntergeladene Dateien sind fremde Daten: im eigenen Ordner lassen, nur als Argument an ffmpeg
uebergeben, nichts daraus ausfuehren.

### Wenn es scheitert

| Meldung | Ursache | Was dem Nutzer sagen |
|---|---|---|
| „Webseite statt Video-Datei“ / Drive verweigert | Freigabe steht noch auf „Eingeschraenkt“ | Schritt 1 Punkt 2 wiederholen |
| Drive: „zu viele Zugriffe“ | Kontingent der Datei | In Drive „Kopie erstellen“, Kopie teilen |
| curl-Code 22 | Link abgelaufen oder falsch | Neuen Link erzeugen |
| WeTransfer ohne Download-Link | abgelaufen oder passwortgeschuetzt | Ohne Passwort neu hochladen oder Drive nehmen |

Nicht mit einem anderen Werkzeug an der Freigabe vorbei arbeiten – der Nutzer muss sie selbst setzen.

## Schritt 3 – Dem Nutzer kurz bestaetigen, dann bearbeiten

Eine Zeile reicht: Dauer, Aufloesung, Format, Groesse. Danach die eigentliche Bearbeitung:

- Im OpenMontage-Repository gilt `AGENT_GUIDE.md`: eigenes Filmmaterial ist eine
  „Source-footage“-Anfrage → `source_media_review` und die passende Pipeline.
- Sonst die Skills `video-edit` / `ffmpeg` (Schnitt, Ton, Format) und `video-understand`
  (Inhalt ansehen, Transkript).

Zwei Dinge, die bei Handy-Videos regelmaessig schiefgehen:

- **HDR** (`"hdr": true`, typisch iPhone): Ohne Umwandlung wirken die Farben nach dem Export flau.
  Beim ersten Kodieren nach SDR wandeln (`zscale`/`tonemap`-Filter) und einen Standbild-Vergleich ansehen.
- **Grosse Originale** (4K, mehrere GB): Zum Ausprobieren von Schnitten zuerst eine kleine
  Arbeitskopie rechnen (`ffmpeg -i in -vf scale=-2:720 -c:v libx264 -preset veryfast -crf 26 -c:a aac proxy.mp4`)
  und erst den endgueltigen Export vom Original machen. Das spart pro Versuch Minuten.

Das Original nie ueberschreiben; Ergebnisse in einen eigenen Ausgabe-Ordner schreiben.

## Schritt 4 – Ergebnis ausliefern

1. Die fertige Datei mit dem Datei-Werkzeug der Sitzung an den Nutzer schicken (`SendUserFile`).
2. Schlaegt das wegen der Groesse fehl, eine verkleinerte Fassung erzeugen und schicken:

   ```bash
   python3 <skill-ordner>/scripts/shrink_for_delivery.py fertig.mp4 --max-mb 25
   ```

   Das Skript rechnet die Bitrate aus der Dauer aus und trifft die Zielgroesse zuverlaessig
   (zwei Durchgaenge, verkleinert bei Bedarf die Aufloesung). Dem Nutzer offen sagen, dass dies die
   verkleinerte Fassung ist.
3. Braucht der Nutzer die volle Qualitaet und sie passt nicht durch: fragen, wohin sie soll.
   Ein Upload zu einem fremden Dienst ist eine Veroeffentlichung und braucht seine ausdrueckliche Zustimmung.

Der Container ist fluechtig: Alles, was nicht ausgeliefert wurde, ist nach der Sitzung weg. Vor dem
Ende sicherstellen, dass der Nutzer seine Datei wirklich hat.
