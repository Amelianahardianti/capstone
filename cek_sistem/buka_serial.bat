@echo off
REM Membuka 2 "Serial Monitor" lewat MQTT: satu untuk Node A, satu untuk Node B.
REM Tambahan opsi diteruskan, mis.:  cek_sistem\buka_serial.bat --tanpa-sensor
cd /d "%~dp0"
start "SERIAL NODE A" cmd /k "mode con: cols=140 lines=45 & python serial_mqtt.py --node A %*"
start "SERIAL NODE B" cmd /k "mode con: cols=140 lines=45 & python serial_mqtt.py --node B %*"
