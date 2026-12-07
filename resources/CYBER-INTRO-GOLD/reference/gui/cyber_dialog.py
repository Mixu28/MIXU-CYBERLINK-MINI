"""MIXU CYBERLINK - Adaptive dark dialogs."""

import tkinter as tk

from gui.live_language import LiveLanguage
from gui.language_switch import create_language_switch


def show_notice(parent, title_key, message_key):

    win = tk.Toplevel(parent)
    win.configure(bg="#080F19")
    win.transient(parent)

    width = min(540, int(win.winfo_screenwidth() * 0.85))
    height = min(320, int(win.winfo_screenheight() * 0.75))

    win.geometry(f"{width}x{height}")
    win.minsize(320, 240)

    live = LiveLanguage(win)
    live.title(title_key, prefix="CYBERLINK - ")

    flags = create_language_switch(win)
    flags.pack(anchor="e", padx=10, pady=4)

    tk.Label(
        win,
        textvariable=live.variable(title_key),
        bg="#080F19",
        fg="#00E5FF",
        font=("Monospace", 12, "bold")
    ).pack(fill="x", padx=8, pady=4)

    tk.Button(
        win,
        textvariable=live.variable("common.close"),
        command=win.destroy,
        bg="#101E2B",
        fg="#00E5FF",
        font=("Monospace", 10, "bold")
    ).pack(side="bottom", fill="x", padx=12, pady=10)

    message = tk.Text(
        win,
        bg="#101E2B",
        fg="#FFAE35",
        font=("Monospace", 10),
        wrap="word",
        height=1,
        relief="flat",
        padx=12,
        pady=10
    )

    scroll = tk.Scrollbar(win, command=message.yview)
    scroll.pack(side="right", fill="y")

    message.configure(yscrollcommand=scroll.set)
    message.pack(fill="both", expand=True, padx=10, pady=6)

    from core.language import tr

    def render():

        message.configure(state="normal")
        message.delete("1.0", "end")
        message.insert("1.0", tr(message_key))
        message.configure(state="disabled")

    live.add(render)

    win.bind("<Escape>", lambda event: win.destroy())


def show_message(title, message, parent=None, kind="info"):

    win = tk.Toplevel(parent)
    win.configure(bg="#080F19")
    win.transient(parent)
    def resolve(value):
        return str(value() if callable(value) else value)

    win.title("CYBERLINK - " + resolve(title))

    width = min(560, int(win.winfo_screenwidth() * .85))
    height = min(340, int(win.winfo_screenheight() * .75))

    win.geometry(f"{width}x{height}")
    win.minsize(320, 240)

    live = LiveLanguage(win)
    result = False

    def finish(value=False):
        nonlocal result
        result = value
        win.destroy()

    flags = create_language_switch(win)
    flags.pack(anchor="e", padx=10, pady=4)

    colors = {
        "info": "#00FF99",
        "error": "#FF5555",
        "confirm": "#FFAE35"
    }

    color = colors.get(kind, "#00E5FF")

    heading = tk.Label(
        win,
        text=resolve(title),
        bg="#080F19",
        fg="#00E5FF",
        font=("Monospace", 12, "bold")
    )
    heading.pack(fill="x", padx=10, pady=5)

    footer = tk.Frame(win, bg="#080F19")
    footer.pack(side="bottom", fill="x", padx=10, pady=8)

    def button(key, command, fg):

        widget = tk.Button(
            footer,
            textvariable=live.variable(key),
            command=command,
            bg="#101E2B",
            fg=fg,
            activebackground="#20384A",
            activeforeground=fg,
            font=("Monospace", 10, "bold")
        )

        widget.pack(
            side="left",
            fill="x",
            expand=True,
            padx=4
        )

        return widget

    if kind == "confirm":
        button("dialog.yes", lambda: finish(True), "#00FF99")
        cancel = button(
            "dialog.no",
            lambda: finish(False),
            "#FFAE35"
        )
    else:
        cancel = button(
            "common.close",
            lambda: finish(False),
            "#00E5FF"
        )

    frame = tk.Frame(win, bg="#101E2B")
    frame.pack(fill="both", expand=True, padx=10, pady=6)

    view = tk.Text(
        frame,
        height=1,
        wrap="word",
        bg="#101E2B",
        fg=color,
        relief="flat",
        font=("Monospace", 10),
        padx=12,
        pady=10
    )

    scroll = tk.Scrollbar(frame, command=view.yview)
    scroll.pack(side="right", fill="y")

    view.configure(yscrollcommand=scroll.set)
    view.pack(side="left", fill="both", expand=True)

    def render():
        current_title = resolve(title)

        win.title("CYBERLINK - " + current_title)
        heading.configure(text=current_title)

        view.configure(state="normal")
        view.delete("1.0", "end")
        view.insert("1.0", resolve(message))
        view.configure(state="disabled")

    live.add(render)

    win.protocol("WM_DELETE_WINDOW", lambda: finish(False))
    win.bind("<Escape>", lambda event: finish(False))

    win.wait_visibility()
    win.grab_set()
    cancel.focus_set()
    win.wait_window()

    return result


def askyesno(title, message, parent=None, **kwargs):
    return show_message(title, message, parent, "confirm")


def showinfo(title, message, parent=None, **kwargs):
    show_message(title, message, parent, "info")


def showerror(title, message, parent=None, **kwargs):
    show_message(title, message, parent, "error")
