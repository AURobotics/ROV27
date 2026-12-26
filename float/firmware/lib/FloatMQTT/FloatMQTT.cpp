#include "FloatMQTT.h"

#include <Arduino.h>
#include <string.h>

FloatMQTT::~FloatMQTT() {
    stop();
    if (client_ != nullptr) {
        esp_mqtt_client_destroy(client_);
        client_ = nullptr;
    }
    if (subs_mutex_ != nullptr) {
        vSemaphoreDelete(subs_mutex_);
        subs_mutex_ = nullptr;
    }
}

bool FloatMQTT::configure(const Config& cfg) {
    if (client_ != nullptr) {
        return false; // Already configured
    }
    if (!cfg.broker_host || cfg.broker_host[0] == '\0') {
        Serial.println("[MQTT] ERROR: broker_host is empty!");
        return false;
    }

    subs_mutex_ = xSemaphoreCreateMutex();
    if (subs_mutex_ == nullptr) {
        Serial.println("[MQTT] ERROR: Failed to create subscription mutex!");
        return false;
    }

    esp_mqtt_client_config_t mqtt_cfg = {};
    mqtt_cfg.broker.address.hostname  = cfg.broker_host;
    mqtt_cfg.broker.address.port      = cfg.broker_port;
    mqtt_cfg.broker.address.transport = MQTT_TRANSPORT_OVER_TCP;

    mqtt_cfg.credentials.client_id               = cfg.client_id;
    mqtt_cfg.credentials.username                = cfg.username;
    mqtt_cfg.credentials.authentication.password = cfg.password;

    if (cfg.lwt_topic && cfg.lwt_topic[0] != '\0') {
        const char* lwt_msg = cfg.lwt_payload ? cfg.lwt_payload : "";
        mqtt_cfg.session.last_will.topic   = cfg.lwt_topic;
        mqtt_cfg.session.last_will.msg     = lwt_msg;
        mqtt_cfg.session.last_will.msg_len = static_cast<int>(strlen(lwt_msg));
        mqtt_cfg.session.last_will.qos     = cfg.lwt_qos;
        mqtt_cfg.session.last_will.retain  = cfg.lwt_retain ? 1 : 0;
    }

    mqtt_cfg.session.keepalive                  = cfg.keepalive_s;
    mqtt_cfg.session.message_retransmit_timeout = cfg.retransmit_timeout_ms;
    mqtt_cfg.network.reconnect_timeout_ms       = cfg.reconnect_timeout_ms;
    mqtt_cfg.network.timeout_ms                 = cfg.network_timeout_ms;
    mqtt_cfg.network.disable_auto_reconnect     = false;
    mqtt_cfg.buffer.size                        = cfg.buffer_size;

    client_ = esp_mqtt_client_init(&mqtt_cfg);
    if (client_ == nullptr) {
        Serial.println("[MQTT] ERROR: esp_mqtt_client_init failed!");
        vSemaphoreDelete(subs_mutex_);
        subs_mutex_ = nullptr;
        return false;
    }

    on_message_   = cfg.on_message;
    on_published_ = cfg.on_published;

    const esp_err_t err = esp_mqtt_client_register_event(client_, MQTT_EVENT_ANY, &FloatMQTT::eventHandler, this);
    if (err != ESP_OK) {
        Serial.printf("[MQTT] ERROR: register_event failed (%s)\n", esp_err_to_name(err));
        esp_mqtt_client_destroy(client_);
        client_ = nullptr;
        vSemaphoreDelete(subs_mutex_);
        subs_mutex_ = nullptr;
        on_message_   = nullptr;
        on_published_ = nullptr;
        return false;
    }

    return true;
}

bool FloatMQTT::start() {
    if (client_ == nullptr) {
        return false;
    }
    if (started_) {
        return true;
    }

    const esp_err_t err = esp_mqtt_client_start(client_);
    if (err != ESP_OK) {
        Serial.printf("[MQTT] ERROR: esp_mqtt_client_start failed (%s)\n", esp_err_to_name(err));
        return false;
    }

    started_ = true;
    return true;
}

void FloatMQTT::stop() {
    connected_.store(false, std::memory_order_release);
    if (client_ != nullptr && started_) {
        esp_mqtt_client_stop(client_);
    }
    started_ = false;
    connected_.store(false, std::memory_order_release);
}

bool FloatMQTT::flushOutbox(uint32_t timeout_ms) {
    const uint32_t start_ms = millis();
    while (isConnected() && outboxSize() > 0 && (millis() - start_ms) < timeout_ms) {
        vTaskDelay(pdMS_TO_TICKS(20));
    }
    return outboxSize() == 0;
}

int FloatMQTT::publish(const char* topic, const char* payload, size_t len, int qos, bool retain) {
    if (client_ == nullptr || !isConnected() || !topic || topic[0] == '\0') {
        return -1;
    }

    // ESP-IDF treats len == 0 as "use strlen(data)", so pass "" explicitly for 0-byte publishes
    const bool  has_data = (payload != nullptr && len > 0);
    const char* data     = has_data ? payload : "";
    const int   data_len = has_data ? static_cast<int>(len) : 0;

    const int msg_id = esp_mqtt_client_publish(
        client_, topic, data, data_len, qos, retain ? 1 : 0);
    if (msg_id < 0) {
        Serial.printf("[MQTT] Publish failed on '%s' (err=%d)\n", topic, msg_id);
    }
    return msg_id;
}

