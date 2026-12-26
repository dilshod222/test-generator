@echo off
cd /d C:\Users\Djhon\Desktop\test_project

echo ==================================================
echo TestGenerator DIST BUILD
echo Faqat desktop dist papka build qilinadi
echo Installer qilinmaydi
echo Desktop shortcut BAT fayli avtomatik qo'shiladi
echo ==================================================
echo.

echo [1/6] Virtual environment tekshirilmoqda...
if not exist "venv\Scripts\activate.bat" (
    echo ERROR: venv topilmadi.
    pause
    exit /b 1
)

call venv\Scripts\activate.bat
echo OK
echo.

echo [2/6] Frontend build qilinmoqda...
if not exist "frontend\package.json" (
    echo ERROR: frontend\package.json topilmadi.
    pause
    exit /b 1
)

cd /d C:\Users\Djhon\Desktop\test_project\frontend

call npm run build

if errorlevel 1 (
    echo.
    echo ERROR: Frontend build xato tugadi.
    pause
    exit /b 1
)

cd /d C:\Users\Djhon\Desktop\test_project
echo OK
echo.

echo [3/6] Eski build/dist papkalar tozalanmoqda...
if exist "dist\TestGenerator\data" (
    echo ERROR: dist\TestGenerator\data ichida ilova ma'lumotlari bo'lishi mumkin.
    echo Bu papkani zaxiralab, dist tashqarisiga ko'chiring; keyin buildni qayta boshlang.
    pause
    exit /b 1
)
if exist "dist\TestGenerator\media" (
    echo ERROR: dist\TestGenerator\media ichida ilova fayllari bo'lishi mumkin.
    echo Bu papkani zaxiralab, dist tashqarisiga ko'chiring; keyin buildni qayta boshlang.
    pause
    exit /b 1
)
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

if exist "desktop_app_log.txt" del /q "desktop_app_log.txt"
if exist "build_log.txt" del /q "build_log.txt"

echo OK
echo.

echo [4/6] Desktop EXE build qilinmoqda...
if not exist "TestGenerator.spec" (
    echo ERROR: TestGenerator.spec topilmadi.
    pause
    exit /b 1
)

python -m PyInstaller --clean -y TestGenerator.spec > build_log.txt 2>&1

if errorlevel 1 (
    echo.
    echo ERROR: Desktop build xato tugadi.
    echo Log:
    type build_log.txt
    pause
    exit /b 1
)

echo OK
echo.

echo [5/6] Dist ichidan eski runtime/database/log fayllar tozalanmoqda...
if exist "dist\TestGenerator\data" rmdir /s /q "dist\TestGenerator\data"
if exist "dist\TestGenerator\media" rmdir /s /q "dist\TestGenerator\media"
if exist "dist\TestGenerator\runtime" rmdir /s /q "dist\TestGenerator\runtime"

if exist "dist\TestGenerator\db.sqlite3" del /s /q "dist\TestGenerator\db.sqlite3"
if exist "dist\TestGenerator\*.sqlite3" del /s /q "dist\TestGenerator\*.sqlite3"
if exist "dist\TestGenerator\*.db" del /s /q "dist\TestGenerator\*.db"
if exist "dist\TestGenerator\*.log" del /s /q "dist\TestGenerator\*.log"

echo OK
echo.

if not exist "dist\TestGenerator\TestGenerator.exe" (
    echo ERROR: TestGenerator.exe topilmadi.
    pause
    exit /b 1
)

echo [6/6] Desktopga chiqarish BAT fayli yozilmoqda...

(
echo @echo off
echo set "APP_DIR=%%~dp0"
echo set "APP_EXE=%%~dp0TestGenerator.exe"
echo.
echo if not exist "%%APP_EXE%%" ^(
echo     echo ERROR: TestGenerator.exe topilmadi.
echo     echo Bu bat fayl TestGenerator.exe bilan bitta papkada turishi kerak.
echo     pause
echo     exit /b 1
echo ^)
echo.
echo powershell -NoProfile -ExecutionPolicy Bypass -Command "$desktop=[Environment]::GetFolderPath('Desktop'); $w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut((Join-Path $desktop 'TestGenerator.lnk')); $s.TargetPath=$env:APP_EXE; $s.WorkingDirectory=$env:APP_DIR; $s.IconLocation=$env:APP_EXE; $s.Description='TestGenerator desktop app'; $s.Save();"
echo.
echo echo.
echo echo Desktopga TestGenerator shortcut chiqarildi.
echo echo Endi Rabochiy stoldagi TestGenerator orqali ochishingiz mumkin.
echo echo.
echo pause
) > "dist\TestGenerator\Desktopga_chiqarish.bat"

echo OK: Desktopga_chiqarish.bat qo'shildi.
echo.

echo ==================================================
echo DIST BUILD TAYYOR
echo ==================================================
echo.
echo App papka:
echo C:\Users\Djhon\Desktop\test_project\dist\TestGenerator
echo.
echo Ichida quyidagilar bo'lishi kerak:
echo - TestGenerator.exe
echo - _internal
echo - Desktopga_chiqarish.bat
echo.
echo Akangizga berishda butun TestGenerator papkasini ZIP qilib yuboring.
echo Exe faylni yolg'iz yubormang.
echo.
pause
