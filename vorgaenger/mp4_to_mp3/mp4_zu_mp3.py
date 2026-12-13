"""
mp4_zu_mp3.py – wandelt MP4-Videos (und mov, mkv, webm …) in MP3-Audiodateien um.
Mehrere Videos laufen gleichzeitig. Dieselbe Funktion steckt auch in der App InkWave («MP4 → MP3»).

Verwendung (Eingabeaufforderung / PowerShell):
    python mp4_zu_mp3.py                                      (öffnet Auswahlfenster)
    python mp4_zu_mp3.py video.mp4
    python mp4_zu_mp3.py video1.mp4 video2.mp4
    python mp4_zu_mp3.py "C:\\Users\\Elias\\Videos"          (ganzer Ordner)
    python mp4_zu_mp3.py "C:\\Videos" -r                      (inkl. Unterordner)
    python mp4_zu_mp3.py video.mp4 -b 320k -o "C:\\Musik"     (Qualität + Zielordner)
    python mp4_zu_mp3.py "C:\\Videos" -j 2                    (höchstens 2 gleichzeitig)

Oder einfach MP4-Dateien / Ordner per Drag & Drop auf das Skript ziehen.

Benötigt FFmpeg. Am einfachsten:
    pip install imageio-ffmpeg
(bringt FFmpeg gleich mit). Alternativ: winget install Gyan.FFmpeg
"""

import argparse
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

# Standard-Zielordner: "output" im selben Ordner wie dieses Skript
STANDARD_AUSGABE = Path(__file__).resolve().parent / "output"
# Aus Ordnern werden diese Videoformate genommen (FFmpeg kann sie alle lesen)
VIDEO_ENDUNGEN = {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".wmv", ".flv", ".mpg", ".mpeg", ".ts", ".3gp"}


def finde_ffmpeg() -> str:
    """Sucht FFmpeg: zuerst im System (PATH), sonst über imageio-ffmpeg."""
    pfad = shutil.which("ffmpeg")
    if pfad:
        return pfad
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        print("FEHLER: FFmpeg nicht gefunden.")
        print("Installiere es mit:  pip install imageio-ffmpeg")
        print("oder:                winget install Gyan.FFmpeg")
        warte_bei_doppelklick()
        sys.exit(1)


def sammle_dateien(eingaben, rekursiv: bool):
    """Macht aus Dateien und Ordnern eine Liste von Videodateien (ohne Doppelte)."""
    dateien = []
    for eingabe in eingaben:
        p = Path(eingabe)
        if p.is_dir():
            muster = "**/*" if rekursiv else "*"
            dateien += sorted(f for f in p.glob(muster)
                              if f.is_file() and f.suffix.lower() in VIDEO_ENDUNGEN)
        elif p.is_file():
            if p.suffix.lower() in VIDEO_ENDUNGEN:
                dateien.append(p)
            else:
                print(f"Übersprungen (kein Video): {p.name}")
        else:
            print(f"Nicht gefunden: {p}")
    return list(dict.fromkeys(dateien))


