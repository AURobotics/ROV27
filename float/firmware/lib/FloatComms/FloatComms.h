#pragma once

#include <Arduino.h>
#include <IPAddress.h>
#include <WiFi.h>
#include <atomic>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <stddef.h>
#include <stdint.h>

#include "FloatOta.h"
#include "float_config.h"

/**
 * @brief Core 0 Network & Communications Manager (Slice 1: Wi-Fi + Radio Gating + OTA).
 *
 * Design principles:
 * 1. Runs in its own FreeRTOS task pinned to Core 0 (same core as ESP32 Wi-Fi/TCP stack).
 * 2. Zero blocking `delay()` reconnect loops: uses `WiFi.onEvent` + timed non-blocking retries.
 * 3. Separates intentional `WIFI_OFF` (underwater dive / pneumatic burst) from accidental
 *    surface drops via `radio_requested_` vs `radio_active_`.
 * 4. All `WiFi.*` and `ArduinoOTA.*` calls execute strictly inside Core 0's `taskLoop()`;
 *    other tasks (Core 1 control / Serial) interact only through lock-free atomics.
 */
class FloatComms {
public:
    struct Config {
        const char* wifi_ssid             = nullptr;
        const char* wifi_password         = nullptr;
        const char* ota_hostname          = FLOAT_OTA_HOSTNAME;
        const char* ota_password          = FLOAT_OTA_PASSWORD;
        bool        ota_enabled           = FLOAT_OTA_ENABLED_DEFAULT;
        uint32_t    retry_cooldown_ms     = FLOAT_WIFI_RETRY_COOLDOWN_MS;
        uint32_t    attempt_timeout_ms    = FLOAT_WIFI_ATTEMPT_TIMEOUT_MS;
        uint32_t    task_stack_bytes      = FLOAT_COMMS_TASK_STACK_BYTES;
        uint8_t     task_priority         = FLOAT_COMMS_TASK_PRIORITY;
        uint8_t     task_core             = FLOAT_COMMS_TASK_CORE;
        uint32_t    task_period_ms        = FLOAT_COMMS_TASK_PERIOD_MS;
    };

    FloatComms() = default;
    ~FloatComms() = default;

    FloatComms(const FloatComms&) = delete;
    FloatComms& operator=(const FloatComms&) = delete;

    /// Initialize Wi-Fi event hooks, configure OTA, and launch the Core 0 FreeRTOS task.
    bool begin(const Config& cfg);

    // ---- Thread-safe controls (safe to call from Core 1 or Serial at any time) ----

    /// Enable (`true` on surface) or completely power down (`false` -> WIFI_OFF underwater) RF.
    void setRadioEnabled(bool enabled);

    /// Enable or disable the surface OTA listener at runtime.
    void setOtaEnabled(bool enabled);

    // ---- Lock-free status getters (safe to call from any task) ----

    bool isRadioRequested() const { return radio_requested_.load(std::memory_order_relaxed); }
    bool isRadioActive() const { return radio_active_.load(std::memory_order_relaxed); }
    bool isWifiConnected() const { return got_ip_.load(std::memory_order_acquire); }
    bool isOtaEnabled() const { return ota_requested_.load(std::memory_order_relaxed); }
    bool isOtaReady() const { return ota_.isReady(); }
    bool isOtaInProgress() const { return ota_.isInProgress(); }
    int8_t rssi() const { return rssi_dbm_.load(std::memory_order_relaxed); }
    IPAddress localIp() const { return IPAddress(ip_raw_.load(std::memory_order_relaxed)); }

    /// Format current IPv4 into caller-provided buffer (writes "0.0.0.0" when offline).
    void formatIp(char* out, size_t out_len) const;

private:
    static void taskEntry(void* arg);
    void taskLoop();

    void handleRadioPowerTransition(uint32_t now_ms);
    void handleWifiLifecycle(uint32_t now_ms);
    void startWifiAttempt(uint32_t now_ms);

    // Slice 2 hooks (FloatMQTT will plug in right here):
    void onNetworkUp();
    void onNetworkDown();

    Config cfg_{};
    FloatOta ota_;
    TaskHandle_t task_handle_ = nullptr;
    wifi_event_id_t evt_got_ip_id_ = 0;
    wifi_event_id_t evt_disconnected_id_ = 0;

    // Cross-task atomic requests & state flags
    std::atomic<bool>     radio_requested_{true};
    std::atomic<bool>     radio_active_{false};
    std::atomic<bool>     ota_requested_{true};
    std::atomic<bool>     got_ip_{false};
    std::atomic<uint32_t> ip_raw_{0};
    std::atomic<int8_t>   rssi_dbm_{0};
    std::atomic<uint32_t> last_disconnect_ms_{0};

    // Core 0 task-local state (only accessed inside taskLoop)
    bool     was_network_up_          = false;
    bool     attempt_in_flight_       = false;
    uint32_t last_attempt_start_ms_   = 0;
    uint32_t last_rssi_sample_ms_     = 0;
};
