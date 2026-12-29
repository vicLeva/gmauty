"""La fenêtre. Aucune logique ici : elle appelle les autres modules.

Onglet « Pièces jointes » : télécharger, trier, et suivre ce qui se passe ; « Mode essai » pour tout voir sans rien faire.
Onglet « Réglages » : adresse Gmail, mot de passe d'application, libellé, dossiers, réglages avancés.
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

from . import VERSION, gmail, reglages, traces
from .mise_a_jour import RELEASES_PAGE, latest_version
from .nommage import NAME_PARTS, SEARCHABLE_PARTS, example_name
from .telechargement import download
from .traces import logger
from .tri import sort_arrival

BLUE, GREEN, RED, GREY = "#0B57D0", "#137333", "#B3261E", "#5F6368"
YELLOW = "#FEEFC3"
NO_PART = "(rien)"


def resource(name: str) -> Path:
    """Fichier livré avec le programme (dans l'exe une fois empaqueté)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / name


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
        self.banner.bind("<Button-1>", lambda e: webbrowser.open(RELEASES_PAGE))
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        self.build_main_tab()
        self.build_settings_tab()
        ttk.Label(root, text=f"Gmauty {VERSION}", foreground=GREY).pack(anchor="e", padx=12, pady=4)

        self.load_settings()
        root.after(100, self.poll)
        threading.Thread(target=self.check_update, daemon=True).start()
        self.load_labels()

    # ------------------------------------------------------------ onglets

    def build_main_tab(self):
        tab = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(tab, text="Pièces jointes")
        self.summary = ttk.Label(tab, foreground=GREY)
        self.summary.pack(anchor="w")

        buttons = ttk.Frame(tab)
        buttons.pack(fill="x", pady=10)
        self.download_btn = ttk.Button(buttons, text="Télécharger les pièces jointes", command=self.start_download)
        self.download_btn.pack(side="left", ipadx=10, ipady=6)
        self.sort_btn = ttk.Button(buttons, text="Trier les fichiers", command=self.start_sort)
        self.sort_btn.pack(side="left", padx=8, ipadx=10, ipady=6)
        ttk.Button(buttons, text="Ouvrir le dossier d'arrivée", command=self.open_folder).pack(side="right", ipady=6)

        # Mode essai : vaut pour les deux boutons ; désactivé à chaque lancement pour ne pas l'oublier
        self.essai = tk.BooleanVar(value=False)
        ttk.Checkbutton(tab, text="Mode essai", variable=self.essai, command=self.refresh_essai).pack(anchor="w")
        self.essai_banner = tk.Label(tab, bg=YELLOW, pady=4,
                                     text="Mode essai : rien n'est téléchargé ni déplacé, le programme montre ce qu'il ferait.")

        self.log = scrolledtext.ScrolledText(tab, height=16, wrap="word", state="disabled",
                                             font=("Segoe UI", 10), relief="flat", borderwidth=1)
        self.log.pack(fill="both", expand=True, pady=(8, 0))

    def build_settings_tab(self):
        tab = ttk.Frame(self.tabs, padding=16)
        self.tabs.add(tab, text="Réglages")
        tab.columnconfigure(1, weight=1)
        self.address = tk.StringVar()
        self.password = tk.StringVar()
        self.label = tk.StringVar()
        self.dest = tk.StringVar()
        self.persons_dir = tk.StringVar()

        def row(r, text, widget, hint=None):
            ttk.Label(tab, text=text).grid(row=r, column=0, sticky="w", pady=(10, 0), padx=(0, 12))
            widget.grid(row=r, column=1, sticky="ew", pady=(10, 0))
            if hint:
                hint.grid(row=r + 1, column=1, columnspan=2, sticky="w")

        row(0, "Adresse Gmail", ttk.Entry(tab, textvariable=self.address))
        link = ttk.Label(tab, foreground=BLUE, cursor="hand2",
                         text="16 lettres, à créer sur myaccount.google.com/apppasswords")
        link.bind("<Button-1>", lambda e: webbrowser.open(gmail.APP_PASSWORD_URL))
        row(1, "Mot de passe d'application", ttk.Entry(tab, textvariable=self.password, show="•"), link)
        self.password_hint = ttk.Label(tab, foreground=GREY)
        self.password_hint.grid(row=3, column=1, columnspan=2, sticky="w")
        self.label_box = ttk.Combobox(tab, textvariable=self.label)
        row(4, "Libellé Gmail", self.label_box)
        self.whole_inbox = tk.BooleanVar(value=False)
        ttk.Checkbutton(tab, text="Toute la boîte de réception", variable=self.whole_inbox,
                        command=self.on_whole_inbox).grid(row=4, column=2, sticky="w", padx=(8, 0), pady=(10, 0))
        row(5, "Dossier d'arrivée", ttk.Entry(tab, textvariable=self.dest))
        ttk.Button(tab, text="Parcourir…", command=lambda: self.browse(self.dest, "Dossier d'arrivée")
                   ).grid(row=5, column=2, sticky="w", padx=(8, 0), pady=(10, 0))
        row(6, "Dossier des majeurs", ttk.Entry(tab, textvariable=self.persons_dir),
            ttk.Label(tab, foreground=GREY, text="Pour le tri : chaque sous-dossier au nom en MAJUSCULES (ex. DUPONT)"
                                                 " est le dossier d'un majeur."))
        ttk.Button(tab, text="Parcourir…", command=lambda: self.browse(self.persons_dir, "Dossier des majeurs")
                   ).grid(row=6, column=2, sticky="w", padx=(8, 0), pady=(10, 0))

        advanced = ttk.LabelFrame(tab, text="Réglages avancés", padding=10)
        advanced.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(20, 0))
        ttk.Label(advanced, text="Ordre des parties du nom des fichiers :").grid(row=0, column=0, columnspan=7, sticky="w")
        self.order = [tk.StringVar() for _ in NAME_PARTS]
        for i, var in enumerate(self.order):
            box = ttk.Combobox(advanced, textvariable=var, state="readonly", width=14,
                               values=list(NAME_PARTS.values()) + [NO_PART])
            box.grid(row=1, column=2 * i, pady=4)
            var.trace_add("write", lambda *_: self.refresh_example())
            if i < len(self.order) - 1:
                ttk.Label(advanced, text="_").grid(row=1, column=2 * i + 1, padx=2)
        self.example = ttk.Label(advanced, foreground=GREY)
        self.example.grid(row=2, column=0, columnspan=7, sticky="w")
        self.skip_images = tk.BooleanVar(value=True)
        ttk.Checkbutton(advanced, variable=self.skip_images,
                        text="Ignorer les logos et images de signature (petites images affichées dans le texte du mail)"
                        ).grid(row=3, column=0, columnspan=7, sticky="w", pady=(8, 0))
        searched = ttk.Frame(advanced)
        searched.grid(row=4, column=0, columnspan=7, sticky="w", pady=(12, 0))
        ttk.Label(searched, text="Le tri cherche le nom du majeur dans :").pack(side="left")
        self.sort_parts = {part: tk.BooleanVar(value=True) for part in SEARCHABLE_PARTS}
        for part, var in self.sort_parts.items():
            ttk.Checkbutton(searched, text=NAME_PARTS[part], variable=var).pack(side="left", padx=(8, 0))
        ttk.Label(advanced, foreground=GREY,
                  text="Ce qui est ajouté à la main à la fin du nom, après un « _ », est toujours pris en compte."
                  ).grid(row=5, column=0, columnspan=7, sticky="w")

        self.save_btn = ttk.Button(tab, text="Enregistrer", command=self.save_settings)
        self.save_btn.grid(row=9, column=1, sticky="w", pady=(16, 0), ipadx=10, ipady=4)
        self.status = ttk.Label(tab, wraplength=480, justify="left")
        self.status.grid(row=10, column=1, columnspan=2, sticky="w", pady=(10, 0))

    # ------------------------------------------------------------ réglages

    def load_settings(self):
        raw = {}
        if self.config_path.exists():
            try:
                raw = reglages.read_config_file(self.config_path)
            except reglages.ConfigError as exc:
                self.set_status(str(exc), RED)
        self.address.set(raw.get("adresse_gmail", ""))
        self.label.set(raw.get("libelle_gmail", reglages.DEFAULT_LABEL))
        self.dest.set(raw.get("dossier_destination", str(reglages.default_destination())))
        config = reglages.with_defaults(raw)
        for i, var in enumerate(self.order):
            parts = config["ordre_nom"]
            var.set(NAME_PARTS[parts[i]] if i < len(parts) else NO_PART)
        self.skip_images.set(config["ignorer_images_integrees"])
        self.persons_dir.set(config["dossier_majeurs"])
        self.whole_inbox.set(config["toute_la_boite"])
        self.refresh_label_box()
        for part, var in self.sort_parts.items():
            var.set(part in config["tri_parties"])
        self.refresh_example()
        self.refresh_summary()
        if not self.configured():
            self.tabs.select(1)
            self.set_status("Remplir les réglages, puis cliquer sur Enregistrer.", BLUE)

    def configured(self) -> bool:
        try:
            config = reglages.load_config(self.config_path)
        except reglages.ConfigError:
            return False
        return bool(reglages.stored_password(config["adresse_gmail"]))

    def refresh_summary(self):
        has_password = bool(reglages.stored_password(self.address.get().strip()))
        self.password_hint.config(text="Un mot de passe est enregistré : laisser vide pour le garder."
                                  if has_password else "")
        if self.configured():
            box = "boîte de réception" if self.whole_inbox.get() else f"libellé « {self.label.get()} »"
            self.summary.config(text=f"{self.address.get()}  ·  {box}  ·  {self.dest.get()}")
        else:
            self.summary.config(text="Réglages à faire dans l'onglet Réglages.")

    def on_whole_inbox(self):
        self.refresh_label_box()
        if self.whole_inbox.get():
            self.set_status("Conseil : pour le premier téléchargement, cocher « Mode essai » dans l'onglet"
                            " Pièces jointes. La boîte de réception peut contenir beaucoup de pièces jointes.", BLUE)

    def load_labels(self):
        """Remplit la liste des libellés en arrière-plan (au lancement et après chaque enregistrement)."""
        def work():
            labels = reglages.fetch_labels(self.config_path)
            if labels:
                self.events.put(("labels", labels))
        threading.Thread(target=work, daemon=True).start()

    def refresh_label_box(self):
        """Libellé grisé quand toute la boîte de réception est traitée."""
        self.label_box.config(state="disabled" if self.whole_inbox.get() else "normal")

    def chosen_order(self) -> list[str]:
        keys = {label: key for key, label in NAME_PARTS.items()}
        # dict.fromkeys : une partie choisie deux fois ne compte qu'une fois
        return list(dict.fromkeys(keys[var.get()] for var in self.order if var.get() in keys))

    def refresh_example(self):
        order = self.chosen_order()
        self.example.config(text=f"Exemple : {example_name(order)}" if order else "Choisir au moins une partie.")

    def browse(self, var: tk.StringVar, title: str):
        folder = filedialog.askdirectory(initialdir=var.get() or None, title=title)
        if folder:
            var.set(os.path.normpath(folder))

    def save_settings(self):
        order = self.chosen_order()
        if not order:
            self.set_status("Choisir au moins une partie pour le nom des fichiers.", RED)
            return
        values = (self.address.get(), self.password.get(), self.label.get(), self.dest.get(),
                  order, self.skip_images.get(), self.persons_dir.get(),
                  [part for part, var in self.sort_parts.items() if var.get()], self.whole_inbox.get())
        self.set_status("Vérification auprès de Gmail…", GREY)

        def done(config, error):
            if error is None:
                self.password.set("")
                self.dest.set(config["dossier_destination"])
                self.refresh_summary()
                self.set_status("Réglages enregistrés.", GREEN)
                self.tabs.select(0)
                self.clear_log()  # un seul message, même après plusieurs enregistrements
                self.write(f"Réglages enregistrés : mails de {reglages.mailbox_name(config)}.\n"
                           "Cocher « Mode essai » pour voir d'abord ce que le programme ferait.")
                self.load_labels()
            else:
                if isinstance(error, reglages.LabelError):
                    self.label_box.config(values=error.labels)
                self.set_status(str(error), RED)

        self.run_task(lambda log: reglages.check_settings(self.config_path, *values), done)

    def set_status(self, text, color):
        self.status.config(text=text, foreground=color)

    # ------------------------------------------------------------ téléchargement

    def refresh_essai(self):
        if self.essai.get():
            self.essai_banner.pack(fill="x", before=self.log, pady=(6, 0))
        else:
            self.essai_banner.pack_forget()

    def start_download(self):
        if not self.configured():
            self.go_to_settings("Remplir les réglages, puis cliquer sur Enregistrer.")
            return
        essai = self.essai.get()
        self.clear_log()
        self.run_task(lambda log: download(self.config_path, essai, log), self.show_error)

    def start_sort(self):
        try:
            config = reglages.load_config(self.config_path)
        except reglages.ConfigError:
            config = {}
        if not config.get("dossier_majeurs"):
            self.go_to_settings("Choisir le dossier des majeurs, puis cliquer sur Enregistrer.")
            return
        essai = self.essai.get()
        self.clear_log()
        self.run_task(lambda log: sort_arrival(self.config_path, essai, log), self.show_error)

    def go_to_settings(self, message: str):
        self.tabs.select(1)
        self.set_status(message, BLUE)

    def show_error(self, result, error):
        if isinstance(error, reglages.ConfigError):
            self.write(f"\n⚠ {error}")
        elif error is not None:
            self.write(f"\nErreur : {error}\n(Détails dans {traces.LOG_NAME}, à côté du programme.)")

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
                if isinstance(exc, reglages.ConfigError):
                    logger.warning("%s", exc)
                else:
                    logger.exception("Erreur")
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
                elif kind == "labels":
                    self.label_box.config(values=data)
                elif kind == "update":
                    self.banner.config(text=f"Nouvelle version disponible ({data}) : cliquer ici pour la télécharger")
                    self.banner.pack(fill="x", before=self.tabs)
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def set_busy(self, busy: bool):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for button in (self.download_btn, self.sort_btn, self.save_btn):
            button.config(state=state)
        self.root.config(cursor="watch" if busy else "")

    def check_update(self):
        latest = latest_version()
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
    traces.start(reglages.app_dir())
    root = tk.Tk()
    root.report_callback_exception = lambda *exc: logger.error("Erreur dans la fenêtre", exc_info=exc)
    App(root, reglages.config_path())
    root.mainloop()
