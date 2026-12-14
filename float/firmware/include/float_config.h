#pragma once

#include <stdint.h>

// ============================================================================
// ROV27 Float — Firmware Configuration (Slice 1: Core 0 Wi-Fi + Radio + OTA)
// ============================================================================

// Company number assigned by MATE prior to competition (e.g. "EX01")
inline constexpr const char* FLOAT_COMPANY_ID = "EX00";

// Over-The-Air (OTA) firmware upload settings (matches [env:ota] in platformio.ini)
inline constexpr const char* FLOAT_OTA_HOSTNAME        = "aurobotics-float-ex00";
inline constexpr const char* FLOAT_OTA_PASSWORD        = "rov27-float-ota";
inline constexpr bool        FLOAT_OTA_ENABLED_DEFAULT = true;

// Non-blocking Wi-Fi reconnect timing (runs inside Core 0 task, zero delay() loops)
// - COOLDOWN_MS: wait after a disconnect event before kicking off a fresh scan/connect
// - ATTEMPT_TIMEOUT_MS: give WPA2 + DHCP enough time to finish before restarting an attempt
inline constexpr uint32_t FLOAT_WIFI_RETRY_COOLDOWN_MS  = 3000;
inline constexpr uint32_t FLOAT_WIFI_ATTEMPT_TIMEOUT_MS = 10000;

// Core 0 Comms FreeRTOS task parameters (Core 0 shares affinity with ESP32 Wi-Fi/TCP stack)
inline constexpr uint32_t FLOAT_COMMS_TASK_STACK_BYTES = 6144;
inline constexpr uint8_t  FLOAT_COMMS_TASK_PRIORITY    = 1;
inline constexpr uint8_t  FLOAT_COMMS_TASK_CORE        = 0;
inline constexpr uint32_t FLOAT_COMMS_TASK_PERIOD_MS   = 50;
