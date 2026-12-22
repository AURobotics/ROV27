#include <Arduino.h>

#include "FloatComms.h"
#include "float_config.h"
#include "secrets.h"

namespace {

FloatComms g_comms;


void printStatus() {
    char ip_buf[16];
    g_comms.formatIp(ip_buf, sizeof(ip_buf));

    Serial.printf(
        "[Status] loop_core=%d | radio_req=%d radio_act=%d | wifi_ip=%s (%s) | "
        // "rssi=%d dBm | "
        "ota_en=%d ota_ready=%d ota_busy=%d\n",
        xPortGetCoreID(),
        g_comms.isRadioRequested() ? 1 : 0,
        g_comms.isRadioActive() ? 1 : 0,
        g_comms.isWifiConnected() ? "YES" : "NO",
        ip_buf,
        // static_cast<int>(g_comms.rssi()),
        g_comms.isOtaEnabled() ? 1 : 0,
        g_comms.isOtaReady() ? 1 : 0,
        g_comms.isOtaInProgress() ? 1 : 0);
}

} // namespace

void setup() {
    Serial.begin(115200);
    delay(300);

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

    // Simulate surface operation
    // g_comms.setRadioEnabled(true);
    
    // Simulate underwater dive
    // This will power down the Wi-Fi and OTA
    // g_comms.setRadioEnabled(false);
    // g_comms.setOtaEnabled(false);

    vTaskDelay(pdMS_TO_TICKS(50));
}
