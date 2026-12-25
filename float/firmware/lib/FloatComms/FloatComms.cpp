#include "FloatComms.h"

#include <ArduinoJson.h>
#include <stdio.h>
#include <string.h>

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

    // Copy company ID and build unidirectional MQTT topics once
    const char* cid = (cfg_.company_id && cfg_.company_id[0] != '\0')
                          ? cfg_.company_id
                          : FLOAT_COMPANY_ID;
    snprintf(company_id_, sizeof(company_id_), "%s", cid);
    snprintf(topic_status_, sizeof(topic_status_), "%s/%s/status", FLOAT_MQTT_TOPIC_PREFIX, company_id_);
    snprintf(topic_telemetry_, sizeof(topic_telemetry_), "%s/%s/telemetry", FLOAT_MQTT_TOPIC_PREFIX, company_id_);
    snprintf(topic_cmd_, sizeof(topic_cmd_), "%s/%s/cmd", FLOAT_MQTT_TOPIC_PREFIX, company_id_);

    tx_queue_ = xQueueCreate(TX_QUEUE_LEN, sizeof(TelemetryPacket));
    rx_queue_ = xQueueCreate(RX_QUEUE_LEN, sizeof(CommandItem));
    if (tx_queue_ == nullptr || rx_queue_ == nullptr) {
        Serial.println("[Comms] ERROR: Failed to create comms queues!");
        if (tx_queue_) { vQueueDelete(tx_queue_); tx_queue_ = nullptr; }
        if (rx_queue_) { vQueueDelete(rx_queue_); rx_queue_ = nullptr; }
        return false;
    }

    // Avoid wearing out NVS flash on every WiFi.begin() cycle across dives,
    // and disable hidden SDK auto-reconnect so Core 0 controls retry timing cleanly.
    WiFi.persistent(false);
    WiFi.setAutoReconnect(false);

    // Configure OTA once; start()/stop() toggle the listener as Wi-Fi comes & goes.
    ota_.configure(cfg_.ota_hostname, cfg_.ota_password);

    // Configure MQTT once if a broker host was provided; start()/stop() run on Wi-Fi edges.
    if (cfg_.mqtt_broker_host && cfg_.mqtt_broker_host[0] != '\0') {
        FloatMQTT::Config mcfg;
        mcfg.broker_host = cfg_.mqtt_broker_host;
        mcfg.broker_port = cfg_.mqtt_broker_port;
        mcfg.client_id   = cfg_.mqtt_client_id;
        mcfg.username    = cfg_.mqtt_username;
        mcfg.password    = cfg_.mqtt_password;
        mcfg.lwt_topic   = topic_status_;
        mcfg.lwt_payload = "{\"state\":\"OFFLINE\"}";
        mcfg.lwt_qos     = 1;
        mcfg.lwt_retain  = true;
        mcfg.keepalive_s  = FLOAT_MQTT_KEEPALIVE_S;
        mcfg.on_message   = [this](const char* topic, const char* payload, size_t len) {
            handleIncomingMessage(topic, payload, len);
        };
        mcfg.on_published = [this](int msg_id) {
            recordAck(msg_id);
        };

        if (mqtt_.configure(mcfg)) {
            mqtt_.subscribe(topic_cmd_, 1);
            mqtt_configured_ = true;
            Serial.printf("[Comms] MQTT configured -> %s:%u (cmd='%s')\n",
                          cfg_.mqtt_broker_host, cfg_.mqtt_broker_port, topic_cmd_);
        } else {
            Serial.println("[Comms] WARN: MQTT configure failed; running Wi-Fi + OTA only");
        }
    }

    // Event callbacks run in ESP-IDF's system event task: only touch atomics here!
    // Core 0's `taskLoop()` reacts to these flags so `ArduinoOTA` and `WiFi` stay single-threaded.
    WiFi.onEvent(
        [this](WiFiEvent_t, WiFiEventInfo_t info) {
            const uint32_t raw_ip = info.got_ip.ip_info.ip.addr;
            ip_raw_.store(raw_ip, std::memory_order_relaxed);
            got_ip_.store(true, std::memory_order_release);
        },
        ARDUINO_EVENT_WIFI_STA_GOT_IP);

    WiFi.onEvent(
        [this](WiFiEvent_t, WiFiEventInfo_t info) {
            (void)info;
            got_ip_.store(false, std::memory_order_release);
            ip_raw_.store(0, std::memory_order_relaxed);
            last_disconnect_ms_.store(millis(), std::memory_order_relaxed);
            disconnect_seq_.fetch_add(1, std::memory_order_release);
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
        vQueueDelete(tx_queue_); tx_queue_ = nullptr;
        vQueueDelete(rx_queue_); rx_queue_ = nullptr;
        return false;
    }

    Serial.printf("[Comms] Task launched on Core %u\n", cfg_.task_core);
    return true;
}

