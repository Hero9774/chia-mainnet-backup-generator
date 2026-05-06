#!/usr/bin/env python3
"""
Chia Mainnet Backup Script Generator
Erstellt systemd Service und Timer für automatische Chia-Mainnet-Backups
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import os
import subprocess
import shutil
from pathlib import Path
import threading


class FileBrowserDialog(tk.Toplevel):
    """Eigener Datei-/Ordner-Browser: Ordner oben, Dark-Theme."""

    def __init__(self, parent, colors, title="Öffnen", mode='file', initialdir=None):
        super().__init__(parent)
        self.result = None
        self.mode = mode        # 'file' oder 'directory'
        self.colors = colors
        self.current_dir = Path(initialdir or Path.home()).resolve()
        self.show_hidden = False

        self.title(title)
        self.geometry("760x530")
        self.configure(bg=colors['bg'])
        self.resizable(True, True)
        self.transient(parent)
        self.grab_set()

        self._build_ui()
        self._refresh()
        self.wait_window()

    def _build_ui(self):
        c = self.colors

        # Pfad-Leiste
        path_frame = tk.Frame(self, bg=c['bg'])
        path_frame.pack(fill='x', padx=10, pady=(10, 4))

        tk.Button(path_frame, text="↑  Übergeordnet",
                  bg=c['button_bg'], fg=c['fg'], activebackground=c['button_hover'],
                  font=('Arial', 11), relief='flat', padx=8, pady=4,
                  command=self._go_up).pack(side='left', padx=(0, 4))

        tk.Button(path_frame, text="/mnt",
                  bg=c['button_bg'], fg=c['accent'], activebackground=c['button_hover'],
                  font=('Arial', 11, 'bold'), relief='flat', padx=8, pady=4,
                  command=lambda: self._navigate_to('/mnt')).pack(side='left', padx=(0, 4))

        tk.Button(path_frame, text="/media",
                  bg=c['button_bg'], fg=c['accent'], activebackground=c['button_hover'],
                  font=('Arial', 11, 'bold'), relief='flat', padx=8, pady=4,
                  command=lambda: self._navigate_to('/media/hero')).pack(side='left', padx=(0, 8))

        self._hidden_btn = tk.Button(path_frame, text="Versteckte: aus",
                  bg=c['button_bg'], fg=c['fg'], activebackground=c['button_hover'],
                  font=('Arial', 10), relief='flat', padx=8, pady=4,
                  command=self._toggle_hidden)
        self._hidden_btn.pack(side='left', padx=(0, 4))

        self.path_var = tk.StringVar()
        path_entry = tk.Entry(path_frame, textvariable=self.path_var,
                              bg=c['entry_bg'], fg=c['fg'], insertbackground=c['fg'],
                              font=('Arial', 11), relief='flat')
        path_entry.pack(side='left', fill='x', expand=True, ipady=4)
        path_entry.bind('<Return>', lambda e: self._navigate_to_path())

        tk.Button(path_frame, text="→",
                  bg=c['button_bg'], fg=c['fg'], activebackground=c['button_hover'],
                  font=('Arial', 11), relief='flat', padx=8, pady=4,
                  command=self._navigate_to_path).pack(side='left', padx=(4, 0))

        # Spalten-Header
        header = tk.Frame(self, bg=c['button_bg'])
        header.pack(fill='x', padx=10)
        tk.Label(header, text="  Typ      Name", bg=c['button_bg'], fg=c['accent'],
                 font=('Arial', 10, 'bold'), anchor='w').pack(side='left', padx=4, pady=2)

        # Listbox + Scrollbar
        list_frame = tk.Frame(self, bg=c['bg'])
        list_frame.pack(fill='both', expand=True, padx=10, pady=(0, 6))

        scrollbar = tk.Scrollbar(list_frame, bg=c['button_bg'])
        scrollbar.pack(side='right', fill='y')

        self.listbox = tk.Listbox(
            list_frame,
            bg=c['text_bg'], fg=c['fg'],
            selectbackground=c['button_hover'], selectforeground=c['accent'],
            font=('Courier', 12),
            relief='flat', borderwidth=0,
            activestyle='none',
            yscrollcommand=scrollbar.set
        )
        self.listbox.pack(side='left', fill='both', expand=True)
        scrollbar.config(command=self.listbox.yview)

        self.listbox.bind('<Double-Button-1>', self._on_double_click)
        self.listbox.bind('<Return>', self._on_double_click)
        self.listbox.bind('<<ListboxSelect>>', self._on_select)

        # Auswahl-Zeile
        entry_frame = tk.Frame(self, bg=c['bg'])
        entry_frame.pack(fill='x', padx=10, pady=(0, 4))
        tk.Label(entry_frame, text="Auswahl:", bg=c['bg'], fg=c['fg'],
                 font=('Arial', 11), anchor='e', width=8).pack(side='left')
        self.filename_var = tk.StringVar()
        tk.Entry(entry_frame, textvariable=self.filename_var,
                 bg=c['entry_bg'], fg=c['fg'], insertbackground=c['fg'],
                 font=('Arial', 11), relief='flat').pack(side='left', fill='x', expand=True, ipady=4, padx=6)

        # Schaltflächen
        btn_frame = tk.Frame(self, bg=c['bg'])
        btn_frame.pack(fill='x', padx=10, pady=(0, 10))

        label = "Ordner wählen" if self.mode == 'directory' else "Öffnen"
        tk.Button(btn_frame, text=label,
                  bg=c['accent'], fg=c['bg'], activebackground=c['button_hover'],
                  font=('Arial', 11, 'bold'), relief='flat', padx=12, pady=5,
                  command=self._confirm).pack(side='right', padx=5)
        tk.Button(btn_frame, text="Abbruch",
                  bg=c['button_bg'], fg=c['fg'], activebackground=c['button_hover'],
                  font=('Arial', 11), relief='flat', padx=12, pady=5,
                  command=self.destroy).pack(side='right', padx=5)

    def _refresh(self):
        self.path_var.set(str(self.current_dir))
        self.listbox.delete(0, tk.END)
        self.items = []

        try:
            all_entries = list(self.current_dir.iterdir())
        except PermissionError:
            return

        dirs  = sorted([e for e in all_entries if e.is_dir()  and (self.show_hidden or not e.name.startswith('.'))], key=lambda p: p.name.lower())
        files = sorted([e for e in all_entries if e.is_file() and (self.show_hidden or not e.name.startswith('.'))], key=lambda p: p.name.lower())

        for entry in dirs:
            self.listbox.insert(tk.END, f"  [Ordner]  {entry.name}/")
            self.listbox.itemconfig(tk.END, fg='#7dd3fc')
            self.items.append(entry)

        for entry in files:
            self.listbox.insert(tk.END, f"  [Datei ]  {entry.name}")
            self.items.append(entry)

        self.filename_var.set(str(self.current_dir) if self.mode == 'directory' else '')

    def _go_up(self):
        parent = self.current_dir.parent
        if parent != self.current_dir:
            self.current_dir = parent
            self._refresh()

    def _toggle_hidden(self):
        self.show_hidden = not self.show_hidden
        if self.show_hidden:
            self._hidden_btn.config(text="Versteckte: an", fg=self.colors['accent'])
        else:
            self._hidden_btn.config(text="Versteckte: aus", fg=self.colors['fg'])
        self._refresh()

    def _navigate_to(self, path_str):
        path = Path(path_str)
        if path.is_dir():
            self.current_dir = path.resolve()
            self._refresh()

    def _navigate_to_path(self):
        path = Path(self.path_var.get()).expanduser()
        if path.is_dir():
            self.current_dir = path.resolve()
            self._refresh()

    def _on_double_click(self, event=None):
        sel = self.listbox.curselection()
        if not sel:
            return
        entry = self.items[sel[0]]
        if entry.is_dir():
            self.current_dir = entry
            self._refresh()
        elif self.mode == 'file':
            self.result = str(entry)
            self.destroy()

    def _on_select(self, event=None):
        sel = self.listbox.curselection()
        if not sel:
            return
        entry = self.items[sel[0]]
        if self.mode == 'file' and entry.is_file():
            self.filename_var.set(entry.name)
        elif self.mode == 'directory' and entry.is_dir():
            self.filename_var.set(str(entry))

    def _confirm(self):
        if self.mode == 'directory':
            sel = self.listbox.curselection()
            if sel and self.items[sel[0]].is_dir():
                self.result = str(self.items[sel[0]])
            else:
                self.result = str(self.current_dir)
        else:
            name = self.filename_var.get().strip()
            if name:
                candidate = Path(name) if Path(name).is_absolute() else self.current_dir / name
                if candidate.exists():
                    self.result = str(candidate)
            else:
                sel = self.listbox.curselection()
                if sel and self.items[sel[0]].is_file():
                    self.result = str(self.items[sel[0]])
        self.destroy()


class ChiaBackupGenerator:
    def __init__(self, root):
        self.root = root
        self.root.title("Chia Mainnet Backup Script Generator")
        self.root.geometry("1100x900")  # Kompakte Größe
        
        # Aktuellen Benutzernamen ermitteln
        self.username = os.getenv('USER') or os.getenv('USERNAME') or 'user'
        
        # Standard-Werte mit echtem Benutzernamen
        self.defaults = {
            'mainnet_db': f'/home/{self.username}/.chia/mainnet/db/blockchain_v2_mainnet.sqlite',
            'wallet_db': f'/home/{self.username}/.chia/mainnet/wallet/db/blockchain_wallet_v2_*.sqlite',
            'work_dir': '/tmp/chia_backup_work',
            'output_dir': f'/home/{self.username}/chia_backups',
            'script_output': f'/home/{self.username}/chia_backup_service',
            'service_name': 'chia-backup',
            'compression_level': '6',
            'use_wallet': False,
            'schedule_type': 'weekly',
            'schedule_day': 'Mo',
            'schedule_hour': '03',
            'schedule_minute': '00'
        }
        
        # LZ4 Optionen
        self.lz4_options = {
            'overwrite': True,
            'preserve': False,
            'remove': True,
            'verbose': True,
            'quiet': False,
            'test': False,
            'favor_dec': False
        }
        
        # Farben aus dem Screenshot
        self.colors = {
            'bg': '#0d1b1e',
            'fg': '#e0e0e0',
            'accent': '#4ade80',
            'button_bg': '#1a3a3e',
            'button_hover': '#2a4a4e',
            'entry_bg': '#1a2a2e',
            'text_bg': '#0a1518'
        }
        
        self.configure_styles()
        self.create_widgets()
        self.check_dependencies()
    
    def configure_styles(self):
        """Konfiguriert das Farbschema und die Schriftgrößen"""
        style = ttk.Style()
        style.theme_use('clam')
        
        # Hintergrundfarben
        self.root.configure(bg=self.colors['bg'])
        
        # TFrame Style
        style.configure('TFrame', background=self.colors['bg'])
        
        # TLabel Style - Einheitliche Schrift
        style.configure('TLabel',
                       background=self.colors['bg'],
                       foreground=self.colors['fg'],
                       font=('Arial', 12))

        style.configure('Header.TLabel',
                       background=self.colors['bg'],
                       foreground=self.colors['accent'],
                       font=('Arial', 12, 'bold'))
        
        # TButton Style - Einheitliche Buttons
        style.configure('TButton',
                       background=self.colors['button_bg'],
                       foreground=self.colors['fg'],
                       borderwidth=1,
                       focuscolor='none',
                       font=('Arial', 12),
                       padding=8)
        
        style.map('TButton',
                 background=[('active', self.colors['button_hover']),
                            ('pressed', self.colors['accent'])])

        # Browse-Button: Akzentfarbe, gut sichtbar
        style.configure('Browse.TButton',
                       background=self.colors['accent'],
                       foreground=self.colors['bg'],
                       borderwidth=0,
                       focuscolor='none',
                       font=('Arial', 12, 'bold'),
                       padding=8)
        style.map('Browse.TButton',
                 background=[('active', '#22c55e'),
                            ('pressed', '#16a34a')])
        
        # TEntry Style - Einheitliche Eingabefelder
        style.configure('TEntry',
                       fieldbackground=self.colors['entry_bg'],
                       foreground=self.colors['fg'],
                       borderwidth=1,
                       font=('Arial', 12))
        
        # TCheckbutton Style
        style.configure('TCheckbutton',
                       background=self.colors['bg'],
                       foreground=self.colors['fg'],
                       font=('Arial', 12),
                       indicatorsize=18)  # Größe der Checkbox an Schriftgröße anpassen

        # TRadiobutton Style
        style.configure('TRadiobutton',
                       background=self.colors['bg'],
                       foreground=self.colors['fg'],
                       font=('Arial', 12),
                       indicatorsize=18)  # Größe der Radiobutton an Schriftgröße anpassen
        
        # TCombobox Style
        style.configure('TCombobox',
                       fieldbackground=self.colors['entry_bg'],
                       background=self.colors['button_bg'],
                       foreground=self.colors['fg'],
                       font=('Arial', 12),
                       arrowsize=28,
                       padding=4)
        
        # Notebook Style
        style.configure('TNotebook',
                       background=self.colors['bg'],
                       borderwidth=0)

        # Gleichmäßige Tab-Größe (feste Breite durch padding)
        style.configure('TNotebook.Tab',
                       background=self.colors['button_bg'],
                       foreground=self.colors['fg'],
                       padding=[40, 10],  # Erhöhtes horizontales padding für gleiche Breite
                       font=('Arial', 12))

        # Gleiche Größe für ausgewählte und nicht ausgewählte Tabs
        style.map('TNotebook.Tab',
                 background=[('selected', self.colors['accent'])],
                 foreground=[('selected', self.colors['bg'])],
                 padding=[('selected', [40, 10])])  # Gleiche padding-Werte für ausgewählte Tabs
        
        # Progressbar Style
        style.configure('TProgressbar',
                       background=self.colors['accent'],
                       troughcolor=self.colors['entry_bg'],
                       borderwidth=0,
                       thickness=25)
    
    def create_widgets(self):
        # Buttons am unteren Rand zuerst packen (damit sie immer sichtbar sind)
        button_frame = ttk.Frame(self.root)
        button_frame.pack(side='bottom', fill='x', padx=10, pady=10)

        ttk.Button(button_frame, text="Script generieren",
                   command=self.generate_script).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Vorschau aktualisieren",
                   command=self.update_preview).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Beenden",
                   command=self.root.quit).pack(side='right', padx=5)

        # Notebook (Tabs) - füllt den verbleibenden Raum
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill='both', expand=True, padx=10, pady=(10, 0))

        # Tab 1: Pfade
        self.tab_paths = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_paths, text='Pfade')
        self.create_paths_tab()

        # Tab 2: Kompression
        self.tab_compression = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_compression, text='Kompression')
        self.create_compression_tab()

        # Tab 3: Vorschau
        self.tab_preview = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_preview, text='Vorschau')
        self.create_preview_tab()

        # Tab 4: Verwaltung
        self.tab_management = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_management, text='Verwaltung')
        self.create_management_tab()
    
    def create_paths_tab(self):
        frame = ttk.Frame(self.tab_paths, padding=15)
        frame.pack(fill='both', expand=True)
        
        # Mainnet Datenbank
        ttk.Label(frame, text="Mainnet Datenbank:").grid(row=0, column=0, sticky='w', pady=8)
        self.mainnet_db_var = tk.StringVar(value=self.defaults['mainnet_db'])
        ttk.Entry(frame, textvariable=self.mainnet_db_var, width=40, font=('Arial', 12)).grid(row=0, column=1, padx=5, sticky='ew')
        ttk.Button(frame, text="  Durchsuchen  ", style='Browse.TButton',
                   command=lambda: self.browse_file(self.mainnet_db_var)).grid(row=0, column=2, padx=5)

        # Wallet Datenbank
        ttk.Label(frame, text="Wallet Datenbank:").grid(row=1, column=0, sticky='w', pady=8)
        self.wallet_db_var = tk.StringVar(value=self.defaults['wallet_db'])
        ttk.Entry(frame, textvariable=self.wallet_db_var, width=40, font=('Arial', 12)).grid(row=1, column=1, padx=5, sticky='ew')
        ttk.Button(frame, text="  Durchsuchen  ", style='Browse.TButton',
                   command=lambda: self.browse_file(self.wallet_db_var)).grid(row=1, column=2, padx=5)
        
        self.use_wallet_var = tk.BooleanVar(value=self.defaults['use_wallet'])
        tk.Checkbutton(
            frame, text="  Wallet-Backup aktivieren  ", variable=self.use_wallet_var,
            indicatoron=False,
            bg='#1a3a2a',
            fg='#0d1b1e',
            selectcolor=self.colors['accent'],
            activebackground='#22533a',
            activeforeground='#0d1b1e',
            font=('Arial', 12, 'bold'),
            relief='flat', bd=1,
            padx=10, pady=6,
            cursor='hand2'
        ).grid(row=2, column=1, sticky='w', pady=8)
        
        # Arbeitsordner
        ttk.Label(frame, text="Arbeitsordner:").grid(row=3, column=0, sticky='w', pady=8)
        self.work_dir_var = tk.StringVar(value=self.defaults['work_dir'])
        ttk.Entry(frame, textvariable=self.work_dir_var, width=40, font=('Arial', 12)).grid(row=3, column=1, padx=5, sticky='ew')
        ttk.Button(frame, text="  Durchsuchen  ", style='Browse.TButton',
                   command=lambda: self.browse_directory(self.work_dir_var)).grid(row=3, column=2, padx=5)

        # Ausgabeordner
        ttk.Label(frame, text="Ausgabeordner (Backups):").grid(row=4, column=0, sticky='w', pady=8)
        self.output_dir_var = tk.StringVar(value=self.defaults['output_dir'])
        ttk.Entry(frame, textvariable=self.output_dir_var, width=40, font=('Arial', 12)).grid(row=4, column=1, padx=5, sticky='ew')
        ttk.Button(frame, text="  Durchsuchen  ", style='Browse.TButton',
                   command=lambda: self.browse_directory(self.output_dir_var)).grid(row=4, column=2, padx=5)

        # Script-Ausgabe
        ttk.Label(frame, text="Script-Ausgabepfad:").grid(row=5, column=0, sticky='w', pady=8)
        self.script_output_var = tk.StringVar(value=self.defaults['script_output'])
        ttk.Entry(frame, textvariable=self.script_output_var, width=40, font=('Arial', 12)).grid(row=5, column=1, padx=5, sticky='ew')
        ttk.Button(frame, text="  Durchsuchen  ", style='Browse.TButton',
                   command=lambda: self.browse_directory(self.script_output_var)).grid(row=5, column=2, padx=5)

        # Service Name
        ttk.Label(frame, text="Service Name:").grid(row=6, column=0, sticky='w', pady=8)
        self.service_name_var = tk.StringVar(value=self.defaults['service_name'])
        ttk.Entry(frame, textvariable=self.service_name_var, width=40, font=('Arial', 12)).grid(row=6, column=1, padx=5, sticky='ew')
        
        # Zeitplan
        ttk.Separator(frame, orient='horizontal').grid(row=7, column=0, columnspan=3, sticky='ew', pady=15)
        ttk.Label(frame, text="Backup-Zeitplan", style='Header.TLabel').grid(row=8, column=0, columnspan=3, pady=8)
        
        self.schedule_type_var = tk.StringVar(value=self.defaults['schedule_type'])
        ttk.Radiobutton(frame, text="Wöchentlich", variable=self.schedule_type_var, 
                        value='weekly', command=self.update_schedule_ui).grid(row=9, column=0, sticky='w')
        ttk.Radiobutton(frame, text="Monatlich", variable=self.schedule_type_var, 
                        value='monthly', command=self.update_schedule_ui).grid(row=9, column=1, sticky='w')
        
        # Wochentag/Monatstag
        ttk.Label(frame, text="Tag:").grid(row=10, column=0, sticky='w', pady=8)
        self.schedule_day_var = tk.StringVar(value=self.defaults['schedule_day'])
        self.day_combo = ttk.Combobox(frame, textvariable=self.schedule_day_var, width=15, font=('Arial', 12))
        self.day_combo.grid(row=10, column=1, sticky='w', padx=5)
        
        # Uhrzeit
        ttk.Label(frame, text="Uhrzeit (HH:MM):").grid(row=11, column=0, sticky='w', pady=8)
        time_frame = ttk.Frame(frame)
        time_frame.grid(row=11, column=1, sticky='w')
        
        self.hour_var = tk.StringVar(value=self.defaults['schedule_hour'])
        ttk.Spinbox(time_frame, from_=0, to=23, textvariable=self.hour_var,
                    width=5, format='%02.0f', font=('Arial', 12)).pack(side='left')
        ttk.Label(time_frame, text=":").pack(side='left', padx=5)
        self.minute_var = tk.StringVar(value=self.defaults['schedule_minute'])
        ttk.Spinbox(time_frame, from_=0, to=59, textvariable=self.minute_var,
                    width=5, format='%02.0f', font=('Arial', 12)).pack(side='left')
        
        # One-Shot Backup Bereich
        ttk.Separator(frame, orient='horizontal').grid(row=12, column=0, columnspan=3, sticky='ew', pady=15)
        ttk.Label(frame, text="Einmal-Backup", style='Header.TLabel').grid(row=13, column=0, columnspan=3, pady=8)
        
        # Backup Button
        ttk.Button(frame, text="Einmal-Backup jetzt ausführen", 
                   command=self.run_oneshot_backup).grid(row=14, column=0, columnspan=3, pady=10)
        
        # Fortschrittsanzeige
        ttk.Label(frame, text="Fortschritt:").grid(row=15, column=0, sticky='w', pady=8)
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(frame, variable=self.progress_var, maximum=100, mode='determinate')
        self.progress_bar.grid(row=15, column=1, columnspan=2, sticky='ew', padx=5)
        
        # Status-Label
        self.status_var = tk.StringVar(value="Bereit")
        status_label = ttk.Label(frame, textvariable=self.status_var, foreground=self.colors['accent'])
        status_label.grid(row=16, column=0, columnspan=3, pady=5)
        
        # Ausgabefenster für Befehle und Fehler
        ttk.Label(frame, text="Backup-Ausgabe:", style='Header.TLabel').grid(row=17, column=0, columnspan=3, pady=8, sticky='w')
        
        output_frame = ttk.Frame(frame)
        output_frame.grid(row=18, column=0, columnspan=3, sticky='nsew', pady=5)
        
        self.output_text = scrolledtext.ScrolledText(output_frame, height=10, width=80,
                                                      wrap=tk.WORD,
                                                      bg=self.colors['text_bg'],
                                                      fg=self.colors['fg'],
                                                      font=('Courier', 12))
        self.output_text.pack(fill='both', expand=True)
        
        # Grid-Gewichte setzen
        frame.grid_rowconfigure(18, weight=1)
        frame.grid_columnconfigure(1, weight=1)
        
        self.update_schedule_ui()
    
    def create_compression_tab(self):
        frame = ttk.Frame(self.tab_compression, padding=15)
        frame.pack(fill='both', expand=True)
        
        ttk.Label(frame, text="LZ4 Kompressionseinstellungen", 
                  style='Header.TLabel').grid(row=0, column=0, columnspan=2, pady=15)
        
        # Kompressionsstufe
        ttk.Label(frame, text="Kompressionsstufe:").grid(row=1, column=0, sticky='w', pady=8)
        self.compression_level_var = tk.StringVar(value=self.defaults['compression_level'])
        ttk.Combobox(frame, textvariable=self.compression_level_var,
                     values=[str(i) for i in range(1, 13)],
                     width=4, font=('Arial', 12), state='readonly'
                     ).grid(row=1, column=1, sticky='w', padx=5)
        
        ttk.Label(frame, text="1 = schnell (Standard), 12 = langsam/beste Kompression").grid(
            row=2, column=0, columnspan=2, sticky='w', padx=5, pady=5)
        
        ttk.Separator(frame, orient='horizontal').grid(row=3, column=0, columnspan=2, sticky='ew', pady=15)
        
        # LZ4 Optionen
        ttk.Label(frame, text="LZ4 Optionen:", style='Header.TLabel').grid(row=4, column=0, columnspan=2, sticky='w', pady=10)
        
        row = 5
        self.lz4_vars = {}
        
        options_list = [
            ('overwrite', '-f : Ausgabe ohne Nachfrage überschreiben'),
            ('preserve', '-k : Quelldateien beibehalten'),
            ('remove', '--rm : Quelldateien nach Kompression entfernen'),
            ('verbose', '-v : Ausführlicher Modus'),
            ('quiet', '-q : Warnungen unterdrücken'),
            ('test', '-t : Integrität der Ausgabedatei nach Kompression prüfen'),
            ('favor_dec', '--favor-decSpeed : Schnellere Dekompression')
        ]
        
        for key, text in options_list:
            var = tk.BooleanVar(value=self.lz4_options[key])
            self.lz4_vars[key] = var
            tk.Checkbutton(
                frame, text=f"  {text}  ", variable=var,
                indicatoron=False,
                bg='#1a3a2a',
                fg='#0d1b1e',
                selectcolor=self.colors['accent'],
                activebackground='#22533a',
                activeforeground='#0d1b1e',
                font=('Arial', 12, 'bold'),
                relief='flat',
                bd=1,
                padx=10, pady=6,
                cursor='hand2'
            ).grid(row=row, column=0, columnspan=2, sticky='w', pady=3)
            row += 1

        # -k und --rm schließen sich gegenseitig aus
        self._lz4_mutex_guard = False
        self.lz4_vars['remove'].trace_add('write', self._on_remove_toggled)
        self.lz4_vars['preserve'].trace_add('write', self._on_preserve_toggled)

    def _on_remove_toggled(self, *_):
        if self._lz4_mutex_guard:
            return
        if self.lz4_vars['remove'].get():
            self._lz4_mutex_guard = True
            self.lz4_vars['preserve'].set(False)
            self._lz4_mutex_guard = False

    def _on_preserve_toggled(self, *_):
        if self._lz4_mutex_guard:
            return
        if self.lz4_vars['preserve'].get():
            self._lz4_mutex_guard = True
            self.lz4_vars['remove'].set(False)
            self._lz4_mutex_guard = False

    def create_preview_tab(self):
        frame = ttk.Frame(self.tab_preview, padding=15)
        frame.pack(fill='both', expand=True)
        
        ttk.Label(frame, text="Vorschau der generierten Dateien", 
                  style='Header.TLabel').pack(pady=15)
        
        # Button zum Aktualisieren der Vorschau
        ttk.Button(frame, text="Vorschau aktualisieren", 
                   command=self.update_preview).pack(pady=10)
        
        # Notebook für die verschiedenen Dateien
        self.preview_notebook = ttk.Notebook(frame)
        self.preview_notebook.pack(fill='both', expand=True, pady=10)
        
        # Tab für Backup-Script
        script_frame = ttk.Frame(self.preview_notebook)
        self.preview_notebook.add(script_frame, text='Backup Script (.sh)')
        self.script_preview = scrolledtext.ScrolledText(script_frame, height=20, width=80,
                                                         wrap=tk.NONE,
                                                         bg=self.colors['text_bg'],
                                                         fg=self.colors['fg'],
                                                         font=('Courier', 12))
        self.script_preview.pack(fill='both', expand=True)

        # Tab für Service-Datei
        service_frame = ttk.Frame(self.preview_notebook)
        self.preview_notebook.add(service_frame, text='Service (.service)')
        self.service_preview = scrolledtext.ScrolledText(service_frame, height=20, width=80,
                                                          wrap=tk.NONE,
                                                          bg=self.colors['text_bg'],
                                                          fg=self.colors['fg'],
                                                          font=('Courier', 12))
        self.service_preview.pack(fill='both', expand=True)

        # Tab für Timer-Datei
        timer_frame = ttk.Frame(self.preview_notebook)
        self.preview_notebook.add(timer_frame, text='Timer (.timer)')
        self.timer_preview = scrolledtext.ScrolledText(timer_frame, height=20, width=80,
                                                        wrap=tk.NONE,
                                                        bg=self.colors['text_bg'],
                                                        fg=self.colors['fg'],
                                                        font=('Courier', 12))
        self.timer_preview.pack(fill='both', expand=True)

        # Tab für Installations-Anleitung
        install_frame = ttk.Frame(self.preview_notebook)
        self.preview_notebook.add(install_frame, text='Installation')
        self.install_preview = scrolledtext.ScrolledText(install_frame, height=20, width=80,
                                                          wrap=tk.WORD,
                                                          bg=self.colors['text_bg'],
                                                          fg=self.colors['fg'],
                                                          font=('Courier', 12))
        self.install_preview.pack(fill='both', expand=True)
        
        # Buttons zum Kopieren
        button_frame = ttk.Frame(frame)
        button_frame.pack(fill='x', pady=10)
        
        ttk.Button(button_frame, text="Script in Zwischenablage", 
                   command=lambda: self.copy_to_clipboard(self.script_preview)).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Service in Zwischenablage", 
                   command=lambda: self.copy_to_clipboard(self.service_preview)).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Timer in Zwischenablage", 
                   command=lambda: self.copy_to_clipboard(self.timer_preview)).pack(side='left', padx=5)
        
        # Initiale Vorschau laden
        self.update_preview()
    
    def update_preview(self):
        """Aktualisiert die Vorschau aller generierten Dateien"""
        try:
            # Backup-Script
            self.script_preview.delete('1.0', tk.END)
            self.script_preview.insert('1.0', self.generate_backup_script())
            
            # Service-Datei
            self.service_preview.delete('1.0', tk.END)
            self.service_preview.insert('1.0', self.generate_systemd_service())
            
            # Timer-Datei
            self.timer_preview.delete('1.0', tk.END)
            self.timer_preview.insert('1.0', self.generate_systemd_timer())
            
            # Installations-Anleitung
            output_dir = Path(self.script_output_var.get())
            service_name = self.service_name_var.get()
            
            install_instructions = f"""# Installation der Chia Backup Services
