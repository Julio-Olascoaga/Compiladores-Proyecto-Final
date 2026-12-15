@echo off
REM Inicia Prisma en Windows
cd /d "%~dp0"
where py >nul 2>nul && (py -3 prisma.py) || (python prisma.py)
pause
