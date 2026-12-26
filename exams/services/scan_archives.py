"""RAR javob varaqlarini xotirada libarchive orqali o‘qish."""
import ctypes
import ctypes.util
import os
from functools import lru_cache
from pathlib import PurePosixPath

MAX_BYTES = 200 * 1024 * 1024


@lru_cache(maxsize=1)
def _archive_library():
    candidates = []
    if os.name == "nt":
        candidates.append(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "archiveint.dll"))
    found = ctypes.util.find_library("archive")
    if found:
        candidates.append(found)
    for path in candidates:
        try:
            lib = ctypes.CDLL(path)
            signatures = {
                "archive_read_new": (ctypes.c_void_p, []),
                "archive_read_support_filter_all": (ctypes.c_int, [ctypes.c_void_p]),
                "archive_read_support_format_rar": (ctypes.c_int, [ctypes.c_void_p]),
                "archive_read_support_format_rar5": (ctypes.c_int, [ctypes.c_void_p]),
                "archive_read_open_memory": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]),
                "archive_read_next_header": (ctypes.c_int, [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]),
                "archive_entry_pathname_utf8": (ctypes.c_char_p, [ctypes.c_void_p]),
                "archive_entry_size": (ctypes.c_int64, [ctypes.c_void_p]),
                "archive_entry_filetype": (ctypes.c_uint, [ctypes.c_void_p]),
                "archive_read_data": (ctypes.c_ssize_t, [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]),
                "archive_read_data_skip": (ctypes.c_int, [ctypes.c_void_p]),
                "archive_read_free": (ctypes.c_int, [ctypes.c_void_p]),
            }
            for name, (result, args) in signatures.items():
                function = getattr(lib, name)
                function.restype, function.argtypes = result, args
            return lib
        except (OSError, AttributeError):
            continue
    raise ValueError("RAR uchun libarchive kerak. Bu qurilmada ZIP faylidan foydalaning.")


def extract_rar_scan_files(archive, supported_image):
    if not archive.startswith((b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00")):
        raise ValueError("Fayl haqiqiy RAR arxivi emas.")
    if len(archive) > MAX_BYTES:
        raise ValueError("RAR fayli 200 MB dan oshmasligi kerak.")
    lib = _archive_library()
    reader = lib.archive_read_new()
    if not reader:
        raise ValueError("RAR o‘qish uchun xotira yetarli emas.")
    source = ctypes.create_string_buffer(archive)
    block = ctypes.create_string_buffer(65536)
    files, total, entries = [], 0, 0
    error = "RAR arxivini ochib bo‘lmadi. Parol qo‘yilgan yoki arxiv buzilgan bo‘lishi mumkin."
    try:
        lib.archive_read_support_filter_all(reader)
        lib.archive_read_support_format_rar(reader)
        lib.archive_read_support_format_rar5(reader)
        if lib.archive_read_open_memory(reader, source, len(archive)) != 0:
            raise ValueError(error)
        while True:
            entry = ctypes.c_void_p()
            status = lib.archive_read_next_header(reader, ctypes.byref(entry))
            if status == 1:
                break
            if status != 0:
                raise ValueError(error)
            entries += 1
            if entries > 2000:
                raise ValueError("RAR ichida juda ko‘p fayl bor.")
            raw_name = lib.archive_entry_pathname_utf8(entry)
            name = raw_name.decode("utf-8") if raw_name else ""
            if lib.archive_entry_filetype(entry) not in (0, 0o100000) or name.endswith("/") or not supported_image(name):
                if lib.archive_read_data_skip(reader) < 0:
                    raise ValueError(error)
                continue
            if len(files) >= 500 or lib.archive_entry_size(entry) > MAX_BYTES - total:
                raise ValueError("RAR ichidagi rasmlar belgilangan hajmdan oshdi.")
            data = bytearray()
            while True:
                count = lib.archive_read_data(reader, block, len(block))
                if count < 0:
                    raise ValueError(error)
                if count == 0:
                    break
                total += count
                if total > MAX_BYTES:
                    raise ValueError("RAR ichidagi rasmlar jami 200 MB dan oshmasligi kerak.")
                data.extend(block.raw[:count])
            files.append((PurePosixPath(name.replace(chr(92), "/")).name, bytes(data)))
        if not files:
            raise ValueError("RAR ichida JPG, PNG yoki WebP rasm topilmadi.")
        return files
    finally:
        lib.archive_read_free(reader)
