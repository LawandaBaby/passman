"""Графический интерфейс на Tkinter с темой Sun Valley (sv-ttk)."""
import ctypes
import sys
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime
from tkinter import messagebox, ttk

import generator
from storage import Entry, Vault, VaultError

try:
    import sv_ttk
except ImportError:
    sv_ttk = None

AUTOLOCK_MS = 5 * 60 * 1000
CLIPBOARD_CLEAR_MS = 20 * 1000
PASSWORD_MASK = "•" * 12

PALETTES = {
    "dark": {
        "bg": "#1c1c1c", "card": "#252526", "row": "#202021", "field": "#2d2d30",
        "fg": "#fafafa", "muted": "#9d9d9d", "accent": "#57c8ff",
        "border": "#3f3f46", "error": "#ff7b72", "warn": "#d29922", "ok": "#7ee787",
    },
    "light": {
        "bg": "#fafafa", "card": "#f3f3f3", "row": "#ffffff", "field": "#ffffff",
        "fg": "#1c1c1c", "muted": "#5f6368", "accent": "#005fb8",
        "border": "#d0d0d0", "error": "#b00020", "warn": "#9a6700", "ok": "#107c10",
    },
}

UI_FONTS = ("Segoe UI", "SF Pro Text", "Helvetica Neue", "Inter",
            "Noto Sans", "DejaVu Sans", "Liberation Sans")
MONO_FONTS = ("Cascadia Mono", "Consolas", "SF Mono", "JetBrains Mono",
              "DejaVu Sans Mono", "Noto Sans Mono", "Liberation Mono")


def _enable_dpi_awareness():
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


def _pick_font(root, candidates, fallback):
    available = set(tkfont.families(root))
    for name in candidates:
        if name in available:
            return name
    return fallback


