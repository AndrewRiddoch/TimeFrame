"""
Test github commit - add this as a change
Scrollable Timeline - CustomTkinter, Tkinter

Features
  * Horizontally scrollable timeline (scrollbar, mouse wheel, or drag)
  * Double-click anywhere on the timeline to create an event at that date
  * "+ Add Event" button for creating events with any date
  * Click an event to edit or delete it
  * Zoom in/out (buttons or Ctrl + mouse wheel)
  * Events are saved to events.json next to this script

Install:  pip install customtkinter
Run:      python timeline_app.py
"""

from importlib.resources import path
import json
import math
import os
import tkinter as tk
import tkinter.font as tkfont
from dataclasses import dataclass, asdict, field
from datetime import date, datetime, timedelta
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageOps
import customtkinter as ctk

SAVE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "events.json")
TL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "TimelineList.json")

COLORS = {
    "Blue": "#3b82f6",
    "Green": "#22c55e",
    "Orange": "#f97316",
    "Purple": "#a855f7",
    "Red": "#ef4444",
    "Teal": "#14b8a6",
}

THEME = {
    "Dark": {
        "bg": "#1e1e1e", "axis": "#333842", "axis_text": "#c9ced6",
        "grid": "#2c2c2c", "card": "#2b2d33", "card_text": "#f2f2f2",
        "sub_text": "#9aa0aa",
    },
    "Light": {
        "bg": "#f6f7f9", "axis": "#dde1e7", "axis_text": "#3a3f47",
        "grid": "#e6e8ec", "card": "#ffffff", "card_text": "#1b1d21",
        "sub_text": "#6b7280",
    },
}

DATE_FMT = "%Y-%m-%d"
PAD = 120            # blank space at both ends of the timeline (px)
CANVAS_H = 440
AXIS_Y = CANVAS_H // 2
BAND_H = 30          # height of the date band
CARD_H = 44
LEVEL_GAP = 12       # vertical gap between stacked cards


@dataclass
class Event:
    id: int
    title: str
    from_day: str        # ISO date string
    to_day: str          # ISO date string
    timeline: str = ""
    description: str = ""
    color: str = "Blue"
    photo: list[str] = field(default_factory=list)   # full paths to the chosen images

    #A list can't be a plain default value in a dataclass, so field(default_factory=list) gives each event its own empty list.

    @property
    def day(self) -> str:
        return self.from_day

    @property
    def date(self) -> date:
        return datetime.strptime(self.from_day, DATE_FMT).date()

    @property
    def display_day(self) -> str:
        if self.to_day == self.from_day:
            return self.from_day
        return f"{self.from_day} → {self.to_day}"

# --------------------------------------------------------------------------- #
#  Event dialog (create / edit)
# --------------------------------------------------------------------------- #
class PhotoPreview(ctk.CTkToplevel):
    """Larger preview opened by clicking a gallery thumbnail."""

    def __init__(self, master, path):
        super().__init__(master)
        self.title(os.path.basename(path))
        self.transient(master)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self._close)

        try:
            with Image.open(path) as original:
                img = ImageOps.exif_transpose(original)
                img.thumbnail((1000, 800))
                self._preview = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
            self.geometry(f"{img.width + 30}x{img.height + 30}")
            ctk.CTkLabel(self, text="", image=self._preview).pack(padx=15, pady=15)
        except OSError:
            ctk.CTkLabel(self, text="Could not open this image.").pack(padx=30, pady=30)

        self.after(150, self.grab_set)

    def _close(self):
        self.destroy()
        if self.master.winfo_exists():
            self.master.grab_set()


