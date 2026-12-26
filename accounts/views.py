from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Count, OuterRef, Subquery
from django.db.models.functions import Coalesce
from django.forms import ValidationError
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt, csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import remote
from .forms import RegisterForm, check_password_strength, check_username
from .owner import acting_owner, is_owner, owner

HOME = "/dashboard"
LOGIN_ATTEMPTS, LOGIN_WINDOW = 10, 15 * 60
REGISTER_ATTEMPTS, REGISTER_WINDOW = 20, 60 * 60


def client_ip(request):
    # Cloudflare (tunnel ham, Render ham) bu sarlavhani o'zi yozadi.
    return request.META.get("HTTP_CF_CONNECTING_IP") or request.META.get("REMOTE_ADDR", "")


def too_many(key, limit, window):
    cache.add(key, 0, window)
    try:
        return cache.incr(key) > limit
    except ValueError:
        return False


def finish_login(request, user):
    """Kirish. Telegram ichida ochilgan bo'lsa, hisob shu Telegram'ga bog'lanadi."""
    from telegram_app.miniapp import attach_pending
    pending = request.session.get("tg_pending")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    attach_pending(request, user, pending)
    return redirect(HOME)


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def login_view(request):
    if not settings.ACCOUNTS or request.user.is_authenticated:
        return redirect(HOME)
    context, status = {"mode": "login"}, 200
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        context["username"] = username
        key = f"login:{client_ip(request)}:{username.lower()[:150]}".replace(" ", "_")
        if too_many(key, LOGIN_ATTEMPTS, LOGIN_WINDOW):
            context["error"], status = "Juda ko‘p urinish. 15 daqiqadan keyin qayta urining.", 429
        else:
            stored = get_user_model().objects.filter(username__iexact=username).values_list("username", flat=True)
            names = list(stored[:2])
            user = authenticate(request, username=names[0] if len(names) == 1 else username,
                                password=request.POST.get("password", ""))
            if user:
                cache.delete(key)
                return finish_login(request, user)
            context["error"], status = "Login yoki parol noto‘g‘ri.", 400
    return render(request, "accounts/form.html", context, status=status)


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def register_view(request):
    if not settings.ACCOUNTS or request.user.is_authenticated:
        return redirect(HOME)
    form, status = RegisterForm(request.POST or None), 200
    context = {"mode": "register", "form": form}
    if request.method == "POST":
        status = 400
        if form.is_valid():
            if too_many(f"register:{client_ip(request)}", REGISTER_ATTEMPTS, REGISTER_WINDOW):
                context["error"], status = "Juda ko‘p urinish. Bir soatdan keyin qayta urining.", 429
            else:
                data = form.cleaned_data
                try:
                    with transaction.atomic():
                        user = get_user_model().objects.create_user(
                            data["username"], password=data["password"], first_name=data["full_name"])
                    return finish_login(request, user)
                except IntegrityError:
                    context["error"] = "Bu login band. Boshqasini tanlang."
    return render(request, "accounts/form.html", context, status=status)


@require_POST
def logout_view(request):
    from telegram_app.miniapp import detach
    pending = detach(request)
    logout(request)
    if pending:
        request.session["tg_pending"] = pending
    return JsonResponse({"ok": True})


@never_cache
@ensure_csrf_cookie
@require_GET
def me(request):
    if not settings.ACCOUNTS or not request.user.is_authenticated:
        return JsonResponse({"accounts": settings.ACCOUNTS, "owner": bool(not settings.ACCOUNTS and acting_owner(request))})
    return JsonResponse({"accounts": True, "username": request.user.username,
                         "name": request.user.first_name or request.user.username,
                         "owner": is_owner(request.user)})