class App(tk.Tk):
    def __init__(self, vault: Vault):
        _enable_dpi_awareness()
        super().__init__()
        self.vault = vault
        self._frame = None
        self._autolock_job = None
        self._clipboard_job = None

        self._theme = "dark" if sv_ttk is not None else "light"
        if sv_ttk is not None:
            sv_ttk.set_theme(self._theme)
        else:
            ttk.Style(self).theme_use("clam")
        self.palette = dict(PALETTES[self._theme])
        self.ui_font = _pick_font(self, UI_FONTS, "TkDefaultFont")
        self.mono_font = _pick_font(self, MONO_FONTS, "TkFixedFont")
        self._configure_fonts()
        self._configure_styles()

        self.title("PassMan — менеджер паролей")
        self.configure(bg=self.palette["bg"])
        self.geometry("1100x720")
        self.minsize(960, 620)
        self.update_idletasks()
        x = max(0, (self.winfo_screenwidth() - 1100) // 2)
        y = max(0, (self.winfo_screenheight() - 720) // 2)
        self.geometry(f"1100x720+{x}+{y}")
        self.bind_all("<Key>", self._activity, add="+")
        self.bind_all("<Button>", self._activity, add="+")
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.show_login()

    @property
    def theme_label(self):
        return "Светлая тема" if self._theme == "dark" else "Тёмная тема"

    def _configure_fonts(self):
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            tkfont.nametofont(name, root=self).configure(family=self.ui_font, size=10)
        tkfont.nametofont("TkHeadingFont", root=self).configure(
            family=self.ui_font, size=10, weight="bold")

    def _configure_styles(self):
        p = self.palette
        style = ttk.Style(self)
        style.configure("Brand.TLabel", font=(self.ui_font, 17, "bold"))
        style.configure("Title.TLabel", font=(self.ui_font, 24, "bold"))
        style.configure("H1.TLabel", font=(self.ui_font, 20, "bold"))
        style.configure("Muted.TLabel", foreground=p["muted"], font=(self.ui_font, 9))
        style.configure("Status.TLabel", foreground=p["muted"], font=(self.ui_font, 9))
        style.configure("Error.TLabel", foreground=p["error"], font=(self.ui_font, 9))
        style.configure("Card.TFrame", background=p["card"])
        style.configure("Card.TLabel", background=p["card"], foreground=p["fg"])
        style.configure("CardMuted.TLabel", background=p["card"],
                        foreground=p["muted"], font=(self.ui_font, 9))
        style.configure("CardValue.TLabel", background=p["card"], foreground=p["fg"],
                        font=(self.ui_font, 11))
        style.configure("CardH1.TLabel", background=p["card"], foreground=p["fg"],
                        font=(self.ui_font, 19, "bold"))
        style.configure("CardH2.TLabel", background=p["card"], foreground=p["fg"],
                        font=(self.ui_font, 12, "bold"))
        style.configure("CardError.TLabel", background=p["card"],
                        foreground=p["error"], font=(self.ui_font, 9))
        style.configure("CardNotice.TLabel", background=p["card"],
                        foreground=p["accent"], font=(self.ui_font, 9))
        style.configure("Card.TCheckbutton", background=p["card"], foreground=p["fg"])
        style.configure("Wide.TButton", padding=(12, 6))
        style.configure("Wide.Accent.TButton", padding=(14, 7),
                        font=(self.ui_font, 10, "bold"))
        style.configure("Small.TButton", padding=(8, 2), font=(self.ui_font, 9))
        style.configure("Danger.TButton", foreground=p["error"])
        style.configure("Treeview", rowheight=30, font=(self.ui_font, 10))
        style.configure("Treeview.Heading", font=(self.ui_font, 10, "bold"))

    def toggle_theme(self):
        if sv_ttk is None:
            return
        self._theme = "light" if self._theme == "dark" else "dark"
        if sv_ttk is not None:
            sv_ttk.set_theme(self._theme)
        self.palette = dict(PALETTES[self._theme])
        self.configure(bg=self.palette["bg"])
        self._configure_styles()
        if self._frame is not None and hasattr(self._frame, "apply_theme"):
            self._frame.apply_theme()

    def _switch(self, frame_cls, *args):
        if self._frame is not None:
            self._frame.destroy()
        self._frame = frame_cls(self, self, *args)
        self._frame.pack(fill="both", expand=True)

    def show_login(self, message: str = ""):
        self._cancel_autolock()
        self._switch(LoginFrame, not self.vault.is_initialized(), message)

    def show_main(self):
        self._switch(MainFrame)
        self._activity()

    def _cancel_autolock(self):
        if self._autolock_job is not None:
            self.after_cancel(self._autolock_job)
            self._autolock_job = None

    def _activity(self, _event=None):
        if not self.vault.is_unlocked:
            return
        self._cancel_autolock()
        self._autolock_job = self.after(AUTOLOCK_MS, lambda: self.lock(auto=True))

    def lock(self, auto: bool = False):
        self._cancel_autolock()
        self.vault.lock()
        for child in self.winfo_children():
            if isinstance(child, tk.Toplevel):
                child.destroy()
        self._clear_clipboard()
        self.show_login("Хранилище заблокировано из-за бездействия" if auto else "")

    def on_close(self):
        self.vault.lock()
        self._clear_clipboard()
        self.destroy()

    def copy_to_clipboard(self, text: str):
        self.clipboard_clear()
        self.clipboard_append(text)
        if self._clipboard_job is not None:
            self.after_cancel(self._clipboard_job)
        self._clipboard_job = self.after(CLIPBOARD_CLEAR_MS, self._clear_clipboard)

    def _clear_clipboard(self):
        if self._clipboard_job is not None:
            self.after_cancel(self._clipboard_job)
            self._clipboard_job = None
            try:
                self.clipboard_clear()
            except tk.TclError:
                pass


class LoginFrame(ttk.Frame):
    def __init__(self, parent, app: App, first_run: bool, message: str = ""):
        super().__init__(parent)
        self.app = app
        self.first_run = first_run
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        top = ttk.Frame(self)
        top.grid(row=0, column=0, sticky="ew", padx=28, pady=(18, 0))
        ttk.Label(top, text="PassMan", style="Brand.TLabel").pack(side="left")
        ttk.Label(top, text="локальный менеджер паролей",
                  style="Muted.TLabel").pack(side="left", padx=(10, 0), pady=(5, 0))
        self.theme_btn = None
        if sv_ttk is not None:
            self.theme_btn = ttk.Button(top, text=app.theme_label,
                                        command=app.toggle_theme)
            self.theme_btn.pack(side="right")

        wrap = ttk.Frame(self)
        wrap.grid(row=1, column=0)
        self.card = tk.Frame(wrap, bg=app.palette["card"], bd=0,
                             highlightthickness=1, highlightbackground=app.palette["border"])
        self.card.pack()
        body = ttk.Frame(self.card, style="Card.TFrame", padding=(40, 32))
        body.pack()

        ttk.Label(body, text="ЛОКАЛЬНОЕ ХРАНИЛИЩЕ",
                  style="CardMuted.TLabel").pack(anchor="w")
        title = "Создайте хранилище" if first_run else "Введите мастер-пароль"
        ttk.Label(body, text=title, style="CardH1.TLabel").pack(anchor="w", pady=(4, 4))
        subtitle = ("Данные шифруются на этом устройстве. Мастер-пароль не хранится "
                    "и не может быть восстановлен.") if first_run else (
                    "Введите мастер-пароль, чтобы разблокировать записи.")
        ttk.Label(body, text=subtitle, style="CardMuted.TLabel", wraplength=380,
                  justify="left").pack(anchor="w")
        if message:
            ttk.Label(body, text=message, style="CardNotice.TLabel",
                      wraplength=380).pack(anchor="w", pady=(10, 0))

        ttk.Label(body, text="Мастер-пароль", style="CardMuted.TLabel").pack(
            anchor="w", pady=(18, 3))
        self.pw = ttk.Entry(body, show="*", width=36, font=(app.ui_font, 11))
        self.pw.pack(fill="x")
        self.pw.bind("<Return>", lambda _e: self.submit())

        self.pw2 = None
        if first_run:
            ttk.Label(body, text="Повторите пароль", style="CardMuted.TLabel").pack(
                anchor="w", pady=(10, 3))
            self.pw2 = ttk.Entry(body, show="*", width=36, font=(app.ui_font, 11))
            self.pw2.pack(fill="x")
            self.pw2.bind("<Return>", lambda _e: self.submit())

        self.show_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(body, text="Показать пароль", variable=self.show_var,
                        style="Card.TCheckbutton", command=self._toggle_show).pack(
            anchor="w", pady=(8, 0))

        self.error = ttk.Label(body, text="", style="CardError.TLabel", wraplength=380)
        self.error.pack(anchor="w", pady=(6, 0))

        self.submit_btn = ttk.Button(
            body, text="Создать хранилище" if first_run else "Войти",
            style="Wide.Accent.TButton", command=self.submit)
        self.submit_btn.pack(fill="x", pady=(14, 0))
        ttk.Label(body, text="Данные не покидают это устройство",
                  style="CardMuted.TLabel").pack(anchor="center", pady=(12, 0))
        self.after(60, self.pw.focus_set)

    def _toggle_show(self):
        char = "" if self.show_var.get() else "*"
        self.pw.config(show=char)
        if self.pw2 is not None:
            self.pw2.config(show=char)

    def _fail(self, text: str):
        self.error.config(text=text)
        self.pw.delete(0, "end")
        if self.pw2 is not None:
            self.pw2.delete(0, "end")
        self.pw.focus_set()

    def submit(self):
        password = self.pw.get()
        self.error.config(text="")
        if self.first_run:
            if len(password) < 8:
                self._fail("Мастер-пароль должен содержать не менее 8 символов")
                return
            if password != self.pw2.get():
                self._fail("Пароли не совпадают")
                return
            try:
                self.app.vault.create(password)
            except VaultError as exc:
                self._fail(str(exc))
                return
        else:
            if not password:
                self._fail("Введите мастер-пароль")
                return
            try:
                self.app.vault.unlock(password)
            except VaultError as exc:
                self._fail(str(exc))
                return
        self.app.show_main()

    def apply_theme(self):
        self.card.configure(bg=self.app.palette["card"],
                            highlightbackground=self.app.palette["border"])
        if self.theme_btn is not None:
            self.theme_btn.config(text=self.app.theme_label)


class PlaceholderEntry(ttk.Entry):
    def __init__(self, master, app: App, placeholder: str):
        self.app = app
        self.placeholder = placeholder
        self._active = False
        self.var = tk.StringVar(master)
        super().__init__(master, textvariable=self.var, font=(app.ui_font, 10))
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self._show_placeholder()

    def _show_placeholder(self):
        self._active = True
        self.var.set(self.placeholder)
        self.configure(foreground=self.app.palette["muted"])

    def _on_focus_in(self, _event):
        if self._active:
            self._active = False
            self.var.set("")
            self.configure(foreground=self.app.palette["fg"])

    def _on_focus_out(self, _event):
        if not self.var.get().strip():
            self._show_placeholder()

    def query(self) -> str:
        return "" if self._active else self.var.get()

    def refresh_theme(self):
        key = "muted" if self._active else "fg"
        self.configure(foreground=self.app.palette[key])


class MainFrame(ttk.Frame):
    def __init__(self, parent, app: App):
        super().__init__(parent, padding=(24, 18, 24, 12))
        self.app = app
        self.vault = app.vault
        self._selected: Entry | None = None
        self._password_visible = False
        self._build()
        self.refresh()

    def _build(self):
        header = ttk.Frame(self)
        header.pack(fill="x")
        ttk.Label(header, text="PassMan", style="Brand.TLabel").pack(side="left")
        ttk.Label(header, text="хранилище разблокировано",
                  style="Muted.TLabel").pack(side="left", padx=(10, 0), pady=(5, 0))
        self.theme_btn = None
        if sv_ttk is not None:
            self.theme_btn = ttk.Button(header, text=self.app.theme_label,
                                        command=self.app.toggle_theme)
            self.theme_btn.pack(side="right")
        ttk.Button(header, text="Заблокировать",
                   command=lambda: self.app.lock()).pack(side="right", padx=(0, 8))

        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(16, 0))
        self.search = PlaceholderEntry(
            toolbar, self.app, "Поиск по названию, адресу или логину")
        self.search.pack(side="left", fill="x", expand=True)
        self.search.var.trace_add("write", lambda *_: self.refresh())
        ttk.Button(toolbar, text="Добавить запись", style="Wide.Accent.TButton",
                   command=self.add).pack(side="right", padx=(10, 0))

        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, pady=(14, 8))

        left = ttk.Frame(body, padding=(0, 0, 8, 0))
        right = tk.Frame(body, bg=self.app.palette["card"], bd=0,
                         highlightthickness=1,
                         highlightbackground=self.app.palette["border"])
        body.add(left, weight=3)
        body.add(right, weight=4)
        self.right = right

        tree_wrap = ttk.Frame(left)
        tree_wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tree_wrap, columns=("title", "username"),
                                 show="headings", selectmode="browse")
        self.tree.heading("title", text="Название")
        self.tree.column("title", width=220, minwidth=140, anchor="w")
        self.tree.heading("username", text="Логин")
        self.tree.column("username", width=140, minwidth=100, anchor="w")
        scroll = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-1>", lambda _e: self.edit())
        self.tree.bind("<Return>", lambda _e: self.edit())
        self.tree.bind("<F2>", lambda _e: self.edit())
        self.tree.bind("<Delete>", lambda _e: self.delete())
        self.tree.bind("<Button-3>", self._context_menu)

        self.empty = ttk.Frame(right, style="Card.TFrame")
        empty_inner = ttk.Frame(self.empty, style="Card.TFrame")
        empty_inner.place(relx=0.5, rely=0.5, anchor="center")
        self.empty_title = ttk.Label(empty_inner, text="Хранилище пусто",
                                     style="CardH1.TLabel")
        self.empty_title.pack()
        self.empty_hint = ttk.Label(empty_inner, text="", style="CardMuted.TLabel",
                                    wraplength=360, justify="center")
        self.empty_hint.pack(pady=(6, 0))

        self.detail = ttk.Frame(right, style="Card.TFrame", padding=(26, 22))
        self.d_title = ttk.Label(self.detail, text="", style="CardH1.TLabel",
                                 wraplength=470, justify="left")
        self.d_title.pack(anchor="w")
        self.d_url = ttk.Label(self.detail, text="", style="CardMuted.TLabel",
                               wraplength=470, justify="left")
        self.d_url.pack(anchor="w", pady=(2, 0))
        ttk.Separator(self.detail, orient="horizontal").pack(fill="x", pady=12)

        login_row = ttk.Frame(self.detail, style="Card.TFrame")
        login_row.pack(fill="x")
        ttk.Label(login_row, text="Логин", style="CardMuted.TLabel").pack(anchor="w")
        login_line = ttk.Frame(login_row, style="Card.TFrame")
        login_line.pack(fill="x", pady=(2, 0))
        self.d_login = ttk.Label(login_line, text="", style="CardValue.TLabel",
                                 anchor="w")
        self.d_login.pack(side="left", fill="x", expand=True)
        ttk.Button(login_line, text="Копировать", style="Small.TButton",
                   command=self.copy_login).pack(side="right")

        pass_row = ttk.Frame(self.detail, style="Card.TFrame")
        pass_row.pack(fill="x", pady=(12, 0))
        pass_head = ttk.Frame(pass_row, style="Card.TFrame")
        pass_head.pack(fill="x")
        ttk.Label(pass_head, text="Пароль", style="CardMuted.TLabel").pack(side="left")
        self.reveal_btn = ttk.Button(pass_head, text="Показать", style="Small.TButton",
                                     command=self.toggle_password)
        self.reveal_btn.pack(side="right")
        pass_line = ttk.Frame(pass_row, style="Card.TFrame")
        pass_line.pack(fill="x", pady=(2, 0))
        self.d_password = ttk.Label(pass_line, text="", style="CardValue.TLabel",
                                    font=(self.app.mono_font, 11), anchor="w")
        self.d_password.pack(side="left", fill="x", expand=True)
        ttk.Button(pass_line, text="Копировать", style="Small.TButton",
                   command=self.copy_password).pack(side="right")

        ttk.Label(self.detail, text="Заметки", style="CardMuted.TLabel").pack(
            anchor="w", pady=(12, 2))
        self.notes = tk.Text(self.detail, height=4, wrap="word", relief="flat",
                             bd=0, highlightthickness=0, font=(self.app.ui_font, 10),
                             padx=0, pady=0, cursor="arrow")
        self.notes.pack(fill="both", expand=True)

        self.d_meta = ttk.Label(self.detail, text="", style="CardMuted.TLabel")
        self.d_meta.pack(anchor="w", pady=(10, 0))
        actions = ttk.Frame(self.detail, style="Card.TFrame")
        actions.pack(fill="x", pady=(10, 0))
        ttk.Button(actions, text="Удалить", style="Danger.TButton",
                   command=self.delete).pack(side="right")
        ttk.Button(actions, text="Изменить", style="Wide.Accent.TButton",
                   command=self.edit).pack(side="right", padx=(0, 8))

        self.menu = tk.Menu(self, tearoff=0, font=(self.app.ui_font, 10))
        self.menu.add_command(label="Изменить", command=self.edit)
        self.menu.add_separator()
        self.menu.add_command(label="Копировать логин", command=self.copy_login)
        self.menu.add_command(label="Копировать пароль", command=self.copy_password)
        self.menu.add_separator()
        self.menu.add_command(label="Удалить", command=self.delete)

        self.status = ttk.Label(self, text="", style="Status.TLabel", anchor="w")
        self.status.pack(fill="x")

        self._style_notes()
        self._style_menu()
        self.tree.tag_configure("odd", background=self.app.palette["row"])
        self._show_empty(empty=True)

    def _style_notes(self):
        p = self.app.palette
        self.notes.configure(bg=p["card"], fg=p["fg"], insertbackground=p["fg"],
                             selectbackground=p["accent"], selectforeground=p["card"])
        self.notes.config(state="normal")
        self.notes.delete("1.0", "end")
        self.notes.config(state="disabled")

    def _style_menu(self):
        p = self.app.palette
        self.menu.configure(bg=p["card"], fg=p["fg"], activebackground=p["accent"],
                            activeforeground=p["card"], bd=0)

    def apply_theme(self):
        p = self.app.palette
        self.right.configure(bg=p["card"], highlightbackground=p["border"])
        self._style_notes()
        self._style_menu()
        if self.theme_btn is not None:
            self.theme_btn.config(text=self.app.theme_label)
        self.search.refresh_theme()
        if self._selected is not None:
            self._set_notes(self._selected.notes)

    def set_status(self, text: str):
        self.status.config(text=text)

    def _show_empty(self, empty: bool):
        if empty:
            self.empty_title.config(text="Хранилище пусто")
            self.empty_hint.config(
                text="Нажмите «Добавить запись», чтобы сохранить первый пароль.")
        else:
            self.empty_title.config(text="Ничего не найдено")
            self.empty_hint.config(text="Измените поисковый запрос.")
        self.detail.pack_forget()
        self.empty.pack(fill="both", expand=True)

    def _show_detail(self):
        self.empty.pack_forget()
        self.detail.pack(fill="both", expand=True)

    def _on_select(self, _event=None):
        selection = self.tree.selection()
        if not selection:
            self._selected = None
            self._show_empty(empty=False)
            return
        try:
            entry = self.vault.get_entry(int(selection[0]))
        except VaultError as exc:
            messagebox.showerror("Ошибка", str(exc), parent=self)
            self._selected = None
            self._show_empty(empty=False)
            return
        self._selected = entry
        self._password_visible = False
        self.d_title.config(text=entry.title)
        self.d_url.config(text=entry.url or "Адрес не указан")
        self.d_login.config(text=entry.username or "—")
        self._render_password()
        self._set_notes(entry.notes)
        self.d_meta.config(
            text=f"Создано {self._fmt(entry.created_at)} · "
                 f"изменено {self._fmt(entry.updated_at)}")
        self._show_detail()

    @staticmethod
    def _fmt(value: str) -> str:
        try:
            return datetime.fromisoformat(value).strftime("%d.%m.%Y %H:%M")
        except (TypeError, ValueError):
            return value or "—"

    def _set_notes(self, notes: str):
        self.notes.config(state="normal")
        self.notes.delete("1.0", "end")
        self.notes.insert("1.0", notes.strip() or "Нет заметок")
        if not notes.strip():
            self.notes.tag_add("muted", "1.0", "end")
            self.notes.tag_configure("muted", foreground=self.app.palette["muted"])
        self.notes.config(state="disabled")

    def _render_password(self):
        if self._selected is None:
            return
        if self._password_visible:
            self.d_password.config(text=self._selected.password)
            self.reveal_btn.config(text="Скрыть")
        else:
            self.d_password.config(text=PASSWORD_MASK)
            self.reveal_btn.config(text="Показать")

    def toggle_password(self):
        self._password_visible = not self._password_visible
        self._render_password()

    def refresh(self, select_id=None):
        query = self.search.query()
        try:
            entries = self.vault.list_entries(query)
        except VaultError as exc:
            self.set_status(str(exc))
            return
        selection = self.tree.selection()
        keep = str(select_id) if select_id is not None else (
            selection[0] if selection else None)
        self.tree.delete(*self.tree.get_children())
        for index, entry in enumerate(entries):
            tags = ("odd",) if index % 2 else ()
            self.tree.insert("", "end", iid=str(entry.id),
                             values=(entry.title, entry.username), tags=tags)
        if query:
            self.set_status(f"Найдено записей: {len(entries)}")
        else:
            self.set_status(f"Записей: {len(entries)}")
        if keep and self.tree.exists(keep):
            self.tree.selection_set(keep)
            self.tree.see(keep)
        elif entries:
            first = str(entries[0].id)
            self.tree.selection_set(first)
            self.tree.see(first)
        else:
            self._selected = None
            self._show_empty(empty=not query)

    def _require_selection(self) -> Entry | None:
        if self._selected is None:
            self.set_status("Сначала выберите запись в списке")
        return self._selected

    def add(self):
        result = EntryDialog(self).show()
        if result is None or not self.winfo_exists():
            return
        try:
            entry_id = self.vault.add_entry(result)
        except VaultError as exc:
            messagebox.showerror("Ошибка", str(exc), parent=self)
            return
        self.refresh(select_id=entry_id)
        self.set_status("Запись добавлена")

    def edit(self):
        entry = self._require_selection()
        if entry is None or entry.id is None:
            return
        result = EntryDialog(self, entry).show()
        if result is None or not self.winfo_exists():
            return
        try:
            self.vault.update_entry(result)
        except VaultError as exc:
            messagebox.showerror("Ошибка", str(exc), parent=self)
            return
        self.refresh(select_id=result.id)
        self.set_status("Запись обновлена")

    def delete(self):
        entry = self._require_selection()
        if entry is None or entry.id is None:
            return
        if not messagebox.askyesno("Удаление", f"Удалить запись «{entry.title}»?",
                                   parent=self):
            return
        try:
            self.vault.delete_entry(entry.id)
        except VaultError as exc:
            messagebox.showerror("Ошибка", str(exc), parent=self)
            return
        self._selected = None
        self.refresh()
        self.set_status("Запись удалена")

    def copy_password(self):
        entry = self._require_selection()
        if entry is None:
            return
        self.app.copy_to_clipboard(entry.password)
        self.set_status(
            f"Пароль скопирован, буфер очистится через {CLIPBOARD_CLEAR_MS // 1000} с")

    def copy_login(self):
        entry = self._require_selection()
        if entry is None:
            return
        if not entry.username:
            self.set_status("У записи не указан логин")
            return
        self.app.copy_to_clipboard(entry.username)
        self.set_status(
            f"Логин скопирован, буфер очистится через {CLIPBOARD_CLEAR_MS // 1000} с")

    def _context_menu(self, event):
        row = self.tree.identify_row(event.y)
        if not row:
            return
        self.tree.selection_set(row)
        self.tree.focus(row)
        self._on_select()
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()


