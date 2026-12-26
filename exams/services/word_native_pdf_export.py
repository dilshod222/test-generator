"""Question-only DOCX copies and a Windows Word PDF conversion fallback."""
import base64
import json
import os
import platform
import subprocess
import tempfile
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from lxml import etree
from pypdf import PdfReader, PdfWriter

NS = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
      'wp': 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'}
W = '{' + NS['w'] + '}'


def valid_pdf(data):
    if not data or not data.startswith(b'%PDF-'):
        return False
    try:
        return bool(len(PdfReader(BytesIO(data)).pages))
    except Exception:
        return False


def remove_standalone_page_breaks(data):
    """Eski variantlardagi savollar orasiga qo‘yilgan sun’iy bet uzilishlarini olib tashlaydi."""
    with ZipFile(BytesIO(data)) as source:
        try:
            root = etree.fromstring(source.read('word/document.xml'))
        except (KeyError, etree.XMLSyntaxError):
            return data
        body = root.find(W + 'body')
        if body is None:
            return data
        changed = False
        for paragraph in list(body.findall(W + 'p')):
            breaks = paragraph.xpath('.//w:br[@w:type="page"]', namespaces=NS)
            if len(breaks) != 1:
                continue
            if paragraph.xpath('.//w:t | .//w:drawing | .//w:object | .//w:sectPr', namespaces=NS):
                continue
            if paragraph.xpath('.//w:br[not(@w:type="page")]', namespaces=NS):
                continue
            body.remove(paragraph)
            changed = True
        if not changed:
            return data
        replacement = etree.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True)
        output = BytesIO()
        with ZipFile(output, 'w', ZIP_DEFLATED) as target:
            for info in source.infolist():
                target.writestr(info, replacement if info.filename == 'word/document.xml' else source.read(info.filename))
        return output.getvalue()


def merge_question_pdfs(documents, pages_per_variant=None):
    """Merge rendered variants, reserving four pages for each when possible."""
    writer = PdfWriter()
    try:
        for number, data in documents:
            if not valid_pdf(data):
                raise ValueError(f"{number}-variant savollari PDFga aylantirilmadi.")
            reader = PdfReader(BytesIO(data))
            for page in reader.pages:
                writer.add_page(page)
            page_count = len(reader.pages)
            if pages_per_variant and page_count < pages_per_variant:
                last_page = reader.pages[-1]
                width = float(last_page.mediabox.width)
                height = float(last_page.mediabox.height)
                for _ in range(pages_per_variant - page_count):
                    writer.add_blank_page(width=width, height=height)
        if not len(writer.pages):
            raise ValueError("Birlashtirish uchun savollar PDFi topilmadi.")
        output = BytesIO()
        writer.write(output)
        return output.getvalue()
    finally:
        writer.close()


def make_print_variant_pdf(question_pdf, answer_sheet_pdf, number):
    """Two A4 question pages, the answer sheet, then a blank fourth page."""
    questions = PdfReader(BytesIO(question_pdf))
    sheets = PdfReader(BytesIO(answer_sheet_pdf))
    if not 1 <= len(questions.pages) <= 2:
        raise ValueError(
            f"{number}-variant savollari {len(questions.pages)} betga chiqdi. "
            "Javob varaqasini 3-betga joylash uchun savollar 2 betga sig‘ishi kerak."
        )
    if len(sheets.pages) != 1:
        raise ValueError(f"{number}-variant javob varaqasi bitta bet bo‘lishi kerak.")
    writer = PdfWriter()
    try:
        for page in questions.pages:
            writer.add_page(page)
        sheet = sheets.pages[0]
        width, height = float(sheet.mediabox.width), float(sheet.mediabox.height)
        if len(questions.pages) == 1:
            writer.add_blank_page(width=width, height=height)
        writer.add_page(sheet)
        writer.add_blank_page(width=width, height=height)
        output = BytesIO()
        writer.write(output)
        return output.getvalue()
    finally:
        writer.close()


