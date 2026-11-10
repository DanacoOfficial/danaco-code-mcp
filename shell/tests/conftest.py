# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Testy programu shell: domyślnie bez czekania wywołania na koniec zadania w tle (DANACO_CODE_CLI_TOOLS_SHELL_FOLLOW=0), aby testy
przejścia w tło widziały wynik `BG job-N` po 3 s; zachowanie z czekaniem sprawdza `test_follow.py`."""
import os

os.environ.setdefault("DANACO_CODE_CLI_TOOLS_SHELL_FOLLOW", "0")
