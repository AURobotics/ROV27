#include <Arduino.h>
#include <ArduinoJson.h>
#include <ctype.h>
#include <string.h>

#include "DiveSimGenerator.h"
#include "FloatComms.h"
#include "float_config.h"
#include "secrets.h"

/**
 * @brief Isolated ESP32 bench simulator for `[env:dry_test]`.
 *
 * Keeps `src/main.cpp` clean while testing the full MQTT lifecycle on real hardware:
 *   1. Connects to Wi-Fi + Mosquitto, publishes `{"state":"ONLINE"}`, and sends 1 pre-dive
 *      surface packet (`profile_id = 0`, "Mic'd Up").
 *   2. Waits on the surface for commands on `aurobotics/float/<company_id>/cmd`
 *      (or single-key commands on USB Serial: `d` = dive, `m` = surface sample, `s` = status):
 *        - `"dive"`   or `{"cmd":"dive"}`   -> shuts down MQTT (`DIVING`) + `WIFI_OFF`,
 *                                              records 16 offline dive packets over ~8 s,
 *                                              then turns radio back ON to burst-upload all 16.
 *        - `"sample"` or `{"cmd":"sample"}` -> queues 1 live surface packet (`profile_id = 0`).
 *        - `"status"` or `{"cmd":"status"}` -> prints connection & queue stats to Serial.
 */
