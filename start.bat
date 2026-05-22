@echo off
cd /d "%~dp0"

echo ====================================================
echo  Pornire chat-camere-virtuale
echo ====================================================
echo.

echo [1/4] Construire imagine (poate dura prima oara)...
docker-compose build
if errorlevel 1 (
    echo.
    echo EROARE la build. Verifica Docker Desktop.
    pause
    exit /b 1
)

echo.
echo [2/4] Pornire server (admin CLI) intr-o fereastra noua...
start "Chat Server (admin)" cmd /c "cd /d %~dp0 && docker-compose run --rm --service-ports server"

echo [3/4] Astept 4 secunde ca serverul sa fie gata...
timeout /t 4 /nobreak >nul

echo [4/4] Pornire clienti Andreea si Alex in ferestre separate...
start "Andreea" cmd /c "cd /d %~dp0 && docker-compose run --rm --service-ports client1"
timeout /t 1 /nobreak >nul
start "Alex"   cmd /c "cd /d %~dp0 && docker-compose run --rm --service-ports client2"

echo.
echo Cele 3 ferestre sunt pornite (Chat Server, Andreea, Alex).
echo Pentru oprire: ruleaza stop.bat sau inchide ferestrele.
