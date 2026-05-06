# CLAUDE.md — Chia Mainnet Backup Script Generator

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Ausführen

```bash
python3 chia_mainnet_backup_generator.py   # benötigt X11/Wayland (GUI)
```

Syntax-Check / Linting:

```bash
python3 -m py_compile chia_mainnet_backup_generator.py
python3 -m pyflakes chia_mainnet_backup_generator.py
```

Keine externen Abhängigkeiten – nur Python-Standardbibliothek (`tkinter`, `pathlib`, `subprocess`, `threading`, `shutil`, `os`).

## Architektur

Die Anwendung besteht aus zwei Klassen in einer einzigen Datei:

### `FileBrowserDialog(tk.Toplevel)`
Eigenständiger modaler Datei-/Ordner-Browser im Dark-Theme. Zeigt Ordner (blau, `[Ordner]`) alphabetisch vor Dateien (`[Datei ]`). Wird von `browse_file()` und `browse_directory()` instanziiert; das Ergebnis steht nach `wait_window()` in `dlg.result`.

### `ChiaBackupGenerator`
Hauptfenster mit 6 Tabs:

| Tab | Zweck |
|-----|-------|
| Pfade | Quell-/Ziel-Pfade, Zeitplan (wöchentlich/monatlich), Einmal-Backup mit Fortschrittsbalken |
| Kompression | LZ4-Stufe (1–12) und Flags; `-k` und `--rm` schließen sich gegenseitig aus (Tkinter-Trace) |
| Vorschau | Live-Vorschau der generierten Dateien (`.sh`, `.service`, `.timer`, Installationsanleitung) |
| Verwaltung | `systemctl enable/disable/restart/status` über `pkexec`; Ausgabe in eigenem scrollbaren Dialog |
| (intern) | Service-Override-Editor (`/etc/systemd/system/<name>.service.d/override.conf`) |

### Generierte Dateien
`generate_script()` schreibt drei Dateien in den konfigurierten Ausgabepfad:

- **`<name>.sh`** – Bash-Backup-Script mit `set -eo pipefail`, Dependency-Check, `sqlite3 VACUUM INTO` (mit `PRAGMA busy_timeout=30000`), LZ4-Kompression
- **`<name>.service`** – systemd Oneshot-Service (`ExecStart=/bin/bash "<pfad>"`, `After=local-fs.target`)
- **`<name>.timer`** – systemd-Timer mit `OnCalendar`

### Wichtige Design-Entscheidungen
- **`-t` (lz4 Test-Flag)** ist kein Kompressionsparameter: Es wird als separater `lz4 -t`-Schritt *nach* der Kompression in das generierte Script eingefügt, nicht in `LZ4_OPTS`.
- **Wallet-DB-Glob**: Das Standard-Muster lautet `blockchain_wallet_v2_*.sqlite` (nicht `blockchain_wallet_v2_mainnet_*`), um auch `r1`-Varianten zu erfassen. Im generierten Script wird die Suche mit `find "$WALLET_DB_DIR" -maxdepth 1 -name "$WALLET_DB_GLOB"` durchgeführt.
- **Service-Verwaltung**: Alle `systemctl`-Aufrufe laufen über `pkexec`. Die Ausgabe wird in `_show_result_dialog()` (scrollbares `Toplevel`) angezeigt, nicht in `messagebox`.
- **`_run_systemctl()`** gibt `(ok, unit, output)` zurück und zeigt selbst keine Dialoge.
