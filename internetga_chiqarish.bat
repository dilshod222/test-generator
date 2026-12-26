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

echo Server ishga tushmoqda...
start "Test Generator server (yopmang)" /min venv\Scripts\waitress-serve --listen=127.0.0.1:%PORT% --trusted-proxy=127.0.0.1 --trusted-proxy-headers=x-forwarded-proto --threads=8 config.wsgi:application

if exist tools\tunnel_bot.log del tools\tunnel_bot.log
if exist tools\havola.txt del tools\havola.txt
start "Cloudflare tunnel (yopmang)" /min tools\cloudflared.exe tunnel --no-autoupdate --url http://127.0.0.1:%PORT% --logfile tools\tunnel_bot.log

echo Havola kutilmoqda...
powershell -NoProfile -Command "$u=$null; for($i=0;$i -lt 60 -and -not $u;$i++){Start-Sleep 1; if(Test-Path 'tools\tunnel_bot.log'){ $m=Select-String -Path 'tools\tunnel_bot.log' -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -First 1; if($m){$u=$m.Matches[0].Value}}}; if($u){Set-Content -Path 'tools\havola.txt' -Value $u; Write-Host ''; Write-Host ('SAYT HAVOLASI: ' + $u) -ForegroundColor Green} else {Write-Host 'Havola topilmadi, tools\tunnel_bot.log ni tekshiring' -ForegroundColor Red}"
rem Botdagi "Test Generator" tugmasini yangi havolaga ulash (token .env.server da)
if defined TELEGRAM_BOT_TOKEN if exist tools\havola.txt (
  for /f "usebackq delims=" %%u in ("tools\havola.txt") do venv\Scripts\python manage.py telegram_menu %%u
  for /f "usebackq delims=" %%u in ("tools\havola.txt") do start "Bot kuzatuvchisi (yopmang)" /min venv\Scripts\python manage.py telegram_menu %%u --watch
)
echo.
echo Login: %SITE_USERNAME%
echo Parol: %SITE_PASSWORD%
echo Uchta kichik oyna (server, tunnel, bot) ochiq turgan paytda sayt ishlaydi.
pause
