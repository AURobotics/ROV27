#pragma once

#include <atomic>
#include <stdint.h>

/**
 * @brief Surface-only Over-The-Air (OTA) firmware updater (firmware-only; rejects FS images).
 *
 * Wraps ESP32's global `ArduinoOTA` singleton from Core 0 (`FloatComms`):
 * - `handle()` is non-blocking while idle, but blocks Core 0 for ~10-30 s during an active
 *   upload (do not attach a short `esp_task_wdt` to Core 0's comms task).
 * - `stop()` calls `ArduinoOTA.end()`, which also stops global `MDNS`.
 * - Core 1 can safely poll `isInProgress()` to block dives while flashing.
 */
class FloatOta {
public:
    FloatOta() = default;
    FloatOta(const FloatOta&) = delete;
    FloatOta& operator=(const FloatOta&) = delete;

    /// One-time setup of hostname and optional password.
    void configure(const char* hostname, const char* password);

    /// Bind UDP :3232 + mDNS OTA listener (call once Wi-Fi has an IP).
    void start();

    /// Tear down UDP :3232 + mDNS listener (call before WIFI_OFF or on Wi-Fi drop).
    void stop();

    /// Poll UDP :3232 while surfaced and connected.
    void handle();

    bool isReady() const { return active_.load(std::memory_order_relaxed); }
    bool isInProgress() const { return in_progress_.load(std::memory_order_acquire); }

private:
    bool configured_ = false;
    uint8_t last_progress_pct_ = 255;

    std::atomic<bool> active_{false};
    std::atomic<bool> in_progress_{false};
};
