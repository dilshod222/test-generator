import random
import shutil
import subprocess
import tempfile
from pathlib import Path


def build_test_bank_question_sets(questions, count, size):
    if size > len(questions):
        raise ValueError("Savollar soni originaldagi savollardan oshmasligi kerak.")
    return [random.sample(questions, size) for _ in range(count)]


def convert_docx_items_to_pdf_bytes(items):
    executable = shutil.which("libreoffice") or shutil.which("soffice")
    if not executable:
        return {}, "PDF uchun LibreOffice kerak."
    with tempfile.TemporaryDirectory(prefix="mini-pdf-") as directory:
        root = Path(directory)
        output = root / "pdf"
        output.mkdir()
        paths = []
        for index, item in enumerate(items):
            path = root / f"variant_{index}.docx"
            path.write_bytes(item["docx_bytes"])
            paths.append(str(path))
        profile = (root / "profile").as_uri()
        result = subprocess.run([executable, f"-env:UserInstallation={profile}", "--headless",
                                 "--convert-to", "pdf", "--outdir", str(output), *paths],
                                capture_output=True, timeout=120, check=False)
        pdfs = {}
        for index, item in enumerate(items):
            path = output / f"variant_{index}.pdf"
            if path.is_file():
                pdfs[item["key"]] = path.read_bytes()
        return pdfs, str(result.returncode)
