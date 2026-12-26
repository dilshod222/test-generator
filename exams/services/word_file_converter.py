"""Eski .doc fayllarni .docx ko'rinishiga aylantirish uchun yordamchilar."""
import os
import platform
import shutil
import subprocess
import tempfile

from django.core.files.base import ContentFile


def ensure_word_file(uploaded_file, field_label="Word fayl"):
    if not uploaded_file:
        raise ValueError(f"{field_label} yuklanmadi.")
    extension = os.path.splitext(uploaded_file.name)[1].lower()
    if extension not in {".doc", ".docx"}:
        raise ValueError(f"{field_label} .doc yoki .docx formatda bo'lishi kerak.")


def ensure_test_source_file(uploaded_file, field_label="Test fayli"):
    if not uploaded_file:
        raise ValueError(f"{field_label} yuklanmadi.")
    extension = os.path.splitext(uploaded_file.name)[1].lower()
    if extension == ".pdf":
        return
    ensure_word_file(uploaded_file, field_label=field_label)


def _convert_with_word_com(input_path, output_path):
    word = document = None
    initialized = False
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        initialized = True
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        word.AutomationSecurity = 3
        document = word.Documents.Open(
            os.path.abspath(input_path),
            ConfirmConversions=False,
            ReadOnly=True,
            AddToRecentFiles=False,
            Visible=False,
        )
        document.SaveAs2(os.path.abspath(output_path), FileFormat=16)
        return os.path.isfile(output_path) and os.path.getsize(output_path) > 0
    except Exception:
        return False
    finally:
        if document is not None:
            try:
                document.Close(False)
            except Exception:
                pass
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass
        if initialized:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass


def _convert_with_powershell(input_path, output_path):
    if platform.system().lower() != "windows":
        return False
    script = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$word = $null
$document = $null
$saveChanges = 0
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $word.AutomationSecurity = 3
    $inputPath = [string]$env:WORD_DOC_INPUT
    $outputPath = [string]$env:WORD_DOC_OUTPUT
    $confirmConversions = $false
    $readOnly = $true
    $addToRecentFiles = $false
    $document = $word.Documents.Open([ref]$inputPath, [ref]$confirmConversions, [ref]$readOnly, [ref]$addToRecentFiles)
    $format = 16
    $document.SaveAs2([ref]$outputPath, [ref]$format)
} finally {
    if ($null -ne $document) { try { $document.Close([ref]$saveChanges) } catch {} }
    if ($null -ne $word) { try { $word.Quit([ref]$saveChanges) } catch {} }
}
"""
    env = os.environ.copy()
    env["WORD_DOC_INPUT"] = os.path.abspath(input_path)
    env["WORD_DOC_OUTPUT"] = os.path.abspath(output_path)
    for command in ("powershell.exe", "powershell"):
        if not shutil.which(command):
            continue
        try:
            subprocess.run(
                [command, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=120,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if os.path.isfile(output_path) and os.path.getsize(output_path) > 0:
                return True
        except Exception:
            continue
    return False


def _convert_with_libreoffice(input_path, output_path):
    candidates = [
        os.environ.get("LIBREOFFICE_PATH"),
        shutil.which("soffice"),
        shutil.which("libreoffice"),
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ]
    executable = next((item for item in candidates if item and os.path.isfile(item)), None)
    if not executable:
        return False
    try:
        from exams.services.office_queue import one_at_a_time
        with one_at_a_time():
            result = subprocess.run(
                [executable, "--headless", "--convert-to", "docx", "--outdir", os.path.dirname(output_path), input_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=120,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        return result.returncode == 0 and os.path.isfile(output_path) and os.path.getsize(output_path) > 0
    except Exception:
        return False


def convert_doc_to_docx(input_path, output_path):
    if _convert_with_word_com(input_path, output_path):
        return output_path
    if _convert_with_powershell(input_path, output_path):
        return output_path
    if _convert_with_libreoffice(input_path, output_path):
        return output_path
    raise ValueError(
        "Eski .doc faylini o'qib bo'lmadi. Kompyuterda Microsoft Word yoki LibreOffice bo'lishi kerak. "
        "Faylni Word orqali .docx formatida saqlab, qayta yuklash ham mumkin."
    )


def save_uploaded_word_to_temp(uploaded_file, temp_dir, index=1, field_label="Word fayl"):
    ensure_word_file(uploaded_file, field_label=field_label)
    safe_name = os.path.basename(uploaded_file.name).replace(" ", "_")
    source_path = os.path.join(temp_dir, f"base_{index}_{safe_name}")
    with open(source_path, "wb") as output:
        for chunk in uploaded_file.chunks():
            output.write(chunk)
    try:
        uploaded_file.seek(0)
    except Exception:
        pass
    if os.path.splitext(source_path)[1].lower() == ".doc":
        output_path = os.path.splitext(source_path)[0] + ".docx"
        return convert_doc_to_docx(source_path, output_path)
    return source_path


def prepare_uploaded_word_file(uploaded_file, field_label="Word fayl"):
    ensure_word_file(uploaded_file, field_label=field_label)
    with tempfile.TemporaryDirectory(prefix="word_upload_") as temp_dir:
        path = save_uploaded_word_to_temp(uploaded_file, temp_dir, field_label=field_label)
        with open(path, "rb") as source:
            content = source.read()
    name = os.path.splitext(os.path.basename(uploaded_file.name))[0] + ".docx"
    return ContentFile(content, name=name)


def prepare_uploaded_test_file(uploaded_file, field_label="Test fayli"):
    ensure_test_source_file(uploaded_file, field_label=field_label)
    if os.path.splitext(uploaded_file.name)[1].lower() != ".pdf":
        return prepare_uploaded_word_file(uploaded_file, field_label=field_label)
    content = uploaded_file.read()
    try:
        uploaded_file.seek(0)
    except Exception:
        pass
    return ContentFile(content, name=os.path.basename(uploaded_file.name))


def save_uploaded_test_file_to_temp(uploaded_file, temp_dir, index=1, field_label="Test fayli"):
    ensure_test_source_file(uploaded_file, field_label=field_label)
    if os.path.splitext(uploaded_file.name)[1].lower() != ".pdf":
        return save_uploaded_word_to_temp(uploaded_file, temp_dir, index=index, field_label=field_label)
    safe_name = os.path.basename(uploaded_file.name).replace(" ", "_")
    source_path = os.path.join(temp_dir, f"base_{index}_{safe_name}")
    with open(source_path, "wb") as output:
        for chunk in uploaded_file.chunks():
            output.write(chunk)
    try:
        uploaded_file.seek(0)
    except Exception:
        pass
    return source_path
