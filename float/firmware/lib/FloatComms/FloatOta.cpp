#include "FloatOta.h"

#include <Arduino.h>
#include <ArduinoOTA.h>
#include <Update.h>

void FloatOta::configure(const char* hostname, const char* password) {
    if (configured_) {
        return;
    }

    ArduinoOTA.setHostname((hostname && hostname[0] != '\0') ? hostname : "aurobotics-float");
    if (password && password[0] != '\0') {
        ArduinoOTA.setPassword(password);
    }
    ArduinoOTA.setRebootOnSuccess(true);

    ArduinoOTA.onStart([this]() {
        // Firmware-only OTA: abort before any data is written if a filesystem upload is sent.
        if (ArduinoOTA.getCommand() != U_FLASH) {
            Serial.println("[OTA] Rejected filesystem update (firmware-only)");
            Update.abort();
            return;
        }
        last_progress_pct_ = 255;
        in_progress_.store(true, std::memory_order_release);
        Serial.println("[OTA] Starting firmware update...");
    });

    // Throttle progress output to 5% steps so Serial TX doesn't slow down the transfer.
    ArduinoOTA.onProgress([this](unsigned int progress, unsigned int total) {
        if (!in_progress_.load(std::memory_order_relaxed)) {
            return;
        }
        const unsigned int safe_total = (total > 0U) ? total : 1U;
        const unsigned int pct = (progress * 100U) / safe_total;
        if (last_progress_pct_ == 255U || pct == 100U ||
            pct >= static_cast<unsigned int>(last_progress_pct_) + 5U) {
            last_progress_pct_ = static_cast<uint8_t>(pct);
            Serial.printf("[OTA] Progress: %3u%% (%u / %u bytes)\n", pct, progress, total);
        }
    });

    ArduinoOTA.onEnd([this]() {
        in_progress_.store(false, std::memory_order_release);
        Serial.println("[OTA] Update complete! Rebooting...");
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
        Serial.printf("[OTA] Error[%u]: %s\n", static_cast<unsigned>(error), reason);
    });

    configured_ = true;
}

void FloatOta::start() {
    if (!configured_ || active_.load(std::memory_order_relaxed)) {
        return;
    }
    ArduinoOTA.begin();
    active_.store(true, std::memory_order_release);
    Serial.printf("[OTA] Ready on %s.local:3232\n", ArduinoOTA.getHostname().c_str());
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