@csrf_protect
@require_POST
def profile(request):
    """Ism, login va parolni o'zgartirish. Har doim hozirgi parol so'raladi."""
    if not settings.ACCOUNTS or not request.user.is_authenticated:
        return JsonResponse({"detail": "Avval hisobingizga kiring."}, status=401)
    user = get_user_model().objects.get(pk=request.user.pk)
    if too_many(f"profile:{user.pk}", LOGIN_ATTEMPTS, LOGIN_WINDOW):
        return JsonResponse({"detail": "Juda ko‘p urinish. 15 daqiqadan keyin qayta urining."}, status=429)
    if not user.check_password(request.POST.get("current_password", "")):
        return JsonResponse({"detail": "Hozirgi parol noto‘g‘ri."}, status=400)
    name, password = request.POST.get("name", "").strip(), request.POST.get("new_password", "")
    try:
        if not name or len(name) > 150:
            raise ValidationError("Ismingizni yozing (150 belgigacha).")
        user.username = check_username(request.POST.get("username", ""), current=user)
        user.first_name = name
        if password:
            check_password_strength(password, user.username)
            user.set_password(password)
        user.save()
    except ValidationError as error:
        return JsonResponse({"detail": error.messages[0]}, status=400)
    except IntegrityError:
        return JsonResponse({"detail": "Bu login band. Boshqasini tanlang."}, status=400)
    cache.delete(f"profile:{user.pk}")
    update_session_auth_hash(request, user)  # shu qurilmada kirgan holat saqlanadi
    return JsonResponse({"username": user.username, "name": user.first_name})


@never_cache
@require_GET
def users(request):
    """Kimlar ro'yxatdan o'tgan va foydalanyapti. Faqat asosiy hisob uchun."""
    main = acting_owner(request)
    if not main:
        return JsonResponse({"detail": "Topilmadi."}, status=404)
    return JsonResponse({"users": user_rows(main)})


def user_rows(main):
    from exams.models import WordNativeScanResult, WordNativeTest, WordNativeVariant
    from exams.scope import owned_by_everyone
    from telegram_app.models import AllowedUser
    with owned_by_everyone():
        tests = (WordNativeTest.objects.order_by().filter(owner=OuterRef("pk"))
                 .values("owner").annotate(n=Count("pk")).values("n"))
        scans = (WordNativeScanResult.objects.order_by().filter(session__native_test__owner=OuterRef("pk"))
                 .values("session__native_test__owner").annotate(n=Count("pk")).values("n"))
        variants = (WordNativeVariant.objects.order_by().filter(native_test__owner=OuterRef("pk"))
                    .values("native_test__owner").annotate(n=Count("pk")).values("n"))
        last_test = (WordNativeTest.objects.filter(owner=OuterRef("pk")).order_by("-created_at").values("created_at")[:1])
    linked = AllowedUser.objects.filter(account=OuterRef("pk")).values("account").annotate(n=Count("pk")).values("n")
    rows = get_user_model().objects.annotate(
        tests=Coalesce(Subquery(tests), 0), scans=Coalesce(Subquery(scans), 0),
        variants=Coalesce(Subquery(variants), 0),
        last_test=Subquery(last_test), telegram=Coalesce(Subquery(linked), 0)
    ).select_related("activity").order_by("-date_joined")
    return [{
        "id": u.pk, "name": u.first_name or u.username, "username": u.username, "joined": u.date_joined,
        "last_seen": u.activity.last_seen if hasattr(u, "activity") else None,
        "tests": u.tests, "scans": u.scans, "variants": u.variants, "last_test": u.last_test, "telegram": bool(u.telegram), "you": bool(main and u.pk == main.pk),
    } for u in rows]


@csrf_protect
@require_POST
def delete_user(request, user_id):
    """Hisobni testlari bilan butunlay o'chiradi. Faqat sayt egasi uchun."""
    main = acting_owner(request)
    if not main:
        return JsonResponse({"detail": "Topilmadi."}, status=404)
    return remove_user(user_id, request.POST.get("tests"), main)