class PhotoGallery(ctk.CTkToplevel):
    """Scrollable grid of photo thumbnails, with a Remove button under each."""
    COLS = 4
    THUMB = 140   # max thumbnail size in pixels

    def __init__(self, master, paths, on_remove=None):
        super().__init__(master)
        self.title("Photos - click a thumbnail to enlarge")
        self.geometry("720x500")
        self.transient(master)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.paths = list(paths)
        self.on_remove = on_remove       # called with the path when a photo is removed
        self._thumbs = []                # keep references, or the images vanish

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.scroll = ctk.CTkScrollableFrame(self)
        self.scroll.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        for col in range(self.COLS):
            self.scroll.columnconfigure(col, weight=1)
        self._populate()
        self.after(150, self.grab_set)

    def _make_thumb(self, path):
        """Return a CTkImage thumbnail, or None if the file can't be opened."""
        try:
            with Image.open(path) as original:
                img = ImageOps.exif_transpose(original)   # honour phone-camera rotation
                img.thumbnail((self.THUMB, self.THUMB))   # keeps aspect ratio
                return ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
        except OSError:
            return None

    def _populate(self):
        """(Re)build the grid from self.paths."""
        for w in self.scroll.winfo_children():
            w.destroy()
        self._thumbs.clear()

        if not self.paths:
            ctk.CTkLabel(self.scroll, text="No photos yet.").grid(row=0, column=0, pady=40)
            return

        for i, path in enumerate(self.paths):
            cell = ctk.CTkFrame(self.scroll)
            cell.grid(row=i // self.COLS, column=i % self.COLS, padx=6, pady=6, sticky="n")

            thumb = self._make_thumb(path)
            if thumb:
                self._thumbs.append(thumb)
                image_label = ctk.CTkLabel(cell, text="", image=thumb)
                image_label.pack(padx=6, pady=(6, 2))
                image_label.bind("<Button-1>", lambda _event, p=path: PhotoPreview(self, p))
            else:
                ctk.CTkLabel(cell, text="Missing or\nunreadable file", width=self.THUMB,
                             height=self.THUMB, text_color="gray60").pack(padx=6, pady=(6, 2))

            # Shorten long filenames so cells stay the same width
            name = os.path.basename(path)
            ctk.CTkLabel(cell, text=name if len(name) <= 20 else name[:17] + "...",
                         text_color="gray60").pack()
            ctk.CTkButton(cell, text="Remove", width=70, height=24,
                          fg_color="gray40", hover_color="#962d22",
                          command=lambda p=path: self._remove(p)).pack(pady=(2, 8))

    def _remove(self, path):
        self.paths.remove(path)
        if self.on_remove:
            self.on_remove(path)   # tell the dialog so it updates its own list
        self._populate()

    def _close(self):
        self.destroy()
        if self.master.winfo_exists():
            self.master.grab_set()


class EventDialog(ctk.CTkToplevel):
    def __init__(self, master, on_save, on_delete=None, event=None, default_day=None):
        super().__init__(master)
        self.on_save = on_save
        self.on_delete = on_delete
        self.event = event
        self.photo_paths = list(event.photo) if event else []
        self.title("Edit Event" if event else "New Event")
        self.geometry("380x620")
        self.resizable(False, False)
        self.transient(master)
        self.columnconfigure(0, weight=1)

        pad = {"padx": 20, "sticky": "ew"}

        ctk.CTkLabel(self, text="Title").grid(row=0, column=0, pady=(12, 2), sticky="w", padx=20)
        self.title_entry = ctk.CTkEntry(self, placeholder_text="e.g. Project kickoff")
        self.title_entry.grid(row=1, columnspan=2, **pad)

        ctk.CTkLabel(self, text="From Date (YYYY-MM-DD)").grid(row=4, column=0, pady=(12, 2), sticky="ew", padx=20)
        self.from_date_entry = ctk.CTkEntry(self)
        self.from_date_entry.grid(row=5, column=0,padx=20, sticky="ew")

        ctk.CTkLabel(self, text="To Date   (YYYY-MM-DD)").grid(row=4, column=1, pady=(12, 2), sticky="ew", padx=20)
        self.to_date_entry = ctk.CTkEntry(self)
        self.to_date_entry.grid(row=5, column=1,padx=20, sticky="ew")
        
        ctk.CTkLabel(self, text="Timeline").grid(row=6, column=0, pady=(12, 2), sticky="w", padx=20)
        self.timeline_entry = ctk.CTkEntry(self)
        self.timeline_entry.grid(row=7, columnspan=2, **pad)
        
        ctk.CTkLabel(self, text="Description").grid(row=8, column=0, pady=(12, 2), sticky="w", padx=20)
        self.desc_box = ctk.CTkTextbox(self, height=80)
        self.desc_box.grid(row=9, columnspan=2, **pad)

        ctk.CTkLabel(self, text="Colour").grid(row=10, column=0, pady=(12, 2), sticky="w", padx=20)
        self.color_menu = ctk.CTkOptionMenu(self, values=list(COLORS))
        self.color_menu.grid(row=11, columnspan=2, **pad)

        # --- Photo chooser ---
        ctk.CTkLabel(self, text="Photo").grid(row=12, column=0, pady=(12, 2), sticky="w", padx=20)
        photo_row = ctk.CTkFrame(self, fg_color="transparent")
        photo_row.grid(row=13, columnspan=2, sticky="ew", padx=20)
        photo_row.columnconfigure(1, weight=1)
        ctk.CTkButton(photo_row, text="Add photos...", width=120,
              command=self._choose_photo).grid(row=0, column=0)
        self.photo_label = ctk.CTkLabel(photo_row, text="", anchor="w", text_color="gray60")
        self.photo_label.grid(row=0, column=1, padx=8, sticky="ew")
        ctk.CTkButton(photo_row, text="View photos", width=100, fg_color="gray40", hover_color="gray30",
              command=self._view_photo).grid(row=0, column=2)
        self._update_photo_label()
                                        


        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=14, columnspan=2, pady=18, padx=20, sticky="ew")
        btns.columnconfigure((0, 1, 2), weight=1)

        ctk.CTkButton(btns, text="Save", command=self._save).grid(row=0, column=0, padx=3, sticky="ew")
        ctk.CTkButton(btns, text="Cancel", fg_color="gray40", hover_color="gray30",
                      command=self.destroy).grid(row=0, column=2, padx=3, sticky="ew")
        if event:
            ctk.CTkButton(btns, text="Delete", fg_color="#c0392b", hover_color="#962d22",
                          command=self._delete).grid(row=0, column=2, padx=3, sticky="ew")

        # Fill in values
        if event:
            self.title_entry.insert(0, event.title)
            self.from_date_entry.insert(0, event.from_day)
            self.to_date_entry.insert(0, event.to_day)
            self.timeline_entry.insert(0, event.timeline)
            self.desc_box.insert("1.0", event.description)
            self.color_menu.set(event.color)
            self._update_photo_label()
        else:
            default_date = (default_day or date.today()).strftime(DATE_FMT)
            self.from_date_entry.insert(0, default_date)
            self.to_date_entry.insert(0, default_date)

        self.bind("<Return>", lambda e: self._save() if e.widget is not self.desc_box._textbox else None)
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(150, self._focus)



    def _choose_photo(self):
        """Select photos and open their thumbnail gallery."""
        paths = filedialog.askopenfilenames(
            parent=self,
            title="Select photos",
            filetypes=[("Images", "*.jpg *.jpeg *.png *.gif *.bmp *.webp"), ("All files", "*.*")],
        )
        if not paths:
            return
        for path in paths:
            if path not in self.photo_paths:
                self.photo_paths.append(path)
        self._update_photo_label()
        self._view_photo()

    def _view_photo(self):
        PhotoGallery(self, self.photo_paths, on_remove=self._remove_photo)

    def _remove_photo(self, path):
        self.photo_paths.remove(path)
        self._update_photo_label()

    def _update_photo_label(self):
        count = len(self.photo_paths)
        if count == 1:
            label = os.path.basename(self.photo_paths[0])
        else:
            label = f"{count} photos selected" if count else "No photos selected"
        self.photo_label.configure(text=label)



    def _focus(self):
        # grab_set must wait until the window is visible (avoids errors on Linux)
        try:
            self.grab_set()
            self.title_entry.focus_set()
        except tk.TclError:
            pass

    def _save(self):
        title = self.title_entry.get().strip()
        if not title:
            messagebox.showwarning("Missing title", "Please enter a title.", parent=self)
            return

        from_text = self.from_date_entry.get().strip()
        to_text = self.to_date_entry.get().strip()

        try:
            from_day = datetime.strptime(from_text, DATE_FMT).date()
        except ValueError:
            messagebox.showwarning("Invalid date", "Use the format YYYY-MM-DD.", parent=self)
            return

        try:
            to_day = datetime.strptime(to_text, DATE_FMT).date() if to_text else from_day
        except ValueError:
            messagebox.showwarning("Invalid date", "Use the format YYYY-MM-DD.", parent=self)
            return

        if to_day < from_day:
            messagebox.showwarning("Invalid date range", "The end date must be on or after the start date.", parent=self)
            return

        self.on_save(
            self.event,
            title,
            from_day.strftime(DATE_FMT),
            to_day.strftime(DATE_FMT),
            self.timeline_entry.get().strip(),
            self.desc_box.get("1.0", "end").strip(),
            self.color_menu.get(),
            self.photo_paths.copy(),
        )
        self.destroy()

    def _delete(self):
        if messagebox.askyesno("Delete event", f"Delete '{self.event.title}'?", parent=self):
            self.on_delete(self.event)
            self.destroy()