# =====================================

## 1. Dateien kopieren (nach Generierung):
sudo cp {output_dir}/{service_name}.service /etc/systemd/system/
sudo cp {output_dir}/{service_name}.timer /etc/systemd/system/

## 2. systemd neu laden:
sudo systemctl daemon-reload

## 3. Timer aktivieren und starten:
sudo systemctl enable {service_name}.timer
sudo systemctl start {service_name}.timer

## 4. Status prüfen:
sudo systemctl status {service_name}.timer
sudo systemctl list-timers | grep {service_name}

## 5. Nächste geplante Ausführung anzeigen:
systemctl list-timers

## 6. Einmalig manuell ausführen (zum Testen):
sudo systemctl start {service_name}.service

## 7. Logs anzeigen:
sudo journalctl -u {service_name}.service -f

## 8. Service deaktivieren (falls gewünscht):
sudo systemctl stop {service_name}.timer
sudo systemctl disable {service_name}.timer

## Wichtige Hinweise:
- Das Backup-Script wird als User '{self.username}' ausgeführt
- Stelle sicher, dass alle Pfade korrekt sind und Schreibrechte bestehen
- Alte .lz4-Dateien werden vor jedem Backup automatisch gelöscht
- Zeitplan: {self.get_schedule_description()}
"""
            
            self.install_preview.delete('1.0', tk.END)
            self.install_preview.insert('1.0', install_instructions)
            
        except Exception as e:
            messagebox.showerror("Fehler", f"Fehler beim Aktualisieren der Vorschau:\n{e}")
    
    def get_schedule_description(self):
        """Gibt eine lesbare Beschreibung des Zeitplans zurück"""
        if self.schedule_type_var.get() == 'weekly':
            day_map = {'Mo': 'Montag', 'Di': 'Dienstag', 'Mi': 'Mittwoch', 
                      'Do': 'Donnerstag', 'Fr': 'Freitag', 'Sa': 'Samstag', 'So': 'Sonntag'}
            day = day_map.get(self.schedule_day_var.get(), self.schedule_day_var.get())
            return f"Wöchentlich jeden {day} um {self.hour_var.get()}:{self.minute_var.get()} Uhr"
        else:
            day = self.schedule_day_var.get()
            return f"Monatlich am {day}. Tag um {self.hour_var.get()}:{self.minute_var.get()} Uhr"
    
    def copy_to_clipboard(self, text_widget):
        """Kopiert den Inhalt eines Text-Widgets in die Zwischenablage"""
        content = text_widget.get('1.0', tk.END)
        self.root.clipboard_clear()
        self.root.clipboard_append(content)
        messagebox.showinfo("Erfolg", "In Zwischenablage kopiert!")
    
    def create_management_tab(self):
        frame = ttk.Frame(self.tab_management, padding=15)
        frame.pack(fill='both', expand=True)
        
        ttk.Label(frame, text="Service-Verwaltung", 
                  style='Header.TLabel').pack(pady=15)
        
        # Service-Buttons
        button_frame = ttk.Frame(frame)
        button_frame.pack(fill='x', pady=15)
        
        ttk.Button(button_frame, text="Service aktivieren", 
                   command=self.enable_service).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Service deaktivieren", 
                   command=self.disable_service).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Service neustarten", 
                   command=self.restart_service).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Service-Status", 
                   command=self.show_service_status).pack(side='left', padx=5)
        
        # systemctl edit Bereich
        ttk.Label(frame, text="Service Override (systemctl edit):").pack(pady=10)
        
        edit_frame = ttk.Frame(frame)
        edit_frame.pack(fill='both', expand=True, pady=5)

        self.edit_text = scrolledtext.ScrolledText(edit_frame, height=20, width=80,
                                                    bg=self.colors['text_bg'],
                                                    fg=self.colors['fg'],
                                                    font=('Courier', 12))
        self.edit_text.pack(fill='both', expand=True)
        
        button_frame2 = ttk.Frame(frame)
        button_frame2.pack(fill='x', pady=10)
        
        ttk.Button(button_frame2, text="Override laden", 
                   command=self.load_override).pack(side='left', padx=5)
        ttk.Button(button_frame2, text="Override speichern", 
                   command=self.save_override).pack(side='left', padx=5)
    
    def browse_file(self, var):
        initialdir = str(Path(var.get()).parent) if var.get() and Path(var.get()).parent.exists() else str(Path.home())
        dlg = FileBrowserDialog(self.root, self.colors, "Datei auswählen", mode='file', initialdir=initialdir)
        if dlg.result:
            var.set(dlg.result)

    def browse_directory(self, var):
        current = var.get()
        initialdir = current if current and Path(current).is_dir() else str(Path.home())
        dlg = FileBrowserDialog(self.root, self.colors, "Ordner auswählen", mode='directory', initialdir=initialdir)
        if dlg.result:
            var.set(dlg.result)
    
    def update_schedule_ui(self):
        if self.schedule_type_var.get() == 'weekly':
            days = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So']
        else:
            days = [str(i) for i in range(1, 32)]
        
        self.day_combo['values'] = days
        if self.schedule_day_var.get() not in days:
            self.schedule_day_var.set(days[0])
    
    def check_dependencies(self):
        missing = []
        for cmd in ['sqlite3', 'lz4']:
            if shutil.which(cmd) is None:
                missing.append(cmd)
        
        if missing:
            msg = f"Fehlende Abhängigkeiten: {', '.join(missing)}\n\n"
            msg += "Möchten Sie diese jetzt installieren?\n"
            msg += f"Befehl: sudo apt install {' '.join(missing)}"
            
            if messagebox.askyesno("Abhängigkeiten fehlen", msg):
                try:
                    subprocess.run(['pkexec', 'apt', 'install', '-y'] + missing, check=True)
                    messagebox.showinfo("Erfolg", "Abhängigkeiten erfolgreich installiert!")
                except Exception as e:
                    messagebox.showerror("Fehler", f"Installation fehlgeschlagen:\n{e}")
    
    def log_output(self, message, is_error=False):
        """Fügt eine Nachricht zum Ausgabefenster hinzu"""
        self.output_text.insert(tk.END, message + "\n")
        if is_error:
            # Letzte Zeile rot färben
            last_line = self.output_text.index('end-1c linestart')
            self.output_text.tag_add('error', last_line, 'end-1c')
            self.output_text.tag_config('error', foreground='#ff4444')
        self.output_text.see(tk.END)
        self.root.update_idletasks()
    
    def generate_backup_script(self):
        flags = {'overwrite': '-f', 'preserve': '-k', 'remove': '--rm',
                 'verbose': '-v', 'quiet': '-q', 'favor_dec': '--favor-decSpeed'}
        lz4_opts = f"-{self.compression_level_var.get()}"
        lz4_opts += ''.join(f" {v}" for k, v in flags.items() if self.lz4_vars[k].get())

        test_line = ('    lz4 -t "$OUTPUT_DIR/${name}_$TIMESTAMP.sqlite.lz4"'
                     if self.lz4_vars['test'].get() else '')

        script = f"""#!/bin/bash
