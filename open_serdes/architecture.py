"""Interactive signal-path diagram for the desktop simulator."""
import tkinter as tk
from tkinter import font


STAGES = ("TX", "Channel", "CTLE", "VGA", "ADC", "DSP")

# Small circuit and response symbols in local coordinates.
SYMBOLS = {
    "TX": [[(0, 14), (5, 14), (5, 2), (13, 2), (13, 9), (19, 9), (19, 5), (25, 5)]],
    "Channel": [[(0, 2), (6, 2), (14, 5), (20, 9), (25, 14)]],
    "CTLE": [[(0, 13), (6, 13), (15, 4), (20, 3), (25, 8)]],
    "VGA": [[(0, 8), (5, 8)], [(5, 0), (20, 8), (5, 16), (5, 0)], [(20, 8), (25, 8)]],
    "ADC": [[(0, 14), (6, 14), (6, 10), (12, 10), (12, 6), (18, 6), (18, 2), (25, 2)]],
    "DSP": [[(0, 10), (25, 10)], [(3, 10), (3, 6)], [(9, 10), (9, 0)],
            [(16, 10), (16, 15)], [(22, 10), (22, 7)]],
}


class SignalPath(tk.Canvas):
    def __init__(self, parent, on_select, summary):
        super().__init__(parent, height=82, bg="#f5f8fa", highlightthickness=1,
                         highlightbackground="#f5f8fa", highlightcolor="#197d75", takefocus=True)
        self.on_select = on_select
        self.summary = summary
        self.selected = STAGES[0]
        self.caption_font = font.Font(self, family="Segoe UI", size=9)
        self.title_font = font.Font(self, family="Segoe UI", size=12, weight="bold")
        self.bind("<Configure>", self.redraw)
        self.bind("<Left>", lambda _: self.move_selection(-1))
        self.bind("<Right>", lambda _: self.move_selection(1))

    def move_selection(self, step):
        self.select(STAGES[(STAGES.index(self.selected) + step) % len(STAGES)])
        return "break"

    def select(self, stage):
        self.focus_set()
        self.selected = stage
        self.on_select(stage)
        self.redraw()

    def redraw(self, event=None):
        self.delete("all")
        width = self.winfo_width()
        gap, margin = 22, 9
        size = (width - 2 * margin - gap * (len(STAGES) - 1)) / len(STAGES)
        if size < 20:
            return
        for i, stage in enumerate(STAGES):
            x = margin + i * (size + gap)
            selected = stage == self.selected
            ink = "#ffffff" if selected else "#17374a"
            accent = "#c4f3e9" if selected else "#14776d"
            self.create_rectangle(x, 7, x + size, 74, fill="#12645f" if selected else "#ffffff",
                                  outline="#12645f" if selected else "#afc4cc", tags=stage)
            for line in SYMBOLS[stage]:
                points = [(x + 12 + dx, 22 + dy) for dx, dy in line]
                self.create_line(points, fill=accent, width=2, tags=stage)
            self.create_text(x + 45, 29, text=stage, anchor="w", font=self.title_font, fill=ink, tags=stage)
            caption = self.summary(stage)
            while caption and self.caption_font.measure(caption) > size - 22:
                caption = caption[:-2].rstrip() + "…" if len(caption) > 1 else ""
            self.create_text(x + 12, 56, text=caption, anchor="w", font=self.caption_font, fill=ink, tags=stage)
            self.tag_bind(stage, "<Button-1>", lambda _, name=stage: self.select(name))
            self.tag_bind(stage, "<Enter>", lambda _: self.configure(cursor="hand2"))
            self.tag_bind(stage, "<Leave>", lambda _: self.configure(cursor=""))
            if i + 1 < len(STAGES):
                self.create_line(x + size + 1, 40, x + size + gap - 2, 40, arrow=tk.LAST,
                                 arrowshape=(6, 7, 3), fill="#5f828c", width=2)