# --------------------------------------------------------------------------- #
#  Main application
# --------------------------------------------------------------------------- #
class TimelineApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Timeline")
        self.geometry("1100x620")
        self.minsize(700, 480)

        self._all_events: list[Event] = []
        self.events: list[Event] = []
        self.current_timeline = "Default"
        self.px_per_day = 40.0
        self.range_start = date.today() - timedelta(days=30)
        self.range_end = date.today() + timedelta(days=180)
        self._drag_x = None
        self._details_font = tkfont.Font(family="Arial", size=10)
        self._title_font = tkfont.Font(family="Arial", size=10, weight="bold")

        self._build_ui()
        self._load()
        self._refresh_timeline_combo()
        self.redraw()
        self.after(100, self.scroll_to_date, date.today())

    # ----------------------------------------------------------------- UI --
    def _refresh_timeline_combo(self):
        # Unique timeline names (set), sorted, as a tuple. The current one is included
        # so a brand-new, still-empty timeline stays in the list.
        list_items = tuple(sorted({e.timeline for e in self._all_events} | {self.current_timeline}))

        if hasattr(self, "timeline_combo"):
            # Already built: just update the entries
            self.timeline_combo.configure(values=list_items)
        else:
            # First call: create and place the box once
            self.timeline_combo = ctk.CTkComboBox(self.toolbar, values=list_items, width=180,
                                              command=self._on_timeline_change)
            self.timeline_combo.pack(side="left", padx=(16, 2))

        self.timeline_combo.set(self.current_timeline)   # show the active timeline


    def _on_timeline_change(self, choice):
        self.current_timeline = choice
        self.events = [e for e in self._all_events if e.timeline == choice]
        self._refresh_timeline_combo()
        self.redraw()
        self.scroll_to_date(date.today())

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        bar = ctk.CTkFrame(self, corner_radius=0)
        bar.grid(row=0, column=0, sticky="ew")

        try:
            with open(TL_FILE, encoding="utf-8") as f:
                data = json.load(f)
                #return [Event(**item) for item in json.load(f)]
        except (OSError, ValueError, TypeError):
            return

        self.toolbar = bar
        list_items = tuple(row["title"] for row in data)
        #items = [str(item) for item in data]
        combo = ctk.CTkComboBox(self.toolbar, values=list_items, width=180)
        
