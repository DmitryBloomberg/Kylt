@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

:: Проверка прав администратора
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [x] Запустите скрипт от имени Администратора!
    pause
    exit /b 1
)

set "SRC_DIR=%~dp0"
if "%SRC_DIR:~-1%"=="\" set "SRC_DIR=%SRC_DIR:~0,-1%"

if not exist "%SRC_DIR%\bot\bot.py" (
    echo [x] Запускайте install.bat рядом с папкой bot!
    pause
    exit /b 1
)

set "APP_DIR=C:\kylt"
set "DATA_DIR=C:\kylt_data"
set "ENV_FILE=%DATA_DIR%\kylt.env"

:: Загрузка прошлых настроек, если есть
if exist "%ENV_FILE%" (
    echo [!] Найдена прошлая установка — нажатие Enter оставит прежнее значение.
    for /f "usebackq tokens=1,* delims==" %%A in ("%ENV_FILE%") do (
        set "VAL=%%B"
        set "VAL=!VAL:"=!"
        set "OLD_%%A=!VAL!"
    )
)

echo.
echo === Настройка Kylt Bot ===

:ask_token
set "BOT_TOKEN="
if defined OLD_BOT_TOKEN (
    set /p "BOT_TOKEN=Токен бота от @BotFather [Enter — оставить прежний]: "
    if "!BOT_TOKEN!"=="" set "BOT_TOKEN=!OLD_BOT_TOKEN!"
) else (
    set /p "BOT_TOKEN=Токен бота от @BotFather: "
)
if "!BOT_TOKEN!"=="" goto ask_token

:ask_admin
set "ADMIN_ID="
if defined OLD_ADMIN_ID (
    set /p "ADMIN_ID=Telegram ID администратора [!OLD_ADMIN_ID!]: "
    if "!ADMIN_ID!"=="" set "ADMIN_ID=!OLD_ADMIN_ID!"
) else (
    set /p "ADMIN_ID=Telegram ID администратора (узнать: @userinfobot): "
)
if "!ADMIN_ID!"=="" goto ask_admin

echo.
echo --- Оплата Platega ---
:ask_merchant
set "PLATEGA_MERCHANT_ID="
if defined OLD_PLATEGA_MERCHANT_ID (
    set /p "PLATEGA_MERCHANT_ID=Merchant ID [!OLD_PLATEGA_MERCHANT_ID!]: "
    if "!PLATEGA_MERCHANT_ID!"=="" set "PLATEGA_MERCHANT_ID=!OLD_PLATEGA_MERCHANT_ID!"
) else (
    set /p "PLATEGA_MERCHANT_ID=Merchant ID: "
)
if "!PLATEGA_MERCHANT_ID!"=="" goto ask_merchant

:ask_secret
set "PLATEGA_SECRET="
if defined OLD_PLATEGA_SECRET (
    set /p "PLATEGA_SECRET=Секретный ключ [Enter — оставить прежний]: "
    if "!PLATEGA_SECRET!"=="" set "PLATEGA_SECRET=!OLD_PLATEGA_SECRET!"
) else (
    set /p "PLATEGA_SECRET=Секретный ключ: "
)
if "!PLATEGA_SECRET!"=="" goto ask_secret

echo.
echo --- Панель Remnawave ---
set "OLD_PANEL_CLEAN=!OLD_REMNAWAVE_URL:https://=!"
:ask_remna_domain
set "REMNAWAVE_DOMAIN="
if defined OLD_PANEL_CLEAN (
    set /p "REMNAWAVE_DOMAIN=Домен панели или секретная ссылка входа целиком [!OLD_PANEL_CLEAN!]: "
    if "!REMNAWAVE_DOMAIN!"=="" set "REMNAWAVE_DOMAIN=!OLD_PANEL_CLEAN!"
) else (
    set /p "REMNAWAVE_DOMAIN=Домен панели или секретная ссылка входа целиком: "
)
if "!REMNAWAVE_DOMAIN!"=="" goto ask_remna_domain

:ask_remna_token
set "REMNAWAVE_TOKEN="
if defined OLD_REMNAWAVE_TOKEN (
    set /p "REMNAWAVE_TOKEN=API-токен [Enter — оставить прежний]: "
    if "!REMNAWAVE_TOKEN!"=="" set "REMNAWAVE_TOKEN=!OLD_REMNAWAVE_TOKEN!"
) else (
    set /p "REMNAWAVE_TOKEN=API-токен (панель -> настройки -> API Tokens): "
)
if "!REMNAWAVE_TOKEN!"=="" goto ask_remna_token

:: Разбор ссылки и cookie через PowerShell
for /f "usebackq tokens=1,2 delims=|" %%A in (`powershell -NoProfile -Command "$u='%REMNAWAVE_DOMAIN%'; $c='%OLD_REMNAWAVE_COOKIE%'; if($u -match '\?([A-Za-z0-9_-]+=[A-Za-z0-9_-]+)'){$c=$matches[1]}; $d=$u -replace '^https?://','' -replace '[/?].*$',''; Write-Output \"$d|$c\""`) do (
    set "REMNAWAVE_DOMAIN=%%A"
    set "REMNAWAVE_COOKIE=%%B"
)
set "REMNAWAVE_URL=https://!REMNAWAVE_DOMAIN!"

echo.
echo [+] Проверяю Python...
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] Python не найден. Пробую установить через winget...
    winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
    set "PATH=%PATH%;%LocalAppData%\Programs\Python\Python312;%LocalAppData%\Programs\Python\Python312\Scripts"
)
where python >nul 2>&1 || (echo [x] Установите Python 3 вручную с python.org и перезапустите скрипт. & pause & exit /b 1)

