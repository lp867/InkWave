# InkWave

Werkzeuge für Audio und Video – alles lokal und offline. Auf der Startseite wählt man, was man tun will:

- **Transkribieren** – Audio und Video in Text verwandeln, mit Whisper (faster-whisper).
  Läuft mit NVIDIA-Grafikkarte (schnell) und ohne (CPU, int8).
- **MP4 → MP3** – die Tonspur aus Videos (mp4, mov, mkv, webm …) als MP3 speichern, mehrere gleichzeitig.
  Rechnet mit dem PyAV, das für die Transkription ohnehin dabei ist – kein eigenes `ffmpeg.exe`.

Unter **Einstellungen**: Design (wie Windows / hell / dunkel), Startseite, Output-Ordner, Hinweiston,
Fenstergrösse merken, Prozessor-Threads. Die Oberfläche kommt mit wenig Text aus; Erklärungen stecken
hinter dem kleinen «i». Logo «Wellen zu Worten». Bis Version 1.0.1 hiess die App «Transcriber».

## Installieren

**Für andere (empfohlen): `InkWave-<Version>-Setup.exe`** starten. Keine Admin-Rechte nötig.
- Installiert nach `%LOCALAPPDATA%\Programs\InkWave`, mit Startmenü, auf Wunsch Desktop-Symbol und
  «Senden an → InkWave» (Rechtsklick auf Audio/Video-Dateien).
- Texte landen in `Dokumente\InkWave`, Modelle und Einstellungen in `%LOCALAPPDATA%\InkWave`.
- Entfernen über Windows «Apps» → InkWave → Deinstallieren. Es fragt, ob auch Modelle, Einstellungen und
  die heruntergeladenen Whisper-Modelle weg sollen (Standard: nein). Texte in Dokumente bleiben immer.
- Eine neue Version einfach drüber installieren.

**Portabel:**
- `InkWave-<Version>.exe` in einen eigenen Ordner legen (z. B. `Desktop\InkWave`) und starten.
  Beim ersten Start einer Version richtet sie sich in etwa 30 Sekunden unter
  `%LOCALAPPDATA%\InkWave\program` ein (ältere Versionen dort räumt sie weg), danach startet sie sofort.
- Alternativ `InkWave-<Version>-Ordner.zip` entpacken und `InkWave.exe` im Ordner starten.

Fragt Windows «Der Computer wurde durch Windows geschützt»: «Weitere Informationen» → «Trotzdem ausführen».
(Die Dateien sind nicht signiert; das gilt für Setup und portable exe gleich.)

Portabel legt die App neben der exe an (installiert: siehe oben):

