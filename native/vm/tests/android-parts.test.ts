// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { deviceProfile } from "../local/android.ts";
import { androidDockerfile } from "../local/android-image.ts";
import { keyCode, touchCommand } from "../local/android-input.ts";
import { ANDROID, readAndroidSettings, screenOf } from "../local/android-settings.ts";
import { slotCount } from "../local/android-slots.ts";
import { systemImageParts, templateConfiguration, templateSettings } from "../local/android-template.ts";
import { decodeXml, uiElements } from "../local/android-ui.ts";

const settings = readAndroidSettings({});
const host = { cpus: 16, memoryMb: 32768, diskFreeGb: 100, kvm: true, programs: {} };

test("ustawienia: wartości domyślne, nadpisanie zmienną DANACO_VM_LOCAL_ANDROID_* i zapis ekranu profilu", () => {
  expect(settings).toEqual({ ...ANDROID });
  expect(readAndroidSettings({ DANACO_VM_LOCAL_ANDROID_IMAGE: "lokalny/android:2", DANACO_VM_LOCAL_ANDROID_SLOTS: "3" })).toMatchObject({ IMAGE: "lokalny/android:2", SLOTS: 3 });
  expect(screenOf("1080x2400@420")).toEqual({ width: "1080", height: "2400", density: "420" });
  expect(screenOf("1080x2400")).toBeNull();
});

test("profile urządzenia: nazwy publiczne i nazwy maszyn Danaco", () => {
  expect(deviceProfile("")).toBe("telefon");
  expect(deviceProfile("phone")).toBe("telefon");
  expect(deviceProfile("tablet")).toBe("tablet");
  expect(() => deviceProfile("zegarek")).toThrow("profil urządzenia: phone, tablet");
});

test("liczba gniazd ograniczona zasobami hosta", () => {
  expect(slotCount(settings, host)).toBe(2);
  expect(slotCount({ ...settings, SLOTS: 8 }, host)).toBe(4);
  expect(slotCount({ ...settings, SLOTS: 8 }, { ...host, memoryMb: 9000 })).toBe(2);
  expect(slotCount(settings, { ...host, cpus: 2, memoryMb: 2048 })).toBe(1);
});

test("przepis obrazu: biblioteki emulatora, Java, pakiety SDK z obrazem systemu, bundletool i curl urządzenia z ustawień", () => {
  const recipe = androidDockerfile({ ...settings, SDK_PACKAGES: "platform-tools emulator build-tools;35.0.0", SYSTEM_IMAGE: "system-images;android-34;default;x86_64", CONTAINER_SDK_DIR: "/opt/sdk" });
  expect(recipe.split("\n")[0]).toBe("FROM " + ANDROID.BASE_IMAGE);
  expect(recipe).toContain(" && apt-get install -y --no-install-recommends libx11-6 ");
  expect(recipe).toContain(" socat curl unzip xz-utils openjdk-17-jre-headless \\\n");
  expect(recipe).toContain("ENV ANDROID_SDK_ROOT=/opt/sdk ANDROID_HOME=/opt/sdk");
  expect(recipe).toContain("yes | /opt/sdk/cmdline-tools/latest/bin/sdkmanager --sdk_root=/opt/sdk --licenses >/dev/null");
  expect(recipe).toContain("sdkmanager --sdk_root=/opt/sdk 'platform-tools' 'emulator' 'build-tools;35.0.0' 'system-images;android-34;default;x86_64'");
  expect(recipe).toContain("curl -fsSL -o /tmp/cmdline-tools.zip '" + ANDROID.CMDLINE_TOOLS_URL + "'");
  expect(recipe).toContain("RUN chmod -R a+rX /opt/sdk /opt/bundletool /opt/urzadzenie");
  const custom = androidDockerfile({ ...settings, DEVICE_CURL_URL: "https://mirror.example/curl.tar.xz", DEVICE_CURL_SHA256: "ab".repeat(32), DEVICE_DOH_URL: "https://dns.example/dns-query", DEVICE_BIN_DIR: "/data/local/tmp/narzedzia" });
  expect(custom).toContain(" && curl -fsSL -o /tmp/curl.tar.xz 'https://mirror.example/curl.tar.xz' \\\n && echo '" + "ab".repeat(32) + "  /tmp/curl.tar.xz' | sha256sum -c - \\\n");
  expect(custom).toContain("'exec /data/local/tmp/narzedzia/curl-statyczny --doh-url https://dns.example/dns-query \"$@\"' > /opt/urzadzenie/bin/curl");
});

