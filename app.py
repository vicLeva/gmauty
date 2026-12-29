"""Gmauty : la fenêtre. Toute la logique est dans gmauty.py.

Onglet « Pièces jointes » : télécharger (ou faire un essai) et suivre ce qui se passe.
Onglet « Réglages » : adresse Gmail, mot de passe d'application, libellé, dossier.
Les opérations réseau tournent dans un fil à part pour que la fenêtre reste réactive.
"""

from __future__ import annotations

import os
import queue
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, scrolledtext, ttk

import gmauty

BLUE, GREEN, RED, GREY = "#0B57D0", "#137333", "#B3261E", "#5F6368"


def resource(name: str) -> Path:
    """Fichier livré avec le programme (dans l'exe une fois empaqueté)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / name


class App:
    def __init__(self, root: tk.Tk, config_path: Path):
        self.root = root
        self.config_path = config_path
        self.events: queue.Queue = queue.Queue()  # messages des fils vers la fenêtre
        self.busy = False

        root.title("Gmauty")
        root.minsize(680, 480)
        try:
            root.iconbitmap(str(resource("assets/gmauty.ico")))
        except tk.TclError:
            pass

        self.banner = tk.Label(root, fg="white", bg=BLUE, cursor="hand2", pady=6)
        self.banner.bind("<Button-1>", lambda e: webbrowser.open(gmauty.RELEASES_PAGE))
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        self.build_main_tab()
        self.build_settings_tab()
        ttk.Label(root, text=f"Gmauty {gmauty.VERSION}", foreground=GREY).pack(anchor="e", padx=12, pady=4)

        self.load_settings()
        root.after(100, self.poll)
        threading.Thread(target=self.check_update, daemon=True).start()

    # ------------------------------------------------------------ onglets

    def build_main_tab(self):
        tab = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(tab, text="Pièces jointes")
        self.summary = ttk.Label(tab, foreground=GREY)
        self.summary.pack(anchor="w")

        buttons = ttk.Frame(tab)
        buttons.pack(fill="x", pady=10)
        self.download_btn = ttk.Button(buttons, text="Télécharger les pièces jointes",
                                       command=lambda: self.start_download(essai=False))
        self.download_btn.pack(side="left", ipadx=10, ipady=6)
        self.trial_btn = ttk.Button(buttons, text="Essai (ne télécharge rien)",
                                    command=lambda: self.start_download(essai=True))
        self.trial_btn.pack(side="left", padx=8, ipady=6)
        ttk.Button(buttons, text="Ouvrir le dossier", command=self.open_folder).pack(side="right", ipady=6)

        self.log = scrolledtext.ScrolledText(tab, height=16, wrap="word", state="disabled",
                                             font=("Segoe UI", 10), relief="flat", borderwidth=1)
        self.log.pack(fill="both", expand=True)

    def build_settings_tab(self):
        tab = ttk.Frame(self.tabs, padding=16)
        self.tabs.add(tab, text="Réglages")
        tab.columnconfigure(1, weight=1)
        self.address = tk.StringVar()
        self.password = tk.StringVar()
        self.label = tk.StringVar()
        self.dest = tk.StringVar()

        def row(r, text, widget, hint=None):
            ttk.Label(tab, text=text).grid(row=r, column=0, sticky="w", pady=(10, 0), padx=(0, 12))
            widget.grid(row=r, column=1, sticky="ew", pady=(10, 0))
            if hint:
                hint.grid(row=r + 1, column=1, columnspan=2, sticky="w")

        row(0, "Adresse Gmail", ttk.Entry(tab, textvariable=self.address))
        link = ttk.Label(tab, foreground=BLUE, cursor="hand2",
                         text="16 lettres, à créer sur myaccount.google.com/apppasswords")
        link.bind("<Button-1>", lambda e: webbrowser.open(gmauty.APP_PASSWORD_URL))
        row(1, "Mot de passe d'application", ttk.Entry(tab, textvariable=self.password, show="•"), link)
        self.password_hint = ttk.Label(tab, foreground=GREY)
        self.password_hint.grid(row=3, column=1, columnspan=2, sticky="w")
        self.label_box = ttk.Combobox(tab, textvariable=self.label)
        row(4, "Libellé Gmail", self.label_box)
        row(5, "Dossier de destination", ttk.Entry(tab, textvariable=self.dest))
        ttk.Button(tab, text="Parcourir…", command=self.browse).grid(row=5, column=2, padx=(8, 0), pady=(10, 0))

        self.save_btn = ttk.Button(tab, text="Enregistrer", command=self.save_settings)
        self.save_btn.grid(row=6, column=1, sticky="w", pady=(20, 0), ipadx=10, ipady=4)
        self.status = ttk.Label(tab, wraplength=480, justify="left")
        self.status.grid(row=7, column=1, columnspan=2, sticky="w", pady=(10, 0))

    # ------------------------------------------------------------ réglages

    def load_settings(self):
        raw = {}
        if self.config_path.exists():
            try:
                raw = gmauty.read_config_file(self.config_path)
            except gmauty.ConfigError as exc:
                self.set_status(str(exc), RED)
        self.address.set(raw.get("adresse_gmail", ""))
        self.label.set(raw.get("libelle_gmail", gmauty.DEFAULT_LABEL))
        self.dest.set(raw.get("dossier_destination", str(gmauty.default_destination())))
        self.refresh_summary()
        if not self.configured():
            self.tabs.select(1)
            self.set_status("Remplir les réglages, puis cliquer sur Enregistrer.", BLUE)

    def configured(self) -> bool:
        try:
            config = gmauty.load_config(self.config_path)
        except gmauty.ConfigError:
            return False
        return bool(gmauty.stored_password(config["adresse_gmail"]))

    def refresh_summary(self):
        has_password = bool(gmauty.stored_password(self.address.get().strip()))
        self.password_hint.config(text="Un mot de passe est enregistré : laisser vide pour le garder."
                                  if has_password else "")
        if self.configured():
            self.summary.config(text=f"{self.address.get()}  ·  libellé « {self.label.get()} »  ·  {self.dest.get()}")
        else:
            self.summary.config(text="Réglages à faire dans l'onglet Réglages.")

    def browse(self):
        folder = filedialog.askdirectory(initialdir=self.dest.get() or None, title="Dossier de destination")
        if folder:
            self.dest.set(os.path.normpath(folder))

    def save_settings(self):
        values = (self.address.get(), self.password.get(), self.label.get(), self.dest.get())
        self.set_status("Vérification auprès de Gmail…", GREY)

        def done(config, error):
            if error is None:
                self.password.set("")
                self.dest.set(config["dossier_destination"])
                self.refresh_summary()
                self.set_status("Réglages enregistrés.", GREEN)
                self.tabs.select(0)
                self.write("Réglages enregistrés. Cliquer sur « Essai » pour voir ce que le programme ferait.")
            else:
                if isinstance(error, gmauty.LabelError):
                    self.label_box.config(values=error.labels)
                self.set_status(str(error), RED)

        self.run_task(lambda log: gmauty.check_settings(self.config_path, *values), done)

    def set_status(self, text, color):
        self.status.config(text=text, foreground=color)

    # ------------------------------------------------------------ téléchargement

    def start_download(self, essai: bool):
        if not self.configured():
            self.tabs.select(1)
            self.set_status("Remplir les réglages, puis cliquer sur Enregistrer.", BLUE)
            return
        self.clear_log()

        def done(result, error):
            if isinstance(error, gmauty.ConfigError):
                self.write(f"\n⚠ {error}")
            elif error is not None:
                self.write(f"\nErreur : {error}")

        self.run_task(lambda log: gmauty.download(self.config_path, essai, log), done)

    def open_folder(self):
        folder = Path(self.dest.get()).expanduser()
        if folder.is_dir():
            os.startfile(folder)
        else:
            self.write("Le dossier de destination n'existe pas encore.")

    # ------------------------------------------------------------ fils et messages

    def run_task(self, work, on_done):
        """Lance work(log) dans un fil ; on_done(résultat, erreur) revient dans la fenêtre."""
        if self.busy:
            return
        self.set_busy(True)
        log = lambda text="": self.events.put(("log", text))  # noqa: E731

        def worker():
            try:
                self.events.put(("done", (on_done, work(log), None)))
            except Exception as exc:  # affiché dans la fenêtre
                self.events.put(("done", (on_done, None, exc)))

        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == "log":
                    self.write(data)
                elif kind == "done":
                    on_done, result, error = data
                    self.set_busy(False)
                    on_done(result, error)
                elif kind == "update":
                    self.banner.config(text=f"Nouvelle version disponible ({data}) : cliquer ici pour la télécharger")
                    self.banner.pack(fill="x", before=self.tabs)
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def set_busy(self, busy: bool):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for button in (self.download_btn, self.trial_btn, self.save_btn):
            button.config(state=state)
        self.root.config(cursor="watch" if busy else "")

    def check_update(self):
        latest = gmauty.latest_version()
        if latest:
            self.events.put(("update", latest))

    def write(self, text: str):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def clear_log(self):
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.config(state="disabled")


def main():
    if sys.platform == "win32":
        try:  # texte net sur les écrans à haute résolution
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    App(root, gmauty.app_dir() / "config.json")
    root.mainloop()


if __name__ == "__main__":
    main()