| Ordner/Datei | Inhalt |
|---|---|
| `output\` | fertige `.txt` (und `.srt`) und MP3s, nie überschrieben (`name_2.txt`, …); in den Einstellungen änderbar |
| `modelle\` | eigene und umgewandelte Modelle |
| `einstellungen.json` | zuletzt gewähltes Modell, Optionen und App-Einstellungen |

Heruntergeladene Standardmodelle liegen im Hugging-Face-Cache (`%USERPROFILE%\.cache\huggingface\hub`).
In `%LOCALAPPDATA%\InkWave` liegen ausserdem das Programm selbst und – falls eingerichtet – das
GPU-Paket (`gpu\`) und das Umwandlungs-Paket (`umwandlung\`).

## Umstieg von Transcriber 1.x

`InkWave.exe` an die Stelle von `Transcriber.exe` legen (Ordner `modelle`, `output` und `einstellungen.json`
bleiben gleich). Beim ersten Start übernimmt InkWave GPU- und Umwandlungs-Paket aus
`%LOCALAPPDATA%\Transcriber` (verschieben, kein neuer Download) und räumt die alten Programmversionen weg.

## Auf einem anderen PC (z. B. Laptop ohne Grafikkarte)

1. `InkWave.exe` in einen eigenen Ordner kopieren (USB-Stick oder Download aus den Releases).
2. Eigene Modelle mitnehmen: den Ordner `modelle\Flix-AI__flix-swissgerman-full` (3 GB) daneben in
   `modelle\` legen. Umwandeln ist dort nicht mehr nötig.
3. Starten. Beim ersten Start fragt die App, welche Modelle sie laden soll; ohne Grafikkarte ist
   `small` empfohlen (`base` ist noch schneller, aber ungenauer).
4. Mit NVIDIA-Grafikkarte: «GPU einrichten …» oben rechts → GPU-Paket herunterladen (1.3 GB) oder
   aus einer vorhandenen Python-Installation übernehmen.

### Tempo ohne Grafikkarte

Auf der CPU rechnet die App mit int8, im Batch-Modus (8 Abschnitte gleichzeitig) und mit höchstens
8 Threads. Gemessen auf einem Core Ultra 7 255HX (2 min deutsche Sprache):

| Modell | normal | Batch, 8 Threads (so läuft die App) |
|---|---|---|
| base | 12x Echtzeit | 19–29x |
| large-v3-turbo | 3.9x | 5.5x |
| Flix (large-v3) | – | 2.7x |

Mehr als 8 Threads bringt nichts (Effizienzkerne) und der Batch-Modus stürzt ab etwa 16 Threads
mit einem Stack-Überlauf ab – deshalb ist die Zahl fest begrenzt. Ein Laptop mit 4 Kernen ist etwa
halb so schnell. «Schonend rechnen» senkt die Priorität, damit der Laptop bedienbar bleibt.

## Warum ein C#-Starter und kein PyInstaller?

Smart App Control blockiert unbekannte, unsignierte Programme. Die `InkWave.exe` ist nur ein kleiner
Starter (übersetzt mit dem `csc.exe`, das in Windows dabei ist). Sie enthält Python, die Pakete und die App
als ZIP, entpackt sie einmal und startet dann das **signierte** `pythonw.exe` von python.org.
Alle übrigen Dateien sind unverändert aus python.org bzw. PyPI. Gleiches Prinzip wie SkyWave.

## Bauen

Auf einem Windows-PC mit Python 3.11:

```
python build.py
```

Ergebnis in `dist\`: `InkWave-<Version>-Setup.exe`, `InkWave-<Version>.exe` und `InkWave-<Version>-Ordner.zip`.
Für das Setup braucht es Inno Setup 6 (`winget install JRSoftware.InnoSetup`); fehlt es, wird nur das Setup
übersprungen. Die Version steht in `launcher\InkWaveLauncher.cs` (`AssemblyVersion`), angezeigt wird sie
zweistellig (2.0, 2.1 …). Ist eine Version fertig verteilt: ihre Dateien aus `dist\` nach `versionen\` schieben.

## Ordner im Projekt

| Ordner | Inhalt | in git |
|---|---|---|
| `app\`, `launcher\`, `installer\`, `tools\` | Code | ja |
| `build\`, `dist\` | Zwischenstand und neuster Build | nein |
| `versionen\` | alle älteren fertigen Builds (Transcriber 0.1.0 bis InkWave 2.3) | nein |
| `daten\` | Daten beim Entwickeln (`python app\main.pyw`) | nein |
| `portabel\` | die eigene InkWave zum Benutzen (exe, Modelle, Texte) | nein |
| `vorgaenger\` | die ersten Skripte `mp3_to_text.py` und `mp4_zu_mp3.py` | Skripte ja |

## Aufbau

- `launcher\InkWaveLauncher.cs` – Starter (entpacken, pythonw starten; erkennt die Installation an der Datei `installiert`)
- `installer\inkwave.iss` – Setup (Inno Setup), `installer\installiert` – Markierung, die das Setup mitinstalliert
- `app\main.pyw` – Einstieg der App
- `app\kern.py` – Logik ohne Oberfläche (Modelle, GPU/CPU, Transkription, Umwandlung, Zusatzpakete)
- `app\konverter.py` – Videos in MP3 umwandeln (PyAV), ohne Oberfläche
- `app\gui.py` – Hauptfenster: Kopfzeile, Seitenwechsel und die Seite «Transkribieren»
- `app\start_seite.py` – Startseite mit den zwei Kacheln
- `app\konverter_seite.py` – Seite «MP4 → MP3»
- `app\einstellungen_seite.py` – Seite «Einstellungen»
- `app\bausteine.py` – gemeinsame Bausteine, u. a. der Info-Knopf «i»
- `app\theme.py` – Aussehen: hell/dunkel (wie Windows oder fest gewählt), Lila-Akzente aus dem Logo
- `app\modelle_dialog.py` – Fenster «Modelle» (Download, Umwandeln, Zusatzpakete)
- `tools\logo.png` – das Logo «Wellen zu Worten»; `tools\make_icon.py` macht daraus die .ico
- `requirements.txt` – Pakete in der exe (exakte Versionen)

## Bekannte Stolpersteine

- PyAV ab Version 19 geht nicht mit faster-whisper → `av<19` (18.1.1).
- GPU: CUDA-DLLs kommen aus den pip-Paketen `nvidia-cublas-cu12` und `nvidia-cudnn-cu12==9.*`
  (GPU-Paket, lädt die App nach). Beim Laden auf der GPU läuft 1 s Stille als Test, sonst Wechsel auf CPU.
- Stille Datei + automatische Spracherkennung → IndexError in faster-whisper, wird abgefangen.
