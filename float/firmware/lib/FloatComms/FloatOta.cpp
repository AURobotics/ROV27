#include "FloatOta.h"

#include <Arduino.h>
#include <ArduinoOTA.h>

void FloatOta::configure(const char* hostname,
                         const char* password,
                         PreFlashCallback pre_flash_cb) {
    if (hostname && hostname[0] != '\0') {
        hostname_ = hostname;
    }
    password_ = (password && password[0] != '\0') ? password : nullptr;
    pre_flash_cb_ = std::move(pre_flash_cb);

    ArduinoOTA.setHostname(hostname_);
    if (password_) {
        ArduinoOTA.setPassword(password_);
    }

    // Do not auto-reboot silently before callbacks finish; default true is fine,
    // kept explicit here for clarity.
    ArduinoOTA.setRebootOnSuccess(true);

    ArduinoOTA.onStart([this]() {
        in_progress_.store(true, std::memory_order_release);
        const bool is_fs = (ArduinoOTA.getCommand() == U_SPIFFS);
        Serial.printf("[OTA] Start updating %s...\n", is_fs ? "filesystem" : "firmware");
        if (pre_flash_cb_) {
            pre_flash_cb_(is_fs);
        }
    });

    ArduinoOTA.onProgress([](unsigned int progress, unsigned int total) {
        const unsigned int safe_total = (total > 0U) ? total : 1U;
        const unsigned int pct = (progress * 100U) / safe_total;
        Serial.printf("[OTA] Progress: %3u%% (%u / %u bytes)\r", pct, progress, total);
    });

    ArduinoOTA.onEnd([this]() {
        in_progress_.store(false, std::memory_order_release);
        Serial.println("\n[OTA] Update complete! Rebooting...");
    });

    ArduinoOTA.onError([this](ota_error_t error) {
        in_progress_.store(false, std::memory_order_release);
        const char* reason = "Unknown";
        switch (error) {
            case OTA_AUTH_ERROR:    reason = "Auth Failed"; break;
            case OTA_BEGIN_ERROR:   reason = "Begin Failed"; break;
            case OTA_CONNECT_ERROR: reason = "Connect Failed"; break;
            case OTA_RECEIVE_ERROR: reason = "Receive Failed"; break;
            case OTA_END_ERROR:     reason = "End Failed"; break;
            default: break;
        }
        Serial.printf("\n[OTA] Error[%u]: %s\n", static_cast<unsigned>(error), reason);
    });

    configured_ = true;
}

void FloatOta::start() {
    if (!configured_ || active_.load(std::memory_order_relaxed)) {
        return;
    }
    ArduinoOTA.begin();
    active_.store(true, std::memory_order_release);
    Serial.printf("[OTA] Ready on %s.local:3232\n", hostname_);
}

void FloatOta::stop() {
    if (!active_.load(std::memory_order_relaxed)) {
        return;
    }
    ArduinoOTA.end();
    active_.store(false, std::memory_order_release);
    in_progress_.store(false, std::memory_order_release);
    Serial.println("[OTA] Stopped listener");
}

void FloatOta::handle() {
    if (active_.load(std::memory_order_relaxed)) {
        ArduinoOTA.handle();
    }
}