namespace {

enum class SimState : uint8_t {
    WAIT_INITIAL_MQTT,
    SURFACE_IDLE,
    WAIT_RADIO_OFF,
    DIVING_OFFLINE,
    SURFACE_UPLOADING
};

constexpr uint32_t OFFLINE_STEP_INTERVAL_MS = 500; // 16 packets * 500 ms = ~8 s offline window

FloatComms       g_comms;
DiveSimGenerator g_gen;
SimState         g_state = SimState::WAIT_INITIAL_MQTT;

uint8_t         g_profile_id = 0;
uint32_t        g_sim_time_offset_ms = 0;
TelemetryPacket g_dive_batch[DiveSimGenerator::PROFILE_PACKETS];
size_t          g_dive_index = 0;
uint32_t        g_last_step_ms = 0;
uint32_t        g_upload_start_ms = 0;

uint32_t simClockMs() {
    return millis() + g_sim_time_offset_ms;
}

void printStatus() {
    char ip_buf[16];
    g_comms.formatIp(ip_buf, sizeof(ip_buf));
    Serial.printf(
        "[Sim] state=%u | radio=%d | wifi=%s (%s) | mqtt=%s | tx_q=%u outbox=%d\n",
        static_cast<unsigned>(g_state),
        g_comms.isRadioActive() ? 1 : 0,
        g_comms.isWifiConnected() ? "YES" : "NO",
        ip_buf,
        g_comms.isMqttConnected() ? "YES" : "NO",
        static_cast<unsigned>(g_comms.pendingTxCount()),
        g_comms.mqttOutboxSize());
}

void queueSurfaceSample() {
    const TelemetryPacket pkt = g_gen.makeSample(0, simClockMs(), 0.0f, 0.01f);
    if (g_comms.queueTelemetry(pkt)) {
        Serial.printf("[Sim] Queued surface packet seq=%u (profile_id=0, time_ms=%lu)\n",
                      static_cast<unsigned>(pkt.seq),
                      static_cast<unsigned long>(pkt.time_ms));
    } else {
        Serial.println("[Sim] WARN: TX queue full; could not queue surface packet");
    }
}

void beginSimulatedDive() {
    if (g_comms.isOtaInProgress()) {
        Serial.println("[Sim] Ignoring dive command while OTA flash is in progress");
        return;
    }

    ++g_profile_id;
    Serial.printf("\n[Sim] === Starting simulated Profile #%u ===\n",
                  static_cast<unsigned>(g_profile_id));
    Serial.println("[Sim] Submerging -> requesting DIVING status & WIFI_OFF...");
    g_comms.setRadioEnabled(false);
    g_state = SimState::WAIT_RADIO_OFF;
}

// Accepts either plain text (`dive`) or JSON (`{"cmd":"dive"}`)
bool extractCommandName(const char* raw, char* out_cmd, size_t out_len) {
    if (!raw || !out_cmd || out_len == 0) {
        return false;
    }
    while (*raw && isspace(static_cast<unsigned char>(*raw))) {
        ++raw;
    }
    if (*raw == '\0') {
        return false;
    }

    if (*raw == '{') {
        JsonDocument doc;
        if (deserializeJson(doc, raw) != DeserializationError::Ok) {
            return false;
        }
        const char* cmd = doc["cmd"] | "";
        if (cmd[0] == '\0') {
            return false;
        }
        snprintf(out_cmd, out_len, "%s", cmd);
        return true;
    }

    // Plain-text command: copy up to trailing whitespace and reject if too long
    size_t len = 0;
    while (raw[len] != '\0' && !isspace(static_cast<unsigned char>(raw[len]))) {
        ++len;
    }
    if (len == 0 || len >= out_len) {
        return false;
    }
    memcpy(out_cmd, raw, len);
    out_cmd[len] = '\0';
    return true;
}

void handleCommand(const char* cmd) {
    if (strcmp(cmd, "dive") == 0 || strcmp(cmd, "start") == 0) {
        beginSimulatedDive();
    } else if (strcmp(cmd, "sample") == 0 || strcmp(cmd, "mic_up") == 0) {
        queueSurfaceSample();
    } else if (strcmp(cmd, "status") == 0) {
        printStatus();
    } else {
        Serial.printf("[Sim] Unknown command '%s' (expected: dive | sample | status)\n", cmd);
    }
}

void pollInputs() {
    char raw_cmd[256];
    while (g_state == SimState::SURFACE_IDLE && g_comms.popCommand(raw_cmd, sizeof(raw_cmd))) {
        char cmd[32];
        if (extractCommandName(raw_cmd, cmd, sizeof(cmd))) {
            Serial.printf("[Sim] Received MQTT cmd: '%s'\n", cmd);
            handleCommand(cmd);
        } else {
            Serial.printf("[Sim] WARN: Malformed MQTT cmd payload: '%s'\n", raw_cmd);
        }
    }

    while (g_state == SimState::SURFACE_IDLE && Serial.available() > 0) {
        const int ch = Serial.read();
        if (ch == 'd' || ch == 'D') {
            handleCommand("dive");
        } else if (ch == 'm' || ch == 'M') {
            handleCommand("sample");
        } else if (ch == 's' || ch == 'S') {
            handleCommand("status");
        }
    }
}

} // namespace

void setup() {
    Serial.begin(115200);
    delay(300);
    Serial.println("\n[Sim] ROV27 Float — Hardware MQTT & Dive Cycle Simulator");
    Serial.println("[Sim] Serial shortcuts: [d] dive | [m] surface sample | [s] status");

    FloatComms::Config cfg;
    cfg.wifi_ssid        = WIFI_SSID;
    cfg.wifi_password    = WIFI_PASSWORD;
    cfg.company_id       = FLOAT_COMPANY_ID;
    cfg.mqtt_broker_host = MQTT_BROKER_HOST;
    cfg.mqtt_broker_port = FLOAT_MQTT_PORT;
    cfg.ota_hostname     = FLOAT_OTA_HOSTNAME;
#ifdef FLOAT_OTA_PASSWORD_OVERRIDE
    cfg.ota_password     = FLOAT_OTA_PASSWORD_OVERRIDE;
#else
    cfg.ota_password     = FLOAT_OTA_PASSWORD;
#endif
    cfg.ota_enabled      = FLOAT_OTA_ENABLED_DEFAULT;

    if (!g_comms.begin(cfg)) {
        Serial.println("[Sim] FATAL: FloatComms failed to initialize!");
    }
}

