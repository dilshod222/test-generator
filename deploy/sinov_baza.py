"""Sinov uchun 'kompyuter' bazasi: ikki hisob, ikki monitoring va bitta natija (hammasi sun'iy)."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from accounts.owner import GROUP
from exams.models import WordNativeMonitoring, WordNativeScanResult, WordNativeScanSession, WordNativeTest
from exams.scope import owned_by_everyone

with owned_by_everyone():
    create = get_user_model().objects.create_user
    main = create("egasi", password="Egasi-2026", first_name="Egasi")
    main.groups.add(Group.objects.get_or_create(name=GROUP)[0])
    other = create("ali", password="Ali-parol-2026")
    last = WordNativeMonitoring.objects.create(title="Oxirgi monitoring", owner=main)
    test = WordNativeTest.objects.first()
    WordNativeTest.objects.filter(pk=test.pk).update(owner=main, monitoring=last, title="Otadigan test")
    WordNativeTest.objects.create(title="Otmaydigan", owner=main, original_file="yoq.docx",
                                  monitoring=WordNativeMonitoring.objects.create(title="Eski", owner=main))
    WordNativeTest.objects.create(title="Alining testi", owner=other, original_file="yoq.docx")
    WordNativeScanResult.objects.create(session=WordNativeScanSession.objects.create(native_test=test),
                                        variant=test.variants.first(), file_name="a.jpg", student_first_name="Sinov")
