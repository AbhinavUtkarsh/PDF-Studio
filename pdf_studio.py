"""
PDF Studio — Material 3 edition
===============================
All-in-one PDF & image toolkit with a Material You inspired UI.

Install once:
    pip install pillow pymupdf tkinterdnd2
Optional extras:
    pip install pdf2docx            (PDF -> Word)
    pip install pytesseract         (+ install Tesseract-OCR for Windows)  -> OCR tool

Run:
    python pdf_studio.py
"""

import io
import json
import os
import shutil
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox, simpledialog

try:
    from PIL import Image, ImageTk, ImageDraw
except ImportError:
    sys.exit("Pillow missing. Run:  pip install pillow")
try:
    import fitz
except ImportError:
    sys.exit("PyMuPDF missing. Run:  pip install pymupdf")

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    BaseTk = TkinterDnD.Tk
    HAS_DND = True
except Exception:
    BaseTk = tk.Tk
    HAS_DND = False

try:
    import pytesseract
    HAS_TESS = shutil.which("tesseract") is not None
except Exception:
    HAS_TESS = False

try:
    from pdf2docx import Converter as DocxConverter
    HAS_DOCX = True
except Exception:
    HAS_DOCX = False

# ------------------------------------------------------------------ M3 theme
M3 = {
    "primary": "#6750A4", "onPrimary": "#FFFFFF",
    "primaryContainer": "#EADDFF", "onPrimaryContainer": "#21005D",
    "secondaryContainer": "#E8DEF8", "onSecondaryContainer": "#1D192B",
    "surface": "#FEF7FF", "surfaceDim": "#F6EDFA",
    "surfaceContainer": "#F3EDF7", "surfaceContainerHigh": "#ECE6F0",
    "onSurface": "#1D1B20", "onSurfaceVariant": "#49454F",
    "outline": "#79747E", "outlineVariant": "#CAC4D0",
    "error": "#B3261E", "scrim": "#000000",
    "hover": "#E7DFF1", "pressed": "#D9CDEB",
}
THUMB = (110, 142)
STATS_FILE = os.path.join(os.path.expanduser("~"), ".pdf_studio_stats.json")

APP = None  # set by App


def pick_font():
    fams = set(tkfont.families())
    for f in ("Google Sans Text", "Google Sans", "Roboto",
              "Segoe UI Variable Text", "Segoe UI", "Noto Sans"):
        if f in fams:
            return f
    return "TkDefaultFont"


def rr(canvas, x0, y0, x1, y1, r, **kw):
    """Rounded rectangle on canvas."""
    pts = [x0+r,y0, x1-r,y0, x1,y0, x1,y0+r, x1,y1-r, x1,y1, x1-r,y1,
           x0+r,y1, x0,y1, x0,y1-r, x0,y0+r, x0,y0]
    return canvas.create_polygon(pts, smooth=True, **kw)


class MButton(tk.Canvas):
    """Material 3 button: filled / tonal / text, with hover, press & ripple."""

    def __init__(self, master, text, command=None, kind="filled", width=None, pad=18):
        self.f = (FONT_FAM, 10, "bold")
        tmp = tkfont.Font(family=FONT_FAM, size=10, weight="bold")
        w = width or tmp.measure(text) + pad * 2
        h = 38
        bg = master["bg"] if isinstance(master, tk.Frame) else M3["surface"]
        super().__init__(master, width=w, height=h, bg=bg, highlightthickness=0)
        self.kind, self.command, self.text = kind, command, text
        self.w, self.h = w, h
        self.state_bg = self._base()
        self._draw()
        self.bind("<Enter>", lambda e: self._tint(M3["hover"] if kind != "filled" else "#7965AF"))
        self.bind("<Leave>", lambda e: self._tint(self._base()))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)

    def _base(self):
        return {"filled": M3["primary"], "tonal": M3["secondaryContainer"],
                "text": self.master["bg"]}[self.kind]

    def _fg(self):
        return {"filled": M3["onPrimary"], "tonal": M3["onSecondaryContainer"],
                "text": M3["primary"]}[self.kind]

    def _draw(self):
        self.delete("all")
        rr(self, 1, 1, self.w - 1, self.h - 1, 18, fill=self.state_bg, outline="")
        self.create_text(self.w // 2, self.h // 2, text=self.text,
                         font=self.f, fill=self._fg())

    def _tint(self, c):
        self.state_bg = c
        self._draw()

    def _press(self, e):
        self._tint(M3["pressed"] if self.kind != "filled" else "#4F3D85")
        # ripple
        r0 = 4
        rip = self.create_oval(e.x - r0, e.y - r0, e.x + r0, e.y + r0,
                               fill="#FFFFFF" if self.kind == "filled" else M3["primary"],
                               outline="", stipple="gray25")
        def grow(step=0):
            if step > 5:
                self.delete(rip); return
            self.coords(rip, e.x - r0 - step * 8, e.y - r0 - step * 8,
                        e.x + r0 + step * 8, e.y + r0 + step * 8)
            self.after(16, lambda: grow(step + 1))
        grow()

    def _release(self, e):
        self._tint(self._base())
        if self.command and 0 <= e.x <= self.w and 0 <= e.y <= self.h:
            self.after(60, self.command)


class SmoothCanvas(tk.Canvas):
    """Canvas with eased mouse-wheel scrolling."""

    def __init__(self, master, **kw):
        super().__init__(master, highlightthickness=0, **kw)
        self._target = None
        self.bind("<Enter>", lambda e: self.bind_all("<MouseWheel>", self._wheel))
        self.bind("<Leave>", lambda e: self.unbind_all("<MouseWheel>"))

    def _wheel(self, e):
        lo, hi = self.yview()
        span = max(hi - lo, 1e-6)
        page = self.bbox("all")
        if not page:
            return
        total = max(page[3] - page[1], 1)
        step = (e.delta / 120) * 90 / total
        if self._target is None:
            self._target = lo
        self._target = min(max(self._target - step, 0), 1 - span)
        self._animate()

    def _animate(self):
        lo, _ = self.yview()
        if self._target is None:
            return
        d = self._target - lo
        if abs(d) < 0.002:
            self.yview_moveto(self._target)
            self._target = None
            return
        self.yview_moveto(lo + d * 0.35)
        self.after(14, self._animate)


# ------------------------------------------------------------------ helpers
def human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} TB"


def pick_pdf(title="Select PDF"):
    return filedialog.askopenfilename(title=title, filetypes=[("PDF", "*.pdf")])


def save_pdf(title="Save PDF as"):
    return filedialog.asksaveasfilename(title=title, defaultextension=".pdf",
                                        filetypes=[("PDF", "*.pdf")])


def open_doc(path):
    doc = fitz.open(path)
    if doc.needs_pass:
        pw = simpledialog.askstring("Password required",
                                    f"{os.path.basename(path)} is protected.\nPassword:", show="*")
        if not pw or not doc.authenticate(pw):
            doc.close()
            raise PermissionError("Wrong or missing password.")
    return doc


def done(msg):
    if APP:
        APP.bump()
    messagebox.showinfo("Done", msg)


def fail(e):
    messagebox.showerror("Error", str(e))


def dnd_paths(event, exts):
    try:
        raw = event.widget.tk.splitlist(event.data)
    except Exception:
        raw = [event.data]
    return [p for p in raw if os.path.splitext(p)[1].lower() in exts]


IMG_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
PDF_EXT = {".pdf"}


