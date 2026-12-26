#include <Arduino.h>

#include "FloatComms.h"
#include "float_config.h"
#include "secrets.h"

namespace {

FloatComms g_comms;

} // namespace

void setup() {
    Serial.begin(115200);
    delay(300);

    FloatComms::Config cfg;
    cfg.wifi_ssid        = WIFI_SSID;
    cfg.wifi_password    = WIFI_PASSWORD;
    cfg.company_id       = FLOAT_COMPANY_ID;
    cfg.mqtt_broker_host = MQTT_BROKER_HOST;
    cfg.mqtt_broker_port = FLOAT_MQTT_PORT;
    cfg.ota_hostname     = FLOAT_OTA_HOSTNAME;
#ifdef FLOAT_OTA_PASSWORD_OVERRIDE
    cfg.ota_password     = FLOAT_OTA_PASSWORD_OVERRIDE;
#else
    cfg.ota_password     = FLOAT_OTA_PASSWORD;
#endif
    cfg.ota_enabled      = FLOAT_OTA_ENABLED_DEFAULT;

    if (!g_comms.begin(cfg)) {
        Serial.println("[Main] FATAL: FloatComms failed to initialize!");
    }
}

void loop() {
    vTaskDelay(pdMS_TO_TICKS(50));
}
