#pragma once

#include <stdint.h>

#include "float_config.h"

// ============================================================================
// ROV27 Float — Shared Fixed-Size POD Types (Safe for FreeRTOS Queues & Flash)
// ============================================================================

/// Dive trigger mode (`COMMAND` implemented now; `AUTO` reserved for future testing).
enum class TriggerMode : uint8_t {
    COMMAND = 0,
    AUTO    = 1
};

/// High-level float mission state reported in MQTT `.../status`.
enum class FloatState : uint8_t {
    BOOT = 0,
    SURFACE_PRE_DIVE,   // Floating on surface prior to Profile 1 ("Mic'd Up")
    DESCENT_TO_HOLD,    // Descending from surface toward 2.0 m hold band
    HOLD_DEPTH,         // Holding 2.0 m +/- 0.33 m for 30 s (7 sequential 5 s packets)
    DESCENT_TO_MAX,     // Descending from 2.0 m to 4.0 m max depth
    ASCENT_PROFILE,     // Ascending 4.0 m -> 0.0 m (depth-triggered every 0.5 m)
    SURFACE_UPLOAD,     // Surfaced, Wi-Fi ON, uploading profile packets
    SURFACE_IDLE,       // Surfaced, upload ACKed, waiting for next command
    ABORT_SURFACE,      // Emergency inflate/surface & hold idle
    FAULT
};

/// Phase tag attached to each Defined Data Packet.
enum class SamplePhase : uint8_t {
    SURFACE_PRE = 0,
    DESCENT_HOLD,
    HOLD_2M,
    DESCENT_MAX,
    ASCENT,
    SURFACE_POST
};

/// Single recorded reading (44 bytes packed) corresponding to one 2027 MATE Defined Data Packet.
struct __attribute__((packed)) FloatSample {
    uint32_t float_time_ms;     // Monotonic milliseconds since boot / recording start
    int64_t  epoch_s;           // UTC Unix timestamp in seconds (0 if not synced from shore)
    float    pressure_kpa;      // Gauge water pressure (kPa)
    float    depth_m;           // Top-of-float compensated depth (m)
    float    sensor_offset_m;   // Sensor depth offset below top of float (m)
    float    temp_c;            // Water temperature (deg C)
    float    light;             // Light sensor measurement in configured unit
    float    battery_v;         // Onboard NiMH/AGM pack voltage (V)
    uint16_t seq;               // 0-based packet sequence index within profile
    uint8_t  profile_id;        // 0 = live Mic'd Up surface packet, 1..N = vertical profile ID
    uint8_t  phase;             // `SamplePhase` enum cast to uint8_t
};

/// Runtime mission parameters (adaptable for shallower regional competition pools).
struct MissionConfig {
    float       hold_depth_m    = FLOAT_HOLD_DEPTH_M_DEFAULT;
    float       hold_tol_m      = FLOAT_HOLD_TOL_M_DEFAULT;
    uint32_t    hold_duration_s = FLOAT_HOLD_DURATION_S_DEFAULT;
    uint32_t    hold_interval_s = FLOAT_HOLD_INTERVAL_S_DEFAULT;
    float       max_depth_m     = FLOAT_MAX_DEPTH_M_DEFAULT;
    float       ascent_step_m   = FLOAT_ASCENT_STEP_M_DEFAULT;
    float       ascent_tol_m    = FLOAT_ASCENT_TOL_M_DEFAULT;
    float       sensor_offset_m = FLOAT_SENSOR_OFFSET_M_DEFAULT;
    TriggerMode trigger_mode    = TriggerMode::COMMAND;
};

/// Commands routed from Core 0 (MQTT `.../cmd`) to Core 1 (Mission/Control task).
enum class CommsCommandType : uint8_t {
    NONE = 0,
    START_PROFILE,      // Begin next vertical profile
    ABORT_SURFACE,      // Immediately surface & stay idle
    SEND_SAMPLE,        // Capture & transmit one immediate live Defined Data Packet
    UPLOAD_PROFILE,     // Request profile upload (`target_profile_id`: 0 = unacked, -1 = all, >0 = specific)
    APPLY_CONFIG,       // Apply updated `config` payload
    CLEAR_LOGS          // Clear stored LittleFS profile logs
};

struct CommsCommand {
    CommsCommandType type              = CommsCommandType::NONE;
    int16_t          target_profile_id = 0;
    MissionConfig    config{};
};
