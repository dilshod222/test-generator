@echo off
chcp 65001 >nul
rem ============================================================
rem  Test Generator — internetga chiqarish (Cloudflare tunnel)
rem  Ikki marta bosing. Oyna ochiq turgan paytda sayt ishlaydi.
rem  Havola tools\havola.txt fayliga yoziladi.
rem ============================================================
cd /d "%~dp0"

rem Login, parol va maxfiy kalit .env.server faylida (GitHub'ga yuklanmaydi)
rem Birinchi ishga tushirishda login/parol va maxfiy kalit avtomatik yaratiladi
if not exist .env.server (
  powershell -NoProfile -Command "$c='abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'.ToCharArray(); $p=-join (1..12 | ForEach-Object { $c | Get-Random }); $k=-join (1..50 | ForEach-Object { $c | Get-Random }); Set-Content -Path '.env.server' -Encoding ascii -Value @('SITE_USERNAME=ustoz', ('SITE_PASSWORD=' + $p), ('SECRET_KEY=' + $k))"
)
for /f "usebackq tokens=1,* delims==" %%a in (".env.server") do set "%%a=%%b"

set DEBUG=False
set ALLOWED_HOSTS=*
set CSRF_TRUSTED_ORIGINS=https://*.trycloudflare.com
set FRONTEND_DIST_DIR=%~dp0frontend\dist_web
set PORT=8766
set REQUIRE_ACCOUNTS=1

if not exist tools mkdir tools

if not exist tools\cloudflared.exe (
  echo Cloudflare dasturi yuklanmoqda...
  powershell -NoProfile -Command "Invoke-WebRequest -Uri https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe -OutFile tools\cloudflared.exe"
)

echo Sayt sahifalari yig'ilmoqda...
pushd frontend
set VITE_API_BASE_URL=/api
call npx vite build --mode web --outDir dist_web >nul
popd

venv\Scripts\python -m pip install --quiet waitress
venv\Scripts\python manage.py migrate --noinput
rem Asosiy hisob (login/parol .env.server da) va eski testlarni unga biriktirish
venv\Scripts\python manage.py ensure_owner
venv\Scripts\python manage.py collectstatic --noinput >nul

echo.
echo Login: %SITE_USERNAME%
echo Parol: %SITE_PASSWORD%
echo Shu oyna ochiq turgan paytda sayt ishlaydi. Server, tunnel yoki bot to'xtasa, o'zi qayta yoqiladi.
echo.
rem Server, tunnel va bot kuzatuvchisini yoqadi va ushlab turadi (jurnal: tools\xizmat.log)
venv\Scripts\python -X utf8 internet_xizmati.py
pause