test("konfiguracja AVD wzorca i ustawienia urządzenia według maszyn Danaco", () => {
  expect(systemImageParts(settings)).toEqual({ path: "system-images/android-35/google_apis/x86_64/", target: "android-35", tag: "google_apis", abi: "x86_64" });
  expect(() => systemImageParts({ ...settings, SYSTEM_IMAGE: "android-35" })).toThrow("DANACO_VM_LOCAL_ANDROID_SYSTEM_IMAGE");
  expect(templateConfiguration(settings)).toMatchObject({ AvdId: "danaco", "abi.type": "x86_64", "hw.cpu.ncore": "4", "hw.ramSize": "4096", "disk.dataPartition.size": "8G", "hw.lcd.width": "1080", "hw.lcd.density": "420", "PlayStore.enabled": "false", "fastboot.forceColdBoot": "yes" });
  expect(() => templateConfiguration({ ...settings, PHONE_SCREEN: "duży" })).toThrow("DANACO_VM_LOCAL_ANDROID_PHONE_SCREEN");
  expect(templateSettings({ ...settings, TIMEZONE: "UTC", LOCALE: "en-US" }).slice(-3)).toEqual(["cmd alarm set-timezone UTC", "setprop persist.sys.timezone UTC", "setprop persist.sys.locale en-US"]);
});

test("gesty dotyku: polecenia input, nazwy klawiszy i odrzucenie niedozwolonych danych", () => {
  expect(touchCommand(settings, { action: "tap", x: 5, y: 7 })).toBe("input tap 5 7");
  expect(touchCommand({ ...settings, SWIPE_MS: 500 }, { action: "swipe", x: 1, y: 2, x2: 3, y2: 4 })).toBe("input swipe 1 2 3 4 500");
  expect(touchCommand(settings, { action: "type", text: "it's ok" })).toBe("input text 'it'\\''s%sok'");
  expect(touchCommand(settings, { action: "key", key: "Enter" })).toBe("input keyevent KEYCODE_ENTER");
  expect(keyCode("keycode_camera")).toBe("KEYCODE_CAMERA");
  expect(keyCode("66")).toBe("66");
  expect(() => keyCode("hiper")).toThrow('nieznany klawisz "hiper"');
  expect(() => touchCommand(settings, { action: "tap", x: 9000, y: 1 })).toThrow("współrzędne podaje się w pikselach ekranu od 0 do 8192");
  expect(() => touchCommand(settings, { action: "type", text: "" })).toThrow("pisz: od 1 do 500 znaków ASCII");
  expect(() => touchCommand({ ...settings, TYPE_MAX_CHARS: 3 }, { action: "type", text: "abcd" })).toThrow("pisz: od 1 do 3 znaków ASCII");
});

test("drzewo interfejsu: elementy z tekstem, opisem albo klikalne, środek i granice, limit i encje XML", () => {
  const dump = [
    "<?xml version='1.0' encoding='UTF-8' standalone='yes' ?><hierarchy rotation=\"0\">",
    '<node text="Dalej &#8594; &quot;OK&quot;" resource-id="a:id/next" class="android.widget.Button" content-desc="" clickable="true" bounds="[0,10][100,30]"/>',
    '<node text="" resource-id="" class="android.view.View" content-desc="Ikona" clickable="false" bounds="[5,5][9,9]">',
    '<node text="" resource-id="" class="android.widget.FrameLayout" content-desc="" clickable="true" bounds="[0,0][2,2]"/>',
    "</node></hierarchy>",
  ].join("");
  expect(uiElements(dump, 300)).toEqual({
    elementy: [
      { tekst: 'Dalej → "OK"', id: "a:id/next", klasa: "Button", klikalny: true, srodek: [50, 20], granice: [0, 10, 100, 30] },
      { opis: "Ikona", klasa: "View", srodek: [7, 7], granice: [5, 5, 9, 9] },
      { klasa: "FrameLayout", klikalny: true, srodek: [1, 1], granice: [0, 0, 2, 2] },
    ],
    liczba: 3,
  });
  expect(uiElements(dump, 1).elementy).toHaveLength(1);
  expect(decodeXml("&lt;a&gt; &amp;amp; &#x41;&apos;")).toBe("<a> &amp; A'");
  expect(() => uiElements("ERROR: null root node returned by UiTestAutomationBridge.", 300)).toThrow("zrzut drzewa interfejsu (uiautomator) nie powiódł się");
});
