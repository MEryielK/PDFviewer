# PyInstaller recipe for the single-file app: `pyinstaller pdfviewer.spec`.
# On Windows this makes dist/PDFviewer.exe (on Linux or macOS, that system's binary).


def used(entry):
    """Leave out files the viewer never touches, which would otherwise more than
    double the size and the start-up time of the single-file app."""
    name = entry[0].replace("\\", "/")
    return not (
        name.startswith(("pymupdf/layout/", "pymupdf/mupdf-devel/"))  # AI layout models, C headers
        or (name.startswith("PySide6/") and "/translations/" in name)  # no translator is installed
        or name.endswith("opengl32sw.dll")  # software OpenGL; pages are drawn without OpenGL
    )


a = Analysis(["pdfviewer/__main__.py"], pathex=["."])
a.binaries = [b for b in a.binaries if used(b)]
a.datas = [d for d in a.datas if used(d)]

exe = EXE(
    PYZ(a.pure),
    a.scripts,
    a.binaries,
    a.datas,
    name="PDFviewer",
    console=False,  # a GUI app: no console window behind it
    upx=False,
)
