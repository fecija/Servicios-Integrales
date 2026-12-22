@echo off
rem Actualiza Gestion Integral: hace una copia de seguridad, sustituye el programa y conserva sus datos
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File \"%~dp0scripts\instalar.ps1\" -Origen \"%~dp0.\" -Actualizar'"
