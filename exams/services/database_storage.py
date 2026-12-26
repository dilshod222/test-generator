"""Bazadagi fayllarni Word vositalari uchun mahalliy keshga chiqaradi."""
import os
import tempfile
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.core.files.utils import validate_file_name
from django.utils._os import safe_join
from django.utils.deconstruct import deconstructible


@deconstructible
class DatabaseFileStorage(Storage):
    def _model(self):
        from exams.models import StoredProjectFile
        return StoredProjectFile

    def _name(self, name):
        return validate_file_name(str(name).replace("\\", "/"), allow_relative_path=True)

    def _open(self, name, mode="rb"):
        name = self._name(name)
        try:
            data = self._model().objects.only("data").get(pk=name).data
        except self._model().DoesNotExist as exc:
            raise FileNotFoundError(name) from exc
        return ContentFile(bytes(data), name=name)

    def _save(self, name, content):
        name = self._name(name)
        data = b"".join(content.chunks())
        self._model().objects.create(name=name, data=data)
        self._cache(name, data)
        return name

    def _cache(self, name, data):
        path = safe_join(settings.MEDIA_ROOT, self._name(name))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=os.path.dirname(path), delete=False) as f:
            tmp = f.name
            f.write(data)
        try:
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        return path

    def path(self, name):
        name = self._name(name)
        path = safe_join(settings.MEDIA_ROOT, name)
        if not os.path.isfile(path):
            with self.open(name) as f:
                self._cache(name, f.read())
        return path

    def exists(self, name):
        return self._model().objects.filter(pk=self._name(name)).exists()

    def size(self, name):
        with self.open(name) as f:
            return f.size

    def delete(self, name):
        name = self._name(name)
        self._model().objects.filter(pk=name).delete()
        path = safe_join(settings.MEDIA_ROOT, name)
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
