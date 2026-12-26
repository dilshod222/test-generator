from exams.models import WordNativeMonitoring


def resolve_monitoring(raw_id):
    """Monitoring identifikatorini tekshiradi; bo‘sh qiymat eski oqimlarga ruxsat beradi."""
    if raw_id in (None, ""):
        return None

    try:
        monitoring_id = int(raw_id)
    except (TypeError, ValueError):
        raise ValueError("Monitoring raqami noto‘g‘ri.")

    try:
        return WordNativeMonitoring.objects.get(pk=monitoring_id)
    except WordNativeMonitoring.DoesNotExist:
        raise ValueError("Tanlangan monitoring topilmadi.")