void FloatComms::setRadioEnabled(bool enabled) {
    radio_requested_.store(enabled, std::memory_order_release);
    if (task_handle_ != nullptr) {
        xTaskNotifyGive(task_handle_);
    }
}

void FloatComms::setOtaEnabled(bool enabled) {
    ota_requested_.store(enabled, std::memory_order_release);
}

bool FloatComms::queueTelemetry(const TelemetryPacket& pkt) {
    if (tx_queue_ == nullptr) {
        return false;
    }
    if (xQueueSend(tx_queue_, &pkt, 0) != pdTRUE) {
        return false;
    }
    if (task_handle_ != nullptr) {
        xTaskNotifyGive(task_handle_);
    }
    return true;
}

bool FloatComms::popCommand(char* out, size_t out_len) {
    if (rx_queue_ == nullptr || !out || out_len == 0) {
        return false;
    }
    CommandItem item{};
    if (xQueueReceive(rx_queue_, &item, 0) != pdTRUE) {
        return false;
    }
    snprintf(out, out_len, "%s", item.payload);
    return true;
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

        // 2. Drive non-blocking Wi-Fi lifecycle, MQTT TX drain, and OTA when radio is active
        if (radio_active_.load(std::memory_order_relaxed)) {
            handleWifiLifecycle(now_ms);
        }

        // Sleep up to `period_ticks`, waking immediately on `PUBACK` or new queued telemetry
        ulTaskNotifyTake(pdTRUE, period_ticks);
    }
}

