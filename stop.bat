@echo off
cd /d "%~dp0"

echo Oprire chat-camere-virtuale...
docker-compose down --remove-orphans
echo Containere oprite si retele curatate.
