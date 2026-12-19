import pymupdf
from PySide6.QtGui import QColor, QImage

from pdfviewer.document import Document
from tests.conftest import press


def pictures_pdf(path):
    """Page 1: a red picture on white. Page 2: a scan (a picture covering the
    page). Page 3: page 1 turned a quarter."""
    red = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), False)
    red.set_rect(red.irect, (255, 0, 0))
    gray = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), False)
    gray.set_rect(gray.irect, (230, 230, 230))
    pdf = pymupdf.open()
    for i in range(3):
        page = pdf.new_page(width=200, height=300)
        if i == 1:
            page.insert_image(page.rect, pixmap=gray)
        else:
            page.insert_image(pymupdf.Rect(20, 40, 120, 90), pixmap=red)
        if i == 2:
            page.set_rotation(90)
    pdf.save(path)


def color(tile, x, y):
    x0, y0, image = tile
    return QColor(image.pixel(x - x0, y - y0)).getRgb()[:3]


def test_dark_modes(tmp_path):
    pictures_pdf(tmp_path / "pictures.pdf")
    document = Document(str(tmp_path / "pictures.pdf"))
    whole = (0, 0, 300, 300)
    assert color(document.render(0, 1, whole), 70, 60) == (255, 0, 0)
    flat = document.render(0, 1, whole, "flat")
    assert color(flat, 5, 5) == (0, 0, 0) and color(flat, 70, 60) == (0, 255, 255)
    smart = document.render(0, 1, whole, "smart")
    assert color(smart, 5, 5) == (0, 0, 0) and color(smart, 70, 60) == (255, 0, 0)
    assert color(document.render(1, 1, whole, "smart"), 100, 100) == (25, 25, 25)  # scans are inverted
    # A turned page: the picture sits at x 210..260, y 20..120 once turned.
    turned = document.render(2, 1, whole, "smart")
    assert color(turned, 235, 70) == (255, 0, 0) and color(turned, 150, 70) == (0, 0, 0)
    # A tile cut out of the middle still finds its part of the picture.
    assert color(document.render(0, 2, (50, 50, 100, 100), "smart"), 140, 120) == (255, 0, 0)


def test_dark_mode_key_and_background(window, files, tmp_path):
    window.open_file(str(files / "mixed.pdf"))
    press(window.view, "I")
    assert window.view.dark == "smart" and window.settings["dark_mode"]
    assert window.actions["dark_mode"].isChecked()
    window.set_setting("smart_dark", False)
    assert window.view.dark == "flat"
    press(window.view, "I")
    assert window.view.dark is None

    picture = QImage(300, 200, QImage.Format.Format_RGB32)
    picture.fill(QColor("orange"))
    picture.save(str(tmp_path / "wall.png"))
    window.set_setting("background_image", str(tmp_path / "wall.png"))
    assert window.view.wallpaper.size().toTuple() == (300, 200)
    window.set_setting("background_blur", 10)
    blurred = window.view.wallpaper
    assert blurred.size().toTuple() == (300, 200)
    assert all(abs(a - b) <= 1 for a, b in zip(QColor(blurred.pixel(0, 0)).getRgb(), QColor("orange").getRgb()))  # no dark rim
    window.set_setting("background_image", str(tmp_path / "missing.png"))
    assert window.view.wallpaper is None
