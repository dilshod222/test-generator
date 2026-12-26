import re


def safe_download_name(value, fallback="Test"):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(value or ""))
    return re.sub(r"\s+", " ", value).strip(" .")[:160].rstrip(" .") or fallback


def native_test_download_name(native_test, suffix="", extension=""):
    title = safe_download_name(native_test.title)
    monitoring = native_test.monitoring if native_test.monitoring_id else None
    if monitoring:
        monitoring_title = safe_download_name(monitoring.title, "")
        number = re.search(r"(\d+)\s*[-–]?\s*monitoring\b", monitoring_title, re.IGNORECASE)
        prefix = f"{number.group(1)}-monitoring" if number else monitoring_title
        if prefix and not re.search(r"(?<!\w)" + re.escape(prefix) + r"(?!\w)", title, re.IGNORECASE):
            title = f"{prefix} {title}"
    parts = [title[:145].rstrip(" .")]
    if suffix:
        parts.append(safe_download_name(suffix)[:85].rstrip(" ."))
    return " ".join(parts) + (f".{extension.lstrip('.')}" if extension else "")
