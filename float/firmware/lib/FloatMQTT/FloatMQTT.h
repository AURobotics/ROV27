#pragma once

#include <atomic>
#include <functional>
#include <stddef.h>
#include <stdint.h>
#include <string>
#include <vector>

#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <mqtt_client.h>

/**
 * @brief Lightweight ESP-IDF MQTT transport wrapper for the float.
 *
 * Wraps `<mqtt_client.h>` (which runs its own background FreeRTOS task):
 * - `configure()` initializes the client once without touching the network.
 * - `start()` / `stop()` connect and cleanly disconnect across dive Wi-Fi cycles
 *   while preserving registered subscriptions.
 * - `subscribe()` is safe to call before connecting; all saved topics are
 *   automatically re-subscribed on every `MQTT_EVENT_CONNECTED`.
 * - `on_message` executes on ESP-IDF's MQTT task: keep it short (copy/enqueue)
 *   and never call `stop()` from inside it.
 */
class FloatMQTT {
public:
    /// Called on ESP-IDF's MQTT background task whenever a subscribed message arrives.
    /// Both `topic` and `payload` are null-terminated (`payload[payload_len] == '\0'`).
    /// Keep it short (copy/enqueue) and never call `stop()` from inside this callback.
    using MessageCallback = std::function<void(const char* topic,
                                               const char* payload,
                                               size_t      payload_len)>;

    /// Called on ESP-IDF's MQTT background task when a QoS 1/2 publish is ACKed by the broker.
    using PublishCallback = std::function<void(int msg_id)>;

    struct Config {
        const char*     broker_host           = nullptr; // Broker IPv4 or hostname
        uint16_t        broker_port           = 1883;
        const char*     client_id             = nullptr; // Optional (nullptr = ESP32 MAC default)
        const char*     username              = nullptr; // Optional (nullptr = anonymous)
        const char*     password              = nullptr; // Optional

        // Last Will & Testament (broker publishes this on ungraceful disconnect)
        const char*     lwt_topic             = nullptr;
        const char*     lwt_payload           = nullptr;
        int             lwt_qos               = 1;
        bool            lwt_retain            = true;

        // Connection tuning
        int             keepalive_s           = 30;
        int             reconnect_timeout_ms  = 3000;
        int             network_timeout_ms    = 10000;
        int             retransmit_timeout_ms = 3500;
        int             buffer_size           = 2048;

        MessageCallback on_message            = nullptr;
        PublishCallback on_published          = nullptr;
    };

    FloatMQTT() = default;
    ~FloatMQTT();

    FloatMQTT(const FloatMQTT&) = delete;
    FloatMQTT& operator=(const FloatMQTT&) = delete;

    /// One-time setup: validates config and initializes the ESP-IDF MQTT client.
    bool configure(const Config& cfg);

    /// Start the background MQTT task and connect to the broker (call once Wi-Fi has an IP).
    bool start();

    /// Cleanly disconnect and stop the background MQTT task (call before WIFI_OFF or on link loss).
    /// May block up to `network_timeout_ms` while shutting down; call only from Core 0 (`FloatComms`).
    void stop();

    /// Thread-safe broker connection state (readable from any task/core).
    bool isConnected() const { return connected_.load(std::memory_order_acquire); }

    /// Unconfirmed bytes in ESP-IDF's outbox (acquires ESP-IDF's internal MQTT mutex; call only from Core 0).
    int outboxSize() const { return client_ ? esp_mqtt_client_get_outbox_size(client_) : 0; }

    /// Wait up to `timeout_ms` for all QoS 1 publishes to be ACKed (returns true if drained).
    /// Call only from Core 0 (`FloatComms`), never from Core 1.
    bool flushOutbox(uint32_t timeout_ms);

    /// Publish a payload. Returns MQTT message ID (>= 0) on success, or -1 if offline/failed.
    /// May block up to `network_timeout_ms` on poor Wi-Fi; call only from Core 0 (`FloatComms`).
    int publish(const char* topic, const char* payload, size_t len, int qos = 1, bool retain = false);
    int publish(const char* topic, const char* cstr_payload, int qos = 1, bool retain = false);

    /// Register a topic subscription (safe before connecting; restored on every reconnect).
    bool subscribe(const char* topic, int qos = 1);

private:
    struct Subscription {
        std::string topic;
        int qos = 1;
    };

    static void eventHandler(void* arg, esp_event_base_t base, int32_t event_id, void* event_data);
    void onEvent(esp_mqtt_event_handle_t event);
    bool sendSubscribe(const char* topic, int qos);
    void resubscribeAll();

    esp_mqtt_client_handle_t  client_       = nullptr;
    SemaphoreHandle_t         subs_mutex_   = nullptr;
    MessageCallback           on_message_   = nullptr;
    PublishCallback           on_published_ = nullptr;
    std::vector<Subscription> subscriptions_;

    bool started_ = false;
    std::atomic<bool> connected_{false};
};