int FloatMQTT::publish(const char* topic, const char* cstr_payload, int qos, bool retain) {
    const size_t len = cstr_payload ? strlen(cstr_payload) : 0;
    return publish(topic, cstr_payload, len, qos, retain);
}

bool FloatMQTT::subscribe(const char* topic, int qos) {
    if (client_ == nullptr || subs_mutex_ == nullptr || !topic || topic[0] == '\0') {
        return false;
    }

    // Save or update the topic under the mutex, then release before any network I/O
    xSemaphoreTake(subs_mutex_, portMAX_DELAY);
    bool found = false;
    for (auto& sub : subscriptions_) {
        if (sub.topic == topic) {
            sub.qos = qos;
            found = true;
            break;
        }
    }
    if (!found) {
        subscriptions_.push_back({topic, qos});
    }
    xSemaphoreGive(subs_mutex_);

    if (isConnected()) {
        return sendSubscribe(topic, qos);
    }
    return true;
}

void FloatMQTT::eventHandler(void* arg, esp_event_base_t base, int32_t event_id, void* event_data) {
    (void)base;
    (void)event_id;
    auto* self  = static_cast<FloatMQTT*>(arg);
    auto* event = static_cast<esp_mqtt_event_handle_t>(event_data);
    self->onEvent(event);
}

void FloatMQTT::onEvent(esp_mqtt_event_handle_t event) {
    if (event == nullptr) {
        return;
    }

    switch (event->event_id) {
        case MQTT_EVENT_CONNECTED:
            connected_.store(true, std::memory_order_release);
            Serial.println("[MQTT] Connected to broker");
            resubscribeAll();
            break;

        case MQTT_EVENT_DISCONNECTED:
            connected_.store(false, std::memory_order_release);
            Serial.println("[MQTT] Disconnected from broker");
            break;

        case MQTT_EVENT_PUBLISHED:
            if (on_published_) {
                on_published_(event->msg_id);
            }
            break;

        case MQTT_EVENT_DATA: {
            // Reject payloads larger than buffer_size that ESP-IDF splits across multiple events
            if (event->current_data_offset != 0 || event->data_len != event->total_data_len) {
                Serial.printf("[MQTT] Dropping fragmented message (offset=%d, len=%d, total=%d)\n",
                              event->current_data_offset, event->data_len, event->total_data_len);
                break;
            }
            if (!event->topic || event->topic_len <= 0) {
                break;
            }

            // ESP-IDF topic strings are length-delimited, not null-terminated
            char topic_buf[128];
            if (static_cast<size_t>(event->topic_len) >= sizeof(topic_buf)) {
                Serial.printf("[MQTT] Dropping message: topic too long (%d bytes)\n", event->topic_len);
                break;
            }
            memcpy(topic_buf, event->topic, static_cast<size_t>(event->topic_len));
            topic_buf[event->topic_len] = '\0';

            if (on_message_) {
                // ESP-IDF payload buffers are reused and not null-terminated; copy to guarantee '\0'
                // without risking a large stack buffer inside ESP-IDF's MQTT task.
                std::string payload_copy;
                if (event->data && event->data_len > 0) {
                    payload_copy.assign(event->data, static_cast<size_t>(event->data_len));
                }
                on_message_(topic_buf, payload_copy.c_str(), payload_copy.size());
            }
            break;
        }

        case MQTT_EVENT_ERROR:
            Serial.println("[MQTT] Error event");
            if (event->error_handle) {
                if (event->error_handle->error_type == MQTT_ERROR_TYPE_TCP_TRANSPORT) {
                    Serial.printf("[MQTT]   TCP transport error (sock_errno=%d, tls_err=0x%x)\n",
                                  event->error_handle->esp_transport_sock_errno,
                                  event->error_handle->esp_tls_last_esp_err);
                } else if (event->error_handle->error_type == MQTT_ERROR_TYPE_CONNECTION_REFUSED) {
                    Serial.printf("[MQTT]   Broker refused connection (code=%d)\n",
                                  event->error_handle->connect_return_code);
                } else if (event->error_handle->error_type == MQTT_ERROR_TYPE_SUBSCRIBE_FAILED) {
                    Serial.println("[MQTT]   Subscribe failed");
                }
            }
            break;

        default:
            break;
    }
}

bool FloatMQTT::sendSubscribe(const char* topic, int qos) {
    const int msg_id = esp_mqtt_client_subscribe(client_, topic, qos);
    if (msg_id < 0) {
        Serial.printf("[MQTT] Subscribe failed for '%s' (err=%d)\n", topic, msg_id);
        return false;
    }
    Serial.printf("[MQTT] Subscribed to '%s' (qos=%d, msg_id=%d)\n", topic, qos, msg_id);
    return true;
}

void FloatMQTT::resubscribeAll() {
    if (client_ == nullptr || subs_mutex_ == nullptr) {
        return;
    }

    // Copy the topic list under the mutex, then release BEFORE calling into ESP-IDF
    std::vector<Subscription> snapshot;
    xSemaphoreTake(subs_mutex_, portMAX_DELAY);
    snapshot = subscriptions_;
    xSemaphoreGive(subs_mutex_);

    for (const auto& sub : snapshot) {
        sendSubscribe(sub.topic.c_str(), sub.qos);
    }
}
