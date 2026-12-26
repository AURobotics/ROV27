#pragma once

#include <Arduino.h>
#include <IPAddress.h>
#include <WiFi.h>
#include <atomic>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/task.h>
#include <stddef.h>
#include <stdint.h>

#include "FloatMQTT.h"
#include "FloatOta.h"
#include "float_config.h"
#include "float_packet.h"

/**
 * @brief Core 0 Network & Communications Manager.
 *
 * Design principles:
 * 1. Runs in its own FreeRTOS task pinned to Core 0 (same core as ESP32 Wi-Fi/TCP stack).
 * 2. Zero blocking `delay()` reconnect loops: uses `WiFi.onEvent` + timed non-blocking retries.
 * 3. Separates intentional `WIFI_OFF` (underwater dive / pneumatic burst) from accidental
 *    surface drops via `radio_requested_` vs `radio_active_`.
 * 4. All `WiFi.*`, `ArduinoOTA.*`, and `FloatMQTT::start/stop/publish` calls execute strictly
 *    inside Core 0's `taskLoop()`; other tasks (Core 1) interact only via atomics and queues.
 */
class FloatComms {
public:
    /// Outgoing telemetry packet queued from Core 1 -> Core 0 and serialized as JSON.
    using TelemetryPacket = ::TelemetryPacket;

    struct Config {
        const char* wifi_ssid          = nullptr;
        const char* wifi_password      = nullptr;
        const char* company_id         = FLOAT_COMPANY_ID;
        const char* mqtt_broker_host   = nullptr; // nullptr/empty disables MQTT (Wi-Fi + OTA only)
        uint16_t    mqtt_broker_port   = FLOAT_MQTT_PORT;
        const char* mqtt_client_id     = FLOAT_MQTT_CLIENT_ID;
        const char* mqtt_username      = nullptr;
        const char* mqtt_password      = nullptr;
        const char* ota_hostname       = FLOAT_OTA_HOSTNAME;
        const char* ota_password       = FLOAT_OTA_PASSWORD;
        bool        ota_enabled        = FLOAT_OTA_ENABLED_DEFAULT;
        uint32_t    retry_cooldown_ms  = FLOAT_WIFI_RETRY_COOLDOWN_MS;
        uint32_t    attempt_timeout_ms = FLOAT_WIFI_ATTEMPT_TIMEOUT_MS;
        uint32_t    task_stack_bytes   = FLOAT_COMMS_TASK_STACK_BYTES;
        uint8_t     task_priority      = FLOAT_COMMS_TASK_PRIORITY;
        uint8_t     task_core          = FLOAT_COMMS_TASK_CORE;
        uint32_t    task_period_ms     = FLOAT_COMMS_TASK_PERIOD_MS;
    };

    FloatComms() = default;
    ~FloatComms() = default;

    FloatComms(const FloatComms&) = delete;
    FloatComms& operator=(const FloatComms&) = delete;

    /// Initialize Wi-Fi event hooks, OTA, MQTT, queues, and launch the Core 0 FreeRTOS task.
    bool begin(const Config& cfg);

    // ---- Thread-safe controls (safe to call from Core 1 or Serial at any time) ----

    /// Enable (`true` on surface) or completely power down (`false` -> WIFI_OFF underwater) RF.
    void setRadioEnabled(bool enabled);

    /// Enable or disable the bench/testing OTA listener at runtime.
    void setOtaEnabled(bool enabled);

    /// Non-blocking: queue a telemetry packet for Core 0 to publish as JSON on `.../telemetry`.
    bool queueTelemetry(const TelemetryPacket& pkt);

    /// Non-blocking: pop the next raw payload received on `.../cmd` into `out`.
    bool popCommand(char* out, size_t out_len);

    // ---- Lock-free status getters (safe to call from any task) ----

