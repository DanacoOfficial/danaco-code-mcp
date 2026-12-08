# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/github_workflow.py
# Responsibility:   The GitHub workflow of the github variant (manual dispatch only) and its installation into a repository on explicit request.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Workflow `.github/workflows/git-test.yml` wariantu github. Wzorzec repozytorium Danaco nie zawiera workflow (testy działają na serwerze Danaco),
więc plik trafia do repozytorium wyłącznie poleceniem `danaco-git-test github install`.

Workflow ma tylko wyzwalacz `workflow_dispatch` (żadnego uruchomienia przy push ani pull request). Jedno uruchomienie testuje jedną maszynę:
wejścia `commit`, `scope` (full albo release), `machine`, `run_id` (przebieg hosta, część nazwy uruchomienia), `areas` i `code_ref` (tag wydania
danaco-code-mcp z pakietem `danaco_git_test`, pobieranego z tokenem z sekretu `DANACO_GIT_TEST_TOKEN`). Wejścia trafiają do kroków przez zmienne
środowiska, nigdy przez podstawienie w treści polecenia. Krok `danaco_git_test.github_job` aktualizuje przebieg sprawdzenia `danaco/git-test
(<maszyna>)` co 10 s i zapisuje raport JSON jako artefakt `git-test-<maszyna>`."""
from __future__ import annotations

import os

PATH = ".github/workflows/git-test.yml"
RUNNERS = {"linux": "ubuntu-latest", "linux-arm64": "ubuntu-24.04-arm", "windows-x64": "windows-latest", "windows-arm64": "windows-11-arm",
           "android": "ubuntu-latest"}
CODE_REPOSITORY = "DanacoOfficial/danaco-code-mcp"
TOKEN_SECRET = "DANACO_GIT_TEST_TOKEN"
ARTIFACT_PREFIX = "git-test-"
REPORT_NAME = "git-test-report.json"

_RUNNER_MAP = "{" + ",".join(f'"{name}":"{runner}"' for name, runner in RUNNERS.items()) + "}"
_MACHINES = ", ".join(RUNNERS)

WORKFLOW = f"""# Workflow wariantu github programu danaco-git-test; instaluje go polecenie `danaco-git-test github install`.
# Uruchamia go wyłącznie danaco-git-test (gh workflow run), jedna maszyna na uruchomienie; zdarzenia repozytorium go nie uruchamiają.
name: git-test
run-name: "git-test ${{{{ inputs.run_id }}}} ${{{{ inputs.machine }}}}"
on:
  workflow_dispatch:
    inputs:
      commit:
        description: "Commit testowany (pełny SHA)"
        required: true
        type: string
      scope:
        description: "Zakres: full albo release"
        required: true
        default: full
        type: choice
        options: [full, release]
      machine:
        description: "Platforma"
        required: true
        type: choice
        options: [{_MACHINES}]
      run_id:
        description: "Identyfikator przebiegu danaco-git-test na hoście"
        required: true
        type: string
      areas:
        description: "Obszary po przecinku (puste: wszystkie obszary zakresu)"
        required: false
        default: ""
        type: string
      code_ref:
        description: "Tag wydania {CODE_REPOSITORY} z pakietem danaco_git_test"
        required: true
        type: string
permissions:
  contents: read
  checks: write
concurrency:
  group: git-test-${{{{ inputs.run_id }}}}-${{{{ inputs.machine }}}}
  cancel-in-progress: true
jobs:
  git-test:
    runs-on: ${{{{ fromJSON('{_RUNNER_MAP}')[inputs.machine] }}}}
    timeout-minutes: 360
    steps:
      - name: Repozytorium na testowanym commicie
        uses: actions/checkout@v4
        with:
          ref: ${{{{ inputs.commit }}}}
          fetch-depth: 0
      - name: Pakiet danaco_git_test z wydania
        uses: actions/checkout@v4
        with:
          repository: {CODE_REPOSITORY}
          ref: ${{{{ inputs.code_ref }}}}
          token: ${{{{ secrets.{TOKEN_SECRET} }}}}
          path: .danaco-git-test/code
          sparse-checkout: services/git-test/src
      - name: Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - name: Pamięć podręczna kompilacji
        uses: actions/cache@v4
        with:
          path: .danaco-git-test/cache
          key: git-test-${{{{ runner.os }}}}-${{{{ runner.arch }}}}-${{{{ hashFiles('**/Cargo.lock', '**/go.sum', '**/package-lock.json', '**/pnpm-lock.yaml', '**/uv.lock', '**/requirements*.txt') }}}}
          restore-keys: git-test-${{{{ runner.os }}}}-${{{{ runner.arch }}}}-
      - name: danaco-git-test
        shell: bash
        env:
          GH_TOKEN: ${{{{ github.token }}}}
          PYTHONPATH: .danaco-git-test/code/services/git-test/src
          DANACO_CODE_MCP_GIT_TEST_CACHE_DIR: ${{{{ github.workspace }}}}/.danaco-git-test/cache
          DANACO_CODE_MCP_GIT_TEST_RUNS_DIR: ${{{{ runner.temp }}}}/git-test-runs
          INPUT_COMMIT: ${{{{ inputs.commit }}}}
          INPUT_SCOPE: ${{{{ inputs.scope }}}}
          INPUT_MACHINE: ${{{{ inputs.machine }}}}
          INPUT_RUN_ID: ${{{{ inputs.run_id }}}}
          INPUT_AREAS: ${{{{ inputs.areas }}}}
          REPORT_FILE: ${{{{ runner.temp }}}}/{REPORT_NAME}
        run: python -m danaco_git_test.github_job --commit "$INPUT_COMMIT" --scope "$INPUT_SCOPE" --machine "$INPUT_MACHINE" --run-id "$INPUT_RUN_ID" --areas "$INPUT_AREAS" --report "$REPORT_FILE"
      - name: Raport
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: {ARTIFACT_PREFIX}${{{{ inputs.machine }}}}
          path: ${{{{ runner.temp }}}}/{REPORT_NAME}
          if-no-files-found: warn
          retention-days: 7
"""


class WorkflowError(Exception):
    """Wyjątek WorkflowError oznacza istniejący plik workflow o innej treści bez zgody na nadpisanie."""


def install(root: str, force: bool = False) -> str:
    """Funkcja zapisuje workflow w repozytorium `root` i zwraca ścieżkę pliku; inny istniejący plik bez `force` to WorkflowError, ten sam pozostaje bez zmian."""
    path = os.path.join(root, PATH)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as stream:
            if stream.read() == WORKFLOW:
                return path
        if not force:
            raise WorkflowError(f"plik {PATH} istnieje i ma inną treść; nadpisanie: danaco-git-test github install --force")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(WORKFLOW)
    return path

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
