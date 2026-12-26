"""Remove Word-native files when their database records are deleted."""

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from exams.models import WordNativeScanSession, WordNativeTest, WordNativeVariant


def _delete_file_after_commit(instance, field_name, using):
    file_field = getattr(instance, field_name)
    if not file_field or not file_field.name:
        return

    name = file_field.name
    storage = file_field.storage
    model = type(instance)

    def cleanup():
        # A second record may still use the same file name.
        if not model._base_manager.using(using).filter(**{field_name: name}).exists():
            storage.delete(name)

    # Keep the file if the database deletion is rolled back.
    transaction.on_commit(cleanup, using=using, robust=True)


@receiver(post_delete, sender=WordNativeTest, dispatch_uid="word_native_test_file_cleanup")
def delete_original_file(sender, instance, using, **kwargs):
    _delete_file_after_commit(instance, "original_file", using)


@receiver(post_delete, sender=WordNativeVariant, dispatch_uid="word_native_variant_file_cleanup")
def delete_variant_file(sender, instance, using, **kwargs):
    _delete_file_after_commit(instance, "docx_file", using)


@receiver(post_delete, sender=WordNativeScanSession, dispatch_uid="word_native_scan_file_cleanup")
def delete_scan_file(sender, instance, using, **kwargs):
    _delete_file_after_commit(instance, "upload_file", using)
