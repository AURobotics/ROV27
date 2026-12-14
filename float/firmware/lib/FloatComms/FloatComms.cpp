#include "FloatComms.h"

#include <stdio.h>

bool FloatComms::begin(const Config& cfg) {
    if (task_handle_ != nullptr) {
        return true; // Already started
    }
    if (!cfg.wifi_ssid || cfg.wifi_ssid[0] == '\0') {
        Serial.println("[Comms] ERROR: wifi_ssid is empty!");
        return false;
    }

    cfg_ = cfg;
    ota_requested_.store(cfg_.ota_enabled, std::memory_order_relaxed);
    radio_requested_.store(true, std::memory_order_relaxed);

    // Avoid wearing out NVS flash on every WiFi.begin() cycle across dives,
    // and disable hidden SDK auto-reconnect so Core 0 controls retry timing cleanly.
    WiFi.persistent(false);
    WiFi.setAutoReconnect(false);

    // Configure OTA callbacks once; start()/stop() toggle the listener as Wi-Fi comes & goes.
    ota_.configure(cfg_.ota_hostname, cfg_.ota_password, [](bool is_fs) {
        // Slice 3 hook: unmount LittleFS here if `is_fs == true`, and notify MQTT in Slice 2.
        (void)is_fs;
    });

    // Event callbacks run in ESP-IDF's system event task: only touch atomics here!
    // Core 0's `taskLoop()` reacts to these flags so `ArduinoOTA` and `WiFi` stay single-threaded.
    evt_got_ip_id_ = WiFi.onEvent(
        [this](WiFiEvent_t, WiFiEventInfo_t info) {
            const uint32_t raw_ip = info.got_ip.ip_info.ip.addr;
            ip_raw_.store(raw_ip, std::memory_order_relaxed);
            got_ip_.store(true, std::memory_order_release);
        },
        ARDUINO_EVENT_WIFI_STA_GOT_IP);

    evt_disconnected_id_ = WiFi.onEvent(
        [this](WiFiEvent_t, WiFiEventInfo_t info) {
            (void)info;
            got_ip_.store(false, std::memory_order_release);
            ip_raw_.store(0, std::memory_order_relaxed);
            rssi_dbm_.store(0, std::memory_order_relaxed);
            last_disconnect_ms_.store(millis(), std::memory_order_relaxed);
        },
        ARDUINO_EVENT_WIFI_STA_DISCONNECTED);

    BaseType_t ok = xTaskCreatePinnedToCore(
        taskEntry,
        "FloatComms",
        cfg_.task_stack_bytes,
        this,
        cfg_.task_priority,
        &task_handle_,
        cfg_.task_core);

    if (ok != pdPASS) {
        Serial.println("[Comms] ERROR: Failed to create Core 0 FloatComms task!");
        task_handle_ = nullptr;
        return false;
    }

    Serial.printf("[Comms] Task launched on Core %u\n", cfg_.task_core);
    return true;
}

void FloatComms::setRadioEnabled(bool enabled) {
    radio_requested_.store(enabled, std::memory_order_release);
}

void FloatComms::setOtaEnabled(bool enabled) {
    ota_requested_.store(enabled, std::memory_order_release);
}

void FloatComms::formatIp(char* out, size_t out_len) const {
    if (!out || out_len == 0) {
        return;
    }
    IPAddress ip = localIp();
    snprintf(out, out_len, "%u.%u.%u.%u", ip[0], ip[1], ip[2], ip[3]);
}

void FloatComms::taskEntry(void* arg) {
    static_cast<FloatComms*>(arg)->taskLoop();
}

void FloatComms::taskLoop() {
    const TickType_t period_ticks = pdMS_TO_TICKS(cfg_.task_period_ms);

    for (;;) {
        const uint32_t now_ms = millis();

        // 1. Apply any requested radio ON <-> OFF transition (surface vs. underwater dive)
        handleRadioPowerTransition(now_ms);

        // 2. Drive non-blocking Wi-Fi lifecycle + OTA when radio is active
        if (radio_active_.load(std::memory_order_relaxed)) {
            handleWifiLifecycle(now_ms);
        }

        vTaskDelay(period_ticks);
    }
}