# Chia Mainnet Backup Script
# Generiert von: Chia Mainnet Backup Script Generator

set -eo pipefail

MAINNET_DB="{self.mainnet_db_var.get()}"
WALLET_DB_PATTERN="{self.wallet_db_var.get()}"
WORK_DIR="{self.work_dir_var.get()}"
OUTPUT_DIR="{self.output_dir_var.get()}"
USE_WALLET={str(self.use_wallet_var.get()).lower()}
LZ4_OPTS="{lz4_opts}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

for cmd in sqlite3 lz4; do
    command -v "$cmd" &>/dev/null || {{ echo "FEHLER: '$cmd' nicht installiert." >&2; exit 1; }}
done

backup_db() {{
    local src="$1" name="$2"
    local tmp="$WORK_DIR/${{name}}_$TIMESTAMP.sqlite"
    echo "Sichere $name..."
    sqlite3 -cmd "PRAGMA busy_timeout=30000;" "$src" "VACUUM INTO '$tmp'"
    echo "Komprimiere $name..."
    lz4 $LZ4_OPTS "$tmp" "$OUTPUT_DIR/${{name}}_$TIMESTAMP.sqlite.lz4"
{test_line}
}}

echo "=== Chia Backup gestartet: $(date) ==="
mkdir -p "$WORK_DIR" "$OUTPUT_DIR"
find "$OUTPUT_DIR" -maxdepth 1 -name "*.lz4" -delete