# ------------------------------------------------------------------ Grid
class Grid(tk.Frame):
    """Canvas thumbnail grid.
       reorder=True  -> drag cards to rearrange
       multi=True    -> click toggles selection (page picker mode)
       on_change()   -> called after any mutation"""

    CW, CH = THUMB[0] + 26, THUMB[1] + 44

    def __init__(self, master, reorder=True, multi=False, height=430, on_change=None):
        super().__init__(master, bg=M3["surfaceContainer"])
        self.canvas = SmoothCanvas(self, bg=M3["surfaceContainer"], height=height)
        vb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vb.set)
        vb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.items = []          # {photo,text,meta,selected}
        self.reorder, self.multi = reorder, multi
        self.on_change = on_change
        self.sel = None          # single-select index when multi=False
        self.press_i = None
        self.press_xy = None
        self.dragging = False
        self.marker = None
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)

    # ---- data ----
    def clear(self):
        self.items.clear(); self.sel = None; self.draw()

    def add(self, photo, text, meta):
        self.items.append({"photo": photo, "text": text, "meta": meta, "selected": False})

    def selected_indices(self):
        if self.multi:
            return [i for i, it in enumerate(self.items) if it["selected"]]
        return [self.sel] if self.sel is not None else []

    def delete_selected(self):
        keep = [it for i, it in enumerate(self.items) if i not in set(self.selected_indices())]
        self.items = keep; self.sel = None
        self.draw(); self._changed()

    def _changed(self):
        if self.on_change:
            self.on_change()

    # ---- geometry ----
    def _cols(self):
        return max(1, self.canvas.winfo_width() // self.CW)

    def _cell_at(self, x, y):
        y += self.canvas.canvasy(0)
        col, row = int(x // self.CW), int(y // self.CH)
        i = row * self._cols() + col
        return i if 0 <= col < self._cols() and 0 <= i < len(self.items) else None

    def _gap_at(self, x, y):
        y += self.canvas.canvasy(0)
        cols = self._cols()
        row = int(y // self.CH)
        col = int(round(x / self.CW))
        g = min(max(row * cols + col, 0), len(self.items))
        return g

    # ---- drawing ----
    def draw(self):
        c = self.canvas
        c.delete("all")
        cols = self._cols()
        for i, it in enumerate(self.items):
            x = (i % cols) * self.CW + 8
            y = (i // cols) * self.CH + 8
            selected = it["selected"] if self.multi else (i == self.sel)
            bg = M3["primaryContainer"] if selected else M3["surface"]
            rr(c, x, y, x + self.CW - 16, y + self.CH - 14, 14, fill=bg,
               outline=M3["primary"] if selected else M3["outlineVariant"],
               width=2 if selected else 1)
            c.create_image(x + (self.CW - 16) // 2, y + 10 + THUMB[1] // 2,
                           image=it["photo"])
            c.create_text(x + (self.CW - 16) // 2, y + THUMB[1] + 24,
                          text=it["text"], font=(FONT_FAM, 8),
                          fill=M3["onSurfaceVariant"])
            if self.multi and selected:
                c.create_oval(x + 8, y + 8, x + 26, y + 26, fill=M3["primary"], outline="")
                c.create_text(x + 17, y + 17, text="✓", fill="white", font=(FONT_FAM, 9, "bold"))
        rows = (len(self.items) + cols - 1) // cols
        c.configure(scrollregion=(0, 0, cols * self.CW, rows * self.CH + 16))

    # ---- interaction ----
    def _press(self, e):
        self.press_i = self._cell_at(e.x, e.y)
        self.press_xy = (e.x, e.y)
        self.dragging = False

    def _motion(self, e):
        if self.press_i is None or not self.reorder:
            return
        if not self.dragging:
            dx = abs(e.x - self.press_xy[0]); dy = abs(e.y - self.press_xy[1])
            if dx + dy < 8:
                return
            self.dragging = True
        g = self._gap_at(e.x, e.y)
        cols = self._cols()
        x = (g % cols) * self.CW + 2
        y = (g // cols) * self.CH + 8
        if g and g % cols == 0 and g >= len(self.items):
            x = ((g - 1) % cols + 1) * self.CW + 2
            y = ((g - 1) // cols) * self.CH + 8
        if self.marker:
            self.canvas.delete(self.marker)
        self.marker = self.canvas.create_line(x, y, x, y + self.CH - 16,
                                              fill=M3["primary"], width=4, capstyle="round")

    def _release(self, e):
        if self.marker:
            self.canvas.delete(self.marker); self.marker = None
        i = self.press_i
        self.press_i = None
        if i is None:
            return
        if self.dragging:
            g = self._gap_at(e.x, e.y)
            it = self.items.pop(i)
            if g > i:
                g -= 1
            self.items.insert(g, it)
            if not self.multi:
                self.sel = g
            self.dragging = False
            self.draw(); self._changed()
        else:
            if self.multi:
                self.items[i]["selected"] = not self.items[i]["selected"]
            else:
                self.sel = None if self.sel == i else i
            self.draw(); self._changed()


def page_photo(doc, pno, zoom=0.22):
    pix = doc[pno].get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    img.thumbnail(THUMB)
    return ImageTk.PhotoImage(img)


# ------------------------------------------------------------------ preview
class PagePreview(tk.Frame):
    def __init__(self, master, height=470, compact=False):
        super().__init__(master, bg=M3["surfaceContainer"])
        nav = tk.Frame(self, bg=M3["surfaceContainer"])
        nav.pack(fill="x")
        if not compact:
            MButton(nav, "◀", kind="text", command=lambda: self.goto(-1), pad=10).pack(side="left")
            self.lbl = tk.Label(nav, text="–", bg=M3["surfaceContainer"],
                                fg=M3["onSurfaceVariant"], font=(FONT_FAM, 9))
            self.lbl.pack(side="left", padx=4)
            MButton(nav, "▶", kind="text", command=lambda: self.goto(1), pad=10).pack(side="left")
        else:
            self.lbl = tk.Label(nav, text="–", bg=M3["surfaceContainer"],
                                fg=M3["onSurfaceVariant"], font=(FONT_FAM, 9))
            self.lbl.pack(side="left", padx=4)
        self.canvas = tk.Canvas(self, bg="#E6E0E9", height=height, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, pady=(4, 0))
        self.doc = None
        self.page_no = 0
        self.zoom = 1.0
        self.off = (0, 0)
        self.photo = None
        self.canvas.bind("<Configure>", lambda e: self.render())

    def load(self, doc):
        self.doc, self.page_no = doc, 0
        self.render()

    def goto(self, d):
        if self.doc and 0 <= self.page_no + d < len(self.doc):
            self.page_no += d
            self.render()

    def render(self):
        self.canvas.delete("all")
        if not self.doc:
            return
        pg = self.doc[self.page_no]
        cw = max(self.canvas.winfo_width(), 180)
        ch = max(self.canvas.winfo_height(), 180)
        r = pg.rect
        self.zoom = min((cw - 16) / r.width, (ch - 16) / r.height)
        pix = pg.get_pixmap(matrix=fitz.Matrix(self.zoom, self.zoom))
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        self.photo = ImageTk.PhotoImage(img)
        self.off = ((cw - pix.width) // 2, (ch - pix.height) // 2)
        self.canvas.create_image(*self.off, image=self.photo, anchor="nw")
        self.lbl.config(text=f"Page {self.page_no + 1} / {len(self.doc)}")
        self.after_render()

    def after_render(self):
        pass

    def to_pdf(self, x, y):
        return (x - self.off[0]) / self.zoom, (y - self.off[1]) / self.zoom

    def to_canvas(self, px, py):
        return px * self.zoom + self.off[0], py * self.zoom + self.off[1]


# ------------------------------------------------------------------ Tool base
class Tool(tk.Frame):
    TITLE, DESC = "", ""
    DROP = None          # set of extensions accepted via drag&drop

    def __init__(self, master):
        super().__init__(master, bg=M3["surface"])
        head = tk.Frame(self, bg=M3["surface"])
        head.pack(fill="x", padx=22, pady=(16, 4))
        tk.Label(head, text=self.TITLE, bg=M3["surface"], fg=M3["onSurface"],
                 font=(FONT_FAM, 17, "bold")).pack(anchor="w")
        if self.DESC:
            tk.Label(head, text=self.DESC, bg=M3["surface"], fg=M3["onSurfaceVariant"],
                     font=(FONT_FAM, 9), wraplength=760, justify="left").pack(anchor="w")
        self.body = tk.Frame(self, bg=M3["surface"])
        self.body.pack(fill="both", expand=True, padx=22, pady=8)
        self.build(self.body)

    def build(self, b): ...
    def accept_files(self, paths): ...


def bar(parent):
    f = tk.Frame(parent, bg=M3["surface"])
    f.pack(fill="x", pady=(0, 8))
    return f


def cardf(parent, fill="x", expand=False):
    outer = tk.Frame(parent, bg=M3["surfaceContainer"])
    outer.pack(fill=fill, expand=expand, pady=4)
    inner = tk.Frame(outer, bg=M3["surfaceContainer"])
    inner.pack(fill="both", expand=True, padx=14, pady=12)
    return inner


class FileRow(tk.Frame):
    def __init__(self, master, label="Choose PDF", filetypes=None, on_pick=None):
        super().__init__(master, bg=master["bg"])
        self.path, self.on_pick = None, on_pick
        self.filetypes = filetypes or [("PDF", "*.pdf")]
        MButton(self, label, kind="tonal", command=self.pick).pack(side="left")
        self.lbl = tk.Label(self, text="nothing selected — or drop a file here",
                            bg=master["bg"], fg=M3["onSurfaceVariant"], font=(FONT_FAM, 9))
        self.lbl.pack(side="left", padx=10)

    def pick(self):
        p = filedialog.askopenfilename(title="Select file", filetypes=self.filetypes)
        if p:
            self.set(p)

    def set(self, p):
        self.path = p
        self.lbl.config(text=os.path.basename(p), fg=M3["onSurface"])
        if self.on_pick:
            self.on_pick(p)


# ============================================================== CONVERT
class ImagesToPdf(Tool):
    TITLE = "Images → PDF"
    DESC = "Add or drop images. Drag cards to reorder — the order shown is the page order."
    DROP = IMG_EXT

    def build(self, b):
        t = bar(b)
        MButton(t, "Add images", command=self.add).pack(side="left")
        MButton(t, "Remove selected", kind="text", command=lambda: self.grid.delete_selected()).pack(side="left", padx=4)
        MButton(t, "Clear", kind="text", command=lambda: self.grid.clear()).pack(side="left")
        MButton(t, "Create PDF", command=self.export).pack(side="right")
        self.grid = Grid(b, reorder=True, multi=True)
        self.grid.pack(fill="both", expand=True)

    def accept_files(self, paths):
        self._add(paths)

    def add(self):
        self._add(filedialog.askopenfilenames(title="Select images",
                  filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp")]))

    def _add(self, paths):
        for p in paths:
            try:
                with Image.open(p) as im:
                    im.thumbnail(THUMB)
                    ph = ImageTk.PhotoImage(im.convert("RGB"))
                nm = os.path.basename(p)
                self.grid.add(ph, nm[:16] + "…" if len(nm) > 17 else nm, p)
            except Exception as e:
                messagebox.showwarning("Skipped", f"{os.path.basename(p)}: {e}")
        self.grid.draw()

    def export(self):
        if not self.grid.items:
            return messagebox.showinfo("Empty", "Add images first.")
        out = save_pdf()
        if not out:
            return
        try:
            pages = [Image.open(it["meta"]).convert("RGB") for it in self.grid.items]
            pages[0].save(out, "PDF", save_all=True, append_images=pages[1:], resolution=150.0)
            for p in pages:
                p.close()
            done(f"PDF created ({len(pages)} pages):\n{out}")
        except Exception as e:
            fail(e)


class PdfToImages(Tool):
    TITLE = "PDF → Images"
    DESC = "Every page becomes a PNG."
    DROP = PDF_EXT

    def build(self, b):
        f = cardf(b)
        self.fr = FileRow(f); self.fr.pack(anchor="w", pady=3)
        row = tk.Frame(f, bg=f["bg"]); row.pack(anchor="w", pady=3)
        tk.Label(row, text="DPI:", bg=f["bg"], font=(FONT_FAM, 9)).pack(side="left")
        self.dpi = tk.IntVar(value=200)
        ttk.Spinbox(row, from_=72, to=600, increment=25, textvariable=self.dpi, width=6).pack(side="left", padx=6)
        MButton(f, "Convert", command=self.run).pack(anchor="w", pady=(8, 0))

    def accept_files(self, paths):
        self.fr.set(paths[0])

    def run(self):
        if not self.fr.path:
            return messagebox.showinfo("No PDF", "Choose a PDF.")
        outdir = filedialog.askdirectory(title="Output folder")
        if not outdir:
            return
        try:
            doc = open_doc(self.fr.path)
            base = os.path.splitext(os.path.basename(self.fr.path))[0]
            z = self.dpi.get() / 72
            for i, pg in enumerate(doc, 1):
                pg.get_pixmap(matrix=fitz.Matrix(z, z)).save(os.path.join(outdir, f"{base}_p{i:02d}.png"))
            n = len(doc); doc.close()
            done(f"{n} PNG file(s) → {outdir}")
        except Exception as e:
            fail(e)


class CompressImages(Tool):
    TITLE = "Compress Images"
    DESC = "Batch compress at three levels. Output JPEG; transparency flattened white."
    DROP = IMG_EXT
    LEVELS = {"Small (best quality)": (85, 2600), "Medium": (65, 1800),
              "High (smallest file)": (40, 1200)}

    def build(self, b):
        f = cardf(b)
        MButton(f, "Add images", kind="tonal", command=self.add).pack(anchor="w")
        self.lst = tk.Listbox(f, height=7, activestyle="none", font=(FONT_FAM, 9),
                              bg=M3["surface"], relief="flat")
        self.lst.pack(fill="x", pady=6)
        row = tk.Frame(f, bg=f["bg"]); row.pack(anchor="w")
        self.level = tk.StringVar(value="Medium")
        for n in self.LEVELS:
            ttk.Radiobutton(row, text=n, value=n, variable=self.level).pack(side="left", padx=6)
        MButton(f, "Compress", command=self.run).pack(anchor="w", pady=(10, 0))
        self.paths = []

    def accept_files(self, paths):
        for p in paths:
            self.paths.append(p); self.lst.insert("end", os.path.basename(p))

    def add(self):
        self.accept_files(filedialog.askopenfilenames(title="Images",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp")]))

    def run(self):
        if not self.paths:
            return messagebox.showinfo("Empty", "Add images first.")
        outdir = filedialog.askdirectory(title="Output folder")
        if not outdir:
            return
        q, mx = self.LEVELS[self.level.get()]
        a = z = 0
        try:
            for p in self.paths:
                im = Image.open(p)
                if im.mode in ("RGBA", "LA", "P"):
                    bg = Image.new("RGB", im.size, (255, 255, 255))
                    bg.paste(im.convert("RGBA"), mask=im.convert("RGBA").split()[-1])
                    im = bg
                else:
                    im = im.convert("RGB")
                if max(im.size) > mx:
                    im.thumbnail((mx, mx))
                out = os.path.join(outdir, os.path.splitext(os.path.basename(p))[0] + "_compressed.jpg")
                im.save(out, "JPEG", quality=q, optimize=True)
                a += os.path.getsize(p); z += os.path.getsize(out)
            done(f"{len(self.paths)} image(s): {human(a)} → {human(z)}\n{outdir}")
        except Exception as e:
            fail(e)


class PdfToWord(Tool):
    TITLE = "PDF → Word"
    DESC = "Convert to an editable .docx (best on text-based PDFs, not scans)."
    DROP = PDF_EXT

    def build(self, b):
        f = cardf(b)
        self.fr = FileRow(f); self.fr.pack(anchor="w", pady=3)
        MButton(f, "Convert to .docx", command=self.run).pack(anchor="w", pady=(8, 0))
        if not HAS_DOCX:
            tk.Label(f, text="pdf2docx not installed — run:  pip install pdf2docx",
                     bg=f["bg"], fg=M3["error"], font=(FONT_FAM, 9)).pack(anchor="w", pady=4)

    def accept_files(self, paths):
        self.fr.set(paths[0])

    def run(self):
        if not HAS_DOCX:
            return messagebox.showerror("Missing", "pip install pdf2docx")
        if not self.fr.path:
            return messagebox.showinfo("No PDF", "Choose a PDF.")
        out = filedialog.asksaveasfilename(defaultextension=".docx",
                                           filetypes=[("Word", "*.docx")])
        if not out:
            return
        try:
            cv = DocxConverter(self.fr.path)
            cv.convert(out); cv.close()
            done(f"Word file created:\n{out}")
        except Exception as e:
            fail(e)


class ExtractText(Tool):
    TITLE = "Extract Text"
    DESC = "Pull all text into a .txt file (for scans, use OCR instead)."
    DROP = PDF_EXT

    def build(self, b):
        f = cardf(b)
        self.fr = FileRow(f); self.fr.pack(anchor="w", pady=3)
        MButton(f, "Extract", command=self.run).pack(anchor="w", pady=(8, 0))

    def accept_files(self, paths):
        self.fr.set(paths[0])

    def run(self):
        if not self.fr.path:
            return messagebox.showinfo("No PDF", "Choose a PDF.")
        out = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Text", "*.txt")])
        if not out:
            return
        try:
            doc = open_doc(self.fr.path)
            with open(out, "w", encoding="utf-8") as fh:
                for i, pg in enumerate(doc, 1):
                    fh.write(f"----- Page {i} -----\n{pg.get_text()}\n")
            doc.close()
            done(f"Text saved:\n{out}")
        except Exception as e:
            fail(e)


class ExtractImages(Tool):
    TITLE = "Extract Images"
    DESC = "Save every embedded image in the PDF as its own file."
    DROP = PDF_EXT

    def build(self, b):
        f = cardf(b)
        self.fr = FileRow(f); self.fr.pack(anchor="w", pady=3)
        MButton(f, "Extract images", command=self.run).pack(anchor="w", pady=(8, 0))

    def accept_files(self, paths):
        self.fr.set(paths[0])

    def run(self):
        if not self.fr.path:
            return messagebox.showinfo("No PDF", "Choose a PDF.")
        outdir = filedialog.askdirectory(title="Output folder")
        if not outdir:
            return
        try:
            doc = open_doc(self.fr.path)
            seen, n = set(), 0
            base = os.path.splitext(os.path.basename(self.fr.path))[0]
            for pno in range(len(doc)):
                for info in doc.get_page_images(pno, full=True):
                    xref = info[0]
                    if xref in seen:
                        continue
                    seen.add(xref)
                    d = doc.extract_image(xref)
                    n += 1
                    with open(os.path.join(outdir, f"{base}_img{n:03d}.{d['ext']}"), "wb") as fh:
                        fh.write(d["image"])
            doc.close()
            done(f"{n} image(s) extracted → {outdir}" if n else "No embedded images found.")
        except Exception as e:
            fail(e)


# ============================================================== ORGANIZE
class MergePdf(Tool):
    TITLE = "Merge PDFs"
    DESC = ("Add or drop PDFs — every page appears as a card. Drag to rearrange pages "
            "freely across files, click to select & remove, then save.")
    DROP = PDF_EXT

    def build(self, b):
        t = bar(b)
        MButton(t, "Add PDFs", command=self.add).pack(side="left")
        MButton(t, "Remove selected", kind="text", command=lambda: self.grid.delete_selected()).pack(side="left", padx=4)
        MButton(t, "Clear", kind="text", command=self.clear).pack(side="left")
        MButton(t, "Save merged PDF", command=self.save).pack(side="right")
        self.grid = Grid(b, reorder=True, multi=True)
        self.grid.pack(fill="both", expand=True)
        self.docs = {}

    def accept_files(self, paths):
        for p in paths:
            try:
                if p not in self.docs:
                    self.docs[p] = open_doc(p)
                d = self.docs[p]
                short = os.path.basename(p)
                short = short[:10] + "…" if len(short) > 11 else short
                for i in range(len(d)):
                    self.grid.add(page_photo(d, i), f"{short} · p{i+1}", (p, i))
            except Exception as e:
                fail(e)
        self.grid.draw()

    def add(self):
        self.accept_files(filedialog.askopenfilenames(title="PDFs", filetypes=[("PDF", "*.pdf")]))

    def clear(self):
        for d in self.docs.values():
            d.close()
        self.docs = {}
        self.grid.clear()

    def save(self):
        if not self.grid.items:
            return messagebox.showinfo("Empty", "Add PDFs first.")
        out = save_pdf()
        if not out:
            return
        try:
            m = fitz.open()
            for it in self.grid.items:
                p, i = it["meta"]
                m.insert_pdf(self.docs[p], from_page=i, to_page=i)
            m.save(out); n = len(m); m.close()
            done(f"Merged {n} pages:\n{out}")
        except Exception as e:
            fail(e)


class PagePickTool(Tool):
    """Base: open pdf -> page cards -> click to pick pages -> act."""
    DROP = PDF_EXT
    BTN = "Go"
    MULTI = True

    def build(self, b):
        t = bar(b)
        MButton(t, "Open PDF", command=self.open_pdf).pack(side="left")
        MButton(t, "All", kind="text", command=lambda: self.mark(True)).pack(side="left", padx=(10, 0))
        MButton(t, "None", kind="text", command=lambda: self.mark(False)).pack(side="left")
        self.extra(t)
        MButton(t, self.BTN, command=self.run).pack(side="right")
        self.grid = Grid(b, reorder=False, multi=self.MULTI)
        self.grid.pack(fill="both", expand=True)
        self.doc, self.src = None, None

    def extra(self, t): ...

    def accept_files(self, paths):
        self.load(paths[0])

    def open_pdf(self):
        p = pick_pdf()
        if p:
            self.load(p)

    def load(self, p):
        try:
            if self.doc:
                self.doc.close()
            self.doc, self.src = open_doc(p), p
            self.grid.clear()
            for i in range(len(self.doc)):
                self.grid.add(page_photo(self.doc, i), f"page {i+1}", i)
            self.grid.draw()
        except Exception as e:
            fail(e)

    def mark(self, v):
        for it in self.grid.items:
            it["selected"] = v
        self.grid.draw()

    def picked(self):
        return [self.grid.items[i]["meta"] for i in self.grid.selected_indices()]


class SplitPdf(PagePickTool):
    TITLE = "Split PDF"
    DESC = "Click the pages you want, save them as a new PDF — or burst every page to its own file."
    BTN = "Save selection"

    def extra(self, t):
        MButton(t, "Burst all pages", kind="tonal", command=self.burst).pack(side="left", padx=10)

    def burst(self):
        if not self.doc:
            return messagebox.showinfo("No PDF", "Open a PDF.")
        outdir = filedialog.askdirectory(title="Output folder")
        if not outdir:
            return
        try:
            base = os.path.splitext(os.path.basename(self.src))[0]
            for i in range(len(self.doc)):
                part = fitz.open(); part.insert_pdf(self.doc, from_page=i, to_page=i)
                part.save(os.path.join(outdir, f"{base}_p{i+1:02d}.pdf")); part.close()
            done(f"{len(self.doc)} single-page PDFs → {outdir}")
        except Exception as e:
            fail(e)

    def run(self):
        idx = self.picked()
        if not self.doc or not idx:
            return messagebox.showinfo("Pick pages", "Open a PDF and click pages.")
        out = save_pdf()
        if not out:
            return
        try:
            nd = fitz.open(); nd.insert_pdf(self.doc)
            nd.select(sorted(idx)); nd.save(out); nd.close()
            done(f"{len(idx)} page(s) saved:\n{out}")
        except Exception as e:
            fail(e)


class RotatePdf(PagePickTool):
    TITLE = "Rotate"
    DESC = "Click pages (or All), pick an angle, save."
    BTN = "Rotate & save"

    def extra(self, t):
        self.angle = tk.IntVar(value=90)
        for a in (90, 180, 270):
            ttk.Radiobutton(t, text=f"{a}°", value=a, variable=self.angle).pack(side="left", padx=4)

    def run(self):
        idx = self.picked()
        if not self.doc or not idx:
            return messagebox.showinfo("Pick pages", "Open a PDF and click pages.")
        out = save_pdf()
        if not out:
            return
        try:
            nd = fitz.open(); nd.insert_pdf(self.doc)
            for i in idx:
                nd[i].set_rotation((nd[i].rotation + self.angle.get()) % 360)
            nd.save(out); nd.close()
            done(f"Rotated {len(idx)} page(s):\n{out}")
        except Exception as e:
            fail(e)


class DeletePages(PagePickTool):
    TITLE = "Delete Pages"
    DESC = "Click the pages to remove, save the rest."
    BTN = "Delete & save"

    def run(self):
        idx = self.picked()
        if not self.doc or not idx:
            return messagebox.showinfo("Pick pages", "Open a PDF and click pages.")
        if len(idx) >= len(self.doc):
            return messagebox.showinfo("Not allowed", "You can't delete every page.")
        out = save_pdf()
        if not out:
            return
        try:
            nd = fitz.open(); nd.insert_pdf(self.doc)
            nd.delete_pages(sorted(idx)); nd.save(out)
            n = len(nd); nd.close()
            done(f"Deleted {len(idx)}, {n} pages remain:\n{out}")
        except Exception as e:
            fail(e)


class ExtractPages(PagePickTool):
    TITLE = "Extract Pages"
    DESC = "Click pages to copy them into a new PDF (original untouched)."
    BTN = "Extract"

    def run(self):
        idx = self.picked()
        if not self.doc or not idx:
            return messagebox.showinfo("Pick pages", "Open a PDF and click pages.")
        out = save_pdf()
        if not out:
            return
        try:
            nd = fitz.open(); nd.insert_pdf(self.doc)
            nd.select(sorted(idx)); nd.save(out); nd.close()
            done(f"Extracted {len(idx)} page(s):\n{out}")
        except Exception as e:
            fail(e)


class OrganizePdf(Tool):
    TITLE = "Organize"
    DESC = "Drag pages into any order, click to select & delete, then save."
    DROP = PDF_EXT

    def build(self, b):
        t = bar(b)
        MButton(t, "Open PDF", command=self.open_pdf).pack(side="left")
        MButton(t, "Delete selected", kind="text", command=self.delete).pack(side="left", padx=6)
        MButton(t, "Save as", command=self.save).pack(side="right")
        self.grid = Grid(b, reorder=True, multi=True)
        self.grid.pack(fill="both", expand=True)
        self.doc = None

    def accept_files(self, paths):
        self.load(paths[0])

    def open_pdf(self):
        p = pick_pdf()
        if p:
            self.load(p)

    def load(self, p):
        try:
            if self.doc:
                self.doc.close()
            self.doc = open_doc(p)
            self.grid.clear()
            for i in range(len(self.doc)):
                self.grid.add(page_photo(self.doc, i), f"was p{i+1}", i)
            self.grid.draw()
        except Exception as e:
            fail(e)

    def delete(self):
        if len(self.grid.items) - len(self.grid.selected_indices()) < 1:
            return messagebox.showinfo("Not allowed", "Keep at least one page.")
        self.grid.delete_selected()

    def save(self):
        if not self.doc or not self.grid.items:
            return messagebox.showinfo("No PDF", "Open a PDF first.")
        out = save_pdf()
        if not out:
            return
        try:
            order = [it["meta"] for it in self.grid.items]
            nd = fitz.open(); nd.insert_pdf(self.doc)
            nd.select(order); nd.save(out); nd.close()
            done(f"Saved with new order ({len(order)} pages):\n{out}")
        except Exception as e:
            fail(e)


class InsertPages(Tool):
    TITLE = "Insert / Duplicate"
    DESC = "Select a page, then insert a blank page next to it or duplicate it. Save when happy."
    DROP = PDF_EXT

    def build(self, b):
        t = bar(b)
        MButton(t, "Open PDF", command=self.open_pdf).pack(side="left")
        MButton(t, "+ Blank after", kind="tonal", command=lambda: self.op("blank")).pack(side="left", padx=(10, 2))
        MButton(t, "Duplicate", kind="tonal", command=lambda: self.op("dup")).pack(side="left", padx=2)
        MButton(t, "Save as", command=self.save).pack(side="right")
        self.grid = Grid(b, reorder=False, multi=False)
        self.grid.pack(fill="both", expand=True)
        self.doc = None

    def accept_files(self, paths):
        self.load(paths[0])

    def open_pdf(self):
        p = pick_pdf()
        if p:
            self.load(p)

    def load(self, p):
        try:
            if self.doc:
                self.doc.close()
            self.doc = open_doc(p)
            self.refresh()
        except Exception as e:
            fail(e)

    def refresh(self, keep=None):
        self.grid.clear()
        for i in range(len(self.doc)):
            self.grid.add(page_photo(self.doc, i), f"page {i+1}", i)
        self.grid.sel = keep
        self.grid.draw()

    def op(self, kind):
        if not self.doc:
            return messagebox.showinfo("No PDF", "Open a PDF.")
        sel = self.grid.sel
        if sel is None:
            return messagebox.showinfo("Pick a page", "Click a page card first.")
        try:
            if kind == "blank":
                r = self.doc[sel].rect
                self.doc.new_page(pno=sel + 1, width=r.width, height=r.height)
            else:
                self.doc.fullcopy_page(sel, sel + 1)
            self.refresh(keep=sel)
        except Exception as e:
            fail(e)

    def save(self):
        if not self.doc:
            return messagebox.showinfo("No PDF", "Open a PDF.")
        out = save_pdf()
        if not out:
            return
        try:
            self.doc.save(out)
            done(f"Saved ({len(self.doc)} pages):\n{out}")
        except Exception as e:
            fail(e)


class CropPdf(Tool):
    TITLE = "Crop"
    DESC = "Drag a rectangle over the preview, then apply to this page or all pages."
    DROP = PDF_EXT

    def build(self, b):
        t = bar(b)
        MButton(t, "Open PDF", command=self.open_pdf).pack(side="left")
        MButton(t, "Reset box", kind="text", command=self.reset).pack(side="left", padx=6)
        MButton(t, "Apply to page", kind="tonal", command=lambda: self.apply(False)).pack(side="right", padx=4)
        MButton(t, "Apply to ALL & save", command=lambda: self.apply(True)).pack(side="right")
        self.pv = PagePreview(b)
        self.pv.after_render = self.draw_box
        self.pv.pack(fill="both", expand=True)
        self.pv.canvas.bind("<ButtonPress-1>", self.press)
        self.pv.canvas.bind("<B1-Motion>", self.drag)
        self.pv.canvas.bind("<ButtonRelease-1>", self.release)
        self.rect = None
        self.p0 = None
        self.src = None
        self.page_boxes = {}

    def accept_files(self, paths):
        self.load(paths[0])

    def open_pdf(self):
        p = pick_pdf()
        if p:
            self.load(p)

    def load(self, p):
        try:
            self.src = p
            self.pv.load(open_doc(p))
            self.rect = None
            self.page_boxes = {}
        except Exception as e:
            fail(e)

    def press(self, e):
        self.p0 = (e.x, e.y)

    def drag(self, e):
        if not self.p0:
            return
        self.pv.canvas.delete("crop")
        self.pv.canvas.create_rectangle(*self.p0, e.x, e.y, outline=M3["primary"],
                                        width=2, dash=(5, 3), tags="crop")

    def release(self, e):
        if not self.p0 or not self.pv.doc:
            return
        x0, y0 = self.p0
        self.p0 = None
        if abs(e.x - x0) < 8 or abs(e.y - y0) < 8:
            return
        a = self.pv.to_pdf(min(x0, e.x), min(y0, e.y))
        b_ = self.pv.to_pdf(max(x0, e.x), max(y0, e.y))
        self.rect = fitz.Rect(a, b_)
        self.draw_box()

    def draw_box(self):
        self.pv.canvas.delete("crop")
        if self.rect:
            a = self.pv.to_canvas(self.rect.x0, self.rect.y0)
            b_ = self.pv.to_canvas(self.rect.x1, self.rect.y1)
            self.pv.canvas.create_rectangle(*a, *b_, outline=M3["primary"], width=2,
                                            dash=(5, 3), tags="crop")

    def reset(self):
        self.rect = None
        self.pv.canvas.delete("crop")

    def apply(self, all_pages):
        if not self.pv.doc:
            return messagebox.showinfo("No PDF", "Open a PDF.")
        if not self.rect:
            return messagebox.showinfo("No box", "Drag a rectangle first.")
        try:
            doc = open_doc(self.src)
            pages = range(len(doc)) if all_pages else [self.pv.page_no]
            for i in pages:
                pg = doc[i]
                r = fitz.Rect(self.rect) & pg.rect
                if not r.is_empty:
                    pg.set_cropbox(r)
            if all_pages:
                out = save_pdf()
                if not out:
                    return
                doc.save(out); doc.close()
                done(f"Cropped all pages:\n{out}")
            else:
                self.page_boxes[self.pv.page_no] = fitz.Rect(self.rect)
                out = save_pdf(f"Save cropped PDF")
                if not out:
                    return
                doc.save(out); doc.close()
                done(f"Cropped page {self.pv.page_no + 1}:\n{out}")
        except Exception as e:
            fail(e)


# ============================================================== EDIT (kept from v1, restyled)
class WatermarkPdf(Tool):
    TITLE = "Watermark"
    DESC = "Semi-transparent text across every page."
    DROP = PDF_EXT

    def build(self, b):
        f = cardf(b)
        self.fr = FileRow(f); self.fr.pack(anchor="w", pady=3)
        row = tk.Frame(f, bg=f["bg"]); row.pack(anchor="w", pady=3)
        tk.Label(row, text="Text:", bg=f["bg"], font=(FONT_FAM, 9)).pack(side="left")
        self.txt = ttk.Entry(row, width=28); self.txt.insert(0, "CONFIDENTIAL")
        self.txt.pack(side="left", padx=6)
        row2 = tk.Frame(f, bg=f["bg"]); row2.pack(anchor="w", pady=3)
        tk.Label(row2, text="Size", bg=f["bg"], font=(FONT_FAM, 9)).pack(side="left")
        self.size = tk.IntVar(value=48)
        ttk.Spinbox(row2, from_=12, to=120, textvariable=self.size, width=5).pack(side="left", padx=6)
        tk.Label(row2, text="Opacity %", bg=f["bg"], font=(FONT_FAM, 9)).pack(side="left")
        self.op = tk.IntVar(value=22)
        ttk.Spinbox(row2, from_=5, to=100, textvariable=self.op, width=5).pack(side="left", padx=6)
        self.diag = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="Diagonal 45°", variable=self.diag).pack(anchor="w")
        MButton(f, "Apply watermark", command=self.run).pack(anchor="w", pady=(8, 0))

    def accept_files(self, paths):
        self.fr.set(paths[0])

    def run(self):
        if not self.fr.path:
            return messagebox.showinfo("No PDF", "Choose a PDF.")
        text = self.txt.get().strip()
        if not text:
            return messagebox.showinfo("No text", "Enter watermark text.")
        out = save_pdf()
        if not out:
            return
        try:
            doc = open_doc(self.fr.path)
            fs = self.size.get(); opac = max(.05, min(1, self.op.get() / 100))
            for pg in doc:
                r = pg.rect
                tw = fitz.get_text_length(text, fontsize=fs)
                pivot = fitz.Point(r.width / 2, r.height / 2)
                start = fitz.Point(pivot.x - tw / 2, pivot.y + fs / 3)
                morph = (pivot, fitz.Matrix(45)) if self.diag.get() else None
                pg.insert_text(start, text, fontsize=fs, color=(.55, .55, .55),
                               fill_opacity=opac, morph=morph, overlay=True)
            doc.save(out); doc.close()
            done(f"Watermark applied:\n{out}")
        except Exception as e:
            fail(e)


class PageNumbers(Tool):
    TITLE = "Page Numbers"
    DESC = "Number every page."
    DROP = PDF_EXT

    def build(self, b):
        f = cardf(b)
        self.fr = FileRow(f); self.fr.pack(anchor="w", pady=3)
        row = tk.Frame(f, bg=f["bg"]); row.pack(anchor="w", pady=3)
        self.pos = tk.StringVar(value="Bottom center")
        for p in ("Bottom center", "Bottom right", "Top right"):
            ttk.Radiobutton(row, text=p, value=p, variable=self.pos).pack(side="left", padx=5)
        row2 = tk.Frame(f, bg=f["bg"]); row2.pack(anchor="w", pady=3)
        tk.Label(row2, text="Start at", bg=f["bg"], font=(FONT_FAM, 9)).pack(side="left")
        self.start = tk.IntVar(value=1)
        ttk.Spinbox(row2, from_=1, to=9999, textvariable=self.start, width=6).pack(side="left", padx=6)
        tk.Label(row2, text="Size", bg=f["bg"], font=(FONT_FAM, 9)).pack(side="left")
        self.fs = tk.IntVar(value=11)
        ttk.Spinbox(row2, from_=7, to=24, textvariable=self.fs, width=5).pack(side="left", padx=6)
        MButton(f, "Add numbers", command=self.run).pack(anchor="w", pady=(8, 0))

    def accept_files(self, paths):
        self.fr.set(paths[0])

    def run(self):
        if not self.fr.path:
            return messagebox.showinfo("No PDF", "Choose a PDF.")
        out = save_pdf()
        if not out:
            return
        try:
            doc = open_doc(self.fr.path)
            fs = self.fs.get()
            for i, pg in enumerate(doc):
                n = str(self.start.get() + i)
                r = pg.rect
                w = fitz.get_text_length(n, fontsize=fs)
                pt = {"Bottom center": fitz.Point((r.width - w) / 2, r.height - 24),
                      "Bottom right": fitz.Point(r.width - w - 30, r.height - 24),
                      "Top right": fitz.Point(r.width - w - 30, 30)}[self.pos.get()]
                pg.insert_text(pt, n, fontsize=fs, color=(.2, .2, .2), overlay=True)
            doc.save(out); doc.close()
            done(f"Page numbers added:\n{out}")
        except Exception as e:
            fail(e)


class RedactPdf(Tool):
    TITLE = "Redact"
    DESC = ("Drag rectangles to black out content — true redaction, the data underneath "
            "is permanently removed on save.")
    DROP = PDF_EXT

    def build(self, b):
        t = bar(b)
        MButton(t, "Open PDF", command=self.open_pdf).pack(side="left")
        MButton(t, "Undo box", kind="text", command=self.undo).pack(side="left", padx=4)
        MButton(t, "Clear page", kind="text", command=self.clearp).pack(side="left")
        MButton(t, "Apply & save", command=self.apply).pack(side="right")
        self.pv = PagePreview(b)
        self.pv.after_render = self.draw_boxes
        self.pv.pack(fill="both", expand=True)
        self.pv.canvas.bind("<ButtonPress-1>", self.press)
        self.pv.canvas.bind("<B1-Motion>", self.drag)
        self.pv.canvas.bind("<ButtonRelease-1>", self.release)
        self.boxes = {}
        self.p0 = None
        self.src = None

    def accept_files(self, paths):
        p = paths[0]
        try:
            self.src = p
            self.pv.load(open_doc(p))
            self.boxes = {}
        except Exception as e:
            fail(e)

    def open_pdf(self):
        p = pick_pdf()
        if p:
            self.accept_files([p])

    def press(self, e):
        if self.pv.doc:
            self.p0 = (e.x, e.y)

    def drag(self, e):
        if not self.p0:
            return
        self.pv.canvas.delete("tmp")
        self.pv.canvas.create_rectangle(*self.p0, e.x, e.y, outline=M3["error"],
                                        width=2, tags="tmp")

    def release(self, e):
        if not self.p0:
            return
        x0, y0 = self.p0
        self.p0 = None
        self.pv.canvas.delete("tmp")
        if abs(e.x - x0) < 5 or abs(e.y - y0) < 5:
            return
        a = self.pv.to_pdf(min(x0, e.x), min(y0, e.y))
        b_ = self.pv.to_pdf(max(x0, e.x), max(y0, e.y))
        self.boxes.setdefault(self.pv.page_no, []).append(fitz.Rect(a, b_))
        self.draw_boxes()

    def draw_boxes(self):
        self.pv.canvas.delete("box")
        for r in self.boxes.get(self.pv.page_no, []):
            a = self.pv.to_canvas(r.x0, r.y0)
            b_ = self.pv.to_canvas(r.x1, r.y1)
            self.pv.canvas.create_rectangle(*a, *b_, fill="black", outline=M3["error"],
                                            tags="box")

    def undo(self):
        lst = self.boxes.get(self.pv.page_no, [])
        if lst:
            lst.pop()
            self.draw_boxes()

    def clearp(self):
        self.boxes.pop(self.pv.page_no, None)
        self.draw_boxes()

    def apply(self):
        if not self.pv.doc:
            return messagebox.showinfo("No PDF", "Open a PDF.")
        if not any(self.boxes.values()):
            return messagebox.showinfo("No boxes", "Drag at least one rectangle.")
        out = save_pdf()
        if not out:
            return
        try:
            doc = open_doc(self.src)
            for pno, rects in self.boxes.items():
                for r in rects:
                    doc[pno].add_redact_annot(r, fill=(0, 0, 0))
                doc[pno].apply_redactions()
            doc.save(out); doc.close()
            done(f"Redacted & saved:\n{out}")
        except Exception as e:
            fail(e)


class SignPdf(Tool):
    TITLE = "Signature"
    DESC = ("Load a signature PNG (transparent works best), click on the page to place, "
            "drag the width slider, save.")
    DROP = PDF_EXT | IMG_EXT

    def build(self, b):
        t = bar(b)
        MButton(t, "Open PDF", command=self.open_pdf).pack(side="left")
        MButton(t, "Load signature", kind="tonal", command=self.load_sig).pack(side="left", padx=6)
        tk.Label(t, text="Width", bg=M3["surface"], font=(FONT_FAM, 9)).pack(side="left", padx=(12, 2))
        self.w = tk.IntVar(value=140)
        ttk.Scale(t, from_=40, to=380, variable=self.w, length=140,
                  command=lambda e: self.mark()).pack(side="left")
        MButton(t, "Save signed PDF", command=self.save).pack(side="right")
        self.pv = PagePreview(b)
        self.pv.after_render = self.mark
        self.pv.pack(fill="both", expand=True)
        self.pv.canvas.bind("<Button-1>", self.place)
        self.sig_path = self.sig_ratio = None
        self.spot = {}
        self.sig_photo = None
        self.src = None

    def accept_files(self, paths):
        for p in paths:
            if os.path.splitext(p)[1].lower() == ".pdf":
                self.src = p
                try:
                    self.pv.load(open_doc(p)); self.spot = {}
                except Exception as e:
                    fail(e)
            else:
                self._set_sig(p)

    def open_pdf(self):
        p = pick_pdf()
        if p:
            self.accept_files([p])

    def load_sig(self):
        p = filedialog.askopenfilename(title="Signature image",
                                       filetypes=[("Images", "*.png *.jpg *.jpeg *.webp")])
        if p:
            self._set_sig(p)

    def _set_sig(self, p):
        try:
            with Image.open(p) as im:
                self.sig_ratio = im.height / im.width
            self.sig_path = p
            self.mark()
        except Exception as e:
            fail(e)

    def place(self, e):
        if not self.pv.doc:
            return
        if not self.sig_path:
            return messagebox.showinfo("No signature", "Load a signature image first.")
        self.spot[self.pv.page_no] = self.pv.to_pdf(e.x, e.y)
        self.mark()

    def mark(self):
        self.pv.canvas.delete("sig")
        pos = self.spot.get(self.pv.page_no)
        if not (pos and self.sig_path):
            return
        wpt = self.w.get(); hpt = wpt * self.sig_ratio
        cx, cy = self.pv.to_canvas(*pos)
        wpx, hpx = max(1, int(wpt * self.pv.zoom)), max(1, int(hpt * self.pv.zoom))
        try:
            with Image.open(self.sig_path) as im:
                self.sig_photo = ImageTk.PhotoImage(im.convert("RGBA").resize((wpx, hpx)))
            self.pv.canvas.create_image(cx, cy, image=self.sig_photo, tags="sig")
        except Exception:
            pass

    def save(self):
        if not self.pv.doc:
            return messagebox.showinfo("No PDF", "Open a PDF.")
        if not self.spot:
            return messagebox.showinfo("No position", "Click on the page first.")
        out = save_pdf()
        if not out:
            return
        try:
            with open(self.sig_path, "rb") as fh:
                sig = fh.read()
            doc = open_doc(self.src)
            wpt = self.w.get(); hpt = wpt * self.sig_ratio
            for pno, (px, py) in self.spot.items():
                doc[pno].insert_image(fitz.Rect(px - wpt/2, py - hpt/2, px + wpt/2, py + hpt/2),
                                      stream=sig, keep_proportion=True, overlay=True)
            doc.save(out); doc.close()
            done(f"Signature placed on {len(self.spot)} page(s):\n{out}")
        except Exception as e:
            fail(e)


class FormFiller(Tool):
    TITLE = "Form Filler"
    DESC = "Fill standard PDF form fields (text + checkboxes)."
    DROP = PDF_EXT

    def build(self, b):
        t = bar(b)
        MButton(t, "Open form PDF", command=self.open_pdf).pack(side="left")
        MButton(t, "Save filled PDF", command=self.save).pack(side="right")
        f = cardf(b, fill="both", expand=True)
        self.cv = SmoothCanvas(f, bg=f["bg"])
        vb = ttk.Scrollbar(f, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=vb.set)
        vb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        self.ff = tk.Frame(self.cv, bg=f["bg"])
        fid = self.cv.create_window((0, 0), window=self.ff, anchor="nw")
        self.ff.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(fid, width=e.width))
        self.vars = []
        self.src = None

    def accept_files(self, paths):
        self.load(paths[0])

    def open_pdf(self):
        p = pick_pdf("Select form PDF")
        if p:
            self.load(p)

    def load(self, p):
        try:
            doc = open_doc(p)
            for w in self.ff.winfo_children():
                w.destroy()
            self.vars = []
            for pno, pg in enumerate(doc):
                for wd in pg.widgets() or []:
                    name = wd.field_name or f"field{len(self.vars)}"
                    row = tk.Frame(self.ff, bg=self.ff["bg"])
                    row.pack(fill="x", pady=3, padx=4)
                    if wd.field_type == fitz.PDF_WIDGET_TYPE_TEXT:
                        var = tk.StringVar(value=wd.field_value or "")
                        tk.Label(row, text=f"{name} (p{pno+1})", width=26, anchor="w",
                                 bg=row["bg"], font=(FONT_FAM, 9)).pack(side="left")
                        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)
                        self.vars.append((pno, name, var, "text"))
                    elif wd.field_type == fitz.PDF_WIDGET_TYPE_CHECKBOX:
                        var = tk.BooleanVar(value=bool(wd.field_value))
                        ttk.Checkbutton(row, text=f"{name} (p{pno+1})", variable=var).pack(anchor="w")
                        self.vars.append((pno, name, var, "check"))
            doc.close()
            if self.vars:
                self.src = p
            else:
                messagebox.showinfo("No fields", "No fillable text/checkbox fields found.")
        except Exception as e:
            fail(e)

    def save(self):
        if not self.src:
            return messagebox.showinfo("No form", "Open a form PDF.")
        out = save_pdf()
        if not out:
            return
        try:
            doc = open_doc(self.src)
            vals = {(p, n): (v.get(), k) for p, n, v, k in self.vars}
            for pno, pg in enumerate(doc):
                for wd in pg.widgets() or []:
                    key = (pno, wd.field_name)
                    if key in vals:
                        val, kind = vals[key]
                        wd.field_value = bool(val) if kind == "check" else str(val)
                        wd.update()
            doc.save(out); doc.close()
            done(f"Form filled:\n{out}")
        except Exception as e:
            fail(e)


# ============================================================== TOOLS
class ComparePdf(Tool):
    TITLE = "Compare"
    DESC = "Open two PDFs side by side with synced page navigation."
    DROP = PDF_EXT

    def build(self, b):
        t = bar(b)
        MButton(t, "Open A", command=lambda: self.open_side(0)).pack(side="left")
        MButton(t, "Open B", kind="tonal", command=lambda: self.open_side(1)).pack(side="left", padx=6)
        MButton(t, "◀ Prev", kind="text", command=lambda: self.nav(-1)).pack(side="left", padx=(16, 0))
        MButton(t, "Next ▶", kind="text", command=lambda: self.nav(1)).pack(side="left")
        row = tk.Frame(b, bg=M3["surface"])
        row.pack(fill="both", expand=True)
        self.pvs = [PagePreview(row, compact=True), PagePreview(row, compact=True)]
        self.pvs[0].pack(side="left", fill="both", expand=True, padx=(0, 4))
        self.pvs[1].pack(side="left", fill="both", expand=True, padx=(4, 0))

    def accept_files(self, paths):
        for i, p in enumerate(paths[:2]):
            try:
                self.pvs[i].load(open_doc(p))
            except Exception as e:
                fail(e)

    def open_side(self, i):
        p = pick_pdf()
        if p:
            try:
                self.pvs[i].load(open_doc(p))
            except Exception as e:
                fail(e)

    def nav(self, d):
        for pv in self.pvs:
            pv.goto(d)


class OcrPdf(Tool):
    TITLE = "OCR"
    DESC = ("Make scanned PDFs searchable. Needs Tesseract-OCR installed "
            "(UB-Mannheim build on Windows) + pip install pytesseract.")
    DROP = PDF_EXT

    def build(self, b):
        f = cardf(b)
        self.fr = FileRow(f); self.fr.pack(anchor="w", pady=3)
        row = tk.Frame(f, bg=f["bg"]); row.pack(anchor="w", pady=3)
        tk.Label(row, text="Languages:", bg=f["bg"], font=(FONT_FAM, 9)).pack(side="left")
        self.lang = ttk.Entry(row, width=16)
        self.lang.insert(0, "eng+deu")
        self.lang.pack(side="left", padx=6)
        tk.Label(row, text="DPI:", bg=f["bg"], font=(FONT_FAM, 9)).pack(side="left")
        self.dpi = tk.IntVar(value=300)
        ttk.Spinbox(row, from_=150, to=600, increment=50, textvariable=self.dpi, width=6).pack(side="left", padx=6)
        MButton(f, "Run OCR → searchable PDF", command=self.run).pack(anchor="w", pady=(8, 0))
        self.status = tk.Label(f, text="", bg=f["bg"], fg=M3["onSurfaceVariant"], font=(FONT_FAM, 9))
        self.status.pack(anchor="w", pady=4)
        if not HAS_TESS:
            self.status.config(text="Tesseract not found — install it and pytesseract first.",
                               fg=M3["error"])

    def accept_files(self, paths):
        self.fr.set(paths[0])

    def run(self):
        if not HAS_TESS:
            return messagebox.showerror("Missing", "Install Tesseract-OCR + pytesseract first.")
        if not self.fr.path:
            return messagebox.showinfo("No PDF", "Choose a PDF.")
        out = save_pdf()
        if not out:
            return
        try:
            doc = open_doc(self.fr.path)
            z = self.dpi.get() / 72
            result = fitz.open()
            for i, pg in enumerate(doc, 1):
                self.status.config(text=f"OCR page {i}/{len(doc)}…")
                self.update_idletasks()
                pix = pg.get_pixmap(matrix=fitz.Matrix(z, z))
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                pdf_bytes = pytesseract.image_to_pdf_or_hocr(img, extension="pdf",
                                                             lang=self.lang.get().strip() or "eng")
                part = fitz.open("pdf", pdf_bytes)
                result.insert_pdf(part)
                part.close()
            result.save(out); result.close(); doc.close()
            self.status.config(text="")
            done(f"Searchable PDF saved:\n{out}")
        except Exception as e:
            fail(e)


# ============================================================== SECURE / COMPRESS
class ProtectPdf(Tool):
    TITLE = "Protect"
    DESC = "AES-256 password encryption."
    DROP = PDF_EXT

    def build(self, b):
        f = cardf(b)
        self.fr = FileRow(f); self.fr.pack(anchor="w", pady=3)
        row = tk.Frame(f, bg=f["bg"]); row.pack(anchor="w", pady=3)
        tk.Label(row, text="Password:", bg=f["bg"], font=(FONT_FAM, 9)).pack(side="left")
        self.pw = ttk.Entry(row, width=22, show="•"); self.pw.pack(side="left", padx=6)
        tk.Label(row, text="Repeat:", bg=f["bg"], font=(FONT_FAM, 9)).pack(side="left")
        self.pw2 = ttk.Entry(row, width=22, show="•"); self.pw2.pack(side="left", padx=6)
        MButton(f, "Protect", command=self.run).pack(anchor="w", pady=(8, 0))

    def accept_files(self, paths):
        self.fr.set(paths[0])

    def run(self):
        if not self.fr.path:
            return messagebox.showinfo("No PDF", "Choose a PDF.")
        if not self.pw.get() or self.pw.get() != self.pw2.get():
            return messagebox.showinfo("Password", "Passwords empty or don't match.")
        out = save_pdf()
        if not out:
            return
        try:
            doc = open_doc(self.fr.path)
            doc.save(out, encryption=fitz.PDF_ENCRYPT_AES_256,
                     user_pw=self.pw.get(), owner_pw=self.pw.get())
            doc.close()
            done(f"Protected:\n{out}")
        except Exception as e:
            fail(e)


class UnlockPdf(Tool):
    TITLE = "Unlock"
    DESC = "Open a protected PDF with its password, save an unlocked copy."
    DROP = PDF_EXT

    def build(self, b):
        f = cardf(b)
        self.fr = FileRow(f); self.fr.pack(anchor="w", pady=3)
        MButton(f, "Unlock & save", command=self.run).pack(anchor="w", pady=(8, 0))

    def accept_files(self, paths):
        self.fr.set(paths[0])

    def run(self):
        if not self.fr.path:
            return messagebox.showinfo("No PDF", "Choose a PDF.")
        out = save_pdf()
        if not out:
            return
        try:
            doc = open_doc(self.fr.path)
            doc.save(out); doc.close()
            done(f"Unlocked copy:\n{out}")
        except Exception as e:
            fail(e)


class CompressPdf(Tool):
    TITLE = "Compress PDF"
    DESC = "Recompress images, subset fonts, strip unused objects."
    DROP = PDF_EXT
    LEVELS = {"Small (best quality)": dict(dpi_threshold=300, dpi_target=200, quality=80),
              "Medium": dict(dpi_threshold=150, dpi_target=120, quality=60),
              "High (smallest file)": dict(dpi_threshold=100, dpi_target=96, quality=35)}

    def build(self, b):
        f = cardf(b)
        self.fr = FileRow(f); self.fr.pack(anchor="w", pady=3)
        row = tk.Frame(f, bg=f["bg"]); row.pack(anchor="w", pady=3)
        self.level = tk.StringVar(value="Medium")
        for n in self.LEVELS:
            ttk.Radiobutton(row, text=n, value=n, variable=self.level).pack(side="left", padx=6)
        MButton(f, "Compress", command=self.run).pack(anchor="w", pady=(8, 0))

    def accept_files(self, paths):
        self.fr.set(paths[0])

    def run(self):
        if not self.fr.path:
            return messagebox.showinfo("No PDF", "Choose a PDF.")
        out = save_pdf()
        if not out:
            return
        try:
            src = os.path.getsize(self.fr.path)
            doc = open_doc(self.fr.path)
            try:
                doc.rewrite_images(**self.LEVELS[self.level.get()])
            except Exception:
                pass
            try:
                doc.subset_fonts()
            except Exception:
                pass
            doc.save(out, garbage=4, deflate=True, deflate_images=True, deflate_fonts=True)
            doc.close()
            new = os.path.getsize(out)
            done(f"{human(src)} → {human(new)}  ({100 - round(new / src * 100)}% smaller)\n{out}")
        except Exception as e:
            fail(e)


# ============================================================== icon & app
def make_icon(path=None):
    s = 256
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # M3 purple rounded square with subtle vertical gradient
    for y in range(s):
        t = y / s
        col = (int(0x67 + (0x4F - 0x67) * t), int(0x50 + (0x3D - 0x50) * t),
               int(0xA4 + (0x85 - 0xA4) * t), 255)
        d.line([(0, y), (s, y)], fill=col)
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, s - 1, s - 1], radius=58, fill=255)
    img.putalpha(mask)
    # white page with folded corner
    d = ImageDraw.Draw(img)
    px0, py0, px1, py1 = 70, 52, 186, 204
    fold = 34
    d.polygon([(px0, py0), (px1 - fold, py0), (px1, py0 + fold), (px1, py1), (px0, py1)],
              fill=(255, 255, 255, 255))
    d.polygon([(px1 - fold, py0), (px1, py0 + fold), (px1 - fold, py0 + fold)],
              fill=(0xEA, 0xDD, 0xFF, 255))
    # text lines
    for i, w in enumerate((72, 88, 60, 80)):
        y = 120 + i * 20
        d.rounded_rectangle([px0 + 16, y, px0 + 16 + w, y + 8], radius=4,
                            fill=(0x67, 0x50, 0xA4, 255))
    if path:
        img.save(path, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return img


SECTIONS = [
    ("CONVERT", [("Images → PDF", ImagesToPdf), ("PDF → Images", PdfToImages),
                 ("PDF → Word", PdfToWord), ("Extract Text", ExtractText),
                 ("Extract Images", ExtractImages), ("Compress Images", CompressImages)]),
    ("ORGANIZE", [("Merge", MergePdf), ("Organize", OrganizePdf), ("Split", SplitPdf),
                  ("Rotate", RotatePdf), ("Delete Pages", DeletePages),
                  ("Extract Pages", ExtractPages), ("Insert / Duplicate", InsertPages),
                  ("Crop", CropPdf)]),
    ("EDIT", [("Watermark", WatermarkPdf), ("Page Numbers", PageNumbers),
              ("Redact", RedactPdf), ("Signature", SignPdf), ("Form Filler", FormFiller)]),
    ("TOOLS", [("Compare", ComparePdf), ("OCR", OcrPdf)]),
    ("SECURE", [("Protect", ProtectPdf), ("Unlock", UnlockPdf)]),
    ("COMPRESS", [("Compress PDF", CompressPdf)]),
]


class App(BaseTk):
    def __init__(self):
        super().__init__()
        global APP, FONT_FAM
        APP = self
        self.title("PDF Studio")
        self.geometry("1180x740")
        self.minsize(940, 620)
        self.configure(bg=M3["surface"])
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", font=(FONT_FAM, 9), background=M3["surfaceContainer"])
        s.configure("TCheckbutton", background=M3["surfaceContainer"])
        s.configure("TRadiobutton", background=M3["surfaceContainer"])
        s.configure("TEntry", padding=5)
        s.configure("TSpinbox", padding=4)
        s.configure("Vertical.TScrollbar", background=M3["surfaceContainerHigh"],
                    troughcolor=M3["surfaceContainer"], borderwidth=0, arrowsize=12)

        # icon
        try:
            self._icon = ImageTk.PhotoImage(make_icon())
            self.iconphoto(True, self._icon)
        except Exception:
            pass

        # stats
        self.count = 0
        try:
            with open(STATS_FILE) as fh:
                self.count = int(json.load(fh).get("count", 0))
        except Exception:
            pass

        # ---- sidebar (scrollable) ----
        side = tk.Frame(self, bg=M3["surfaceContainer"], width=222)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Label(side, text="PDF Studio", bg=M3["surfaceContainer"], fg=M3["onSurface"],
                 font=(FONT_FAM, 15, "bold"), pady=14).pack(fill="x")

        self.counter = tk.Label(side, text="", bg=M3["surfaceContainer"],
                                fg=M3["primary"], font=(FONT_FAM, 9, "bold"))
        self.counter.pack(side="bottom", fill="x", pady=10)
        self._counter_text()

        self.nav_canvas = SmoothCanvas(side, bg=M3["surfaceContainer"], width=222)
        self.nav_canvas.pack(fill="both", expand=True)
        self.nav = tk.Frame(self.nav_canvas, bg=M3["surfaceContainer"])
        nid = self.nav_canvas.create_window((0, 0), window=self.nav, anchor="nw", width=222)
        self.nav.bind("<Configure>",
                      lambda e: self.nav_canvas.configure(scrollregion=self.nav_canvas.bbox("all")))

        self.container = tk.Frame(self, bg=M3["surface"])
        self.container.pack(side="left", fill="both", expand=True)

        self.frames, self.pills = {}, {}
        self.current = None
        for section, tools in SECTIONS:
            tk.Label(self.nav, text=section, bg=M3["surfaceContainer"],
                     fg=M3["onSurfaceVariant"], font=(FONT_FAM, 7, "bold"),
                     anchor="w", padx=18, pady=5).pack(fill="x")
            for name, cls in tools:
                self._pill(name)
                self.frames[name] = (cls, None)

        # global drag & drop
        if HAS_DND:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._drop)

        self.show("Images → PDF")

    # ---- nav pill (M3 style: full-round highlight, hover/press states) ----
    def _pill(self, name):
        c = tk.Canvas(self.nav, height=38, bg=M3["surfaceContainer"], highlightthickness=0)
        c.pack(fill="x", padx=10, pady=1)
        def draw(state):
            c.delete("all")
            bg = {"idle": M3["surfaceContainer"], "hover": M3["hover"],
                  "press": M3["pressed"], "active": M3["secondaryContainer"]}[state]
            if state != "idle":
                rr(c, 2, 2, c.winfo_width() - 2 or 198, 36, 17, fill=bg, outline="")
            c.create_text(20, 19, text=name, anchor="w", font=(FONT_FAM, 10),
                          fill=M3["onSecondaryContainer"] if state == "active" else M3["onSurfaceVariant"])
        c.draw = draw
        draw("idle")
        c.bind("<Configure>", lambda e: draw("active" if self.current == name else "idle"))
        c.bind("<Enter>", lambda e: draw("hover") if self.current != name else None)
        c.bind("<Leave>", lambda e: draw("active" if self.current == name else "idle"))
        c.bind("<ButtonPress-1>", lambda e: draw("press"))
        c.bind("<ButtonRelease-1>", lambda e: self.show(name))
        self.pills[name] = c

    def show(self, name):
        cls, frame = self.frames[name]
        if frame is None:
            frame = cls(self.container)
            self.frames[name] = (cls, frame)
        if self.current:
            _, old = self.frames[self.current]
            if old:
                old.pack_forget()
            self.pills[self.current].draw("idle")
        frame.pack(fill="both", expand=True)
        self.current = name
        self.pills[name].draw("active")

    # ---- dnd routing ----
    def _drop(self, event):
        _, frame = self.frames[self.current]
        if not frame or not frame.DROP:
            return
        paths = dnd_paths(event, frame.DROP)
        if paths:
            frame.accept_files(paths)

    # ---- fun counter ----
    def _counter_text(self):
        emoji = "🎉" if self.count and self.count % 25 == 0 else "📄"
        self.counter.config(text=f"{emoji}  {self.count} PDFs processed")

    def bump(self):
        self.count += 1
        try:
            with open(STATS_FILE, "w") as fh:
                json.dump({"count": self.count}, fh)
        except Exception:
            pass
        self._counter_text()


if __name__ == "__main__":
    _boot = tk.Tk(); _boot.withdraw()
    FONT_FAM = pick_font()
    _boot.destroy()
    App().mainloop()
else:
    FONT_FAM = "Segoe UI"