void FloatComms::handleRadioPowerTransition(uint32_t now_ms) {
    const bool wanted = radio_requested_.load(std::memory_order_acquire);
    const bool active = radio_active_.load(std::memory_order_relaxed);

    if (wanted && !active) {
        // Surfacing / Boot: power up 2.4 GHz STA radio and kick off non-blocking connect
        Serial.printf("[Comms] Radio ON (Core %d) -> connecting to '%s'...\n",
                      xPortGetCoreID(), cfg_.wifi_ssid);
        WiFi.mode(WIFI_STA);
        radio_active_.store(true, std::memory_order_release);
        startWifiAttempt(now_ms);
    } else if (!wanted && active) {
        // Safety interlock: NEVER cut Wi-Fi power mid-OTA flash or we risk half-written flash
        if (ota_.isInProgress()) {
            return;
        }

        Serial.println("[Comms] Radio OFF -> shutting down OTA & Wi-Fi (WIFI_OFF for dive)");
        if (was_network_up_) {
            onNetworkDown();
            was_network_up_ = false;
        }

        got_ip_.store(false, std::memory_order_release);
        ip_raw_.store(0, std::memory_order_relaxed);
        rssi_dbm_.store(0, std::memory_order_relaxed);
        attempt_in_flight_ = false;

        // `wifioff = true`, `eraseap = false` cleanly powers down the RF transceiver
        WiFi.disconnect(true, false);
        WiFi.mode(WIFI_OFF);
        radio_active_.store(false, std::memory_order_release);
    }
}

void FloatComms::handleWifiLifecycle(uint32_t now_ms) {
    const bool has_ip = got_ip_.load(std::memory_order_acquire);

    // Detect clean rising/falling network edges strictly on Core 0
    if (has_ip && !was_network_up_) {
        was_network_up_ = true;
        attempt_in_flight_ = false;
        onNetworkUp();
    } else if (!has_ip && was_network_up_) {
        was_network_up_ = false;
        attempt_in_flight_ = false;
        Serial.println("[Comms] Wi-Fi link lost while radio ON; scheduling retry...");
        onNetworkDown();
    }

    if (has_ip) {
        // Refresh cached RSSI once per second for lock-free telemetry queries
        if (now_ms - last_rssi_sample_ms_ >= 1000U) {
            last_rssi_sample_ms_ = now_ms;
            rssi_dbm_.store(static_cast<int8_t>(WiFi.RSSI()), std::memory_order_relaxed);
        }

        // Sync runtime OTA enable/disable toggle and service incoming OTA packets
        const bool want_ota = ota_requested_.load(std::memory_order_relaxed);
        if (want_ota && !ota_.isReady()) {
            ota_.start();
        } else if (!want_ota && ota_.isReady() && !ota_.isInProgress()) {
            ota_.stop();
        }
        ota_.handle();
        return;
    }

    // Not connected yet while radio is ON:
    // - If an attempt is in flight, give WPA2 + DHCP `attempt_timeout_ms` (10s) to finish.
    // - Otherwise, wait `retry_cooldown_ms` (3s) after last disconnect before starting a new attempt.
    if (attempt_in_flight_) {
        if (now_ms - last_attempt_start_ms_ >= cfg_.attempt_timeout_ms) {
            Serial.println("[Comms] Wi-Fi attempt timed out; retrying...");
            startWifiAttempt(now_ms);
        }
    } else {
        const uint32_t last_disc = last_disconnect_ms_.load(std::memory_order_relaxed);
        if (now_ms - last_disc >= cfg_.retry_cooldown_ms) {
            startWifiAttempt(now_ms);
        }
    }
}

void FloatComms::startWifiAttempt(uint32_t now_ms) {
    WiFi.disconnect(false, false);
    WiFi.begin(cfg_.wifi_ssid, cfg_.wifi_password);
    attempt_in_flight_ = true;
    last_attempt_start_ms_ = now_ms;
}

void FloatComms::onNetworkUp() {
    char ip_buf[16];
    formatIp(ip_buf, sizeof(ip_buf));
    rssi_dbm_.store(static_cast<int8_t>(WiFi.RSSI()), std::memory_order_relaxed);

    Serial.printf("[Comms] Wi-Fi GOT_IP: %s | RSSI: %d dBm\n",
                  ip_buf, static_cast<int>(rssi()));

    if (ota_requested_.load(std::memory_order_relaxed)) {
        ota_.start();
    }
    // Slice 2: mqtt_.start() will be triggered right here!
}

void FloatComms::onNetworkDown() {
    // Slice 2: mqtt_.stop() will be triggered right here!
    ota_.stop();
}