    bool isRadioRequested() const { return radio_requested_.load(std::memory_order_relaxed); }
    bool isRadioActive() const { return radio_active_.load(std::memory_order_relaxed); }
    bool isWifiConnected() const { return got_ip_.load(std::memory_order_acquire); }
    bool isMqttConnected() const { return mqtt_.isConnected(); }
    int  mqttOutboxSize() const { return cached_outbox_bytes_.load(std::memory_order_acquire); }
    size_t pendingTxCount() const {
        return tx_queue_ ? static_cast<size_t>(uxQueueMessagesWaiting(tx_queue_)) : 0;
    }
    /// True if packets are still waiting/in-flight in `tx_queue_` OR awaiting QoS 1 broker ACKs.
    bool hasPendingTx() const { return pendingTxCount() > 0 || mqttOutboxSize() > 0; }
    bool isOtaEnabled() const { return ota_requested_.load(std::memory_order_relaxed); }
    bool isOtaReady() const { return ota_.isReady(); }
    bool isOtaInProgress() const { return ota_.isInProgress(); }
    IPAddress localIp() const { return IPAddress(ip_raw_.load(std::memory_order_relaxed)); }

    /// Format current IPv4 into caller-provided buffer (writes "0.0.0.0" when offline).
    void formatIp(char* out, size_t out_len) const;

private:
    static constexpr size_t TX_QUEUE_LEN        = 64;
    static constexpr size_t MAX_DRAIN_PER_TICK  = 4;
    static constexpr size_t RX_QUEUE_LEN        = 8;
    static constexpr size_t MAX_CMD_PAYLOAD_LEN = 512;
    static constexpr size_t ACK_RING_LEN        = 4;

    struct CommandItem {
        char payload[MAX_CMD_PAYLOAD_LEN];
    };

    enum class PublishResult : uint8_t {
        SENT,
        RETRY,
        DROP
    };

    static void taskEntry(void* arg);
    void taskLoop();

    void handleRadioPowerTransition(uint32_t now_ms);
    void handleWifiLifecycle(uint32_t now_ms);
    void startWifiAttempt(uint32_t now_ms);

    // Network & MQTT lifecycle handlers (all run strictly on Core 0)
    void onNetworkUp();
    void onNetworkDown();
    void onMqttConnected();
    void drainTxQueue(size_t max_packets = MAX_DRAIN_PER_TICK);
    PublishResult publishTelemetryPacket(const TelemetryPacket& pkt, int& out_msg_id);
    void prepareMqttForDive();
    void refreshCachedOutbox();
    void resetInflightState();
    void recordAck(int msg_id);
    bool consumeAck(int msg_id);

    // Runs on ESP-IDF's MQTT task: validates length and pushes to `rx_queue_`
    void handleIncomingMessage(const char* topic, const char* payload, size_t payload_len);

    Config        cfg_{};
    FloatOta      ota_;
    FloatMQTT     mqtt_;
    bool          mqtt_configured_ = false;
    TaskHandle_t  task_handle_     = nullptr;
    QueueHandle_t tx_queue_        = nullptr;
    QueueHandle_t rx_queue_        = nullptr;

    // Topic strings & company ID built once during begin()
    char company_id_[16]      = {};
    char topic_status_[64]    = {};
    char topic_telemetry_[64] = {};
    char topic_cmd_[64]       = {};

    // Cross-task atomic requests & state flags
    std::atomic<bool>     radio_requested_{true};
    std::atomic<bool>     radio_active_{false};
    std::atomic<bool>     ota_requested_{true};
    std::atomic<bool>     got_ip_{false};
    std::atomic<uint32_t> ip_raw_{0};
    std::atomic<int>      cached_outbox_bytes_{0};
    std::atomic<uint32_t> last_disconnect_ms_{0};
    std::atomic<uint32_t> disconnect_seq_{0};

    // Spinlock-guarded ring of recently ACKed MQTT msg_ids (`MQTT_EVENT_PUBLISHED` -> Core 0)
    portMUX_TYPE ack_mux_               = portMUX_INITIALIZER_UNLOCKED;
    int          acked_ids_[ACK_RING_LEN] = {-1, -1, -1, -1};
    uint8_t      ack_write_idx_         = 0;

    // Core 0 task-local state (only accessed inside taskLoop)
    bool     was_network_up_        = false;
    bool     was_mqtt_up_           = false;
    bool     attempt_in_flight_     = false;
    int      inflight_msg_id_       = -1;
    uint32_t attempt_disc_seq_      = 0;
    uint32_t last_attempt_start_ms_ = 0;
};
