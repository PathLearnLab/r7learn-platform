"""Which application saved an OOXML file (docProps/app.xml). A soft signal only: the field is trivially editable."""
import re
import zipfile
from xml.etree import ElementTree

_R7_PATTERN = re.compile(r"(r7|р7|onlyoffice)", re.IGNORECASE)
MAX_UNCOMPRESSED = 200 * 1024 * 1024


def check_zip_safe(path: str) -> None:
    """Reject zip bombs and non-zip files before any parser opens them."""
    if not zipfile.is_zipfile(path):
        raise ValueError("Файл повреждён или не является документом Office (.docx/.xlsx)")
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_UNCOMPRESSED:
            raise ValueError("Файл слишком большой после распаковки")


def produced_by(path: str) -> dict:
    app, version = None, None
    try:
        with zipfile.ZipFile(path) as z:
            root = ElementTree.fromstring(z.read("docProps/app.xml"))
        for el in root:
            tag = el.tag.split("}")[-1]
            if tag == "Application":
                app = (el.text or "").strip() or None
            elif tag == "AppVersion":
                version = (el.text or "").strip() or None
    except Exception:
        pass
    return {"application": app, "version": version, "r7Office": bool(app and _R7_PATTERN.search(app))}
