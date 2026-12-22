@echo off
rem Instala o actualiza Gestion Integral (pide permisos de administrador)
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File \"%~dp0scripts\instalar.ps1\" -Origen \"%~dp0.\"'"
