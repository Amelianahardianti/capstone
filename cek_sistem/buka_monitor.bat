@echo off
REM Membuka 2 terminal: CEK SENSOR dan CEK KOMUNIKASI.
REM Pemakaian:  cek_sistem\buka_monitor.bat                 (broker di laptop ini)
REM             cek_sistem\buka_monitor.bat --host 192.168.137.1
cd /d "%~dp0"
start "CEK SENSOR" cmd /k "mode con: cols=150 lines=40 & python cek_sensor.py %*"
start "CEK KOMUNIKASI" cmd /k "mode con: cols=150 lines=45 & python cek_komunikasi.py %*"