#        if hasattr(self, "timeline_combo"):
#            self.timeline_combo.configure(values=list_items)
#            combo.pack(side="left", padx=100)
#        else:
#            self.timeline_combo = ctk.CTkComboBox(self.toolbar, values=list_items, width=180)
#            self.timeline_combo.pack(side="left", padx=100)

        ctk.CTkButton(bar, text="+ Add Event", width=110,
                      command=lambda: self.open_dialog()).pack(side="left", padx=10, pady=10)

#        ctk.CTkButton(bar, text="Timelines", width=70, fg_color="gray40", hover_color="gray30",      
#                      command=self.load_TimelineList).pack(side="left", padx=4) 

        if hasattr(self, "timeline_combo"):
            self.timeline_combo.configure(values=list_items)
            combo.pack(side="left", padx=100)
        else:
            self.timeline_combo = ctk.CTkComboBox(self.toolbar, values=list_items, width=180, command=self._on_timeline_change)
            self.timeline_combo.pack(side="left", padx=100)
#        ctk.CTkComboBox(bar, values=list_items, width=180)

        ctk.CTkButton(bar, text="Today", width=70, fg_color="gray40", hover_color="gray30",
                      command=lambda: self.scroll_to_date(date.today())).pack(side="right", padx=4)
                      #command=lambda: self.scroll_to_date(date.today())).pack(side="left", padx=4)
        ctk.CTkButton(bar, text="-", width=36, fg_color="gray40", hover_color="gray30",
                      command=lambda: self.zoom(1 / 1.3)).pack(side="right", padx=(2))
        ctk.CTkButton(bar, text="+", width=36, fg_color="gray40", hover_color="gray30",
                      command=lambda: self.zoom(1.3)).pack(side="right", padx=(16,2))

        self.hint = ctk.CTkLabel(bar, text="Double-click the timeline to add an event  |  "
                                           "Click an event to edit  |  Ctrl+Wheel to zoom",
                                 text_color="gray60")
        self.hint.pack(padx=14)
        #self.hint.pack(side="right", padx=14)

        body = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(body, height=CANVAS_H, highlightthickness=0, bd=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")

        self.hbar = ctk.CTkScrollbar(body, orientation="horizontal", command=self.canvas.xview)
        self.hbar.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 6))
        self.canvas.configure(xscrollcommand=self.hbar.set)

        # Interaction bindings
        c = self.canvas
        c.bind("<Double-Button-1>", self._on_double_click)
        c.bind("<ButtonPress-1>", self._drag_start)
        c.bind("<B1-Motion>", self._drag_move)
        c.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag_x", None))
        c.bind("<MouseWheel>", self._on_wheel)        # Windows / macOS
        c.bind("<Button-4>", self._on_wheel)          # Linux scroll up
        c.bind("<Button-5>", self._on_wheel)          # Linux scroll down

    # ------------------------------------------------------ date <-> pixel --
    def date_to_x(self, d: date) -> float:
        return PAD + (d - self.range_start).days * self.px_per_day

    def x_to_date(self, x: float) -> date:
        return self.range_start + timedelta(days=round((x - PAD) / self.px_per_day))

    # ------------------------------------------------------------ drawing --
    def _palette(self):
        return THEME["Dark" if ctk.get_appearance_mode() == "Dark" else "Light"]

    def _update_range(self):
        today = date.today()
        start = today - timedelta(days=30)
        end = today + timedelta(days=180)
        if self.events:
            start = min(start, min(e.date for e in self.events) - timedelta(days=14))
            end = max(end, max(e.date for e in self.events) + timedelta(days=30))
        self.range_start, self.range_end = start, end

    """
    def load_TimelineList(self):
        try:
            with open(TL_FILE, encoding="utf-8") as f:
                data = json.load(f)
                #return [Event(**item) for item in json.load(f)]
        except (OSError, ValueError, TypeError):
            return
        bar = ctk.CTkFrame(self, corner_radius=0)
        bar.grid(row=0, column=0, sticky="ew")
        self.toolbar = bar
        list_items = tuple(row["title"] for row in data)
        #items = [str(item) for item in data]
        combo = ctk.CTkComboBox(self.toolbar, values=list_items, width=180)
        
        if hasattr(self, "timeline_combo"):
            self.timeline_combo.configure(values=list_items)
            combo.pack(side="left", padx=100)
        else:
            self.timeline_combo = ctk.CTkComboBox(self.toolbar, values=list_items, width=180)
            self.timeline_combo.pack(side="left", padx=100)
    """
    def redraw(self):
        c = self.canvas
        pal = self._palette()
        c.delete("all")
        c.configure(bg=pal["bg"])
        self._update_range()

        total_days = (self.range_end - self.range_start).days
        width = PAD * 2 + total_days * self.px_per_day
        c.configure(scrollregion=(0, 0, width, CANVAS_H))

        # Date band
        c.create_rectangle(0, AXIS_Y - BAND_H / 2, width, AXIS_Y + BAND_H / 2,
                           fill=pal["axis"], outline="")

        # Choose label spacing so labels never collide
        step = next((s for s in (1, 2, 7, 14, 30, 60) if s * self.px_per_day >= 46), 90)

        for i in range(total_days + 1):
            d = self.range_start + timedelta(days=i)
            x = self.date_to_x(d)

            if d.day == 1:  # month boundary: full-height guide + month label
                c.create_line(x, 0, x, CANVAS_H, fill=pal["grid"])
                c.create_text(x + 6, 14, text=d.strftime("%B %Y"), anchor="w",
                              fill=pal["axis_text"], font=("Arial", 11, "bold"))

            c.create_line(x, AXIS_Y + BAND_H / 2 - 6, x, AXIS_Y + BAND_H / 2, fill=pal["axis_text"])

            if i % step == 0:
                label = d.strftime("%d") if step <= 2 else d.strftime("%d %b")
                c.create_text(x, AXIS_Y, text=label, fill=pal["axis_text"], font=("Arial", 9))

        # Today marker
        tx = self.date_to_x(date.today())
        c.create_line(tx, 28, tx, CANVAS_H, fill="#ef4444", dash=(4, 3), width=2)
        c.create_text(tx, CANVAS_H - 12, text="Today", fill="#ef4444", font=("Arial", 9, "bold"))

        self._draw_events(pal)

    def _draw_events(self, pal):
        c = self.canvas
        # Assign each event to a lane so cards don't overlap.
        # Lanes alternate above (even) / below (odd) the axis.
        lanes_right_edge: list[float] = []
        ordered = sorted(self.events, key=lambda e: (e.date, e.id))

        for ev in ordered:
            x = self.date_to_x(ev.date)
            text_w = max(self._title_font.measure(ev.title), self._details_font.measure(ev.display_day))
            card_w = max(90, text_w + 28)
            left, right = x - 10, x - 10 + card_w

            lane = next((i for i, edge in enumerate(lanes_right_edge) if left > edge + 8), None)
            if lane is None:
                lanes_right_edge.append(right)
                lane = len(lanes_right_edge) - 1
            else:
                lanes_right_edge[lane] = right

            above = lane % 2 == 0
            level = lane // 2
            offset = BAND_H / 2 + 26 + level * (CARD_H + LEVEL_GAP)
            color = COLORS.get(ev.color, COLORS["Blue"])
            tag = f"event{ev.id}"

            if above:
                card_y0 = AXIS_Y - offset - CARD_H
                stem_from, stem_to = AXIS_Y - BAND_H / 2, card_y0 + CARD_H
            else:
                card_y0 = AXIS_Y + offset
                stem_from, stem_to = AXIS_Y + BAND_H / 2, card_y0
            card_y1 = card_y0 + CARD_H

            c.create_line(x, stem_from, x, stem_to, fill=color, width=2, tags=("event", tag))
            c.create_oval(x - 6, AXIS_Y - 6, x + 6, AXIS_Y + 6, fill=color,
                          outline=pal["bg"], width=2, tags=("event", tag))
            c.create_rectangle(left, card_y0, right, card_y1, fill=pal["card"],
                               outline=color, width=2, tags=("event", tag))
            c.create_rectangle(left, card_y0, left + 5, card_y1, fill=color, outline=color,
                               tags=("event", tag))
            c.create_text(left + 14, card_y0 + 14, text=ev.title, anchor="w",
                          fill=pal["card_text"], font=self._title_font, tags=("event", tag))
            c.create_text(left + 14, card_y0 + 31, text=ev.display_day, anchor="w",
                          fill=pal["sub_text"], font=self._details_font, tags=("event", tag))

            c.tag_bind(tag, "<ButtonRelease-1>", lambda e, ev=ev: self._on_event_click(e, ev))
            c.tag_bind(tag, "<Enter>", lambda e: c.configure(cursor="hand2"))
            c.tag_bind(tag, "<Leave>", lambda e: c.configure(cursor=""))

    # -------------------------------------------------------- interaction --
    def _on_double_click(self, event):
        if "event" in self.canvas.gettags("current"):
            return
        d = self.x_to_date(self.canvas.canvasx(event.x))
        self.open_dialog(default_day=d)

    def _on_event_click(self, event, ev):
        # Ignore if the user was dragging the timeline
        if getattr(self, "_moved", False):
            return
        self.open_dialog(event=ev)

    def _drag_start(self, event):
        self._moved = False
        self._drag_x = event.x
        self.canvas.scan_mark(event.x, 0)

    def _drag_move(self, event):
        if self._drag_x is None:
            return
        if abs(event.x - self._drag_x) > 4:
            self._moved = True
        self.canvas.scan_dragto(event.x, 0, gain=1)

    def _on_wheel(self, event):
        ctrl = bool(event.state & 0x4)
        if event.num == 4 or getattr(event, "delta", 0) > 0:
            direction = 1
        else:
            direction = -1

        if ctrl:
            self.zoom(1.15 if direction > 0 else 1 / 1.15, anchor_x=event.x)
        else:
            self.canvas.xview_scroll(-direction * 3, "units")

    def zoom(self, factor, anchor_x=None):
        """Zoom while keeping the date under `anchor_x` (or view centre) fixed."""
        new_ppd = min(160.0, max(6.0, self.px_per_day * factor))
        if abs(new_ppd - self.px_per_day) < 1e-6:
            return
        view_w = self.canvas.winfo_width()
        anchor = view_w / 2 if anchor_x is None else anchor_x
        anchor_canvas_x = self.canvas.canvasx(anchor)
        anchor_day = (anchor_canvas_x - PAD) / self.px_per_day   # fractional days from start

        self.px_per_day = new_ppd
        self.redraw()

        new_anchor_x = PAD + anchor_day * self.px_per_day
        self._scroll_to_x(new_anchor_x - anchor)

    def _scroll_to_x(self, x):
        region = self.canvas.cget("scrollregion").split()
        total = float(region[2]) if len(region) == 4 else 1
        self.canvas.xview_moveto(max(0.0, x / total))

    def scroll_to_date(self, d: date):
        self.update_idletasks()
        self._scroll_to_x(self.date_to_x(d) - self.canvas.winfo_width() / 2)

    # -------------------------------------------------------- event CRUD --
    def open_dialog(self, event=None, default_day=None):
        EventDialog(self, on_save=self._save_event, on_delete=self._delete_event,
                    event=event, default_day=default_day)

    def _save_event(self, existing, title, from_day, to_day, timeline, description, color, photos):
        timeline = timeline or self.current_timeline
        if existing:
            existing.title = title
            existing.from_day = from_day
            existing.to_day = to_day
            existing.timeline = timeline
            existing.description = description
            existing.color = color
            existing.photo = list(photos)
        else:
            new_id = max((e.id for e in self._all_events), default=0) + 1
            self._all_events.append(Event(new_id, title, from_day, to_day, timeline, description, color,
                                         photo=list(photos)))
        self.current_timeline = timeline
        self.events = [e for e in self._all_events if e.timeline == self.current_timeline]
        self._refresh_timeline_combo()
        self._persist()
        self.redraw()

    def _delete_event(self, ev):
        self._all_events = [e for e in self._all_events if e.id != ev.id]
        self.events = [e for e in self._all_events if e.timeline == self.current_timeline]
        self._persist()
        self.redraw()

    # ------------------------------------------------------- persistence --
    def _persist(self):
        try:
            with open(SAVE_FILE, "w", encoding="utf-8") as f:
                json.dump([asdict(e) for e in self._all_events], f, indent=2)
        except OSError as exc:
            messagebox.showerror("Save failed", str(exc))
    def _load(self):
        try:
            with open(SAVE_FILE, encoding="utf-8") as f:
                items = json.load(f)

            self._all_events = []
            for item in items:
                photos = item.pop("photos", None)
                photo = item.get("photo")
                if not photo and photos is not None:
                    photo = photos
                if isinstance(photo, str):
                    photo = [photo] if photo else []
                if photo is None:
                    photo = []
                if not isinstance(photo, list) or not all(isinstance(path, str) for path in photo):
                    raise TypeError("Event photo paths must be strings.")
                item["photo"] = photo
                self._all_events.append(Event(**item))
        except FileNotFoundError:
            self._all_events = []
        except (OSError, ValueError, TypeError) as exc:
            messagebox.showerror("Load failed", str(exc))
            self._all_events = []

        for event in self._all_events:
            if not event.timeline:
                event.timeline = "Default"

        if self._all_events:
            self.current_timeline = self._all_events[0].timeline
        else:
            timeline_values = self.timeline_combo.cget("values")
            self.current_timeline = timeline_values[0] if timeline_values else "Default"

        self.events = [e for e in self._all_events if e.timeline == self.current_timeline]

if __name__ == "__main__":
    ctk.set_appearance_mode("System")      # "Dark", "Light" or "System"
    ctk.set_default_color_theme("blue")
    TimelineApp().mainloop()