def remove_user(user_id, expected_tests, main):
    from exams.models import WordNativeMonitoring, WordNativeTest
    from exams.scope import owned_by_everyone
    from telegram_app.models import AllowedUser, ChatState, MiniTest
    with transaction.atomic(), owned_by_everyone():
        user = get_user_model().objects.select_for_update().filter(pk=user_id).first()
        if not user:
            return JsonResponse({"detail": "Bu hisob allaqachon o‘chirilgan."}, status=404)
        if (main and user.pk == main.pk) or is_owner(user):
            return JsonResponse({"detail": "Sayt egasining hisobini o‘chirib bo‘lmaydi."}, status=400)
        # Tasdiqlashdan keyin yangi test qo'shilgan bo'lsa, u bilmasdan o'chib ketmasin.
        if expected_tests != str(WordNativeTest.objects.filter(owner=user).count()):
            return JsonResponse({"detail": "Testlar soni o‘zgargan. Ro‘yxatni yangilab, qayta urining."}, status=409)
        chats = list(AllowedUser.objects.filter(account=user).values_list("user_id", flat=True))
        for model in (MiniTest, ChatState):
            model.objects.filter(owner_id__in=chats).delete()
        WordNativeTest.objects.filter(owner=user).delete()
        WordNativeMonitoring.objects.filter(owner=user).delete()
        user.delete()
    return JsonResponse({"ok": True})


# Serverda: egasining kompyuteridagi admin panel uchun. Kirish sessiyasi o'rniga maxfiy kalit tekshiriladi.
@never_cache
@csrf_exempt
def remote_api_users(request, user_id=None):
    if not remote.key_is_valid(request):
        return JsonResponse({"detail": "Topilmadi."}, status=404)
    if user_id is None:
        return JsonResponse({"users": user_rows(owner())})
    if request.method != "POST":
        return JsonResponse({"detail": "POST kerak."}, status=405)
    return remove_user(user_id, request.POST.get("tests"), owner())


# Kompyuterda: server ro'yxati alohida so'raladi, server o'chiq bo'lsa ham localhost ishlayveradi.
@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def server_users(request, user_id=None):
    if not acting_owner(request):
        return JsonResponse({"detail": "Topilmadi."}, status=404)
    if not remote.connection():
        return JsonResponse({"connected": False, "users": []})
    try:
        if request.method == "GET":
            status, answer = remote.call("/accounts/api/users/")
            if status == 200 and isinstance(answer.get("users"), list):
                return JsonResponse({"connected": True, "users": answer["users"]})
        elif user_id is not None:
            status, answer = remote.call(f"/accounts/api/users/{user_id}/delete/", {"tests": request.POST.get("tests", "")})
            if status in (200, 400, 404, 409) and answer:
                return JsonResponse(answer, status=status)
    except OSError:
        return JsonResponse({"detail": "Serverga ulanib bo‘lmadi. Internetni tekshirib, keyinroq qayta urining."}, status=502)
    return JsonResponse({"detail": "Server so‘rovni qabul qilmadi."}, status=502)


@never_cache
@csrf_exempt
@require_GET
def remote_api_tests(request, test_id=None):
    """Serverda: faqat egasining testlari. Boshqa odamning testi raqami bilan so'ralsa ham berilmaydi."""
    from exams.models import WordNativeTest
    from exams.scope import owned_by
    from exams.services.test_backup import build_backup
    from telegram_app.storage import ArchiveError, ensure
    from . import sync
    main = owner()
    if not remote.key_is_valid(request) or not main:
        return JsonResponse({"detail": "Topilmadi."}, status=404)
    if test_id is None:
        return JsonResponse({"tests": sync.describe(main)})
    with owned_by(main.pk):
        if not WordNativeTest.objects.filter(pk=test_id).exists():
            return JsonResponse({"detail": "Topilmadi."}, status=404)
        try:
            ensure(test_id)
            data = build_backup(WordNativeTest.objects.get(pk=test_id))
        except (ArchiveError, OSError, ValueError):
            return JsonResponse({"detail": "Test fayllari hozir tayyor emas."}, status=503)
    return HttpResponse(data, content_type="application/octet-stream")


@never_cache
@csrf_protect
@require_POST
def server_sync(request):
    """Kompyuterda: botda tuzilgan testlarni olib keladi."""
    from . import sync
    main = acting_owner(request)
    if not main:
        return JsonResponse({"detail": "Topilmadi."}, status=404)
    if not remote.connection():
        return JsonResponse({"connected": False})
    try:
        return JsonResponse({"connected": True, **sync.pull(main)})
    except OSError:
        return JsonResponse({"detail": "Serverga ulanib bo‘lmadi. Internetni tekshirib, keyinroq qayta urining."}, status=502)
