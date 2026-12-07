import tkinter as tk

from core.language import language

BG = "#080F19"
PANEL = "#101E2B"
GREEN = "#00FF99"
GRAY = "#64748B"


def make_flag(parent, code):

    width, height = 32, 20

    image = tk.PhotoImage(
        master=parent,
        width=width,
        height=height
    )

    for y in range(height):

        row = []

        for x in range(width):

            if code == "de":

                color = (
                    "#000000" if y < 7
                    else "#DD0000" if y < 14
                    else "#FFCE00"
                )

            elif code == "pl":

                color = (
                    "#FFFFFF" if y < 10
                    else "#DC143C"
                )

            else:

                color = "#012169"

                d1 = y - x * height / width
                d2 = y + x * height / width - height

                if min(abs(d1), abs(d2)) < 2.8:
                    color = "#FFFFFF"

                if min(abs(d1 - .8), abs(d2 + .8)) < 1:
                    color = "#C8102E"

                if abs(x - 15.5) < 4.5 or abs(y - 9.5) < 3.5:
                    color = "#FFFFFF"

                if abs(x - 15.5) < 2.5 or abs(y - 9.5) < 1.5:
                    color = "#C8102E"

            row.append(color)

        image.put(
            "{" + " ".join(row) + "}",
            to=(0, y)
        )

    return image


def create_language_switch(parent, on_error=None):

    frame = tk.Frame(parent, bg=BG)

    buttons = {}
    images = {}

    def update():

        for code, button in buttons.items():

            active = code == language.current

            button.configure(
                fg=GREEN if active else GRAY,
                highlightbackground=GREEN if active else GRAY,
                highlightcolor=GREEN
            )

    def select(code):

        try:
            language.set_language(code)
        except Exception as exc:
            if on_error:
                on_error(str(exc))

    for code in ("de", "en", "pl"):

        images[code] = make_flag(frame, code)

        button = tk.Button(
            frame,
            image=images[code],
            text=code.upper(),
            compound="top",
            command=lambda c=code: select(c),
            bg=PANEL,
            activebackground=PANEL,
            activeforeground=GREEN,
            font=("Monospace", 8, "bold"),
            relief="flat",
            borderwidth=0,
            highlightthickness=1,
            padx=3,
            pady=2,
            cursor="hand2"
        )

        button.pack(side="left", padx=2)
        buttons[code] = button

    frame.flag_images = images

    language.subscribe(update)

    def cleanup(event):
        if event.widget is frame:
            language.unsubscribe(update)

    frame.bind("<Destroy>", cleanup, add="+")
    update()

    return frame
