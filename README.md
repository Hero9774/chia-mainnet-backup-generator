# Chia Mainnet Backup Generator

![Screenshot der Anwendung](screenshot.png)

GUI-Anwendung (Tkinter, Dark-Theme) zur Generierung von automatisierten Backup-Skripten für die Chia-Blockchain-Datenbank unter Linux.

> **English summary** — A Tkinter GUI that generates automated backup scripts for the Chia blockchain database on Linux. It writes a Bash script (`sqlite3 VACUUM INTO` plus LZ4 compression) along with matching systemd `.service` and `.timer` units for weekly or monthly runs.
>
> Backing up a 240 GB SQLite database has two failure modes that silently destroy a system, and this tool guards against both. If the work or output directory resolves to the root partition, the expected drive is not mounted — a common outcome with `nofail` in `/etc/fstab` — so the script aborts instead of letting `mkdir -p` quietly fill the system disk. It also verifies free space up front: 1.5× the source database size in the work directory (2.0× with `lz4 -k`) and 1.2× in the output directory. The same calculation runs in the GUI, which refuses a directory that is too small and tells you exactly how much is missing.
>
> Compression happens in the work directory; archives are moved to their destination only after every database has been backed up and verified, so a failed run leaves the previous backup untouched. Retention keeps N generations per database. The rest of the documentation is in German — the generated scripts and their comments are German as well.

## Funktionen

- Generiert ein Bash-Backup-Script (`sqlite3 VACUUM INTO` + LZ4-Komprimierung)
- Erstellt passende systemd `.service`- und `.timer`-Dateien für wöchentliche/monatliche Ausführung
- Prüft freien Speicherplatz schon bei der Ordnerauswahl und blockiert zu kleine Datenträger
- Prüft vor jedem Lauf, ob die Zieldatenträger gemountet sind — schützt die Systempartition
- Staging-Workflow: Kompression im Arbeitsordner, Verschieben ins Ziel erst nach Erfolg
- Aufbewahrung mehrerer Backup-Generationen pro Datenbank
- Integrierte systemd-Verwaltung (enable / disable / restart / status) über `pkexec`
- Einmal-Backup direkt aus der GUI ausführbar
- Live-Vorschau aller generierten Dateien
- Datei-Browser mit SMB-Unterstützung und Profil-Persistenz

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
| `<name>.sh` | Bash-Script: Vorprüfungen, VACUUM INTO + LZ4, Staging-Transfer, Retention |
| `<name>.service` | systemd Oneshot-Service (mit `RequiresMountsFor`) |
| `<name>.timer` | systemd-Timer (`OnCalendar`) |
| `install.sh` | Idempotentes Installationsscript (Units kopieren, `daemon-reload`, `enable --now`) |

## Sicherheitsnetze im generierten Script

Vor dem ersten Schreibvorgang prüft das Script zwei Dinge und bricht andernfalls ab:

- **Mount-Prüfung**: Liegt der Arbeits- oder Ausgabeordner auf der Root-Partition, gilt der erwartete Datenträger als nicht eingebunden — typisch bei `nofail` in der `/etc/fstab`. Ohne diese Prüfung würde `mkdir -p` den Ordner still auf der Systemplatte anlegen und eine mehrere hundert GB große VACUUM-Kopie sie volllaufen lassen. Bewusst gewollte Root-Pfade lassen sich über `ALLOW_ROOT_FS=true` erlauben.
- **Speicherplatz-Prüfung**: Benötigt wird ein Faktor der Quell-Datenbankgröße — **1.5** im Arbeitsordner (VACUUM-Kopie plus entstehendes Archiv; **2.0** bei `-k`, da die Kopie dort liegen bleibt) und **1.2** im Ausgabeordner (neues Archiv, während der alte Stand noch liegt). Dieselbe Rechnung blockiert schon in der GUI die Auswahl eines zu kleinen Ordners.

Komprimiert wird immer im Arbeitsordner; ins Ziel verschoben wird erst, wenn alle Datenbanken erfolgreich gesichert und verifiziert sind. Bricht ein Schritt ab, räumt ein `ERR`-Trap die Fragmente auf und der vorhandene Backup-Stand bleibt unangetastet.

## Hinweise

- Die Wallet-DB wird per Glob (`blockchain_wallet_v2_*.sqlite`) gesucht, da der Fingerprint im Dateinamen vom Master-Key abhängt. Sie wird vor den Prüfungen aufgelöst, damit ihre Größe in den Platzbedarf eingeht.
- Das Script verwendet `set -euo pipefail` und `PRAGMA busy_timeout=30000`, um Fehler bei laufendem Chia-Daemon abzufangen.
- Der lz4-Flag `-t` (Verifikation) wird als separater Schritt nach der Komprimierung eingefügt, nicht als Kompressionsparameter.
- Alte Backups werden pro Datenbank-Familie aufgeräumt (Dateiname ohne Zeitstempel), gesteuert über „Generationen behalten" im Tab *Kompression*.
