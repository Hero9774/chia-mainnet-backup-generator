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
| Kompression | LZ4-Stufe (1–12) und Flags; `-k` und `--rm` schließen sich gegenseitig aus (Tkinter-Trace); Abschnitt „Aufbewahrung" mit `keep_generations` (1–20) |
| Vorschau | Live-Vorschau der generierten Dateien (`.sh`, `.service`, `.timer`, Installationsanleitung) |
| Verwaltung | `systemctl enable/disable/restart/status` über `pkexec`; Ausgabe in eigenem scrollbaren Dialog |
| (intern) | Service-Override-Editor (`/etc/systemd/system/<name>.service.d/override.conf`) |

### Generierte Dateien
`generate_script()` schreibt drei Dateien in den konfigurierten Ausgabepfad:

- **`<name>.sh`** – Bash-Backup-Script mit `set -euo pipefail`, Dependency-Check, Vorprüfungen (Mount + freier Speicherplatz), `sqlite3 VACUUM INTO` (mit `PRAGMA busy_timeout=30000`), LZ4-Kompression, Staging-Transfer und Generationen-Retention
- **`<name>.service`** – systemd Oneshot-Service (`ExecStart=/bin/bash "<pfad>"`, `After=local-fs.target`, `RequiresMountsFor` für alle beteiligten Mounts)
- **`<name>.timer`** – systemd-Timer mit `OnCalendar`
- **`install.sh`** – idempotentes Installationsscript (kopiert Units, `daemon-reload`, `enable --now`)

### Vorprüfungen im generierten Script
Vor dem ersten Schreibvorgang prüft das Script zwei Dinge und bricht sonst mit Exit 1 ab — noch **vor** `mkdir -p`, damit kein Ordner auf der falschen Partition entsteht:

- **Mount**: `mount_point_of()` läuft den Pfad hoch bis zum ersten existierenden Element und liest `stat -c %m`. Ist der Mountpunkt `/`, gilt der erwartete Datenträger als nicht eingebunden (typisch bei `nofail` in der fstab) — sonst würde eine mehrere hundert GB große VACUUM-Kopie die Systempartition volllaufen lassen. Bewusst gewollte Root-Pfade über `ALLOW_ROOT_FS=true` erlauben.
- **Speicherplatz**: `check_space()` vergleicht `df` gegen Faktor × Summe der Quell-Datenbanken (Mainnet + aufgelöste Wallet-DB). `MIN_FREE_FACTOR_WORK` ist **1.5** bei `--rm` und **2.0** bei `-k` (dort bleibt die VACUUM-Kopie neben dem Archiv liegen), `MIN_FREE_FACTOR_OUTPUT` ist **1.2** (neues Archiv, während der alte Stand noch im Ziel liegt).

Die Wallet-DB wird deshalb **vor** den Prüfungen per `find` aufgelöst, damit ihre Größe in den Platzbedarf eingeht.

Dieselbe Rechnung läuft schon in der GUI: `browse_directory(var, space_factor, label)` lehnt eine Ordnerauswahl ab und öffnet den Browser erneut, wenn `_check_space_for()` zu wenig Platz meldet (`_source_size_bytes()` × Faktor gegen `shutil.disk_usage`). `_confirm_space_before_generate()` fängt zusätzlich manuell eingetippte Pfade beim Generieren ab (Rückfrage mit Standard „Nein"). Ist die Quell-DB nicht lesbar, liefert `_source_size_bytes()` 0 und es wird **nicht** blockiert.

### Wichtige Design-Entscheidungen
- **`-t` (lz4 Test-Flag)** ist kein Kompressionsparameter: Es wird als separater `lz4 -t -q`-Schritt *nach* der Kompression in das generierte Script eingefügt, nicht in `LZ4_OPTS`.
- **Staging**: Kompression läuft immer in `WORK_DIR`; erst nach erfolgreichem Abschluss aller Datenbanken wird per `mv` ins Ziel verschoben. Bei einem Fehler räumt `trap cleanup_on_error ERR` die Fragmente des aktuellen Timestamps auf und der alte Backup-Stand bleibt unangetastet.
- **Retention** erfolgt pro Backup-Familie (Dateiname ohne `_YYYYMMDD_HHMMSS`), nicht global über den Timestamp — damit überlebt eine Wallet-Sicherung auch dann, wenn im selben Lauf keine Mainnet-Sicherung entstand.
- **`_mounts_for_paths(paths, only_network)`** liest `/proc/mounts`. `only_network=True` liefert nur cifs/nfs/sshfs-Mounts (für `After=`/`Wants=network-online.target`), `only_network=False` alle echten Mounts außer `/` und den Pseudo-Dateisystemen (für ein gesammeltes `RequiresMountsFor=`). So wartet systemd auch auf lokale externe Platten.
- **Wallet-DB-Glob**: Das Standard-Muster lautet `blockchain_wallet_v2_*.sqlite` (nicht `blockchain_wallet_v2_mainnet_*`), um auch `r1`-Varianten zu erfassen. Im generierten Script wird die Suche mit `find "$WALLET_DB_DIR" -maxdepth 1 -name "$WALLET_DB_GLOB"` durchgeführt.
- **Service-Verwaltung**: Alle `systemctl`-Aufrufe laufen über `pkexec`. Die Ausgabe wird in `_show_result_dialog()` (scrollbares `Toplevel`) angezeigt, nicht in `messagebox`.
- **`_run_systemctl()`** gibt `(ok, unit, output)` zurück und zeigt selbst keine Dialoge.