class EntryDialog(tk.Toplevel):
    def __init__(self, parent, entry: Entry = None):
        super().__init__(parent)
        self.parent = parent
        self.app = parent.app
        self.entry = entry
        self.result = None
        self.title("Новая запись" if entry is None else "Редактирование записи")
        self.configure(bg=self.app.palette["bg"])
        self.transient(parent.winfo_toplevel())
        self.resizable(False, True)
        self._build()
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Control-Return>", lambda _e: self._save())
        self.after(60, self._center)

    def _build(self):
        p = self.app.palette
        header = ttk.Frame(self, padding=(24, 20, 24, 0))
        header.pack(fill="x")
        ttk.Label(header, style="H1.TLabel",
                  text="Новая запись" if self.entry is None else "Редактирование").pack(
            anchor="w")
        ttk.Label(header, style="Muted.TLabel",
                  text="Поля со звёздочкой обязательны. Данные шифруются перед "
                       "сохранением.").pack(anchor="w", pady=(4, 0))

        body = ttk.Frame(self, padding=(24, 14, 24, 18))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        row = 0

        def add_label(text: str, first: bool = False):
            nonlocal row
            ttk.Label(body, text=text, style="Muted.TLabel").grid(
                row=row, column=0, sticky="w", pady=(0 if first else 10, 2))
            row += 1

        def add_widget(widget, sticky="ew", pady=(0, 0)):
            nonlocal row
            widget.grid(row=row, column=0, sticky=sticky, pady=pady)
            row += 1

        self.v_title = tk.StringVar(value=self.entry.title if self.entry else "")
        self.v_url = tk.StringVar(value=self.entry.url if self.entry else "")
        self.v_user = tk.StringVar(value=self.entry.username if self.entry else "")
        self.v_pass = tk.StringVar(value=self.entry.password if self.entry else "")

        add_label("Название *", first=True)
        self.title_entry = ttk.Entry(body, textvariable=self.v_title,
                                     font=(self.app.ui_font, 11))
        add_widget(self.title_entry)
        add_label("Адрес (URL)")
        add_widget(ttk.Entry(body, textvariable=self.v_url,
                             font=(self.app.ui_font, 11)))
        add_label("Логин")
        add_widget(ttk.Entry(body, textvariable=self.v_user,
                             font=(self.app.ui_font, 11)))

        add_label("Пароль *")
        pw_line = ttk.Frame(body)
        self.pw_entry = ttk.Entry(pw_line, textvariable=self.v_pass, show="*",
                                  font=(self.app.ui_font, 11))
        self.pw_entry.pack(side="left", fill="x", expand=True)
        self.show_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(pw_line, text="Показать", variable=self.show_var,
                        command=self._toggle_show).pack(side="left", padx=(8, 0))
        ttk.Button(pw_line, text="Сгенерировать", style="Small.TButton",
                   command=self._generate).pack(side="left", padx=(8, 0))
        add_widget(pw_line)

        strength = ttk.Frame(body)
        self.strength_bar = ttk.Progressbar(strength, maximum=100, value=0,
                                            length=240)
        self.strength_bar.pack(side="left", fill="x", expand=True)
        self.strength_label = ttk.Label(strength, text="", style="Muted.TLabel")
        self.strength_label.pack(side="left", padx=(10, 0))
        add_widget(strength, pady=(4, 0))

        gen = ttk.LabelFrame(body, text="Генератор пароля", padding=(10, 8))
        gen.grid(row=row, column=0, sticky="ew", pady=(12, 0))
        row += 1
        ttk.Label(gen, text="Длина:", style="Muted.TLabel").grid(row=0, column=0)
        self.v_len = tk.StringVar(value="20")
        ttk.Spinbox(gen, from_=generator.MIN_LENGTH, to=generator.MAX_LENGTH,
                    textvariable=self.v_len, width=5).grid(row=0, column=1, padx=(4, 14))
        self.opts = {}
        for column, (key, text) in enumerate((("lower", "a-z"), ("upper", "A-Z"),
                                              ("digits", "0-9"),
                                              ("symbols", "!@#")), start=2):
            var = tk.BooleanVar(value=True)
            self.opts[key] = var
            ttk.Checkbutton(gen, text=text, variable=var).grid(
                row=0, column=column, padx=4)

        add_label("Заметки")
        notes_wrap = ttk.Frame(body)
        self.notes = tk.Text(notes_wrap, height=4, wrap="word", relief="flat",
                             bd=0, highlightthickness=1, font=(self.app.ui_font, 10),
                             padx=8, pady=6,
                             bg=p["field"], fg=p["fg"], insertbackground=p["fg"],
                             selectbackground=p["accent"],
                             selectforeground=p["field"],
                             highlightbackground=p["border"],
                             highlightcolor=p["accent"])
        self.notes.pack(fill="x")
        if self.entry is not None:
            self.notes.insert("1.0", self.entry.notes)
        add_widget(notes_wrap)

        self.error = ttk.Label(body, text="", style="Error.TLabel", wraplength=680,
                               justify="left")
        self.error.grid(row=row, column=0, sticky="w", pady=(8, 0))
        row += 1

        actions = ttk.Frame(body)
        actions.grid(row=row, column=0, sticky="e", pady=(12, 0))
        ttk.Button(actions, text="Отмена", command=self.destroy).pack(side="right")
        ttk.Button(actions, text="Сохранить", style="Wide.Accent.TButton",
                   command=self._save).pack(side="right", padx=(0, 8))

        self.v_pass.trace_add("write", lambda *_: self._update_strength())
        self._update_strength()
        self.after(80, self.title_entry.focus_set)

    def _center(self):
        self.update_idletasks()
        width = 780
        height = min(880, max(600, self.winfo_reqheight()))
        x = self.parent.winfo_rootx() + (self.parent.winfo_width() - width) // 2
        y = self.parent.winfo_rooty() + (self.parent.winfo_height() - height) // 2
        self.geometry(f"{width}x{height}+{max(20, x)}+{max(20, y)}")

    def show(self):
        self.wait_visibility()
        self.grab_set()
        self.wait_window()
        return self.result

    def _toggle_show(self):
        self.pw_entry.config(show="" if self.show_var.get() else "*")

    def _update_strength(self):
        password = self.v_pass.get()
        if not password:
            self.strength_bar.config(value=0)
            self.strength_label.config(text="", foreground=self.app.palette["muted"])
            return
        bits, label = generator.estimate_strength(password)
        self.strength_bar.config(value=min(100, bits))
        p = self.app.palette
        color = p["error"] if bits < 40 else p["warn"] if bits < 60 else (
            p["ok"] if bits >= 80 else p["fg"])
        self.strength_label.config(text=f"{label} · ~{int(bits)} бит", foreground=color)

    def _generate(self):
        try:
            length = int(self.v_len.get())
        except ValueError:
            self.error.config(text="Длина должна быть целым числом")
            return
        try:
            password = generator.generate_password(
                length, **{key: var.get() for key, var in self.opts.items()})
        except ValueError as exc:
            self.error.config(text=str(exc))
            return
        self.error.config(text="")
        self.v_pass.set(password)
        self.show_var.set(True)
        self._toggle_show()

    def _save(self):
        title = self.v_title.get().strip()
        password = self.v_pass.get()
        if not title:
            self.error.config(text="Введите название записи")
            self.title_entry.focus_set()
            return
        if not password:
            self.error.config(text="Введите или сгенерируйте пароль")
            self.pw_entry.focus_set()
            return
        self.result = Entry(
            id=self.entry.id if self.entry else None,
            title=title,
            url=self.v_url.get().strip(),
            username=self.v_user.get(),
            password=password,
            notes=self.notes.get("1.0", "end-1c"),
        )
        self.destroy()
