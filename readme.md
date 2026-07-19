# PDF Studio 📄

A free, offline, all-in-one PDF toolkit for Windows - everything the popular PDF websites do, without uploading your documents anywhere.

![Material 3 styled desktop app](pdfstudio.ico)

## Why?

Uploading sensitive documents to a random is bad.

## What?

**Convert**
- **Images to PDF** - drop images, drag the cards into order, export
- **PDF to Images** - every page as PNG, DPI of your choice
- **PDF to Word** - editable .docx (text-based PDFs)
- **Extract Text** - all text into a .txt
- **Extract Images** - pull every embedded image out of a PDF
- **Compress Images** - batch, three levels (Small / Medium / High)

**Organize**
- **Merge** - drop multiple PDFs; every page becomes a card you can freely rearrange *across files* before saving
- **Organize** - reorder or delete pages of one PDF by dragging
- **Split** - click the pages you want (visual picker), or burst every page to its own file
- **Rotate / Delete / Extract pages** - all with the visual page picker, no typing "1-3,5"
- **Insert / Duplicate** - add blank pages or duplicate existing ones
- **Crop** - drag a rectangle on the live preview, apply to one page or all

**Edit**
- **Watermark** - diagonal or flat text, size and opacity control
- **Page Numbers** - three positions, custom start
- **Redact** - drag black boxes on the preview; on save this is *true* redaction - the content underneath is permanently removed, not just covered
- **Signature** - load a PNG of your signature, click on the page where it goes, live preview, adjustable width
- **Form Filler** - fill standard PDF form fields (text + checkboxes)

**Tools**
- **Compare** - two PDFs side by side with synced page navigation
- **OCR** - turn scanned PDFs into searchable ones (English, German, Hindi, … any Tesseract language)

**Secure**
- **Protect** - AES-256 password encryption
- **Unlock** - save a password-free copy (you need the password)
- Every tool transparently opens protected PDFs - it simply asks for the password

**Compress**
- **Compress PDF** - three levels; recompresses images, subsets fonts, strips unused data

## How to run it

1. Install [Python 3.10+](https://www.python.org/downloads/) - tick **"Add python.exe to PATH"** during install.
2. Open Command Prompt and install the libraries (one time):

   ```
   pip install pillow pymupdf tkinterdnd2
   ```

3. Optional extras:

   ```
   pip install pdf2docx        # enables PDF to Word
   pip install pytesseract     # enables OCR (also install Tesseract-OCR:
                               # https://github.com/UB-Mannheim/tesseract/wiki)
   ```

4. Start the app:

   ```
   python pdf_studio.py
   ```

   (Or just double-click `pdf_studio.py`.)

The app runs fully offline. Nothing ever leaves your computer.

## Nice touches

- **Drag & drop** files onto any tool - PDFs and images are routed automatically
- **Draggable page cards** everywhere instead of up/down buttons or typed ranges
- **Google-style theming** - Material You baseline palette, Google Sans/Roboto when available (falls back to Segoe UI Variable on Windows)

## Honest limitations

- **PDF to Word** works best on digitally-created PDFs; scans should go through OCR first, and complex layouts won't be pixel-perfect (that's true of every converter).
- **Compress PDF** gains depend on the file: image-heavy scans shrink dramatically, lean text PDFs barely change.
- **Form Filler** covers text fields and checkboxes; exotic widgets (dropdowns, radio groups) aren't wired up yet.
- Editing *existing* text inside a PDF is not included - that genuinely requires a commercial-grade engine.

## Privacy

No network access, no telemetry, no accounts. The only file the app writes on its own is the little stats counter in your home folder.

*Vibe coded with LLM - it works, but test it, feel free to fork.*