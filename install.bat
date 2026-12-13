@echo off
REM ============================================================
REM Cerebro Artificial - Instalador Windows (Batch)
REM Ejecuta: install.bat
REM ============================================================

title Cerebro Artificial - Instalador Universal
color 0A

echo.
echo  ╔═════════════════════════════════════════════════════════╗
echo  ║          CEREBRO ARTIFICIAL - INSTALADOR WINDOWS         ║
echo  ╚═════════════════════════════════════════════════════════╝
echo.
echo Sistema: %OS% %PROCESSOR_ARCHITECTURE%
echo Python: 
python --version 2>nul || echo "Python NO instalado"
echo.

REM Verificar Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python no encontrado.
    echo Por favor instala Python 3.8+ desde https://python.org
    echo O usa la Microsoft Store: "Python 3.11"
    pause
    exit /b 1
)

echo [OK] Python detectado

REM Verificar si estamos en el directorio correcto
if not exist "install.py" (
    echo [INFO] install.py no encontrado en directorio actual.
    echo Descargando instalador...
    powershell -Command "Invoke-WebRequest -Uri 'https://raw.githubusercontent.com/jorgeflores1-hash/cerebro-artificial/main/install.py' -OutFile 'install.py'" 2>nul
    if errorlevel 1 (
        echo [ERROR] No se pudo descargar install.py
        echo Ejecuta manualmente: python install.py
        pause
        exit /b 1
    )
    echo [OK] install.py descargado
)

echo.
echo Iniciando instalador Python...
echo.

python install.py

if errorlevel 1 (
    echo.
    echo [ERROR] La instalacion fallo.
    pause
    exit /b 1
)

echo.
echo [EXITO] Instalacion completada!
pause