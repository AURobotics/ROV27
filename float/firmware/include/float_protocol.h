#pragma once

#include <stddef.h>
#include <stdio.h>

#include "float_types.h"

// ============================================================================
// ROV27 Float — MQTT Topic Hierarchy & Canonical Wire Strings
// ============================================================================
//
// All topics are strictly unidirectional and namespaced by company ID:
//   Float -> Shore:
//     aurobotics/float/<company_id>/status        (QoS 1, Retained + LWT)
//     aurobotics/float/<company_id>/telemetry     (QoS 1, Defined Data Packets)
//     aurobotics/float/<company_id>/profile/meta  (QoS 1, Profile upload header)
//     aurobotics/float/<company_id>/profile/end   (QoS 1, Profile upload footer)
//     aurobotics/float/<company_id>/event         (QoS 1, Events & cmd ACKs)
//   Shore -> Float:
//     aurobotics/float/<company_id>/cmd           (QoS 1, JSON commands)
// ============================================================================

namespace float_protocol {

inline constexpr const char* TOPIC_PREFIX = "aurobotics/float";

inline void buildTopic(char* out, size_t out_len, const char* company_id, const char* leaf) {
    if (!out || out_len == 0) {
        return;
    }
    const char* cid = (company_id && company_id[0] != '\0') ? company_id : FLOAT_COMPANY_ID;
    snprintf(out, out_len, "%s/%s/%s", TOPIC_PREFIX, cid, leaf);
}

inline const char* stateToString(FloatState state) {
    switch (state) {
        case FloatState::BOOT:             return "BOOT";
        case FloatState::SURFACE_PRE_DIVE: return "SURFACE_PRE_DIVE";
        case FloatState::DESCENT_TO_HOLD:  return "DESCENT_TO_HOLD";
        case FloatState::HOLD_DEPTH:       return "HOLD_DEPTH";
        case FloatState::DESCENT_TO_MAX:   return "DESCENT_TO_MAX";
        case FloatState::ASCENT_PROFILE:   return "ASCENT_PROFILE";
        case FloatState::SURFACE_UPLOAD:   return "SURFACE_UPLOAD";
        case FloatState::SURFACE_IDLE:     return "SURFACE_IDLE";
        case FloatState::ABORT_SURFACE:    return "ABORT_SURFACE";
        case FloatState::FAULT:            return "FAULT";
        default:                           return "UNKNOWN";
    }
}

inline const char* phaseToString(SamplePhase phase) {
    switch (phase) {
        case SamplePhase::SURFACE_PRE:  return "surface_pre";
        case SamplePhase::DESCENT_HOLD: return "descent_hold";
        case SamplePhase::HOLD_2M:      return "hold_2m";
        case SamplePhase::DESCENT_MAX:  return "descent_max";
        case SamplePhase::ASCENT:       return "ascent";
        case SamplePhase::SURFACE_POST: return "surface_post";
        default:                        return "unknown";
    }
}

inline const char* triggerModeToString(TriggerMode mode) {
    return (mode == TriggerMode::AUTO) ? "auto" : "command";
}

} // namespace float_protocol
