#pragma once

#include <math.h>
#include <stddef.h>
#include <stdint.h>

#include "float_packet.h"

/**
 * @brief Generates realistic 2027 MATE Float packets for bench testing MQTT comms.
 *
 * Models freshwater pool physics (~998 kg/m^3 -> 9.787 kPa/m), a mild pool temperature
 * gradient (~24.4 C at surface -> ~23.2 C at 4 m), exponential light attenuation with
 * depth, and small deterministic pseudo-random sensor noise.
 */
class DiveSimGenerator {
public:
    static constexpr size_t HOLD_PACKETS   = 7;  // 30 s hold @ 2.0 m (7 packets, 5 s apart)
    static constexpr size_t ASCENT_PACKETS = 9;  // 4.0 m -> 0.0 m every 0.5 m
    static constexpr size_t PROFILE_PACKETS = HOLD_PACKETS + ASCENT_PACKETS;

    /// Build a single packet at `target_depth_m` with realistic sensor values + small jitter.
    TelemetryPacket makeSample(uint8_t profile_id,
                               uint32_t time_ms,
                               float target_depth_m,
                               float depth_jitter_max_m = 0.04f) {
        float depth = target_depth_m + symmetricNoise(depth_jitter_max_m);
        if (depth < 0.0f) {
            depth = 0.0f;
        }

        // Freshwater hydrostatic gauge pressure: rho * g * h (998 kg/m^3 * 9.80665 m/s^2)
        float pressure_kpa = 9.787f * depth + symmetricNoise(0.08f);
        if (pressure_kpa < 0.0f) {
            pressure_kpa = 0.0f;
        }

        // Slight pool thermocline (warmer near surface lights, cooler at 4 m)
        const float temp_c = 24.4f - (0.30f * depth) + symmetricNoise(0.06f);

        // Beer-Lambert light decay (e.g. photodiode voltage: ~0.90 V at surface -> ~0.20 V at 4 m)
        float light_v = 0.90f * expf(-0.38f * depth) + symmetricNoise(0.012f);
        if (light_v < 0.01f) {
            light_v = 0.01f;
        }

        TelemetryPacket pkt{};
        pkt.time_ms      = time_ms;
        pkt.seq          = next_seq_++;
        pkt.profile_id   = profile_id;
        pkt.pressure_kpa = roundTo(pressure_kpa, 100.0f);
        pkt.depth_m      = roundTo(depth, 1000.0f);
        pkt.temp_c       = roundTo(temp_c, 100.0f);
        pkt.light        = roundTo(light_v, 1000.0f);
        return pkt;
    }

    /**
     * @brief Generate a complete 16-packet 2027 vertical profile:
     *   - 7 hold packets strictly 5000 ms apart inside 2.00 +- 0.08 m (rule allows +-0.33 m)
     *   - 9 ascent packets from 4.0 m to 0.0 m in 0.5 m steps (+-0.05 m, rule allows +-0.20 m)
     *
     * @param profile_id      1, 2, 3...
     * @param start_time_ms   Simulated float elapsed clock at start of hold phase.
     * @param out_packets     Output array of size `PROFILE_PACKETS` (16).
     * @return Simulated float elapsed clock (`time_ms`) at the end of the profile.
     */
    uint32_t buildDiveProfile(uint8_t profile_id,
                              uint32_t start_time_ms,
                              TelemetryPacket out_packets[PROFILE_PACKETS]) {
        uint32_t t_ms = start_time_ms;

        // 1. 2.0 m hold phase: 7 sequential packets strictly 5000 ms apart (t = 0..30 s)
        for (size_t i = 0; i < HOLD_PACKETS; ++i) {
            // Gentle bobbing around 2.00 m + small noise (stays well within 1.67..2.33 m)
            const float bob_m = 0.06f * sinf(static_cast<float>(i) * 0.9f);
            out_packets[i] = makeSample(profile_id, t_ms, 2.00f + bob_m, 0.03f);
            if (i + 1 < HOLD_PACKETS) {
                t_ms += 5000U;
            }
        }

        // Simulate descent time from 2.0 m hold down to 4.0 m bottom turn (+12 s)
        t_ms += 12000U;

        // 2. Ascent phase: 9 depth-triggered packets from 4.0 m -> 0.0 m every 0.5 m
        for (size_t j = 0; j < ASCENT_PACKETS; ++j) {
            const float target_depth = 4.0f - (0.5f * static_cast<float>(j));
            out_packets[HOLD_PACKETS + j] =
                makeSample(profile_id, t_ms, target_depth, (j + 1 == ASCENT_PACKETS) ? 0.01f : 0.05f);
            if (j + 1 < ASCENT_PACKETS) {
                t_ms += 3000U; // ~0.17 m/s ascent rate (3 s per 0.5 m)
            }
        }

        return t_ms;
    }

private:
    // Lightweight xorshift32 PRNG so simulated profiles vary slightly without stdlib state
    uint32_t nextRand() {
        rng_state_ ^= rng_state_ << 13;
        rng_state_ ^= rng_state_ >> 17;
        rng_state_ ^= rng_state_ << 5;
        return rng_state_;
    }

    // Uniform noise in [-amplitude, +amplitude]
    float symmetricNoise(float amplitude) {
        const float unit = static_cast<float>(nextRand() & 0xFFFFU) / 32767.5f - 1.0f;
        return unit * amplitude;
    }

    static float roundTo(float val, float scale) {
        return roundf(val * scale) / scale;
    }

    uint32_t rng_state_ = 0x2027F10AU;
    uint16_t next_seq_  = 0;
};
