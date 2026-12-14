#include <Arduino.h>

#include "FloatComms.h"
#include "float_config.h"
#include "secrets.h"

namespace {

FloatComms g_comms;

void printHelp() {
    Serial.println("\n=== ROV27 Float — Slice 1 (Core 0 Wi-Fi + Radio + OTA) ===");
    Serial.println("  [1] Surface mode -> setRadioEnabled(true)  (Wi-Fi STA + OTA)");
    Serial.println("  [0] Dive mode    -> setRadioEnabled(false) (stop OTA + WIFI_OFF)");
    Serial.println("  [o] Toggle OTA listener ON/OFF while surfaced");
    Serial.println("  [s] Print current Core 0 status (IP, RSSI, OTA)");
    Serial.println("  [h] Show this help menu\n");
}

void printStatus() {
    char ip_buf[16];
    g_comms.formatIp(ip_buf, sizeof(ip_buf));

    Serial.printf(
        "[Status] loop_core=%d | radio_req=%d radio_act=%d | wifi_ip=%s (%s) | rssi=%d dBm | "
        "ota_en=%d ota_ready=%d ota_busy=%d\n",
        xPortGetCoreID(),
        g_comms.isRadioRequested() ? 1 : 0,
        g_comms.isRadioActive() ? 1 : 0,
        g_comms.isWifiConnected() ? "YES" : "NO",
        ip_buf,
        static_cast<int>(g_comms.rssi()),
        g_comms.isOtaEnabled() ? 1 : 0,
        g_comms.isOtaReady() ? 1 : 0,
        g_comms.isOtaInProgress() ? 1 : 0);
}

} // namespace

void setup() {
    Serial.begin(115200);
    delay(300);

    printHelp();

    FloatComms::Config cfg;
    cfg.wifi_ssid     = WIFI_SSID;
    cfg.wifi_password = WIFI_PASSWORD;
    cfg.ota_hostname  = FLOAT_OTA_HOSTNAME;
#ifdef FLOAT_OTA_PASSWORD_OVERRIDE
    cfg.ota_password  = FLOAT_OTA_PASSWORD_OVERRIDE;
#else
    cfg.ota_password  = FLOAT_OTA_PASSWORD;
#endif
    cfg.ota_enabled   = FLOAT_OTA_ENABLED_DEFAULT;

    if (!g_comms.begin(cfg)) {
        Serial.println("[Main] FATAL: FloatComms failed to initialize!");
    }
}

void loop() {
    // Interactive USB Serial test harness (runs on Core 1 while FloatComms runs on Core 0)
    while (Serial.available() > 0) {
        const char ch = static_cast<char>(Serial.read());
        switch (ch) {
            case '1':
                Serial.println("[Main] Requesting Radio ON (simulating surface)...");
                g_comms.setRadioEnabled(true);
                break;
            case '0':
                Serial.println("[Main] Requesting Radio OFF (simulating underwater dive)...");
                g_comms.setRadioEnabled(false);
                break;
            case 'o':
            case 'O': {
                const bool next = !g_comms.isOtaEnabled();
                Serial.printf("[Main] Toggling OTA enabled -> %s\n", next ? "ON" : "OFF");
                g_comms.setOtaEnabled(next);
                break;
            }
            case 's':
            case 'S':
                printStatus();
                break;
            case 'h':
            case 'H':
                printHelp();
                break;
            default:
                break;
        }
    }

    vTaskDelay(pdMS_TO_TICKS(50));
}
