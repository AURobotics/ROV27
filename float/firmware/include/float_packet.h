#pragma once

#include <stdint.h>

/**
 * @brief 2027 MATE Float Defined Data Packet.
 *
 * Shared between packet producers (sensors, offline storage, bench simulator)
 * and `FloatComms` (which stamps `company_id` and serializes to JSON on `.../telemetry`).
 */
struct TelemetryPacket {
    uint32_t time_ms      = 0;     // Float elapsed time since boot / recording start (ms)
    uint16_t seq          = 0;     // Monotonic packet sequence number (0, 1, 2, ...)
    uint8_t  profile_id   = 0;     // 0 = pre-dive surface ("Mic'd Up"), 1 = Profile 1, 2 = Profile 2...
    float    pressure_kpa = 0.0f;  // Gauge water pressure (kPa)
    float    depth_m      = 0.0f;  // Depth referenced to top of float (m)
    float    temp_c       = 0.0f;  // Water temperature (deg C)
    float    light        = 0.0f;  // Light sensor reading (shore formats configured units)
};
