@echo off
chcp 65001 >nul
rem ============================================================
rem  Test Generator localhost: bitta oynada ikkita varaq
rem  "Server" (8000) va "Sayt" (5173). Biri to'xtasa, o'zi qayta yonadi.
rem  O'chirish: oynani yoping. Bot bunga bog'liq emas, u internetdagi serverda.
rem ============================================================
cd /d "%~dp0"
if "%~1"=="server" goto server
if "%~1"=="sayt" goto sayt

where wt >nul 2>nul
if errorlevel 1 (
  rem Windows Terminal yo'q: ikkalasi shu oynaning o'zida ishlaydi
  start "" /b cmd /c ""%~f0" server"
  start "" /b cmd /c "timeout /t 8 /nobreak >nul & start http://localhost:5173"
  call "%~f0" sayt
  exit /b
)
start "" wt -w new new-tab --title Server --suppressApplicationTitle cmd /k ""%~f0" server" ; new-tab --title Sayt --suppressApplicationTitle cmd /k ""%~f0" sayt"
timeout /t 8 /nobreak >nul
start http://localhost:5173
exit /b

:server
netstat -ano | findstr /r /c:":8000 .*LISTENING" >nul && (echo 8000-port band: server allaqachon ishlayapti, masalan PyCharm'da. & exit /b)
:server_again
venv\Scripts\python.exe manage.py runserver 8000
echo Server to'xtadi, 5 soniyadan keyin qayta yonadi. O'chirish uchun oynani yoping.
ping -n 6 127.0.0.1 >nul
goto server_again

:sayt
netstat -ano | findstr /r /c:":5173 .*LISTENING" >nul && (echo 5173-port band: sayt allaqachon ishlayapti. & exit /b)
cd frontend
:sayt_again
call npm run dev
echo Sayt to'xtadi, 5 soniyadan keyin qayta yonadi. O'chirish uchun oynani yoping.
ping -n 6 127.0.0.1 >nul
goto sayt_again