def questions_only_docx(data):
    """Remove only the known generated final answer-sheet section.

    Never remove an arbitrary last picture: require the dedicated 0.5 cm,
    single-column section containing only one 19 cm answer-sheet drawing.
    Work on bytes, so saved variants and their order remain unchanged.
    """
    with ZipFile(BytesIO(data)) as source:
        root = etree.fromstring(source.read('word/document.xml'))
        body = root.find(W + 'body')
        sections = body.findall(W + 'sectPr')
        if not sections:
            return data
        final = sections[-1]
        margin = final.find(W + 'pgMar')
        columns = final.find(W + 'cols')
        if margin is None or columns is None or columns.get(W + 'num', '1') != '1':
            return data
        if any(not 270 <= int(margin.get(W + name, '0')) <= 295 for name in ('top', 'bottom', 'left', 'right')):
            return data
        children = list(body)
        boundaries = [(i, child.find('./' + W + 'pPr/' + W + 'sectPr'))
                      for i, child in enumerate(children) if child.tag == W + 'p']
        boundaries = [(i, section) for i, section in boundaries if section is not None]
        if not boundaries:
            return data
        index, previous = boundaries[-1]
        tail = [child for child in children[index + 1:] if child.tag != W + 'sectPr']
        if any(child.tag != W + 'p' for child in tail):
            return data
        if any(''.join(child.xpath('.//w:t/text()', namespaces=NS)).strip() for child in tail):
            return data
        drawings = [drawing for child in tail for drawing in child.xpath('.//w:drawing', namespaces=NS)]
        if len(drawings) != 1:
            return data
        extent = drawings[0].find('.//' + '{' + NS['wp'] + '}extent')
        if extent is None or not 6_800_000 <= int(extent.get('cx', '0')) <= 6_880_000:
            return data
        restored = deepcopy(previous)
        boundary = children[index]
        boundary.find(W + 'pPr').remove(previous)
        if not boundary.xpath('./w:r | ./w:hyperlink | ./w:fldSimple', namespaces=NS):
            body.remove(boundary)
        for child in tail:
            body.remove(child)
        body.replace(final, restored)
        replacement = etree.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True)
        output = BytesIO()
        with ZipFile(output, 'w', ZIP_DEFLATED) as target:
            for info in source.infolist():
                target.writestr(info, replacement if info.filename == 'word/document.xml' else source.read(info.filename))
        return output.getvalue()


def convert_with_windows_word(docx_paths, output_dir):
    """Use installed Word without requiring Python-version-specific pywin32."""
    if platform.system().lower() != 'windows':
        return False, 'Microsoft Word Windowsda ishlaydi.'
    script = r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$manifest = Get-Content -LiteralPath $env:TEST_PDF_MANIFEST -Raw -Encoding UTF8 | ConvertFrom-Json
$word = $null
$oldUpdateLinks = $null
$failures = @()
$saveChanges = 0
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $word.AutomationSecurity = 3
    $oldUpdateLinks = $word.Options.UpdateLinksAtOpen
    $word.Options.UpdateLinksAtOpen = $false
    foreach ($entry in $manifest) {
        $document = $null
        try {
            $inputPath = [string]$entry.input
            $confirmConversions = $false
            $readOnly = $true
            $addToRecentFiles = $false
            $document = $word.Documents.Open([ref]$inputPath, [ref]$confirmConversions, [ref]$readOnly, [ref]$addToRecentFiles)
            $document.ExportAsFixedFormat([string]$entry.output, 17)
        } catch {
            $failures += $_.Exception.Message
        } finally {
            if ($null -ne $document) {
                try { $document.Close([ref]$saveChanges) } catch { $failures += $_.Exception.Message }
                try { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($document) } catch {}
            }
        }
    }
} catch {
    $failures += $_.Exception.Message
} finally {
    if ($null -ne $word) {
        try { if ($null -ne $oldUpdateLinks) { $word.Options.UpdateLinksAtOpen = $oldUpdateLinks } } catch {}
        try { $word.Quit([ref]$saveChanges) } catch { $failures += $_.Exception.Message }
        try { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($word) } catch {}
    }
}
if ($failures.Count -gt 0) { Write-Output ($failures -join '; '); exit 1 }
'''
    items = [{'input': os.path.abspath(path),
              'output': os.path.abspath(os.path.join(output_dir, Path(path).stem + '.pdf'))}
             for path in docx_paths]
    with tempfile.TemporaryDirectory(prefix='word_pdf_manifest_') as directory:
        manifest = Path(directory) / 'items.json'
        manifest.write_text(json.dumps(items), encoding='utf-8')
        env = dict(os.environ, TEST_PDF_MANIFEST=str(manifest))
        encoded = base64.b64encode(script.encode('utf-16le')).decode('ascii')
        try:
            result = subprocess.run(
                ['powershell.exe', '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=max(300, 20 * len(items)), check=False,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return False, str(error)
        message = (result.stdout or result.stderr).decode('utf-8', errors='replace').strip()
        return result.returncode == 0, message[:1500]