backup_db "$MAINNET_DB" "blockchain_v2_mainnet"

if [ "$USE_WALLET" = "true" ]; then
    WALLET_DB_FILE=$(find "$(dirname "$WALLET_DB_PATTERN")" -maxdepth 1 \\
        -name "$(basename "$WALLET_DB_PATTERN")" 2>/dev/null | head -n 1) || true
    if [ -n "$WALLET_DB_FILE" ]; then
        backup_db "$WALLET_DB_FILE" "$(basename "$WALLET_DB_FILE" .sqlite)"
    else
        echo "WARNUNG: Wallet-DB nicht gefunden unter $WALLET_DB_PATTERN" >&2
    fi
fi

find "$WORK_DIR" -maxdepth 1 -name "*.sqlite" -delete 2>/dev/null || true
echo "=== Backup abgeschlossen: $(date) ==="
ls -lh "$OUTPUT_DIR"/*.lz4 2>/dev/null || true
"""
        return script
    
    def generate_systemd_service(self):
        """Generiert systemd Service-Datei"""
        script_path = os.path.join(self.script_output_var.get(), 
                                   f"{self.service_name_var.get()}.sh")
        
        service = f"""[Unit]
Description=Chia Database Backup Service
After=local-fs.target

[Service]
Type=oneshot
ExecStart=/bin/bash "{script_path}"
User={self.username}
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
"""
        return service
    
    def generate_systemd_timer(self):
        """Generiert systemd Timer-Datei"""
        # OnCalendar Format erstellen
        if self.schedule_type_var.get() == 'weekly':
            day_map = {'Mo': 'Mon', 'Di': 'Tue', 'Mi': 'Wed', 'Do': 'Thu', 
                      'Fr': 'Fri', 'Sa': 'Sat', 'So': 'Sun'}
            day = day_map[self.schedule_day_var.get()]
            on_calendar = f"{day} {self.hour_var.get()}:{self.minute_var.get()}:00"
        else:
            day = self.schedule_day_var.get().zfill(2)
            on_calendar = f"*-*-{day} {self.hour_var.get()}:{self.minute_var.get()}:00"
        
        timer = f"""[Unit]
Description=Chia Database Backup Timer
Requires={self.service_name_var.get()}.service

[Timer]
OnCalendar={on_calendar}
Persistent=true

[Install]
WantedBy=timers.target
"""
        return timer
    
    def generate_script(self):
        """Generiert alle Dateien"""
        try:
            output_dir = Path(self.script_output_var.get())
            output_dir.mkdir(parents=True, exist_ok=True)
            
            service_name = self.service_name_var.get()
            
            # Backup-Script
            script_path = output_dir / f"{service_name}.sh"
            with open(script_path, 'w') as f:
                f.write(self.generate_backup_script())
            script_path.chmod(0o755)
            
            # systemd Service
            service_path = output_dir / f"{service_name}.service"
            with open(service_path, 'w') as f:
                f.write(self.generate_systemd_service())
            
            # systemd Timer
            timer_path = output_dir / f"{service_name}.timer"
            with open(timer_path, 'w') as f:
                f.write(self.generate_systemd_timer())
            
            # Installations-Anleitung
            install_instructions = f"""# Installation:
sudo cp {service_path} /etc/systemd/system/
sudo cp {timer_path} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable {service_name}.timer
sudo systemctl start {service_name}.timer

# Status prüfen:
sudo systemctl status {service_name}.timer
sudo systemctl list-timers

# Einmalig ausführen:
sudo systemctl start {service_name}.service
"""
            
            instructions_path = output_dir / "INSTALLATION.txt"
            with open(instructions_path, 'w') as f:
                f.write(install_instructions)
            
            self._show_generate_success(output_dir)
            
            # Vorschau aktualisieren
            self.update_preview()
            
        except Exception as e:
            messagebox.showerror("Fehler", f"Fehler beim Generieren:\n{e}")
    
    def run_oneshot_backup(self):
        """Führt ein einmaliges Backup aus"""
        if messagebox.askyesno("Bestätigung", 
                               "Einmal-Backup jetzt ausführen?"):
            # In separatem Thread ausführen, um GUI nicht zu blockieren
            thread = threading.Thread(target=self._execute_backup)
            thread.daemon = True
            thread.start()
    
    def _execute_backup(self):
        """Führt das Backup im Hintergrund aus"""
        try:
            # GUI zurücksetzen
            self.root.after(0, lambda: self.output_text.delete('1.0', tk.END))
            self.root.after(0, lambda: self.progress_var.set(0))
            self.root.after(0, lambda: self.status_var.set("Backup läuft..."))
            
            self.root.after(0, lambda: self.log_output("=== Starte Backup-Prozess ==="))
            
            script_content = self.generate_backup_script()
            
            # Temporäres Script erstellen
            temp_script = Path("/tmp/chia_backup_oneshot.sh")
            with open(temp_script, 'w') as f:
                f.write(script_content)
            temp_script.chmod(0o755)
            
            self.root.after(0, lambda: self.log_output(f"Script erstellt: {temp_script}"))
            self.root.after(0, lambda: self.progress_var.set(10))
            
            # Script ausführen
            self.root.after(0, lambda: self.log_output("Führe Backup aus..."))
            self.root.after(0, lambda: self.log_output(""))
            
            process = subprocess.Popen(
                ['bash', str(temp_script)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1
            )
            
            # Fortschritt simulieren
            progress_steps = [20, 40, 60, 80]
            step_index = 0
            
            # Stdout lesen
            for line in process.stdout:
                self.root.after(0, lambda l=line: self.log_output(l.rstrip()))
                if step_index < len(progress_steps):
                    self.root.after(0, lambda v=progress_steps[step_index]: self.progress_var.set(v))
                    step_index += 1
            
            # Stderr lesen
            stderr_output = process.stderr.read()
            if stderr_output:
                self.root.after(0, lambda: self.log_output(""))
                self.root.after(0, lambda: self.log_output("=== Fehlerausgabe ===", True))
                for line in stderr_output.split('\n'):
                    if line.strip():
                        self.root.after(0, lambda l=line: self.log_output(l, True))
            
            process.wait()
            
            if process.returncode == 0:
                self.root.after(0, lambda: self.progress_var.set(100))
                self.root.after(0, lambda: self.status_var.set("Backup erfolgreich abgeschlossen!"))
                self.root.after(0, lambda: self.log_output(""))
                self.root.after(0, lambda: self.log_output("=== Backup erfolgreich abgeschlossen! ==="))
                self.root.after(0, lambda: messagebox.showinfo("Erfolg", "Backup erfolgreich abgeschlossen!"))
            else:
                self.root.after(0, lambda: self.status_var.set(f"Backup fehlgeschlagen! (Exit Code: {process.returncode})"))
                self.root.after(0, lambda: self.log_output(""))
                self.root.after(0, lambda: self.log_output(f"=== Backup fehlgeschlagen! Exit Code: {process.returncode} ===", True))
                self.root.after(0, lambda: messagebox.showerror("Fehler", f"Backup fehlgeschlagen!\nExit Code: {process.returncode}\n\nSiehe Ausgabefenster für Details."))
            
        except Exception as e:
            err = str(e)
            self.root.after(0, lambda: self.status_var.set("Fehler beim Ausführen!"))
            self.root.after(0, lambda: self.log_output(""))
            self.root.after(0, lambda msg=err: self.log_output(f"=== FEHLER: {msg} ===", True))
            self.root.after(0, lambda msg=err: messagebox.showerror("Fehler", f"Fehler beim Ausführen:\n{msg}"))
    
    def _show_result_dialog(self, title, content, success=True):
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.geometry("700x380")
        dialog.configure(bg=self.colors['bg'])
        dialog.transient(self.root)
        dialog.grab_set()

        status_color = self.colors['accent'] if success else '#ff4444'
        status_text = "Erfolgreich abgeschlossen" if success else "Fehler aufgetreten"
        tk.Label(dialog, text=status_text, fg=status_color,
                 bg=self.colors['bg'], font=('Arial', 12, 'bold')).pack(pady=(12, 4))

        text = scrolledtext.ScrolledText(
            dialog,
            wrap=tk.WORD,
            bg=self.colors['text_bg'],
            fg=self.colors['fg'],
            font=('Courier', 11),
            padx=10, pady=8
        )
        text.pack(fill='both', expand=True, padx=10, pady=(0, 0))
        text.insert('1.0', content)
        text.configure(state='disabled')

        ttk.Button(dialog, text="OK", command=dialog.destroy).pack(pady=10)

    def _show_generate_success(self, output_dir):
        dlg = tk.Toplevel(self.root)
        dlg.title("Erfolg")
        dlg.configure(bg=self.colors['bg'])
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.resizable(True, False)

        c = self.colors

        tk.Label(dlg, text="Script erfolgreich generiert!",
                 fg=c['accent'], bg=c['bg'],
                 font=('Arial', 13, 'bold')).pack(pady=(20, 6), padx=30)

        tk.Label(dlg, text="Dateien gespeichert in:",
                 fg=c['fg'], bg=c['bg'],
                 font=('Arial', 10)).pack(anchor='w', padx=30)

        link = tk.Label(dlg, text=str(output_dir),
                        fg=c['accent'], bg=c['bg'],
                        font=('Courier', 10, 'underline'), cursor='hand2',
                        wraplength=440, justify='left')
        link.pack(anchor='w', padx=30, pady=(2, 10))
        link.bind('<Button-1>', lambda _e: subprocess.run(['xdg-open', str(output_dir)]))

        sep = tk.Frame(dlg, bg=c['button_bg'], height=1)
        sep.pack(fill='x', padx=20, pady=(0, 10))

        tk.Label(dlg, text="Siehe INSTALLATION.txt für Installationsanleitung.",
                 fg=c['fg'], bg=c['bg'],
                 font=('Arial', 9)).pack(anchor='w', padx=30, pady=(0, 6))

        ttk.Button(dlg, text="OK", command=dlg.destroy).pack(pady=(4, 18))

        dlg.update_idletasks()
        w = max(dlg.winfo_reqwidth() + 60, 460)
        dlg.geometry(f"{w}x{dlg.winfo_reqheight()}")

    def _run_systemctl(self, action, timer=False):
        service_name = self.service_name_var.get()
        suffix = ".timer" if timer else ".service"
        unit = f"{service_name}{suffix}"
        try:
            result = subprocess.run(
                ['pkexec', 'systemctl', action, unit],
                capture_output=True, text=True
            )
            return result.returncode == 0, unit, (result.stdout + result.stderr).strip()
        except Exception as e:
            return False, unit, str(e)

    def enable_service(self):
        lines = []
        all_ok = True
        for action, timer in [("enable", False), ("start", True)]:
            ok, unit, out = self._run_systemctl(action, timer)
            lines.append(f"$ systemctl {action} {unit}")
            if out:
                lines.append(out)
            lines.append("→ OK" if ok else "→ FEHLER")
            lines.append("")
            if not ok:
                all_ok = False
        self._show_result_dialog("Service aktivieren", "\n".join(lines), all_ok)

    def disable_service(self):
        lines = []
        all_ok = True
        for action, timer in [("stop", True), ("disable", False)]:
            ok, unit, out = self._run_systemctl(action, timer)
            lines.append(f"$ systemctl {action} {unit}")
            if out:
                lines.append(out)
            lines.append("→ OK" if ok else "→ FEHLER")
            lines.append("")
            if not ok:
                all_ok = False
        self._show_result_dialog("Service deaktivieren", "\n".join(lines), all_ok)

    def restart_service(self):
        ok, unit, out = self._run_systemctl("restart", timer=True)
        lines = [f"$ systemctl restart {unit}"]
        if out:
            lines.append(out)
        lines.append("→ OK" if ok else "→ FEHLER")
        self._show_result_dialog("Service neustarten", "\n".join(lines), ok)


    def show_service_status(self):
        service_name = self.service_name_var.get()
        try:
            result = subprocess.run(
                ['systemctl', 'status', f"{service_name}.timer"],
                capture_output=True, text=True
            )
            output = result.stdout or result.stderr or "(Keine Ausgabe)"
        except Exception as e:
            messagebox.showerror("Fehler", f"Fehler beim Abrufen des Status:\n{e}")
            return

        dialog = tk.Toplevel(self.root)
        dialog.title(f"Status: {service_name}.timer")
        dialog.geometry("780x520")
        dialog.configure(bg=self.colors['bg'])
        dialog.transient(self.root)
        dialog.grab_set()

        text = scrolledtext.ScrolledText(
            dialog,
            wrap=tk.WORD,
            bg=self.colors['text_bg'],
            fg=self.colors['fg'],
            font=('Courier', 11),
            padx=10, pady=10
        )
        text.pack(fill='both', expand=True, padx=10, pady=(10, 0))
        text.insert('1.0', output)
        text.configure(state='disabled')

        ttk.Button(dialog, text="OK", command=dialog.destroy).pack(pady=10)
    
    def load_override(self):
        service_name = self.service_name_var.get()
        override_path = f"/etc/systemd/system/{service_name}.service.d/override.conf"
        
        try:
            result = subprocess.run(['pkexec', 'cat', override_path], 
                                   capture_output=True, text=True)
            if result.returncode == 0:
                self.edit_text.delete('1.0', tk.END)
                self.edit_text.insert('1.0', result.stdout)
            else:
                messagebox.showinfo("Info", "Keine Override-Konfiguration vorhanden.")
        except Exception as e:
            messagebox.showerror("Fehler", f"Fehler beim Laden:\n{e}")
    
    def save_override(self):
        service_name = self.service_name_var.get()
        content = self.edit_text.get('1.0', tk.END)
        
        try:
            # Temporäre Datei erstellen
            temp_file = Path("/tmp/service_override.conf")
            with open(temp_file, 'w') as f:
                f.write(content)
            
            # Mit pkexec kopieren und systemd neu laden
            override_dir = f"/etc/systemd/system/{service_name}.service.d"
            subprocess.run(['pkexec', 'mkdir', '-p', override_dir], check=True)
            subprocess.run(['pkexec', 'cp', str(temp_file), 
                          f"{override_dir}/override.conf"], check=True)
            subprocess.run(['pkexec', 'systemctl', 'daemon-reload'], check=True)
            
            messagebox.showinfo("Erfolg", "Override gespeichert und systemd neu geladen!")
        except Exception as e:
            messagebox.showerror("Fehler", f"Fehler beim Speichern:\n{e}")

if __name__ == "__main__":
    root = tk.Tk()
    app = ChiaBackupGenerator(root)
    root.mainloop()