def konvertiere(ffmpeg: str, quelle: Path, ziel: Path, bitrate: str,
                ueberschreiben: bool):
    """Wandelt ein Video um. Gibt (ok, Meldung) zurück – gedruckt wird in main(), damit die Zeilen
    bei mehreren gleichzeitigen Umwandlungen nicht durcheinandergeraten."""
    if ziel.exists() and not ueberschreiben:
        return True, "existiert schon, übersprungen  (mit -f überschreiben)"
    ziel = ziel.resolve()
    ziel.parent.mkdir(parents=True, exist_ok=True)
    # Erst in eine .part-Datei schreiben und am Schluss umbenennen: wird mittendrin abgebrochen
    # (Fenster geschlossen, Strg+C), bleibt keine halbe .mp3 liegen, die beim nächsten Mal als
    # «existiert schon» übersprungen würde.
    teil = ziel.with_name(ziel.name + ".part")
    befehl = [
        ffmpeg, "-hide_banner", "-loglevel", "error",
        "-y",                      # .part-Datei überschreiben (Prüfung der Zieldatei oben)
        "-i", str(quelle.resolve()),
        "-vn",                     # kein Video
        "-map", "0:a:0",           # erste Tonspur
        "-c:a", "libmp3lame",
        "-b:a", bitrate,
        "-map_metadata", "0",      # Titel etc. übernehmen
        "-f", "mp3",               # Format ausdrücklich nennen (die Endung ist jetzt .part)
        str(teil),
    ]
    try:
        # FFmpeg schreibt Meldungen in UTF-8 – mit der Windows-Standardkodierung stürzte das Lesen
        # bei manchen Sonderzeichen im Dateinamen ab.
        ergebnis = subprocess.run(befehl, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except BaseException:          # auch Strg+C: halbe Datei wegräumen
        _loeschen(teil)
        raise
    if ergebnis.returncode != 0:
        zeilen = ergebnis.stderr.strip().splitlines()
        meldung = zeilen[-1] if zeilen else "unbekannter Fehler"       # letzte Zeile = der eigentliche Grund
        if "matches no streams" in ergebnis.stderr:
            meldung = "Das Video hat keine Tonspur."
        _loeschen(teil)
        return False, f"FEHLER: {meldung}"
    teil.replace(ziel)
    return True, f"fertig ({ziel.stat().st_size / 1e6:.1f} MB)"


def _loeschen(datei: Path):
    try:
        datei.unlink(missing_ok=True)
    except OSError:
        pass


def warte_bei_doppelklick():
    """Hält das Fenster offen, wenn das Skript per Doppelklick/Drag & Drop lief."""
    if sys.platform == "win32":
        try:
            import ctypes
            # Nur ein Prozess am Konsolenfenster = eigenes Fenster, das sich sonst sofort schliesst
            if ctypes.windll.kernel32.GetConsoleProcessList((ctypes.c_uint * 2)(), 2) <= 1:
                input("\nEnter drücken zum Schliessen …")
        except Exception:
            pass


def waehle_dateien():
    """Öffnet ein Auswahlfenster für eine oder mehrere MP4-Dateien."""
    import tkinter as tk
    from tkinter import filedialog

    fenster = tk.Tk()
    fenster.withdraw()                      # leeres Hauptfenster verstecken
    fenster.attributes("-topmost", True)    # Dialog im Vordergrund öffnen
    dateien = filedialog.askopenfilenames(
        parent=fenster,
        title="Video(s) auswählen",
        filetypes=[("Videos", " ".join(f"*{e}" for e in sorted(VIDEO_ENDUNGEN))), ("Alle Dateien", "*.*")],
    )
    fenster.destroy()
    return list(dateien)


def main():
    parser = argparse.ArgumentParser(description="Wandelt MP4-Dateien in MP3 um.")
    parser.add_argument("eingaben", nargs="*",
                        help="MP4-Dateien und/oder Ordner")
    parser.add_argument("-b", "--bitrate", default="192k",
                        help="MP3-Qualität, z. B. 128k, 192k (Standard), 320k")
    parser.add_argument("-o", "--ausgabe",
                        help="Zielordner (Standard: Ordner 'output' neben dem Skript)")
    parser.add_argument("-r", "--rekursiv", action="store_true",
                        help="Bei Ordnern auch Unterordner durchsuchen")
    parser.add_argument("-f", "--ueberschreiben", action="store_true",
                        help="Bestehende MP3-Dateien überschreiben")
    parser.add_argument("-j", "--gleichzeitig", type=int, default=0,
                        help="Wie viele Videos gleichzeitig (Standard: halbe Kernzahl, höchstens 4)")
    args = parser.parse_args()

    if not args.eingaben:
        args.eingaben = waehle_dateien()
        if not args.eingaben:
            print("Keine Datei ausgewählt.")
            return

    ffmpeg = finde_ffmpeg()
    dateien = sammle_dateien(args.eingaben, args.rekursiv)
    if not dateien:
        print("Keine MP4-Dateien gefunden.")
        warte_bei_doppelklick()
        return

    zielordner = Path(args.ausgabe) if args.ausgabe else STANDARD_AUSGABE
    # Zwei verschiedene Videos mit gleichem Namen (z. B. aus Unterordnern) bekommen name.mp3 und name_2.mp3,
    # statt dass das zweite stillschweigend als «existiert schon» wegfällt.
    ziele, vergeben = [], set()
    for quelle in dateien:
        ziel, n = zielordner / f"{quelle.stem}.mp3", 2
        while str(ziel).lower() in vergeben:
            ziel, n = zielordner / f"{quelle.stem}_{n}.mp3", n + 1
        vergeben.add(str(ziel).lower())
        ziele.append(ziel)

    gleichzeitig = args.gleichzeitig if args.gleichzeitig > 0 else max(1, min(4, (os.cpu_count() or 2) // 2))
    gleichzeitig = min(gleichzeitig, len(dateien))
    print(f"{len(dateien)} Datei(en) werden umgewandelt ({args.bitrate}, {gleichzeitig} gleichzeitig) "
          f"→ {zielordner}\n")
    start = time.time()
    ok = fertig = 0
    becken = ThreadPoolExecutor(max_workers=gleichzeitig)
    try:
        auftraege = {becken.submit(konvertiere, ffmpeg, quelle, ziel, args.bitrate, args.ueberschreiben): quelle
                     for quelle, ziel in zip(dateien, ziele)}
        for auftrag in as_completed(auftraege):
            fertig += 1
            try:
                gut, meldung = auftrag.result()
            except Exception as e:                      # z. B. Zielordner nicht beschreibbar
                gut, meldung = False, f"FEHLER: {e}"
            ok += gut
            print(f"[{fertig}/{len(dateien)}] {auftraege[auftrag].name}: {meldung}")
    except KeyboardInterrupt:
        print("\nAbgebrochen – angefangene Dateien werden gelöscht.")
        becken.shutdown(wait=True, cancel_futures=True)
        raise SystemExit(1)
    becken.shutdown()

    print(f"\nFertig: {ok} von {len(dateien)} erfolgreich in {time.time() - start:.0f} s.")
    warte_bei_doppelklick()


if __name__ == "__main__":
    main()