echo [+] Проверяю ключи Platega и панель Remnawave...
set "REMNAWAVE_SQUADS=!OLD_REMNAWAVE_SQUADS!"
for /f "usebackq delims=" %%S in (`powershell -NoProfile -Command ^
  "$ErrorActionPreference='SilentlyContinue';" ^
  "try { Invoke-RestMethod -Uri 'https://platega.io' -Headers @{'X-MerchantId'='%PLATEGA_MERCHANT_ID%';'X-Secret'='%PLATEGA_SECRET%'} -TimeoutSec 15 | Out-Null } catch { Write-Host '[!] Platega не подтвердила ключи.' -ForegroundColor Yellow };" ^
  "$h=@{'Authorization'='Bearer %REMNAWAVE_TOKEN%'}; if('%REMNAWAVE_COOKIE%' -ne ''){$h['Cookie']='%REMNAWAVE_COOKIE%'};" ^
  "try { $r=Invoke-RestMethod -Uri '%REMNAWAVE_URL%/api/internal-squads' -Headers $h -TimeoutSec 15; $sq=$r.response.internalSquads; if($sq){ Write-Output ('SQUADS_OK:' + (($sq | ForEach-Object { $_.uuid + '=' + $_.name }) -join ';')) } } catch { Write-Host '[!] Панель Remnawave не отвечает или неверный токен.' -ForegroundColor Yellow }"`) do (
    set "LINE=%%S"
    if "!LINE:~0,10!"=="SQUADS_OK:" (
        set "RAW_SQUADS=!LINE:~10!"
        echo Доступные сквады: !RAW_SQUADS!
        set /p "PICK_UUIDS=Введите UUID нужных сквадов через запятую [Enter — оставить прежние/все]: "
        if not "!PICK_UUIDS!"=="" set "REMNAWAVE_SQUADS=!PICK_UUIDS!"
    ) else (
        echo !LINE!
    )
)

echo [+] Копирую бота в %APP_DIR% ...
if not exist "%APP_DIR%" mkdir "%APP_DIR%"
if not exist "%DATA_DIR%\users" mkdir "%DATA_DIR%\users"

robocopy "%SRC_DIR%\bot" "%APP_DIR%\bot" /MIR /XD .git .venv __pycache__ >nul

if exist "%SRC_DIR%\users_data.json" (
    if not exist "%DATA_DIR%\users_data.json" (
        copy /y "%SRC_DIR%\users_data.json" "%DATA_DIR%\users_data.json" >nul
        echo [+] Найден users_data.json — данные восстановлены.
    )
)

echo [+] Создаю виртуальное окружение Python и ставлю библиотеки...
python -m venv "%APP_DIR%\.venv"
"%APP_DIR%\.venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
if exist "%APP_DIR%\bot\requirements.txt" (
    "%APP_DIR%\.venv\Scripts\pip.exe" install --quiet -r "%APP_DIR%\bot\requirements.txt"
) else (
    "%APP_DIR%\.venv\Scripts\pip.exe" install --quiet aiogram aiohttp
)

echo [+] Сохраняю конфигурацию в %ENV_FILE% ...
(
    echo BOT_TOKEN="!BOT_TOKEN!"
    echo ADMIN_ID="!ADMIN_ID!"
    echo KYLT_DATA_DIR="!DATA_DIR!"
    echo PLATEGA_MERCHANT_ID="!PLATEGA_MERCHANT_ID!"
    echo PLATEGA_SECRET="!PLATEGA_SECRET!"
    echo REMNAWAVE_URL="!REMNAWAVE_URL!"
    echo REMNAWAVE_TOKEN="!REMNAWAVE_TOKEN!"
    echo REMNAWAVE_COOKIE="!REMNAWAVE_COOKIE!"
    echo REMNAWAVE_SQUADS="!REMNAWAVE_SQUADS!"
) > "%ENV_FILE%"

echo [+] Создаю скрипт запуска бота с автоперезапуском при сбое...
(
    echo @echo off
    echo setlocal EnableDelayedExpansion
    echo cd /d "%DATA_DIR%"
    echo for /f "usebackq tokens=1,* delims==" %%%%A in ("%ENV_FILE%"^) do (
    echo     set "VAL=%%%%B"
    echo     set "VAL=^!VAL:"=^!"
    echo     set "%%%%A=^!VAL^!"
    echo ^)
    echo :loop
    echo "%APP_DIR%\.venv\Scripts\python.exe" "%APP_DIR%\bot\bot.py"
    echo timeout /t 5 /nobreak ^>nul
    echo goto loop
) > "%APP_DIR%\run_bot.bat"

echo [+] Настраиваю автозапуск через Планировщик задач Windows...
schtasks /create /tn "Kylt-Bot" /tr "\"%APP_DIR%\run_bot.bat\"" /sc onstart /ru SYSTEM /rl HIGHEST /f >nul
schtasks /run /tn "Kylt-Bot" >nul

echo.
echo === Готово ===
echo   Бот запущен в фоне и добавлен в автозапуск Windows.
echo   Папка бота:    %APP_DIR%\bot
echo   Данные и БД:   %DATA_DIR%\vpn.db
echo   Файл настроек: %ENV_FILE%
echo.
echo Полезные команды (в командной строке от Администратора):
echo   schtasks /run /tn "Kylt-Bot"    - запустить бота
echo   schtasks /end /tn "Kylt-Bot"    - остановить бота
echo   %APP_DIR%\run_bot.bat           - запустить вручную в окне (чтобы видеть логи)
echo.
pause
