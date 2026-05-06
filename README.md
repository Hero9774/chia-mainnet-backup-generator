# Chia Mainnet Backup Generator

![Screenshot der Anwendung](screenshot.png)

GUI-Anwendung (Tkinter, Dark-Theme) zur Generierung von automatisierten Backup-Skripten für die Chia-Blockchain-Datenbank unter Linux.

## Funktionen

- Generiert ein Bash-Backup-Script (`sqlite3 VACUUM INTO` + LZ4-Komprimierung)
- Erstellt passende systemd `.service`- und `.timer`-Dateien für wöchentliche/monatliche Ausführung
- Integrierte systemd-Verwaltung (enable / disable / restart / status) über `pkexec`
- Einmal-Backup direkt aus der GUI ausführbar
- Live-Vorschau aller generierten Dateien

## Voraussetzungen

- Python 3.8+ mit `tkinter` (in der Regel in `python3-tk` enthalten)
- `sqlite3` ≥ 3.27 (für `VACUUM INTO`)
- `lz4`

```bash
sudo apt install python3-tk sqlite3 lz4
```

## Starten

```bash
python3 chia_mainnet_backup_generator.py
```

Erfordert eine grafische Umgebung (X11 oder Wayland). Keine weiteren Abhängigkeiten außer der Python-Standardbibliothek.

## Generierte Dateien

| Datei | Beschreibung |
|-------|-------------|
| `<name>.sh` | Bash-Script: VACUUM INTO + LZ4, mit `PRAGMA busy_timeout` |
| `<name>.service` | systemd Oneshot-Service |
| `<name>.timer` | systemd-Timer (`OnCalendar`) |
| `INSTALLATION.txt` | Schritt-für-Schritt-Installationsanleitung |

## Hinweise

- Die Wallet-DB wird per Glob (`blockchain_wallet_v2_*.sqlite`) gesucht, da der Fingerprint im Dateinamen vom Master-Key abhängt.
- Das Script verwendet `set -eo pipefail` und `PRAGMA busy_timeout=30000`, um Fehler bei laufendem Chia-Daemon abzufangen.
- Der lz4-Flag `-t` (Verifikation) wird als separater Schritt nach der Komprimierung eingefügt, nicht als Kompressionsparameter.
