#pragma once

#include <atomic>
#include <functional>

/**
 * @brief Surface-only Over-The-Air (OTA) firmware/filesystem updater wrapper.
 *
 * All lifecycle methods (`configure`, `start`, `stop`, `handle`) are called
 * exclusively from the Core 0 `FloatComms` task so `ArduinoOTA` is never
 * touched concurrently across FreeRTOS tasks.
 *
 * State queries (`isReady`, `isInProgress`) use `std::atomic<bool>` so Core 1
 * can safely check `isInProgress()` before starting a dive.
 */
class FloatOta {
public:
    /// Optional hook invoked right before flashing starts (`is_filesystem == true` for LittleFS image).
    using PreFlashCallback = std::function<void(bool is_filesystem)>;

    FloatOta() = default;

    /// Configure hostname, optional password, and optional pre-flash safety callback.
    void configure(const char* hostname,
                   const char* password,
                   PreFlashCallback pre_flash_cb = nullptr);

    /// Start UDP :3232 + mDNS OTA listener (call once Wi-Fi has a valid IP).
    void start();

    /// Tear down UDP :3232 + mDNS listener (call before WIFI_OFF or on Wi-Fi drop).
    void stop();

    /// Non-blocking poll; call periodically from Core 0 while Wi-Fi is connected.
    void handle();

    bool isReady() const { return active_.load(std::memory_order_relaxed); }
    bool isInProgress() const { return in_progress_.load(std::memory_order_acquire); }

private:
    const char* hostname_ = "aurobotics-float";
    const char* password_ = nullptr;
    PreFlashCallback pre_flash_cb_;
    bool configured_ = false;

    std::atomic<bool> active_{false};
    std::atomic<bool> in_progress_{false};
};
