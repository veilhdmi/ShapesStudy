@echo off
rem Launches ShapesStudy as an always-on-top app window.
start "" powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0launch.ps1"
