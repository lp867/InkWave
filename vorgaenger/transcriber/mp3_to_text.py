"""
mp3_to_text.py – wandelt Audiodateien (MP3, M4A, WAV, ...) lokal in Text um.

Nutzt faster-whisper (Whisper von OpenAI, schnelle Variante). Läuft komplett
offline, nur beim ersten Mal wird das gewählte Modell einmalig heruntergeladen
(mit Fortschrittsanzeige). Danach wird es direkt von der Festplatte geladen.

Beispiele:
  python mp3_to_text.py                                         (Dateiauswahl + Modellauswahl)
  python mp3_to_text.py aufnahme.mp3
  python mp3_to_text.py aufnahme.mp3 --modell small --sprache de --srt
  python mp3_to_text.py "C:\\Users\\Elias\\Music\\Aufnahmen"     (ganzer Ordner)

Beim ersten Start fragt das Skript, welche Modelle heruntergeladen werden sollen.
Weitere Modelle später:   python mp3_to_text.py --download
(oder im Modellmenü «D» eingeben).
Ohne --modell erscheint ein Auswahlmenü; das zuletzt gewählte Modell ist vorausgewählt.
Ergebnis: die .txt (und optional .srt) landet im Ordner "output" neben diesem Skript.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

# Windows-Warnung von Hugging Face zu Symlinks unterdrücken (harmlos, nur störend)
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

AUDIO_ENDUNGEN = {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus", ".aac",
                  ".wma", ".mp4", ".mkv", ".webm", ".mov"}

# Name, ungefähre Download-Grösse, Beschreibung
MODELLE = [
    ("tiny",           "75 MB",  "sehr schnell, ungenau"),
    ("base",           "145 MB", "schnell, eher ungenau"),
    ("small",          "485 MB", "guter Kompromiss ohne Grafikkarte"),
    ("medium",         "1.5 GB", "genau, auf CPU langsam"),
    ("large-v3",       "3.1 GB", "am genauesten, langsam"),
    ("large-v3-turbo", "1.6 GB", "fast so genau wie large-v3, viel schneller"),
]
EMPFEHLUNG = {"cuda": "large-v3-turbo", "cpu": "small"}

SKRIPT_ORDNER = Path(__file__).resolve().parent
# Fertige Texte landen im Ordner "output" direkt neben diesem Skript
OUTPUT_ORDNER = SKRIPT_ORDNER / "output"
# Merkt sich das zuletzt gewählte Modell
EINSTELLUNGEN = SKRIPT_ORDNER / "einstellungen.json"


# ---------------------------------------------------------------- Hilfsfunktionen

def nvidia_dlls_einbinden():
    """Windows: CUDA-DLLs aus den pip-Paketen (nvidia-cublas-cu12, nvidia-cudnn-cu12)
    auffindbar machen, damit man CUDA/cuDNN nicht separat installieren muss."""
    if os.name != "nt":
        return
    try:
        import nvidia  # Namespace-Paket der NVIDIA-pip-Pakete
    except ImportError:
        return
    for basis in nvidia.__path__:
        for bin_ordner in Path(basis).glob("*/bin"):
            os.add_dll_directory(str(bin_ordner))
            os.environ["PATH"] = str(bin_ordner) + os.pathsep + os.environ.get("PATH", "")


def av_version_pruefen():
    """faster-whisper 1.2.x kann mit PyAV ab Version 19 keine Dateien mehr öffnen."""
    try:
        import av
        if int(av.__version__.split(".")[0]) >= 19:
            sys.exit(f"PyAV {av.__version__} ist zu neu für faster-whisper.\n"
                     f'Bitte ausführen:  pip install "av<19"')
    except ImportError:
        sys.exit("faster-whisper fehlt. Bitte installieren.bat ausführen.")


def einstellungen_lesen() -> dict:
    try:
        return json.loads(EINSTELLUNGEN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def einstellungen_speichern(**werte):
    daten = einstellungen_lesen()
    daten.update(werte)
    try:
        EINSTELLUNGEN.write_text(json.dumps(daten, indent=2), encoding="utf-8")
    except OSError:
        pass


def freier_pfad(name: str, endung: str) -> Path:
    """output\\name.txt – falls schon vorhanden: name_2.txt, name_3.txt, ..."""
    pfad = OUTPUT_ORDNER / f"{name}{endung}"
    n = 2
    while pfad.exists():
        pfad = OUTPUT_ORDNER / f"{name}_{n}{endung}"
        n += 1
    return pfad


def zeit(sek: float) -> str:
    """Sekunden -> hh:mm:ss"""
    sek = int(sek)
    return f"{sek // 3600:02d}:{sek % 3600 // 60:02d}:{sek % 60:02d}"


def srt_zeit(sek: float) -> str:
    """Sekunden -> hh:mm:ss,mmm (SRT-Format)"""
    ms = int(round(sek * 1000))
    return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d},{ms % 1000:03d}"


def dateien_sammeln(eingaben):
    dateien = []
    for e in eingaben:
        p = Path(e)
        if p.is_dir():
            dateien += sorted(f for f in p.rglob("*") if f.suffix.lower() in AUDIO_ENDUNGEN)
        elif p.is_file():
            dateien.append(p)
        else:
            print(f"Nicht gefunden: {e}")
    return dateien


def dateiauswahl():
    """Öffnet ein Windows-Dateiauswahlfenster, falls keine Datei angegeben wurde."""
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)  # Fenster nicht hinter der Konsole verstecken
    pfade = filedialog.askopenfilenames(
        parent=root,
        title="Audiodateien auswählen",
        filetypes=[("Audio/Video", " ".join(f"*{e}" for e in sorted(AUDIO_ENDUNGEN))),
                   ("Alle Dateien", "*.*")])
    root.destroy()
    return list(pfade)


# ---------------------------------------------------------------- Modell

def gpu_vorhanden() -> bool:
    """Schneller Check, ob eine NVIDIA-Grafikkarte für CTranslate2 sichtbar ist."""
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def lokaler_pfad(name: str):
    """Pfad zum bereits heruntergeladenen Modell – oder None. Kein Internetzugriff."""
    if Path(name).is_dir():          # eigener Modellordner
        return name
    from faster_whisper.utils import download_model
    try:
        return download_model(name, local_files_only=True)
    except Exception:
        return None


def modell_herunterladen(name: str) -> str:
    """Lädt das Modell einmalig herunter – mit sichtbarem Fortschrittsbalken
    (faster-whisper selbst lädt sonst ohne jede Anzeige)."""
    import huggingface_hub
    from faster_whisper.utils import _MODELS
    repo = name if "/" in name else _MODELS.get(name)
    if repo is None:
        sys.exit(f"Unbekanntes Modell '{name}'. Möglich: "
                 + ", ".join(m for m, _, _ in MODELLE))
    print(f"\nModell '{name}' wird heruntergeladen ...")
    try:
        return huggingface_hub.snapshot_download(
            repo,
            allow_patterns=["config.json", "preprocessor_config.json", "model.bin",
                            "tokenizer.json", "vocabulary.*"],
        )
    except Exception as e:
        print(f"  Download fehlgeschlagen ({type(e).__name__}). "
              f"Besteht eine Internetverbindung?\n  {str(e)[:200]}")
        return None


def download_menue(gpu: bool, erster_start: bool = False):
    """Lässt mehrere Modelle auf einmal zum Herunterladen auswählen."""
    empfohlen = EMPFEHLUNG["cuda" if gpu else "cpu"]
    if erster_start:
        print("\n=== Erster Start: Welche Modelle sollen heruntergeladen werden? ===")
    else:
        print("\n=== Modelle herunterladen ===")
    print(f"Grafikkarte (CUDA): {'gefunden' if gpu else 'nicht gefunden – läuft auf CPU'}\n")

    vorhanden = {}
    for i, (name, groesse, info) in enumerate(MODELLE, 1):
        vorhanden[name] = lokaler_pfad(name) is not None
        da = "✓" if vorhanden[name] else " "
        tipp = "  ← empfohlen" if name == empfohlen else ""
        print(f"  {i}  {da} {name:<15} {groesse:>7}   {info}{tipp}")

    standard = [] if vorhanden[empfohlen] else [empfohlen]
    print("\nMehrere Nummern mit Leerzeichen oder Komma trennen (z. B. 5 6), «alle» für alle.")
    while True:
        eingabe = input(f"Auswahl [Enter = {', '.join(standard) or 'nichts'}]: ").strip().lower()
        if not eingabe:
            auswahl = standard
            break
        if eingabe == "alle":
            auswahl = [m for m, _, _ in MODELLE]
            break
        teile = eingabe.replace(",", " ").split()
        if all(t.isdigit() and 1 <= int(t) <= len(MODELLE) for t in teile):
            auswahl = [MODELLE[int(t) - 1][0] for t in teile]
            break
        print("Ungültige Eingabe.")

    for name in dict.fromkeys(auswahl):          # Duplikate entfernen, Reihenfolge behalten
        if vorhanden[name]:
            print(f"\n'{name}' ist schon heruntergeladen.")
        elif modell_herunterladen(name):
            print(f"  -> '{name}' fertig.")
    print()


def modell_auswaehlen(gpu: bool) -> str:
    """Zeigt ein Menü in der Konsole. Enter = zuletzt benutztes bzw. empfohlenes Modell."""
    standard = einstellungen_lesen().get("modell") or EMPFEHLUNG["cuda" if gpu else "cpu"]
    namen = [m for m, _, _ in MODELLE]
    if standard not in namen:
        standard = EMPFEHLUNG["cuda" if gpu else "cpu"]

    print(f"\nGrafikkarte (CUDA): {'gefunden' if gpu else 'nicht gefunden – läuft auf CPU'}")
    print("Welches Modell?   (✓ = schon heruntergeladen, sonst wird es jetzt geladen)\n")
    for i, (name, groesse, info) in enumerate(MODELLE, 1):
        da = "✓" if lokaler_pfad(name) else " "
        tipp = "  ← empfohlen" if name == EMPFEHLUNG["cuda" if gpu else "cpu"] else ""
        print(f"  {i}  {da} {name:<15} {groesse:>7}   {info}{tipp}")
    print("\n  D  = mehrere Modelle herunterladen")

    while True:
        wahl = input(f"\nNummer eingeben [Enter = {standard}]: ").strip()
        if not wahl:
            return standard
        if wahl.lower() == "d":
            download_menue(gpu)
            return modell_auswaehlen(gpu)
        if wahl.isdigit() and 1 <= int(wahl) <= len(MODELLE):
            return MODELLE[int(wahl) - 1][0]
        if wahl in namen:
            return wahl
        print("Ungültige Eingabe.")


# ---------------------------------------------------------------- Pfeiltasten-Menü

def taste_lesen() -> str:
    """Liest eine Taste ohne Enter. Gibt 'hoch', 'runter', 'enter', 'esc' oder das Zeichen zurück."""
    if os.name == "nt":
        import msvcrt
        z = msvcrt.getwch()
        if z in ("\x00", "\xe0"):                 # Sondertaste -> zweites Zeichen folgt
            z2 = msvcrt.getwch()
            return {"H": "hoch", "P": "runter", "G": "pos1", "O": "ende"}.get(z2, "")
    else:
        import termios
        import tty
        fd = sys.stdin.fileno()
        alt = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            z = os.read(fd, 1).decode(errors="ignore")
            if z == "\x1b":
                import select
                if select.select([fd], [], [], 0.05)[0]:
                    folge = os.read(fd, 2).decode(errors="ignore")
                    return {"[A": "hoch", "[B": "runter", "[H": "pos1", "[F": "ende"}.get(folge, "")
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, alt)
    if z == "\x03":
        raise KeyboardInterrupt
    return {"\r": "enter", "\n": "enter", "\x1b": "esc"}.get(z, z)


def modell_auswaehlen_pfeile(gpu: bool) -> str:
    """Modellauswahl mit ↑/↓ und Enter. Startet auf dem zuletzt benutzten Modell."""
    if os.name == "nt":
        os.system("")                              # Farb-/Cursor-Steuerzeichen in cmd aktivieren
    empfohlen = EMPFEHLUNG["cuda" if gpu else "cpu"]
    namen = [m for m, _, _ in MODELLE]
    letztes = einstellungen_lesen().get("modell")
    pos = namen.index(letztes) if letztes in namen else namen.index(empfohlen)
    da = {name: lokaler_pfad(name) is not None for name in namen}

    print(f"\nGrafikkarte (CUDA): {'gefunden' if gpu else 'nicht gefunden – läuft auf CPU'}")
    print("Welches Modell?   (✓ = schon heruntergeladen, sonst wird es jetzt geladen)\n")

    def zeilen():
        z = []
        for i, (name, groesse, info) in enumerate(MODELLE):
            haken = "✓" if da[name] else " "
            tipp = "  ← empfohlen" if name == empfohlen else ""
            text = f" {haken} {name:<15} {groesse:>7}   {info}{tipp} "
            z.append(f"  \x1b[7m>{text}\x1b[0m" if i == pos else f"   {text}")
        z.append("")
        z.append("  ↑/↓ wählen · Enter bestätigen · D = Modelle herunterladen · Esc = abbrechen")
        return z

    anzahl = len(zeilen())
    for zeile in zeilen():
        print(zeile)
    while True:
        taste = taste_lesen()
        if taste == "hoch":
            pos = (pos - 1) % len(namen)
        elif taste == "runter":
            pos = (pos + 1) % len(namen)
        elif taste == "pos1":
            pos = 0
        elif taste == "ende":
            pos = len(namen) - 1
        elif taste.isdigit() and 1 <= int(taste) <= len(namen):
            pos = int(taste) - 1
        elif taste == "enter":
            print(f"\nGewählt: {namen[pos]}")
            return namen[pos]
        elif taste.lower() == "d":
            print()
            download_menue(gpu)
            return modell_auswaehlen_pfeile(gpu)
        elif taste == "esc":
            sys.exit("\nAbgebrochen.")
        else:
            continue
        # Menü an gleicher Stelle neu zeichnen
        sys.stdout.write(f"\x1b[{anzahl}F")
        for zeile in zeilen():
            sys.stdout.write("\x1b[2K" + zeile + "\n")
        sys.stdout.flush()


def modell_menue(gpu: bool) -> str:
    """Pfeiltasten-Menü in einer echten Konsole, sonst (z. B. umgeleitete Eingabe) Nummern-Menü."""
    if sys.stdin.isatty() and sys.stdout.isatty():
        return modell_auswaehlen_pfeile(gpu)
    return modell_auswaehlen(gpu)


def modell_laden(name: str, geraet: str, gpu: bool):
    from faster_whisper import WhisperModel

    # Modell lokal suchen, nur falls nötig herunterladen.
    # Danach wird es per Pfad geladen -> keine Online-Prüfung bei jedem Start.
    pfad = lokaler_pfad(name) or modell_herunterladen(name)
    if pfad is None:
        sys.exit(f"Modell '{name}' ist nicht verfügbar.")

    versuche = []
    if geraet == "cuda" or (geraet == "auto" and gpu):
        versuche.append(("cuda", "float16"))
    if geraet in ("auto", "cpu"):
        versuche.append(("cpu", "int8"))

    letzter_fehler = None
    for dev, rechentyp in versuche:
        try:
            print(f"Lade Modell '{name}' auf {dev.upper()} ...")
            t0 = time.time()
            modell = WhisperModel(pfad, device=dev, compute_type=rechentyp)
            if dev == "cuda":
                # Kurzer Testlauf mit 1 s Stille, damit fehlende CUDA/cuDNN-DLLs jetzt auffallen
                import numpy as np
                segs, _ = modell.transcribe(np.zeros(16000, dtype=np.float32), language="en")
                list(segs)
            print(f"  -> bereit auf {dev.upper()} (geladen in {time.time() - t0:.1f} s)")
            return modell, dev
        except Exception as e:
            letzter_fehler = e
            print(f"  -> {dev.upper()} geht nicht: {type(e).__name__}: {str(e)[:200]}")
    sys.exit(f"Modell konnte nicht geladen werden: {letzter_fehler}")


# ---------------------------------------------------------------- Transkription

def transkribieren(modell, batch, datei: Path, sprache, srt: bool, zeitstempel: bool):
    print(f"\n{datei.name}")
    start = time.time()

    if batch is not None:
        # GPU: mehrere Abschnitte gleichzeitig -> deutlich schneller
        segmente, info = batch.transcribe(str(datei), language=sprache,
                                          batch_size=16, beam_size=5)
    else:
        segmente, info = modell.transcribe(
            str(datei),
            language=sprache,      # None = automatisch erkennen
            vad_filter=True,       # Stille/Pausen überspringen -> schneller, weniger Halluzinationen
            beam_size=5,
        )
    if sprache is None:
        print(f"  Erkannte Sprache: {info.language} ({info.language_probability:.0%})")
    dauer = info.duration or 0

    zeilen, srt_bloecke = [], []
    for i, s in enumerate(segmente, 1):
        text = s.text.strip()
        zeilen.append(f"[{zeit(s.start)}] {text}" if zeitstempel else text)
        if srt:
            srt_bloecke.append(f"{i}\n{srt_zeit(s.start)} --> {srt_zeit(s.end)}\n{text}\n")
        if dauer:
            print(f"\r  Fortschritt: {min(s.end / dauer, 1):4.0%}  ({zeit(s.end)} / {zeit(dauer)})",
                  end="", flush=True)
    print()

    OUTPUT_ORDNER.mkdir(exist_ok=True)
    txt = freier_pfad(datei.stem, ".txt")
    txt.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    print(f"  Gespeichert: {txt}")
    if srt:
        srt_datei = txt.with_suffix(".srt")
        srt_datei.write_text("\n".join(srt_bloecke), encoding="utf-8")
        print(f"  Gespeichert: {srt_datei}")

    benoetigt = time.time() - start
    if dauer:
        print(f"  Fertig in {benoetigt:.0f} s ({dauer / max(benoetigt, 0.1):.1f}x Echtzeit)")


# ---------------------------------------------------------------- Start

def main():
    p = argparse.ArgumentParser(description="Audio (MP3 usw.) lokal in Text umwandeln – mit Whisper.")
    p.add_argument("eingaben", nargs="*", help="Audiodateien oder Ordner (leer = Dateiauswahl öffnen)")
    p.add_argument("--modell", default=None,
                   help="tiny, base, small, medium, large-v3, large-v3-turbo "
                        "(weglassen = Auswahlmenü)")
    p.add_argument("--sprache", default=None, help="z. B. de oder en (Standard: automatisch)")
    p.add_argument("--geraet", default="auto", choices=["auto", "cuda", "cpu"],
                   help="auto = Grafikkarte wenn möglich, sonst CPU")
    p.add_argument("--srt", action="store_true", help="zusätzlich Untertitel (.srt) erstellen")
    p.add_argument("--zeitstempel", action="store_true", help="Zeitstempel in die .txt schreiben")
    p.add_argument("--download", action="store_true",
                   help="nur Modelle herunterladen (Auswahlmenü), danach beenden")
    args = p.parse_args()

    av_version_pruefen()
    nvidia_dlls_einbinden()
    gpu = args.geraet != "cpu" and gpu_vorhanden()

    if args.download:
        download_menue(gpu)
        einstellungen_speichern(eingerichtet=True)
        return
    if not einstellungen_lesen().get("eingerichtet"):
        download_menue(gpu, erster_start=True)
        einstellungen_speichern(eingerichtet=True)

    eingaben = args.eingaben or dateiauswahl()
    dateien = dateien_sammeln(eingaben)
    if not dateien:
        sys.exit("Keine Audiodateien gefunden.")

    modell_name = args.modell or modell_menue(gpu)
    modell, dev = modell_laden(modell_name, args.geraet, gpu)
    einstellungen_speichern(modell=modell_name)   # nur merken, wenn es geklappt hat

    batch = None
    if dev == "cuda":
        try:
            from faster_whisper import BatchedInferencePipeline
            batch = BatchedInferencePipeline(model=modell)
        except ImportError:
            pass

    for datei in dateien:
        try:
            transkribieren(modell, batch, datei, args.sprache, args.srt, args.zeitstempel)
        except Exception as e:
            print(f"  Fehler bei {datei.name}: {e}")

    print(f"\nAlles erledigt ({len(dateien)} Datei(en)).")


if __name__ == "__main__":
    main()