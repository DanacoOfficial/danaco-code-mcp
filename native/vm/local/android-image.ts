// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdirSync } from "node:fs";
import { join, posix } from "node:path";
import { AndroidError, containerRun, quoted, tail } from "./android-device.ts";
import type { AndroidRun } from "./android-device.ts";
import type { AndroidSettings } from "./android-settings.ts";

/** Wiersze dziennika budowy oznaczające kolejny krok (docker klasyczny, BuildKit, podman). */
const BUILD_STEP = /^(Step \d+\/\d+|#\d+ \[|STEP \d+\/\d+)/;
const PROGRESS_CHARS = 160;

function words(text: string): string[] {
  return text.split(/\s+/).filter((word) => word !== "");
}

/**
 * Przepis obrazu stosu android według kontenera maszyn Danaco: biblioteki emulatora bez okna, a ponadto (bo forma
 * lokalna nie ma półki programów hosta) Java, Android SDK z emulatorem i obrazem systemu oraz bundletool.
 */
function androidDockerfile(settings: AndroidSettings): string {
  const sdk = settings.CONTAINER_SDK_DIR;
  const tools = sdk + "/cmdline-tools";
  const sdkmanager = tools + "/latest/bin/sdkmanager --sdk_root=" + sdk;
  const packages = [...words(settings.SDK_PACKAGES), settings.SYSTEM_IMAGE].map(quoted).join(" ");
  const bundletoolDir = posix.dirname(settings.CONTAINER_BUNDLETOOL);
  return [
    "FROM " + settings.BASE_IMAGE,
    "ARG DEBIAN_FRONTEND=noninteractive",
    "RUN apt-get update \\",
    " && apt-get install -y --no-install-recommends " + [...words(settings.SYSTEM_PACKAGES), ...words(settings.JAVA_PACKAGE)].join(" ") + " \\",
    " && rm -rf /var/lib/apt/lists/*",
    "ENV ANDROID_SDK_ROOT=" + sdk + " ANDROID_HOME=" + sdk,
    "RUN mkdir -p " + tools + " \\",
    " && curl -fsSL -o /tmp/cmdline-tools.zip " + quoted(settings.CMDLINE_TOOLS_URL) + " \\",
    " && unzip -q /tmp/cmdline-tools.zip -d " + tools + " \\",
    " && mv " + tools + "/cmdline-tools " + tools + "/latest \\",
    " && rm /tmp/cmdline-tools.zip",
    "RUN yes | " + sdkmanager + " --licenses >/dev/null \\",
    " && " + sdkmanager + " " + packages,
    "RUN mkdir -p " + bundletoolDir + " \\",
    " && curl -fsSL -o " + settings.CONTAINER_BUNDLETOOL + " " + quoted(settings.BUNDLETOOL_URL),
    "RUN chmod -R a+rX " + sdk + " " + bundletoolDir,
    'LABEL org.opencontainers.image.title="danaco-vm-local-android" org.opencontainers.image.description="Emulator Androida bez okna formy lokalnej maszyn Danaco"',
    "",
  ].join("\n");
}

/** Buduje obraz stosu, gdy środowisko kontenerów go nie zna; przepis trafia na wejście `build -f -`. Zwraca `true` po budowie. */
async function ensureImage(run: AndroidRun): Promise<boolean> {
  const settings = run.settings;
  const present = await containerRun(run, ["image", "inspect", settings.IMAGE], settings.STEP_TIMEOUT_S);
  if (present.exitCode === 0) return false;
  const call = run.local.call;
  call.progress("Budowa obrazu " + settings.IMAGE + " (jednorazowo: Android SDK, emulator, obraz systemu, Java, bundletool)");
  const context = join(run.local.stateDir, "image-context");
  mkdirSync(context, { recursive: true });
  const onLine = (_stream: "stdout" | "stderr", line: string): void => {
    if (BUILD_STEP.test(line)) call.progress(("obraz android: " + line).slice(0, PROGRESS_CHARS));
  };
  const built = await containerRun(run, ["build", "-t", settings.IMAGE, "-f", "-", context], settings.BUILD_TIMEOUT_S, { stdin: androidDockerfile(settings), onLine });
  if (built.exitCode !== 0) throw new AndroidError("budowa obrazu " + settings.IMAGE + " nie powiodła się: " + tail(built.stdout + "\n" + built.stderr, 600));
  return true;
}

export { androidDockerfile, ensureImage, words };
