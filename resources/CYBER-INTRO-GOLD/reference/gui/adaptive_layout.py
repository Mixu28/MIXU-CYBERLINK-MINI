"""MIXU CYBERLINK - Responsive window layout."""

import tkinter as tk
from tkinter import ttk


def prioritize_footer(container, footer):

    children = container.pack_slaves()

    if footer not in children:
        return

    options = footer.pack_info()

    for key in ("in", "before", "after", "side"):
        options.pop(key, None)

    options["fill"] = "x"
    options["expand"] = False

    footer.pack_forget()

    remaining = container.pack_slaves()

    if remaining:
        footer.pack(
            side="bottom",
            before=remaining[0],
            **options
        )
    else:
        footer.pack(side="bottom", **options)


def compact_text(widget):

    if isinstance(widget, tk.Text):
        widget.configure(height=1)

    elif isinstance(widget, ttk.Treeview):
        widget.configure(height=3)

    for child in widget.winfo_children():
        compact_text(child)


def responsive_wrap(window, widget, margin=30):

    def resize(event):

        if event.widget is not window:
            return

        widget.configure(
            wraplength=max(100, event.width - margin)
        )

    window.bind("<Configure>", resize, add="+")


def adaptive_window(window, width=780, height=620):

    window.geometry(
        f"{min(width, int(window.winfo_screenwidth() * .90))}"
        f"x{min(height, int(window.winfo_screenheight() * .85))}"
    )

    window.resizable(True, True)