void loop() {
    const uint32_t now_ms = millis();

    switch (g_state) {
        case SimState::WAIT_INITIAL_MQTT: {
            if (g_comms.isMqttConnected()) {
                Serial.println("[Sim] MQTT connected! Sending pre-dive surface packet (Mic'd Up)...");
                queueSurfaceSample();
                Serial.println("[Sim] Ready on surface. Send MQTT cmd 'dive' (or press 'd') to run a profile.");
                g_state = SimState::SURFACE_IDLE;
            }
            break;
        }

        case SimState::SURFACE_IDLE: {
            pollInputs();
            break;
        }

        case SimState::WAIT_RADIO_OFF: {
            if (!g_comms.isRadioActive()) {
                const uint32_t start_clock = simClockMs() + 10000U; // +10 s descent to 2.0 m hold
                const uint32_t end_clock =
                    g_gen.buildDiveProfile(g_profile_id, start_clock, g_dive_batch);

                // Keep simulated float clock monotonic when returning to surface
                const uint32_t bench_offline_ms =
                    static_cast<uint32_t>(DiveSimGenerator::PROFILE_PACKETS) * OFFLINE_STEP_INTERVAL_MS;
                if (end_clock > simClockMs() + bench_offline_ms) {
                    g_sim_time_offset_ms += (end_clock - (simClockMs() + bench_offline_ms));
                }

                g_dive_index   = 0;
                g_last_step_ms = now_ms;
                g_state        = SimState::DIVING_OFFLINE;
                Serial.println("[Sim][OFFLINE] Radio is WIFI_OFF. Recording underwater samples to RAM queue...");
            }
            break;
        }

        case SimState::DIVING_OFFLINE: {
            if (now_ms - g_last_step_ms >= OFFLINE_STEP_INTERVAL_MS) {
                g_last_step_ms = now_ms;
                const TelemetryPacket& pkt = g_dive_batch[g_dive_index];
                const bool ok = g_comms.queueTelemetry(pkt);
                const char* phase = (g_dive_index < DiveSimGenerator::HOLD_PACKETS) ? "HOLD" : "ASCENT";

                Serial.printf(
                    "[Sim][OFFLINE] Stored %2u/%u (%-6s) seq=%u depth=%.2fm P=%.1fkPa T=%.2fC L=%.3f | queued=%u (%s)\n",
                    static_cast<unsigned>(g_dive_index + 1),
                    static_cast<unsigned>(DiveSimGenerator::PROFILE_PACKETS),
                    phase,
                    static_cast<unsigned>(pkt.seq),
                    pkt.depth_m,
                    pkt.pressure_kpa,
                    pkt.temp_c,
                    pkt.light,
                    static_cast<unsigned>(g_comms.pendingTxCount()),
                    ok ? "OK" : "DROPPED");

                ++g_dive_index;
                if (g_dive_index >= DiveSimGenerator::PROFILE_PACKETS) {
                    Serial.printf(
                        "[Sim] Surfaced! Turning radio ON to upload %u stored packets...\n",
                        static_cast<unsigned>(g_comms.pendingTxCount()));
                    g_comms.setRadioEnabled(true);
                    g_upload_start_ms = now_ms;
                    g_state = SimState::SURFACE_UPLOADING;
                }
            }
            break;
        }

        case SimState::SURFACE_UPLOADING: {
            if (g_comms.isMqttConnected() && !g_comms.hasPendingTx()) {
                Serial.printf(
                    "[Sim] === Profile #%u upload COMPLETE in %lu ms (all packets ACKed by broker) ===\n\n",
                    static_cast<unsigned>(g_profile_id),
                    static_cast<unsigned long>(now_ms - g_upload_start_ms));
                g_state = SimState::SURFACE_IDLE;
            }
            break;
        }
    }

    vTaskDelay(pdMS_TO_TICKS(50));
}
