#pragma once

#include <stdint.h>

// ============================================================================
// ROV27 Float — Firmware Configuration
// ============================================================================

// Company number assigned by MATE prior to competition (e.g. "EX01")
inline constexpr const char* FLOAT_COMPANY_ID = "EX00";

// Over-The-Air (OTA) firmware upload settings (testing/debugging only; matches [env:ota])
inline constexpr const char* FLOAT_OTA_HOSTNAME        = "aurobotics-float-ex00";
inline constexpr const char* FLOAT_OTA_PASSWORD        = "rov27-float-ota";
inline constexpr bool        FLOAT_OTA_ENABLED_DEFAULT = true;

// MQTT broker & topic settings
inline constexpr const char* FLOAT_MQTT_CLIENT_ID        = "aurobotics-float-ex00";
inline constexpr const char* FLOAT_MQTT_TOPIC_PREFIX     = "aurobotics/float";
inline constexpr uint16_t    FLOAT_MQTT_PORT             = 1883;
inline constexpr int         FLOAT_MQTT_KEEPALIVE_S      = 30; // ESP-IDF sends PINGREQ at keepalive/2 (15 s)
inline constexpr uint32_t    FLOAT_MQTT_DRAIN_TIMEOUT_MS = 2000;

// Non-blocking Wi-Fi reconnect timing (runs inside Core 0 task, zero delay() loops)
// - COOLDOWN_MS: wait after a disconnect event before kicking off a fresh scan/connect
// - ATTEMPT_TIMEOUT_MS: give WPA2 + DHCP enough time to finish before restarting an attempt
inline constexpr uint32_t FLOAT_WIFI_RETRY_COOLDOWN_MS  = 3000;
inline constexpr uint32_t FLOAT_WIFI_ATTEMPT_TIMEOUT_MS = 10000;

// Core 0 Comms FreeRTOS task parameters (Core 0 shares affinity with ESP32 Wi-Fi/TCP stack)
inline constexpr uint32_t FLOAT_COMMS_TASK_STACK_BYTES = 8192;
inline constexpr uint8_t  FLOAT_COMMS_TASK_PRIORITY    = 1;
inline constexpr uint8_t  FLOAT_COMMS_TASK_CORE        = 0;
inline constexpr uint32_t FLOAT_COMMS_TASK_PERIOD_MS   = 50;
