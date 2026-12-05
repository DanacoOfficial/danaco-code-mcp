# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/src/danaco_vm/legacy_names.py
# Responsibility:   Interfejs zgodny z hookami /danaco-nexus/danaco-config i klientem `danaco-vm`; zmiana nazw w etapie zmiennych.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Interfejs zgodny z hookami repozytorium konfiguracji Danaco i klientem `danaco-vm`.

Zbiera literały współdzielone z zewnętrznymi konsumentami: operacje i flagi polecenia `danaco-vm`, wartości profili klienta oraz nazwy
katalogów skilli maszyn w katalogu programów.
"""

OP_STATUS = "stan"
OP_START = "start"
OP_STOP = "stop"
OP_WINDOWS_EXEC = "ssh"
OP_SHELL_EXEC = "shell"
OP_DOWNLOAD = "pobierz"
OP_UPLOAD = "przeslij"
OP_INSTALL = "instaluj"
OP_LAUNCH = "uruchom"
OP_UI = "ui"
OP_LOGCAT = "logcat"
OP_RENDER = "renderuj"
OP_SHEET = "arkusz"
OP_PREVIEW = "podglad"
OP_CHANGE_PROFILE = "zmien-profil"
OP_SCREEN = "ekran"
OP_VNC = "vnc"
OP_TAP = "dotknij"
OP_SWIPE = "przesun"
OP_TYPE = "pisz"
OP_KEY = "klawisz"

FLAG_JOB = "--zadanie"
FLAG_WAIT = "--czekaj"
FLAG_PROFILE = "--profil"
FLAG_PROJECT = "--projekt"
FLAG_TIME = "--czas"
FLAG_DESKTOP = "--pulpit"
FLAG_TARGET = "--do"
FLAG_REPLACE = "--zastap"
FLAG_LINES = "--linie"
FLAG_FILTER = "--filtr"
FLAG_LIST = "--lista"
FLAG_ALL = "--wszystkie"
FLAG_CANCEL = "--anuluj"
FLAG_FETCH = "--pobierz"
FLAG_SAMPLES = "--probki"
FLAG_RESOLUTION = "--rozdzielczosc"
FLAG_FRAMES = "--klatki"
FLAG_FORMAT = "--format"
FLAG_QUALITY = "--jakosc"
FLAG_FPS = "--fps"
FLAG_CRF = "--crf"
FLAG_STATE = "--stan"
FLAG_FILE = "--plik"

# Słownik przypisuje nazwom publicznym (angielskim) wartości `--profil` klienta danaco-vm.
STUDIO_PROFILES = {"graphics": "grafika", "web": "strony", "3d": "3d", "animation": "animacja", "video": "wideo"}
ANDROID_PROFILES = {"phone": "telefon", "tablet": "tablet"}

# Słownik wskazuje katalogi skilli maszyn w katalogu programów.
POOL_SKILLS = {"windows": "maszyna-windows", "android": "android-emulator", "linux": "maszyna-linux",
               "design-studio": "vm-design-studio"}
COMMON_SKILL = "maszyny-wirtualne"

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