void FloatComms::handleRadioPowerTransition(uint32_t now_ms) {
    const bool wanted = radio_requested_.load(std::memory_order_acquire);
    const bool active = radio_active_.load(std::memory_order_relaxed);

    if (wanted && !active) {
        // Surfacing / Boot: power up 2.4 GHz STA radio with modem sleep disabled so router
        // packets (ARP, MQTT PINGRESP, PUBACK, commands) are never buffered/dropped while awake.
        Serial.printf("[Comms] Radio ON (Core %d) -> connecting to '%s'...\n",
                      xPortGetCoreID(), cfg_.wifi_ssid);
        WiFi.mode(WIFI_STA);
        WiFi.setSleep(false);
        radio_active_.store(true, std::memory_order_release);
        startWifiAttempt(now_ms);
    } else if (!wanted && active) {
        Serial.println("[Comms] Radio OFF -> shutting down MQTT, OTA & Wi-Fi (WIFI_OFF for dive)");
        if (was_network_up_) {
            prepareMqttForDive();
            onNetworkDown();
            was_network_up_ = false;
        }

        got_ip_.store(false, std::memory_order_release);
        ip_raw_.store(0, std::memory_order_relaxed);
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
        // Handle MQTT connect/disconnect edges and drain queued telemetry on Core 0
        if (mqtt_configured_) {
            const bool mqtt_up = mqtt_.isConnected();
            if (mqtt_up && !was_mqtt_up_) {
                was_mqtt_up_ = true;
                onMqttConnected();
            } else if (!mqtt_up && was_mqtt_up_) {
                was_mqtt_up_ = false;
                resetInflightState();
            }
            if (mqtt_up) {
                drainTxQueue();
            } else {
                refreshCachedOutbox();
            }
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
    // - If an attempt is in flight, watch for a fast STA_DISCONNECTED failure so we fall back
    //   to `retry_cooldown_ms` (3s) immediately instead of waiting out the full 10s timeout.
    // - If an attempt hangs silently (e.g. DHCP stall), `attempt_timeout_ms` (10s) aborts it
    //   cleanly and lets the cooldown settle before starting a fresh `WiFi.begin()`.
    if (attempt_in_flight_) {
        if (disconnect_seq_.load(std::memory_order_acquire) != attempt_disc_seq_) {
            attempt_in_flight_ = false;
            Serial.println("[Comms] Wi-Fi attempt failed; waiting retry cooldown...");
        } else if (now_ms - last_attempt_start_ms_ >= cfg_.attempt_timeout_ms) {
            Serial.println("[Comms] Wi-Fi attempt timed out; resetting for retry...");
            WiFi.disconnect(false, false);
            last_disconnect_ms_.store(now_ms, std::memory_order_relaxed);
            attempt_in_flight_ = false;
        }
    } else {
        const uint32_t last_disc = last_disconnect_ms_.load(std::memory_order_relaxed);
        if (now_ms - last_disc >= cfg_.retry_cooldown_ms) {
            startWifiAttempt(now_ms);
        }
    }
}

void FloatComms::startWifiAttempt(uint32_t now_ms) {
    attempt_disc_seq_ = disconnect_seq_.load(std::memory_order_acquire);
    WiFi.begin(cfg_.wifi_ssid, cfg_.wifi_password);
    attempt_in_flight_ = true;
    last_attempt_start_ms_ = now_ms;
}

void FloatComms::onNetworkUp() {
    char ip_buf[16];
    formatIp(ip_buf, sizeof(ip_buf));
    Serial.printf("[Comms] Wi-Fi GOT_IP: %s\n", ip_buf);

    if (mqtt_configured_) {
        mqtt_.start();
    }
    if (ota_requested_.load(std::memory_order_relaxed)) {
        ota_.start();
    }
}

void FloatComms::onNetworkDown() {
    if (mqtt_configured_) {
        mqtt_.stop();
        was_mqtt_up_ = false;
    }
    resetInflightState();
    cached_outbox_bytes_.store(0, std::memory_order_release);
    ota_.stop();
}

void FloatComms::onMqttConnected() {
    resetInflightState();
    mqtt_.publish(topic_status_, "{\"state\":\"ONLINE\"}", 1, true);
    refreshCachedOutbox();
}

void FloatComms::drainTxQueue(size_t max_packets) {
    TelemetryPacket pkt{};
    for (size_t step = 0; step < max_packets && mqtt_.isConnected(); ++step) {
        if (inflight_msg_id_ >= 0) {
            if (!consumeAck(inflight_msg_id_)) {
                break; // Keep packet at head of tx_queue_ until broker PUBACK arrives
            }
            xQueueReceive(tx_queue_, &pkt, 0);
            inflight_msg_id_ = -1;
        }

        if (xQueuePeek(tx_queue_, &pkt, 0) != pdTRUE) {
            break;
        }

        int msg_id = -1;
        const PublishResult res = publishTelemetryPacket(pkt, msg_id);
        if (res == PublishResult::DROP) {
            xQueueReceive(tx_queue_, &pkt, 0);
            continue;
        }
        if (res == PublishResult::RETRY) {
            break;
        }
        inflight_msg_id_ = msg_id;
    }
    refreshCachedOutbox();
}

FloatComms::PublishResult FloatComms::publishTelemetryPacket(const TelemetryPacket& pkt,
                                                             int& out_msg_id) {
    JsonDocument doc;
    doc["company_id"]   = company_id_;
    doc["seq"]          = pkt.seq;
    doc["profile_id"]   = pkt.profile_id;
    doc["time_ms"]      = pkt.time_ms;
    doc["pressure_kpa"] = pkt.pressure_kpa;
    doc["depth_m"]      = pkt.depth_m;
    doc["temp_c"]       = pkt.temp_c;
    doc["light"]        = pkt.light;

    char payload[320];
    const size_t len = serializeJson(doc, payload, sizeof(payload));
    if (doc.overflowed() || len == 0 || len >= sizeof(payload) - 1) {
        Serial.println("[Comms] ERROR: Telemetry JSON buffer overflow! Dropping malformed packet");
        return PublishResult::DROP;
    }

    const int msg_id = mqtt_.publish(topic_telemetry_, payload, len, 1, false);
    if (msg_id < 0) {
        return PublishResult::RETRY;
    }
    out_msg_id = msg_id;
    return PublishResult::SENT;
}

void FloatComms::prepareMqttForDive() {
    if (!mqtt_configured_ || !mqtt_.isConnected()) {
        return;
    }

    // 1. Drain queued telemetry and wait for broker PUBACKs before popping from tx_queue_
    const uint32_t start_ms = millis();
    while (mqtt_.isConnected() &&
           uxQueueMessagesWaiting(tx_queue_) > 0 &&
           (millis() - start_ms) < FLOAT_MQTT_DRAIN_TIMEOUT_MS) {
        drainTxQueue(TX_QUEUE_LEN);
        if (uxQueueMessagesWaiting(tx_queue_) > 0) {
            ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(20));
        }
    }

    // 2. Mark status as DIVING (retained) before disconnecting cleanly (prevents LWT OFFLINE)
    mqtt_.publish(topic_status_, "{\"state\":\"DIVING\"}", 1, true);

    // 3. Wait briefly for the DIVING status QoS 1 ACK
    const uint32_t elapsed_ms = millis() - start_ms;
    const uint32_t rem_ms = (elapsed_ms < FLOAT_MQTT_DRAIN_TIMEOUT_MS)
                                ? (FLOAT_MQTT_DRAIN_TIMEOUT_MS - elapsed_ms)
                                : 250U;
    if (!mqtt_.flushOutbox(rem_ms)) {
        Serial.printf("[Comms] WARN: Diving with %d unconfirmed outbox bytes (%u telemetry still queued)\n",
                      mqtt_.outboxSize(),
                      static_cast<unsigned>(uxQueueMessagesWaiting(tx_queue_)));
    }
    refreshCachedOutbox();
}

void FloatComms::refreshCachedOutbox() {
    const int bytes = (mqtt_configured_ && mqtt_.isConnected()) ? mqtt_.outboxSize() : 0;
    cached_outbox_bytes_.store(bytes, std::memory_order_release);
}

void FloatComms::resetInflightState() {
    inflight_msg_id_ = -1;
    portENTER_CRITICAL(&ack_mux_);
    for (size_t i = 0; i < ACK_RING_LEN; ++i) {
        acked_ids_[i] = -1;
    }
    ack_write_idx_ = 0;
    portEXIT_CRITICAL(&ack_mux_);
}

void FloatComms::recordAck(int msg_id) {
    if (msg_id < 0) {
        return;
    }
    portENTER_CRITICAL(&ack_mux_);
    acked_ids_[ack_write_idx_ % ACK_RING_LEN] = msg_id;
    ++ack_write_idx_;
    portEXIT_CRITICAL(&ack_mux_);

    if (task_handle_ != nullptr) {
        xTaskNotifyGive(task_handle_);
    }
}

bool FloatComms::consumeAck(int msg_id) {
    bool found = false;
    portENTER_CRITICAL(&ack_mux_);
    for (size_t i = 0; i < ACK_RING_LEN; ++i) {
        if (acked_ids_[i] == msg_id) {
            acked_ids_[i] = -1;
            found = true;
            break;
        }
    }
    portEXIT_CRITICAL(&ack_mux_);
    return found;
}

void FloatComms::handleIncomingMessage(const char* topic, const char* payload, size_t payload_len) {
    if (rx_queue_ == nullptr || strcmp(topic, topic_cmd_) != 0) {
        return;
    }

    if (payload_len >= MAX_CMD_PAYLOAD_LEN) {
        Serial.printf("[Comms] WARN: Command too long (%u bytes), dropping\n",
                      static_cast<unsigned>(payload_len));
        return;
    }

    Serial.printf("[Comms] MQTT RX [%s]: %s\n", topic, payload);

    CommandItem item{};
    memcpy(item.payload, payload, payload_len);
    item.payload[payload_len] = '\0';

    if (xQueueSend(rx_queue_, &item, 0) != pdTRUE) {
        Serial.println("[Comms] WARN: RX command queue full, dropping command");
    }
}
