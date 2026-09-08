#!/usr/bin/env python3
"""
Chia Mainnet Backup Script Generator
Erstellt systemd Service und Timer für automatische Chia-Mainnet-Backups
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog
import os
import json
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
        self.geometry("920x680")
        self.configure(bg=colors['bg'])
        self.resizable(True, True)
        self.transient(parent)
        self.grab_set()

        self._create_icons()
        self._build_ui()
        self._refresh()
        self.wait_window()

    def _create_icons(self):
        bg = self.colors['bg']
        S = 24

        # Folder icon: blue with tab notch at top-left
        self._icon_dir = tk.PhotoImage(width=S, height=S)
        self._icon_dir.put(bg,         to=(0, 0, S, S))
        self._icon_dir.put('#7dd3fc',  to=(0, 3, 7, 5))
        self._icon_dir.put('#7dd3fc',  to=(0, 5, S, S - 1))

        # Generic file icon: gray document with dog-ear corner
        self._icon_file = tk.PhotoImage(width=S, height=S)
        self._icon_file.put(bg,        to=(0, 0, S, S))
        self._icon_file.put('#888888', to=(1, 0, S - 4, S - 1))
        self._icon_file.put('#888888', to=(S - 4, 4, S - 1, S - 1))
        self._icon_file.put('#bbbbbb', to=(S - 4, 0, S - 1, 4))

        # SQLite icon: green document with table lines
        self._icon_sqlite = tk.PhotoImage(width=S, height=S)
        self._icon_sqlite.put(bg,        to=(0, 0, S, S))
        self._icon_sqlite.put('#4ade80', to=(1, 0, S - 4, S - 1))
        self._icon_sqlite.put('#4ade80', to=(S - 4, 4, S - 1, S - 1))
        self._icon_sqlite.put('#2db865', to=(S - 4, 0, S - 1, 4))
        for ly in [6, 9, 12]:
            self._icon_sqlite.put(bg, to=(3, ly, S - 5, ly + 1))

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
                  command=lambda: self._navigate_to('/media/hero')).pack(side='left', padx=(0, 4))

        tk.Button(path_frame, text="Netzlaufwerk",
                  bg=c['button_bg'], fg=c['accent'], activebackground=c['button_hover'],
                  font=('Arial', 11, 'bold'), relief='flat', padx=8, pady=4,
                  command=self._open_smb_dialog).pack(side='left', padx=(0, 8))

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

        # Treeview (mit Icon-Unterstützung)
        tv_style = ttk.Style()
        tv_style.configure('Browser.Treeview',
                           background=c['text_bg'], foreground=c['fg'],
                           fieldbackground=c['text_bg'],
                           font=('Arial', 11), rowheight=32, borderwidth=0)
        tv_style.map('Browser.Treeview',
                     background=[('selected', c['button_hover'])],
                     foreground=[('selected', c['accent'])])

        list_frame = tk.Frame(self, bg=c['bg'])
        list_frame.pack(fill='both', expand=True, padx=10, pady=(0, 6))

        scrollbar = tk.Scrollbar(list_frame, bg=c['button_bg'])
        scrollbar.pack(side='right', fill='y')

        self.listbox = ttk.Treeview(list_frame, style='Browser.Treeview',
                                    columns=(), show='tree', selectmode='browse',
                                    yscrollcommand=scrollbar.set)
        self.listbox.column('#0', stretch=True, minwidth=200)
        self.listbox.pack(side='left', fill='both', expand=True)
        scrollbar.config(command=self.listbox.yview)

        self.listbox.bind('<Double-Button-1>', self._on_double_click)
        self.listbox.bind('<Return>', self._on_double_click)
        self.listbox.bind('<<TreeviewSelect>>', self._on_select)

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
        self.listbox.delete(*self.listbox.get_children())
        self.items = []

        try:
            all_entries = list(self.current_dir.iterdir())
        except PermissionError:
            return

        dirs  = sorted([e for e in all_entries if e.is_dir()  and (self.show_hidden or not e.name.startswith('.'))], key=lambda p: p.name.lower())
        files = sorted([e for e in all_entries if e.is_file() and (self.show_hidden or not e.name.startswith('.'))], key=lambda p: p.name.lower())

        for i, entry in enumerate(dirs):
            self.listbox.insert('', 'end', iid=str(i),
                                image=self._icon_dir,
                                text=f'  {entry.name}/',
                                tags=('dir',))
            self.items.append(entry)

        offset = len(dirs)
        _sqlite_exts = {'.sqlite', '.db', '.sqlite3', '.db3'}
        for j, entry in enumerate(files):
            icon = self._icon_sqlite if entry.suffix.lower() in _sqlite_exts else self._icon_file
            self.listbox.insert('', 'end', iid=str(offset + j),
                                image=icon,
                                text=f'  {entry.name}',
                                tags=('file',))
            self.items.append(entry)

        self.listbox.tag_configure('dir', foreground='#7dd3fc')
        self.filename_var.set(str(self.current_dir) if self.mode == 'directory' else '')

    def _go_up(self):
        parent = self.current_dir.parent
        if parent != self.current_dir:
            self.current_dir = parent
            self._refresh()

    def _toggle_hidden(self):
        self.show_hidden = not self.show_hidden
        c = self.colors
        if self.show_hidden:
            self._hidden_btn.config(text="Versteckte: an",
                                    bg=c['accent'], fg=c['bg'],
                                    activebackground=c['button_hover'])
        else:
            self._hidden_btn.config(text="Versteckte: aus",
                                    bg=c['button_bg'], fg=c['fg'],
                                    activebackground=c['button_hover'])
        self._refresh()

    def _navigate_to(self, path_str):
        path = Path(path_str)
        if path.is_dir():
            self.current_dir = path.resolve()
            self._refresh()

    def _navigate_to_path(self):
        raw = self.path_var.get().strip()
        if raw.startswith(('smb://', 'cifs://', 'ftp://', 'sftp://', 'nfs://', 'dav://', 'davs://')):
            self._navigate_to_uri(raw)
            return
        path = Path(raw).expanduser()
        if path.is_dir():
            self.current_dir = path.resolve()
            self._refresh()

    def _gvfs_root(self):
        """Pfad zum GVFS-FUSE-Mountpoint des aktuellen Benutzers."""
        uid = os.getuid()
        return Path(f'/run/user/{uid}/gvfs')

    def _uri_to_gvfs_path(self, uri):
        """Wandelt smb://host/share[/sub] in /run/user/<uid>/gvfs/smb-share:server=host,share=share[/sub] um."""
        if not uri.startswith('smb://'):
            return None
        rest = uri[len('smb://'):].strip('/')
        if not rest:
            return None
        parts = rest.split('/', 2)
        host = parts[0]
        share = parts[1] if len(parts) > 1 else None
        sub = parts[2] if len(parts) > 2 else ''
        if not share:
            return self._gvfs_root()
        mount = self._gvfs_root() / f'smb-share:server={host},share={share}'
        return mount / sub if sub else mount

    def _split_smb_uri(self, uri):
        """Zerlegt smb://host/share/sub/path in (share_uri, sub_path)."""
        rest = uri[len('smb://'):].strip('/')
        parts = rest.split('/', 2)
        host = parts[0] if parts else ''
        share = parts[1] if len(parts) > 1 else ''
        sub = parts[2] if len(parts) > 2 else ''
        share_uri = f"smb://{host}" + (f"/{share}" if share else '')
        return share_uri, sub

    def _navigate_to_uri(self, uri):
        """Mountet eine Netzwerk-URI via gio und navigiert zum FUSE-Pfad."""
        if shutil.which('gio') is None:
            messagebox.showerror("Netzlaufwerk",
                                 "Das Programm 'gio' wurde nicht gefunden.\n"
                                 "Bitte installieren: 'glib2.0-bin' bzw. 'glib2'.",
                                 parent=self)
            return

        # Bei SMB nur die Freigabe mounten, Unterordner nur in den Pfad einbeziehen
        if uri.startswith('smb://'):
            mount_uri, _ = self._split_smb_uri(uri)
        else:
            mount_uri = uri

        target = self._uri_to_gvfs_path(uri) if uri.startswith('smb://') else None

        # Bereits gemountet?
        if target and target.exists():
            self.current_dir = target.resolve()
            self._refresh()
            return

        # Versuch ohne Anmeldedaten (Gast/anonym oder bereits zwischengespeichert)
        try:
            res = subprocess.run(['gio', 'mount', mount_uri],
                                 capture_output=True, text=True, timeout=15,
                                 input='\n\n\n')
        except subprocess.TimeoutExpired:
            res = None

        if not target or not target.exists():
            # Interaktive Anmeldung anbieten
            self._smb_credentials_dialog(mount_uri)
            target = self._uri_to_gvfs_path(uri) if uri.startswith('smb://') else None

        if target and target.exists():
            self.current_dir = target.resolve()
            self._refresh()
        else:
            # Wenn nur der Unterordner fehlt, wenigstens auf den Share-Mount springen
            share_target = self._uri_to_gvfs_path(mount_uri) if uri.startswith('smb://') else None
            if share_target and share_target.exists():
                self.current_dir = share_target.resolve()
                self._refresh()
                messagebox.showwarning("Netzlaufwerk",
                                       f"Unterordner nicht gefunden – Freigabe geöffnet.\n\n"
                                       f"Gesucht: {target}", parent=self)
            else:
                err = (res.stderr if res else '').strip() or "Mount fehlgeschlagen."
                messagebox.showerror("Netzlaufwerk", f"Konnte {mount_uri} nicht einbinden:\n{err}", parent=self)

    def _format_mount_name(self, raw):
        """Macht GVFS-Mountnamen lesbar: 'smb-share:server=H,share=S' -> 'SMB  H / S'."""
        if raw.startswith('smb-share:'):
            params = dict(p.split('=', 1) for p in raw[len('smb-share:'):].split(',') if '=' in p)
            srv = params.get('server', '?')
            shr = params.get('share', '')
            usr = params.get('user', '')
            label = f"SMB   {srv}" + (f" / {shr}" if shr else '')
            if usr:
                label += f"   (Benutzer: {usr})"
            return label
        for prefix, name in (('ftp:', 'FTP'), ('sftp:', 'SFTP'),
                             ('dav:', 'WebDAV'), ('davs:', 'WebDAV'),
                             ('nfs:', 'NFS')):
            if raw.startswith(prefix):
                return f"{name}   {raw[len(prefix):]}"
        return raw

    def _list_gvfs_mounts(self):
        gv = self._gvfs_root()
        if not gv.exists():
            return []
        try:
            return sorted([m for m in gv.iterdir() if m.is_dir()], key=lambda p: p.name.lower())
        except OSError:
            return []

    def _open_smb_dialog(self):
        """Dialog zur Eingabe einer SMB-Adresse und Auswahl bereits gemounteter Laufwerke."""
        dlg = tk.Toplevel(self)
        dlg.title("Netzlaufwerk öffnen")
        dlg.configure(bg=self.colors['bg'])
        dlg.geometry("620x460")
        dlg.transient(self)
        dlg.grab_set()
        c = self.colors

        tk.Label(dlg, text="Neue Netzwerkadresse (z.B. smb://192.168.178.5 oder smb://server/share):",
                 bg=c['bg'], fg=c['fg'], font=('Arial', 11)).pack(padx=14, pady=(14, 4), anchor='w')

        addr = tk.StringVar(value='smb://')
        entry = tk.Entry(dlg, textvariable=addr,
                         bg=c['entry_bg'], fg=c['fg'], insertbackground=c['fg'],
                         font=('Arial', 12), relief='flat')
        entry.pack(fill='x', padx=14, ipady=5)
        entry.icursor('end')

        gv = self._gvfs_root()
        mounts = self._list_gvfs_mounts()

        tk.Label(dlg, text=f"Bereits eingebunden ({len(mounts)}) unter {gv}:",
                 bg=c['bg'], fg=c['accent'], font=('Arial', 10)).pack(padx=14, pady=(14, 4), anchor='w')

        list_frame = tk.Frame(dlg, bg=c['bg'])
        list_frame.pack(fill='both', expand=True, padx=14, pady=(0, 6))

        sb = tk.Scrollbar(list_frame, bg=c['button_bg'])
        sb.pack(side='right', fill='y')

        mount_lb = tk.Listbox(list_frame, bg=c['text_bg'], fg=c['fg'],
                              selectbackground=c['button_hover'],
                              selectforeground=c['accent'],
                              font=('Arial', 11), relief='flat',
                              activestyle='none',
                              yscrollcommand=sb.set)
        mount_lb.pack(side='left', fill='both', expand=True)
        sb.config(command=mount_lb.yview)

        if not mounts:
            mount_lb.insert('end', '  (keine aktiven Mounts)')
            mount_lb.itemconfig(0, fg='#888888')
        else:
            for m in mounts:
                mount_lb.insert('end', '  ' + self._format_mount_name(m.name))

        def open_selected():
            sel = mount_lb.curselection()
            if not sel or not mounts:
                return
            target = mounts[sel[0]]
            dlg.destroy()
            self.current_dir = target.resolve()
            self._refresh()

        def unmount_selected():
            sel = mount_lb.curselection()
            if not sel or not mounts:
                return
            target = mounts[sel[0]]
            # Aus dem GVFS-Pfad die Original-URI rekonstruieren
            raw = target.name
            uri = None
            if raw.startswith('smb-share:'):
                params = dict(p.split('=', 1) for p in raw[len('smb-share:'):].split(',') if '=' in p)
                srv = params.get('server')
                shr = params.get('share', '')
                if srv:
                    uri = f"smb://{srv}/{shr}".rstrip('/')
            if not uri:
                messagebox.showinfo("Aushängen", "Diesen Mount-Typ kann der Dialog nicht automatisch aushängen.", parent=dlg)
                return
            try:
                subprocess.run(['gio', 'mount', '-u', uri], capture_output=True, text=True, timeout=15)
            except Exception:
                pass
            # Liste neu aufbauen
            dlg.destroy()
            self._open_smb_dialog()

        def go():
            uri = addr.get().strip()
            if not uri or uri == 'smb://':
                return
            dlg.destroy()
            self._navigate_to_uri(uri)

        mount_lb.bind('<Double-Button-1>', lambda e: open_selected())
        mount_lb.bind('<Return>', lambda e: open_selected())
        entry.bind('<Return>', lambda e: go())

        btn_frame = tk.Frame(dlg, bg=c['bg'])
        btn_frame.pack(fill='x', padx=14, pady=(6, 14))

        tk.Button(btn_frame, text="Verbinden",
                  bg=c['accent'], fg=c['bg'], activebackground=c['button_hover'],
                  font=('Arial', 11, 'bold'), relief='flat', padx=12, pady=5,
                  command=go).pack(side='right', padx=(6, 0))
        tk.Button(btn_frame, text="Abbruch",
                  bg=c['button_bg'], fg=c['fg'], activebackground=c['button_hover'],
                  font=('Arial', 11), relief='flat', padx=12, pady=5,
                  command=dlg.destroy).pack(side='right')
        tk.Button(btn_frame, text="Auswahl öffnen",
                  bg=c['accent'], fg=c['bg'], activebackground=c['button_hover'],
                  font=('Arial', 11, 'bold'), relief='flat', padx=12, pady=5,
                  command=open_selected).pack(side='left')
        tk.Button(btn_frame, text="Aushängen",
                  bg=c['button_bg'], fg=c['fg'], activebackground=c['button_hover'],
                  font=('Arial', 11), relief='flat', padx=12, pady=5,
                  command=unmount_selected).pack(side='left', padx=(6, 0))

        if mounts:
            mount_lb.selection_set(0)
            mount_lb.focus_set()
        else:
            entry.focus_set()

    def _smb_credentials_dialog(self, uri):
        """Fragt Anmeldedaten ab und übergibt sie an 'gio mount' via stdin."""
        dlg = tk.Toplevel(self)
        dlg.title("Anmeldung")
        dlg.configure(bg=self.colors['bg'])
        dlg.geometry("420x260")
        dlg.transient(self)
        dlg.grab_set()
        c = self.colors

        tk.Label(dlg, text=f"Anmeldung an {uri}",
                 bg=c['bg'], fg=c['accent'], font=('Arial', 11, 'bold')).pack(padx=14, pady=(14, 8), anchor='w')

        user_var = tk.StringVar(value=os.getenv('USER') or '')
        dom_var = tk.StringVar(value='WORKGROUP')
        pwd_var = tk.StringVar()
        anon_var = tk.BooleanVar(value=False)

        def row(label, var, show=None):
            f = tk.Frame(dlg, bg=c['bg'])
            f.pack(fill='x', padx=14, pady=3)
            tk.Label(f, text=label, bg=c['bg'], fg=c['fg'], font=('Arial', 11), width=10, anchor='e').pack(side='left')
            e = tk.Entry(f, textvariable=var, bg=c['entry_bg'], fg=c['fg'],
                         insertbackground=c['fg'], font=('Arial', 11), relief='flat',
                         show=show or '')
            e.pack(side='left', fill='x', expand=True, ipady=4, padx=6)
            return e

        row("Benutzer:", user_var)
        row("Domäne:", dom_var)
        row("Passwort:", pwd_var, show='•')
        tk.Checkbutton(dlg, text="Anonym verbinden", variable=anon_var,
                       bg=c['bg'], fg=c['fg'], activebackground=c['bg'],
                       selectcolor=c['entry_bg'], font=('Arial', 10)).pack(anchor='w', padx=14, pady=(6, 0))

        result = {'ok': False}

        def submit():
            result['ok'] = True
            dlg.destroy()

        btn_frame = tk.Frame(dlg, bg=c['bg'])
        btn_frame.pack(fill='x', padx=14, pady=14)
        tk.Button(btn_frame, text="Verbinden",
                  bg=c['accent'], fg=c['bg'], activebackground=c['button_hover'],
                  font=('Arial', 11, 'bold'), relief='flat', padx=12, pady=5,
                  command=submit).pack(side='right', padx=(6, 0))
        tk.Button(btn_frame, text="Abbruch",
                  bg=c['button_bg'], fg=c['fg'], activebackground=c['button_hover'],
                  font=('Arial', 11), relief='flat', padx=12, pady=5,
                  command=dlg.destroy).pack(side='right')

        dlg.wait_window()
        if not result['ok']:
            return

        # gio mount fragt nacheinander: User, Domäne, Passwort. Bei "Anonym" leeren User senden.
        if anon_var.get():
            stdin_data = "\n\n\n"
        else:
            stdin_data = f"{user_var.get()}\n{dom_var.get()}\n{pwd_var.get()}\n"
        try:
            subprocess.run(['gio', 'mount', uri],
                           input=stdin_data, capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired:
            messagebox.showerror("Netzlaufwerk", "Zeitüberschreitung beim Einbinden.", parent=self)

    def _on_double_click(self, event=None):
        sel = self.listbox.selection()
        if not sel:
            return
        entry = self.items[int(sel[0])]
        if entry.is_dir():
            self.current_dir = entry
            self._refresh()
        elif self.mode == 'file':
            self.result = str(entry)
            self.destroy()

    def _on_select(self, event=None):
        sel = self.listbox.selection()
        if not sel:
            return
        entry = self.items[int(sel[0])]
        if self.mode == 'file' and entry.is_file():
            self.filename_var.set(entry.name)
        elif self.mode == 'directory' and entry.is_dir():
            self.filename_var.set(str(entry))

    def _confirm(self):
        if self.mode == 'directory':
            sel = self.listbox.selection()
            if sel and self.items[int(sel[0])].is_dir():
                self.result = str(self.items[int(sel[0])])
            else:
                self.result = str(self.current_dir)
        else:
            name = self.filename_var.get().strip()
            if name:
                candidate = Path(name) if Path(name).is_absolute() else self.current_dir / name
                if candidate.exists():
                    self.result = str(candidate)
            else:
                sel = self.listbox.selection()
                if sel and self.items[int(sel[0])].is_file():
                    self.result = str(self.items[int(sel[0])])
        self.destroy()


class ChiaBackupGenerator:
    def __init__(self, root):
        self.root = root
        self.root.title("Chia Mainnet Backup Script Generator")
        self.root.geometry("1280x980")
        self.root.minsize(900, 720)
        
        # Aktuellen Benutzernamen ermitteln
        self.username = os.getenv('USER') or os.getenv('USERNAME') or 'user'
        
        # Standard-Werte mit echtem Benutzernamen
        self.defaults = {
            'mainnet_db': f'/home/{self.username}/.chia/mainnet/db/blockchain_v2_mainnet.sqlite',
            'wallet_db': f'/home/{self.username}/.chia/mainnet/wallet/db/blockchain_wallet_v2_*.sqlite',
            'work_dir': '/tmp/chia_backup_work',
            'output_dir': '/mnt/backup_lw3/Chia_Block',
            'script_output': f'/home/{self.username}/chia_backup_service',
            'service_name': 'chia-backup',
            'compression_level': '6',
            'keep_generations': '1',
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
        self._load_default_profile()
    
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
        ttk.Button(button_frame, text="Profil speichern…",
                   command=self.save_profile_as).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Profil laden…",
                   command=self.load_profile_from).pack(side='left', padx=5)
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
                   command=lambda: self.browse_directory(
                       self.work_dir_var,
                       space_factor=self._work_space_factor(),
                       label="Arbeitsordner")).grid(row=3, column=2, padx=5)

        # Ausgabeordner
        ttk.Label(frame, text="Ausgabeordner (Backups):").grid(row=4, column=0, sticky='w', pady=8)
        self.output_dir_var = tk.StringVar(value=self.defaults['output_dir'])
        ttk.Entry(frame, textvariable=self.output_dir_var, width=40, font=('Arial', 12)).grid(row=4, column=1, padx=5, sticky='ew')
        ttk.Button(frame, text="  Durchsuchen  ", style='Browse.TButton',
                   command=lambda: self.browse_directory(
                       self.output_dir_var,
                       space_factor=self.OUTPUT_SPACE_FACTOR,
                       label="Ausgabeordner")).grid(row=4, column=2, padx=5)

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

        # Aufbewahrung alter Backups
        ttk.Separator(frame, orient='horizontal').grid(
            row=row, column=0, columnspan=2, sticky='ew', pady=15)
        row += 1
        ttk.Label(frame, text="Aufbewahrung", style='Header.TLabel').grid(
            row=row, column=0, columnspan=2, sticky='w', pady=10)
        row += 1

        ttk.Label(frame, text="Generationen behalten:").grid(row=row, column=0, sticky='w', pady=8)
        self.keep_generations_var = tk.StringVar(value=self.defaults['keep_generations'])
        ttk.Spinbox(frame, from_=1, to=20, textvariable=self.keep_generations_var,
                    width=5, font=('Arial', 12)).grid(row=row, column=1, sticky='w', padx=5)
        row += 1
        ttk.Label(frame, text="Pro Datenbank werden die neuesten N Archive im Ausgabeordner behalten.").grid(
            row=row, column=0, columnspan=2, sticky='w', padx=5, pady=5)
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
- Vor dem Start prüft das Script Mounts und freien Speicherplatz und bricht sonst ab
- Kompression läuft im Arbeitsordner; erst danach wird ins Ziel verschoben
- Pro Datenbank werden die neuesten {self.keep_generations_var.get()} Archive behalten, ältere gelöscht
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

    def browse_directory(self, var, space_factor=None, label=''):
        """Ordner auswählen. Ist space_factor gesetzt, wird die Auswahl
        abgelehnt, wenn auf dem Ziel-Dateisystem zu wenig Platz frei ist."""
        current = var.get()
        initialdir = current if current and Path(current).is_dir() else str(Path.home())
        while True:
            dlg = FileBrowserDialog(self.root, self.colors, "Ordner auswählen",
                                    mode='directory', initialdir=initialdir)
            if not dlg.result:
                return
            if space_factor is None:
                var.set(dlg.result)
                return
            ok, message = self._check_space_for(dlg.result, space_factor, label)
            if ok:
                var.set(dlg.result)
                return
            # Auswahl blockieren und erneut fragen
            messagebox.showerror("Zu wenig Speicherplatz", message)
            initialdir = dlg.result

    # ------------------------------------------------------------------
    # Speicherplatz-Prüfung (dieselben Faktoren wie im generierten Script)
    # ------------------------------------------------------------------

    def _work_space_factor(self):
        """VACUUM-Kopie + lz4-Archiv; mit -k bleibt die Kopie zusätzlich liegen."""
        return 2.0 if self.lz4_vars['preserve'].get() else 1.5

    OUTPUT_SPACE_FACTOR = 1.2   # neues Archiv, während der alte Stand noch liegt

    def _source_size_bytes(self):
        """Größe der zu sichernden Datenbanken (Mainnet + ggf. Wallet) in Bytes.
        0 bedeutet: Quellgröße unbekannt, keine Prüfung möglich."""
        try:
            total = os.path.getsize(self.mainnet_db_var.get())
        except OSError:
            return 0
        if self.use_wallet_var.get():
            pattern = Path(self.wallet_db_var.get())
            try:
                matches = sorted(pattern.parent.glob(pattern.name))
                if matches:
                    total += os.path.getsize(matches[0])
            except OSError:
                pass
        return total

    @staticmethod
    def _free_bytes(path):
        """Freier Platz auf dem Dateisystem eines Pfades. Existiert der Pfad
        noch nicht, wird der erste vorhandene übergeordnete Ordner genutzt."""
        p = Path(path)
        while not p.exists() and p != p.parent:
            p = p.parent
        return shutil.disk_usage(p).free

    @staticmethod
    def _gib(num_bytes):
        return f"{num_bytes / 1024 ** 3:.1f} GiB"

    def _confirm_space_before_generate(self):
        """Prüft beide Zielordner vor dem Generieren. Bei Unterschreitung
        Rückfrage; Standard ist Abbruch. Gibt True zurück, wenn fortgefahren
        werden darf."""
        checks = [
            (self.work_dir_var.get(), self._work_space_factor(), "Arbeitsordner"),
            (self.output_dir_var.get(), self.OUTPUT_SPACE_FACTOR, "Ausgabeordner"),
        ]
        problems = []
        for path, factor, label in checks:
            if not path:
                continue
            ok, message = self._check_space_for(path, factor, label)
            if not ok:
                problems.append(message)
        if not problems:
            return True
        return messagebox.askyesno(
            "Zu wenig Speicherplatz",
            "\n\n".join(problems)
            + "\n\nDas generierte Script würde beim Lauf abbrechen.\n"
              "Trotzdem generieren?",
            default='no')

    def _check_space_for(self, path, factor, label):
        """Prüft, ob Faktor * Quellgröße frei ist. Gibt (ok, Meldung) zurück."""
        src = self._source_size_bytes()
        if src <= 0:
            return True, ''     # Quelle nicht lesbar - nicht blockieren
        need = int(src * factor)
        try:
            free = self._free_bytes(path)
        except OSError as e:
            return True, f"Freier Platz nicht ermittelbar: {e}"
        if free >= need:
            return True, ''
        return False, (
            f"Der gewählte {label} hat zu wenig freien Speicherplatz.\n\n"
            f"Ordner:      {path}\n"
            f"Verfügbar:   {self._gib(free)}\n"
            f"Benötigt:    {self._gib(need)}  "
            f"({factor} × {self._gib(src)} Quelldaten)\n"
            f"Es fehlen:   {self._gib(need - free)}\n\n"
            "Bitte einen Datenträger mit mehr Platz wählen."
        )
    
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
        lz4_opts_list = [f"-{self.compression_level_var.get()}"]
        lz4_opts_list += [v for k, v in flags.items() if self.lz4_vars[k].get()]
        lz4_opts_array = ' '.join(lz4_opts_list)

        test_line = ('    echo "Prüfe Archiv-Integrität..."\n    lz4 -t -q "$out"'
                     if self.lz4_vars['test'].get() else '')

        # Platzbedarf im Arbeitsverzeichnis hängt davon ab, ob die VACUUM-Kopie
        # während der Kompression gelöscht wird (--rm) oder liegen bleibt (-k).
        work_factor = '2.0' if self.lz4_vars['preserve'].get() else '1.5'

        script = f"""#!/bin/bash
# Chia Mainnet Backup Script
# Generiert von: Chia Mainnet Backup Script Generator

set -euo pipefail

MAINNET_DB="{self.mainnet_db_var.get()}"
WALLET_DB_PATTERN="{self.wallet_db_var.get()}"
WORK_DIR="{self.work_dir_var.get()}"
OUTPUT_DIR="{self.output_dir_var.get()}"
USE_WALLET={str(self.use_wallet_var.get()).lower()}
KEEP_GENERATIONS={self.keep_generations_var.get()}

# Mindestens freier Platz als Faktor der Quell-Datenbankgröße:
#   WORK   = VACUUM-Kopie + parallel entstehendes lz4-Archiv
#   OUTPUT = neues Archiv, während der alte Stand noch dort liegt
MIN_FREE_FACTOR_WORK={work_factor}
MIN_FREE_FACTOR_OUTPUT=1.2

# Auf true setzen, wenn Arbeits-/Ausgabeordner absichtlich auf der
# Root-Partition liegen sollen (dann entfällt die Mount-Prüfung).
ALLOW_ROOT_FS=false

LZ4_OPTS=({lz4_opts_array})
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

for cmd in sqlite3 lz4 awk stat df du; do
    command -v "$cmd" &>/dev/null || {{ echo "FEHLER: '$cmd' nicht installiert." >&2; exit 1; }}
done

# ---------------------------------------------------------------------------
# Hilfsfunktionen für die Vorprüfungen
# ---------------------------------------------------------------------------

# Mountpunkt eines Pfades ermitteln, auch wenn der Pfad noch nicht existiert.
mount_point_of() {{
    local p="$1"
    while [ ! -e "$p" ] && [ "$p" != "/" ]; do
        p=$(dirname "$p")
    done
    stat -c '%m' -- "$p"
}}

# Externe Datenträger MÜSSEN gemountet sein. Steht der Mount z.B. mit 'nofail'
# in der fstab und fehlt beim Timer-Lauf, würde mkdir -p den Ordner auf der
# Root-Partition anlegen und diese mit mehreren hundert GB volllaufen lassen.
require_mounted() {{
    local label="$1" path="$2" mp
    mp=$(mount_point_of "$path")
    if [ "$mp" = "/" ] && [ "$ALLOW_ROOT_FS" != "true" ]; then
        echo "FEHLER: $label ($path) liegt auf der Root-Partition." >&2
        echo "       Der erwartete Datenträger ist nicht gemountet. Abbruch." >&2
        echo "       (Bewusst gewollt? Dann ALLOW_ROOT_FS=true setzen.)" >&2
        exit 1
    fi
    echo "Mount OK: $label -> $mp"
}}

gib() {{ awk -v k="$1" 'BEGIN {{ printf "%.1f", k / 1048576 }}'; }}

# Freier Platz in KiB auf dem Dateisystem eines Pfades
free_kb() {{
    df -Pk "$(mount_point_of "$1")" | awk 'NR == 2 {{ print $4 }}'
}}

# Prüft, ob Faktor * Quellgröße auf dem Ziel-Dateisystem frei ist.
check_space() {{
    local label="$1" path="$2" factor="$3" free need
    free=$(free_kb "$path")
    need=$(awk -v s="$SRC_KB" -v f="$factor" 'BEGIN {{ printf "%d", s * f }}')
    echo "Platz $label: $(gib "$free") GiB frei, $(gib "$need") GiB benötigt (Faktor $factor)"
    if [ "$free" -lt "$need" ]; then
        echo "FEHLER: zu wenig freier Platz für $label ($path). Abbruch." >&2
        exit 1
    fi
}}

# Bei Fehlern halbfertige Dateien im Arbeitsverzeichnis entfernen
cleanup_on_error() {{
    echo "FEHLER aufgetreten - räume Arbeitsverzeichnis auf..." >&2
    find "$WORK_DIR" -maxdepth 1 -name "*_$TIMESTAMP.sqlite*" -delete 2>/dev/null || true
}}
trap cleanup_on_error ERR

# Komprimiert in WORK_DIR (Staging), NICHT direkt nach OUTPUT_DIR.
# Erst nach erfolgreichem Abschluss aller Backups wird ins Ziel verschoben.
backup_db() {{
    local src="$1" name="$2"
    local tmp="$WORK_DIR/${{name}}_$TIMESTAMP.sqlite"
    local out="$WORK_DIR/${{name}}_$TIMESTAMP.sqlite.lz4"
    echo "Sichere $name..."
    sqlite3 -cmd "PRAGMA busy_timeout=30000;" "$src" "VACUUM INTO '$tmp'"
    echo "Komprimiere $name..."
    lz4 "${{LZ4_OPTS[@]}}" "$tmp" "$out"
{test_line}
}}

echo "=== Chia Backup gestartet: $(date) ==="

[ -f "$MAINNET_DB" ] || {{ echo "FEHLER: Mainnet-DB nicht gefunden: $MAINNET_DB" >&2; exit 1; }}

# Wallet-DB vorab auflösen, damit sie in die Platzberechnung eingeht.
WALLET_DB_FILE=""
if [ "$USE_WALLET" = "true" ]; then
    WALLET_DB_FILE=$(find "$(dirname "$WALLET_DB_PATTERN")" -maxdepth 1 \\
        -name "$(basename "$WALLET_DB_PATTERN")" 2>/dev/null | head -n 1) || true
    [ -n "$WALLET_DB_FILE" ] \\
        || echo "WARNUNG: Wallet-DB nicht gefunden unter $WALLET_DB_PATTERN" >&2
fi

# --- Vorprüfungen: Mounts und freier Speicherplatz -------------------------
require_mounted "Arbeitsverzeichnis" "$WORK_DIR"
require_mounted "Ausgabeordner" "$OUTPUT_DIR"

SRC_KB=$(du -k -c "$MAINNET_DB" ${{WALLET_DB_FILE:+"$WALLET_DB_FILE"}} \\
    | awk 'END {{ print $1 }}')
echo "Quell-Datenbanken: $(gib "$SRC_KB") GiB"

check_space "Arbeitsverzeichnis" "$WORK_DIR" "$MIN_FREE_FACTOR_WORK"
check_space "Ausgabeordner" "$OUTPUT_DIR" "$MIN_FREE_FACTOR_OUTPUT"

mkdir -p "$WORK_DIR" "$OUTPUT_DIR"

backup_db "$MAINNET_DB" "blockchain_v2_mainnet"

if [ -n "$WALLET_DB_FILE" ]; then
    backup_db "$WALLET_DB_FILE" "$(basename "$WALLET_DB_FILE" .sqlite)"
fi

# Übertrage neue Backups erst, NACHDEM alle Schritte erfolgreich waren.
# Damit bleiben die alten Sicherungen erhalten, falls etwas fehlschlägt.
shopt -s nullglob
NEW_FILES=("$WORK_DIR"/*_"$TIMESTAMP".sqlite.lz4)
shopt -u nullglob

if [ "${{#NEW_FILES[@]}}" -eq 0 ]; then
    echo "FEHLER: keine neuen Backup-Dateien im Arbeitsverzeichnis." >&2
    exit 1
fi

echo "Übertrage ${{#NEW_FILES[@]}} Datei(en) nach $OUTPUT_DIR..."
for f in "${{NEW_FILES[@]}}"; do
    mv -f "$f" "$OUTPUT_DIR/"
done

# Alte Backups entfernen: pro Backup-Familie (Name ohne Timestamp)
# nur die neuesten $KEEP_GENERATIONS Stände behalten.
echo "Entferne alte Backups (behalte $KEEP_GENERATIONS)..."
find "$OUTPUT_DIR" -maxdepth 1 -name "*.sqlite.lz4" -printf '%f\\n' \\
    | sed -E 's/_[0-9]{{8}}_[0-9]{{6}}\\.sqlite\\.lz4$//' | sort -u \\
    | while read -r base; do
        ls -1t "$OUTPUT_DIR/${{base}}"_*.sqlite.lz4 2>/dev/null \\
            | tail -n +$((KEEP_GENERATIONS + 1)) \\
            | xargs -r rm -f
      done

# Arbeitsverzeichnis aufräumen
find "$WORK_DIR" -maxdepth 1 \\( -name "*.sqlite" -o -name "*.lz4" \\) -delete 2>/dev/null || true

echo "=== Backup abgeschlossen: $(date) ==="
ls -lh "$OUTPUT_DIR"/*.lz4 2>/dev/null || true
"""
        return script
    
    NET_FSTYPES = {'cifs', 'smb3', 'nfs', 'nfs4', 'sshfs',
                   'fuse.sshfs', 'fuse.davfs', 'davfs', 'fuse.rclone'}

    def _mounts_for_paths(self, paths, only_network):
        """Findet alle Mountpunkte, unter denen einer der gegebenen Pfade liegt.

        only_network=True  -> nur Netzwerk-Dateisysteme (cifs/nfs/sshfs/...)
        only_network=False -> alle echten Mounts außer '/' (also auch lokale
                              Datenträger wie eine externe Platte unter /mnt/...)
        Gibt sortierte Liste der Mountpunkte zurück."""
        mounts = []
        try:
            with open('/proc/mounts', 'r') as f:
                for line in f:
                    parts = line.split()
                    if len(parts) < 3:
                        continue
                    mountpoint, fstype = parts[1], parts[2]
                    if only_network:
                        if fstype in self.NET_FSTYPES:
                            mounts.append(mountpoint)
                    elif mountpoint != '/' and not mountpoint.startswith(
                            ('/proc', '/sys', '/dev', '/run', '/snap')):
                        mounts.append(mountpoint)
        except OSError:
            return []

        # Längste Mountpunkte zuerst, damit der spezifischste passt
        mounts.sort(key=len, reverse=True)

        hits = set()
        for p in paths:
            if not p:
                continue
            try:
                resolved = str(Path(p).expanduser())
            except Exception:
                resolved = p
            for mp in mounts:
                if resolved == mp or resolved.startswith(mp.rstrip('/') + '/'):
                    hits.add(mp)
                    break
        return sorted(hits)

    def generate_systemd_service(self):
        """Generiert systemd Service-Datei"""
        script_path = os.path.join(self.script_output_var.get(),
                                   f"{self.service_name_var.get()}.sh")

        paths = [
            self.output_dir_var.get(),
            self.work_dir_var.get(),
            self.mainnet_db_var.get(),
            self.wallet_db_var.get(),
        ]
        # Netz-Mounts brauchen zusätzlich network-online.target,
        # alle beteiligten Mounts (auch lokale Platten) brauchen RequiresMountsFor.
        net_mounts = self._mounts_for_paths(paths, only_network=True)
        all_mounts = self._mounts_for_paths(paths, only_network=False)

        lines = ["[Unit]", "Description=Chia Database Backup Service"]

        after = ["local-fs.target"]
        if net_mounts:
            after.insert(0, "network-online.target")
        after += [f"{mp.lstrip('/').replace('/', '-')}.mount" for mp in net_mounts]
        lines.append("After=" + " ".join(after))

        if net_mounts:
            lines.append("Wants=network-online.target")

        # Ein RequiresMountsFor mit allen Pfaden: systemd wartet auf die Mounts
        # und bricht ab, statt bei fehlendem Mount auf die Root-Partition zu schreiben.
        if all_mounts:
            lines.append("RequiresMountsFor=" + " ".join(all_mounts))

        unit_block = "\n".join(lines) + "\n"

        service = f"""{unit_block}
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

[Timer]
Unit={self.service_name_var.get()}.service
OnCalendar={on_calendar}
Persistent=true

[Install]
WantedBy=timers.target
"""
        return timer
    
    def _check_gvfs_paths(self):
        """Warnt, wenn Backup-Pfade auf einen GVFS-User-Mount zeigen.

        Gibt True zurück, wenn fortgefahren werden darf, False bei Abbruch.
        """
        candidates = {
            'Backup-Ausgabe (OUTPUT_DIR)': self.output_dir_var.get(),
            'Arbeitsverzeichnis (WORK_DIR)': self.work_dir_var.get(),
            'Mainnet-DB': self.mainnet_db_var.get(),
            'Wallet-DB': self.wallet_db_var.get(),
        }
        offenders = [(label, path) for label, path in candidates.items()
                     if path and '/gvfs/' in path]
        if not offenders:
            return True

        # Ersten SMB-Pfad extrahieren, um konkreten fstab-Vorschlag zu generieren
        sample = next((p for _, p in offenders if 'smb-share:' in p), '')
        srv = shr = ''
        if sample:
            marker = 'smb-share:'
            tail = sample.split(marker, 1)[1]
            params_part = tail.split('/', 1)[0]
            params = dict(kv.split('=', 1) for kv in params_part.split(',') if '=' in kv)
            srv = params.get('server', 'SERVER')
            shr = params.get('share', 'SHARE')
        uid = os.getuid()

        return self._show_gvfs_warning_dialog(offenders, srv, shr, uid)

    def _show_gvfs_warning_dialog(self, offenders, srv, shr, uid):
        """Eigener breiter Warn-Dialog mit scrollbarem Inhalt und Monospace-fstab."""
        c = self.colors
        dlg = tk.Toplevel(self.root)
        dlg.title("GVFS-Pfad erkannt")
        dlg.configure(bg=c['bg'])
        dlg.geometry("820x640")
        dlg.transient(self.root)
        dlg.grab_set()

        # Header
        header = tk.Frame(dlg, bg=c['bg'])
        header.pack(fill='x', padx=16, pady=(16, 8))
        tk.Label(header, text="⚠", bg=c['bg'], fg='#f59e0b',
                 font=('Arial', 22, 'bold')).pack(side='left', padx=(0, 10))
        tk.Label(header, text="GVFS-Pfad erkannt — Backup im systemd-Service wird scheitern",
                 bg=c['bg'], fg=c['accent'], font=('Arial', 13, 'bold'),
                 anchor='w', justify='left', wraplength=720).pack(side='left', fill='x', expand=True)

        # Scrollbarer Text
        text_frame = tk.Frame(dlg, bg=c['bg'])
        text_frame.pack(fill='both', expand=True, padx=16, pady=(0, 10))

        sb = tk.Scrollbar(text_frame, bg=c['button_bg'])
        sb.pack(side='right', fill='y')

        txt = tk.Text(text_frame, wrap='word', bg=c['text_bg'], fg=c['fg'],
                      insertbackground=c['fg'], font=('Arial', 11),
                      relief='flat', padx=12, pady=10,
                      yscrollcommand=sb.set, height=20)
        txt.pack(side='left', fill='both', expand=True)
        sb.config(command=txt.yview)

        txt.tag_configure('h', font=('Arial', 11, 'bold'), foreground=c['accent'],
                          spacing1=8, spacing3=4)
        txt.tag_configure('path', font=('Monospace', 10), foreground='#7dd3fc',
                          lmargin1=24, lmargin2=24, spacing3=2)
        txt.tag_configure('label', font=('Arial', 11, 'bold'), lmargin1=12)
        txt.tag_configure('code', font=('Monospace', 10), background='#1f2937',
                          foreground='#e5e7eb', lmargin1=12, lmargin2=12,
                          spacing1=4, spacing3=4)
        txt.tag_configure('hint', font=('Arial', 10, 'italic'), foreground='#9ca3af')

        txt.insert('end', "Betroffene Pfade\n", 'h')
        for label, path in offenders:
            txt.insert('end', f"• {label}\n", 'label')
            txt.insert('end', f"{path}\n", 'path')

        txt.insert('end', "\nWarum das nicht funktioniert\n", 'h')
        txt.insert('end',
            "GVFS-Mounts existieren nur innerhalb deiner Login-Session "
            "(Wayland/X11 + DBus + Keyring). Der generierte systemd-Service "
            "läuft im System-Kontext OHNE deine Session — der Pfad "
            "/run/user/<UID>/gvfs/… ist dort nicht verfügbar. Beim geplanten "
            "Lauf scheitern mkdir/Schreibzugriff, oder das Backup landet im "
            "leeren tmpfs unter /run/user/<UID>/.\n")

        if srv and shr:
            txt.insert('end', "\nEmpfohlene Lösung: systemweiter CIFS-Mount\n", 'h')
            txt.insert('end', "1. Diese Zeile als root in /etc/fstab eintragen:\n", 'label')
            fstab_line = (
                f"//{srv}/{shr}  /mnt/{shr}  cifs  "
                f"credentials=/etc/cifs.creds,uid={uid},gid={uid},"
                f"_netdev,nofail,x-systemd.automount  0 0\n"
            )
            txt.insert('end', fstab_line, 'code')

            txt.insert('end', "\n2. Mountpunkt und Credentials anlegen:\n", 'label')
            txt.insert('end',
                f"sudo mkdir -p /mnt/{shr}\n"
                "sudo touch /etc/cifs.creds && sudo chmod 600 /etc/cifs.creds\n",
                'code')

            txt.insert('end', "\n3. /etc/cifs.creds mit folgendem Inhalt füllen:\n", 'label')
            txt.insert('end',
                "username=DEIN_USER\n"
                "password=DEIN_PASS\n"
                "domain=WORKGROUP\n",
                'code')

            txt.insert('end', "\n4. Mount aktivieren:\n", 'label')
            txt.insert('end',
                "sudo systemctl daemon-reload\n"
                "sudo mount -a\n",
                'code')

            txt.insert('end',
                f"\n5. Im Generator den Pfad ändern zu /mnt/{shr}/… und neu generieren.\n",
                'label')

            # Bonus-Hinweis falls Passwort Sonderzeichen enthält
            txt.insert('end',
                "\nHinweis: Enthält das Passwort Sonderzeichen wie & oder #, schreib die "
                "creds-Datei mit einem Heredoc-Editor (bash) oder fish-„read -s\", damit "
                "die Shell die Zeichen nicht interpretiert.\n",
                'hint')

        txt.config(state='disabled')

        # Buttons
        result = {'ok': False}
        btn_frame = tk.Frame(dlg, bg=c['bg'])
        btn_frame.pack(fill='x', padx=16, pady=(0, 16))

        def go_on():
            result['ok'] = True
            dlg.destroy()

        tk.Button(btn_frame, text="Trotzdem generieren",
                  bg=c['button_bg'], fg=c['fg'], activebackground=c['button_hover'],
                  font=('Arial', 11), relief='flat', padx=12, pady=6,
                  command=go_on).pack(side='right', padx=(8, 0))
        tk.Button(btn_frame, text="Abbrechen und Pfad ändern",
                  bg=c['accent'], fg=c['bg'], activebackground=c['button_hover'],
                  font=('Arial', 11, 'bold'), relief='flat', padx=12, pady=6,
                  command=dlg.destroy).pack(side='right')

        if srv and shr:
            def copy_fstab():
                self.root.clipboard_clear()
                self.root.clipboard_append(
                    f"//{srv}/{shr}  /mnt/{shr}  cifs  "
                    f"credentials=/etc/cifs.creds,uid={uid},gid={uid},"
                    f"_netdev,nofail,x-systemd.automount  0 0"
                )
            tk.Button(btn_frame, text="fstab-Zeile kopieren",
                      bg=c['button_bg'], fg=c['fg'], activebackground=c['button_hover'],
                      font=('Arial', 11), relief='flat', padx=12, pady=6,
                      command=copy_fstab).pack(side='left')

        dlg.wait_window()
        return result['ok']

    def generate_script(self):
        """Generiert alle Dateien"""
        try:
            if not self._check_gvfs_paths():
                return
            # Auch manuell eingetippte Pfade gegen den Platzbedarf prüfen
            if not self._confirm_space_before_generate():
                return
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
            
            # Ausführbares install.sh
            install_script = f"""#!/bin/bash
# Installiert {service_name}.service und {service_name}.timer in systemd.
# Idempotent — kann mehrfach ausgeführt werden.

set -eo pipefail

SERVICE_NAME="{service_name}"
SRC_DIR="{output_dir}"
SYSTEMD_DIR="/etc/systemd/system"

if [ "$(id -u)" -ne 0 ]; then
    echo "→ Erfordert root-Rechte, starte erneut mit sudo..."
    exec sudo --preserve-env=PATH "$0" "$@"
fi

echo "→ Kopiere Service- und Timer-Unit nach $SYSTEMD_DIR ..."
install -m 644 "$SRC_DIR/$SERVICE_NAME.service" "$SYSTEMD_DIR/"
install -m 644 "$SRC_DIR/$SERVICE_NAME.timer"   "$SYSTEMD_DIR/"

echo "→ systemctl daemon-reload"
systemctl daemon-reload

# Falls vorher in 'failed'-State, zurücksetzen
systemctl reset-failed "$SERVICE_NAME.service" "$SERVICE_NAME.timer" 2>/dev/null || true

echo "→ Timer aktivieren und starten"
systemctl enable --now "$SERVICE_NAME.timer"

echo ""
echo "✓ Installation abgeschlossen."
echo ""
echo "Nächste geplante Ausführungen:"
systemctl list-timers --no-pager "$SERVICE_NAME.timer" 2>/dev/null || true
echo ""
echo "Status prüfen:"
echo "  systemctl status $SERVICE_NAME.timer"
echo "  systemctl status $SERVICE_NAME.service"
echo "  journalctl -u $SERVICE_NAME.service -n 50"
echo ""
echo "Einmalig sofort ausführen:"
echo "  sudo systemctl start $SERVICE_NAME.service"
"""
            install_script_path = output_dir / "install.sh"
            with open(install_script_path, 'w') as f:
                f.write(install_script)
            install_script_path.chmod(0o755)

            # Kurze Begleit-Doku (für Lesefaule)
            install_instructions = f"""# Installation (ausführen):

./install.sh

# Manuell (falls install.sh nicht passt):
sudo cp {service_path} /etc/systemd/system/
sudo cp {timer_path} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now {service_name}.timer

# Status prüfen:
systemctl status {service_name}.timer
systemctl list-timers {service_name}.timer
journalctl -u {service_name}.service -n 50

# Einmalig ausführen:
sudo systemctl start {service_name}.service

# Deinstallieren:
sudo systemctl disable --now {service_name}.timer
sudo rm /etc/systemd/system/{service_name}.{{service,timer}}
sudo systemctl daemon-reload
"""

            instructions_path = output_dir / "INSTALLATION.txt"
            with open(instructions_path, 'w') as f:
                f.write(install_instructions)
            
            # Aktuelle Eingaben als Default-Profil speichern (für nächsten Start)
            self._save_default_profile()

            self._show_generate_success(output_dir)

            # Vorschau aktualisieren
            self.update_preview()

        except Exception as e:
            messagebox.showerror("Fehler", f"Fehler beim Generieren:\n{e}")

    # ---------- Profil-Persistenz (JSON) ----------

    def _profile_dir(self):
        return Path.home() / '.config' / 'chia-backup-generator'

    def _default_profile_path(self):
        return self._profile_dir() / 'last_inputs.json'

    def _collect_state(self):
        """Sammelt alle GUI-Eingaben in ein serialisierbares Dict."""
        return {
            'version': 1,
            'mainnet_db': self.mainnet_db_var.get(),
            'wallet_db': self.wallet_db_var.get(),
            'use_wallet': bool(self.use_wallet_var.get()),
            'work_dir': self.work_dir_var.get(),
            'output_dir': self.output_dir_var.get(),
            'script_output': self.script_output_var.get(),
            'service_name': self.service_name_var.get(),
            'schedule_type': self.schedule_type_var.get(),
            'schedule_day': self.schedule_day_var.get(),
            'schedule_hour': self.hour_var.get(),
            'schedule_minute': self.minute_var.get(),
            'compression_level': self.compression_level_var.get(),
            'keep_generations': self.keep_generations_var.get(),
            'lz4_options': {k: bool(v.get()) for k, v in self.lz4_vars.items()},
        }

    def _apply_state(self, data):
        """Wendet ein zuvor gespeichertes Profil auf die GUI an."""
        mapping = {
            'mainnet_db': self.mainnet_db_var,
            'wallet_db': self.wallet_db_var,
            'work_dir': self.work_dir_var,
            'output_dir': self.output_dir_var,
            'script_output': self.script_output_var,
            'service_name': self.service_name_var,
            'schedule_type': self.schedule_type_var,
            'schedule_day': self.schedule_day_var,
            'schedule_hour': self.hour_var,
            'schedule_minute': self.minute_var,
            'compression_level': self.compression_level_var,
            'keep_generations': self.keep_generations_var,
        }
        for key, var in mapping.items():
            if key in data and isinstance(data[key], str):
                var.set(data[key])
        if 'use_wallet' in data:
            self.use_wallet_var.set(bool(data['use_wallet']))
        for k, v in (data.get('lz4_options') or {}).items():
            if k in self.lz4_vars:
                self.lz4_vars[k].set(bool(v))

    def _save_state(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(self._collect_state(), f, indent=2, ensure_ascii=False)

    def _load_state(self, path):
        with open(path, 'r', encoding='utf-8') as f:
            self._apply_state(json.load(f))

    def _save_default_profile(self):
        try:
            self._save_state(self._default_profile_path())
        except Exception as e:
            # Nicht fatal — nur in der Konsole loggen
            print(f"Profil konnte nicht gespeichert werden: {e}")

    def _load_default_profile(self):
        path = self._default_profile_path()
        if path.exists():
            try:
                self._load_state(path)
            except Exception as e:
                print(f"Profil konnte nicht geladen werden: {e}")

    def save_profile_as(self):
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Profil speichern",
            initialdir=str(self._profile_dir()),
            initialfile=f"{self.service_name_var.get() or 'profil'}.json",
            defaultextension='.json',
            filetypes=[("JSON-Profil", "*.json"), ("Alle Dateien", "*.*")],
        )
        if not path:
            return
        try:
            self._save_state(path)
            messagebox.showinfo("Profil gespeichert", f"Gespeichert nach:\n{path}", parent=self.root)
        except Exception as e:
            messagebox.showerror("Fehler", f"Konnte Profil nicht speichern:\n{e}", parent=self.root)

    def load_profile_from(self):
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Profil laden",
            initialdir=str(self._profile_dir()) if self._profile_dir().exists() else str(Path.home()),
            filetypes=[("JSON-Profil", "*.json"), ("Alle Dateien", "*.*")],
        )
        if not path:
            return
        try:
            self._load_state(path)
            self.update_preview()
            messagebox.showinfo("Profil geladen", f"Geladen aus:\n{path}", parent=self.root)
        except Exception as e:
            messagebox.showerror("Fehler", f"Konnte Profil nicht laden:\n{e}", parent=self.root)
    
    def run_oneshot_backup(self):
        """Führt ein einmaliges Backup aus"""
        if messagebox.askyesno("Bestätigung", 
                               "Einmal-Backup jetzt ausführen?"):
            # Script-Inhalt HIER im Hauptthread generieren, denn
            # generate_backup_script() liest Tkinter-Variablen und
            # Tkinter ist nicht threadsicher.
            script_content = self.generate_backup_script()
            # In separatem Thread ausführen, um GUI nicht zu blockieren
            thread = threading.Thread(target=self._execute_backup,
                                      args=(script_content,))
            thread.daemon = True
            thread.start()
    
    def _execute_backup(self, script_content):
        """Führt das Backup im Hintergrund aus"""
        try:
            # GUI zurücksetzen
            self.root.after(0, lambda: self.output_text.delete('1.0', tk.END))
            self.root.after(0, lambda: self.progress_var.set(0))
            self.root.after(0, lambda: self.status_var.set("Backup läuft..."))
            
            self.root.after(0, lambda: self.log_output("=== Starte Backup-Prozess ==="))
            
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
            
            # stderr in stdout umleiten: lz4 -v schreibt Fortschritt auf
            # stderr. Zwei getrennte Pipes können sich gegenseitig
            # blockieren (Deadlock), wenn ein Puffer volläuft.
            process = subprocess.Popen(
                ['bash', str(temp_script)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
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
        # Der TIMER muss enabled werden (nicht der Service), sonst läuft
        # das Backup bei jedem Boot und der Timer überlebt keinen Neustart.
        for action, timer in [("enable", True), ("start", True)]:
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
        # Auch hier: den TIMER disablen, sonst startet er nach dem
        # nächsten Reboot einfach wieder.
        for action, timer in [("stop", True), ("disable", True)]:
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