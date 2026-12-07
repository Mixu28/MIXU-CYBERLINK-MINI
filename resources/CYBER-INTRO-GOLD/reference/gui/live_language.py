
# MIXU CYBERLINK V3.0 PROFESSIONAL
# LANG05A - Live Language Binding

import logging
import tkinter as tk

from core.language import language, tr


class LiveLanguage:

    def __init__(self, owner):

        self.owner = owner
        self.bindings = []
        self.closed = False

        language.subscribe(self.refresh)

        owner.bind(
            "<Destroy>",
            self._destroy,
            add="+"
        )

    def add(self, callback):

        if self.closed:
            return

        callback()
        self.bindings.append(callback)

    def variable(self, key, **values):

        variable = tk.StringVar(
            master=self.owner
        )

        self.add(
            lambda: variable.set(
                tr(key, **values)
            )
        )

        return variable

    def text(self, widget, key, **values):

        self.add(
            lambda: widget.configure(
                text=tr(key, **values)
            )
        )

        return widget

    def title(self, key, prefix=""):

        self.add(
            lambda: self.owner.title(
                prefix + tr(key)
            )
        )

    def tab(self, notebook, tab, key):

        self.add(
            lambda: notebook.tab(
                tab,
                text=tr(key)
            )
        )

    def heading(self, tree, column, key):

        self.add(
            lambda: tree.heading(
                column,
                text=tr(key)
            )
        )

    def refresh(self):

        if self.closed:
            return

        for callback in tuple(self.bindings):

            try:
                callback()

            except Exception:
                logging.getLogger(__name__).exception(
                    "Live language binding failed"
                )

    def _destroy(self, event):

        if event.widget is self.owner:
            self.close()

    def close(self):

        if self.closed:
            return

        self.closed = True

        language.unsubscribe(self.refresh)
        self.bindings.clear()

