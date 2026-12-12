// DShot frame decoding: pulse widths -> 16 raw bits -> CRC check -> dshot_frame_t.
// Pure logic, no hardware access, so it can be unit tested on the PC.
#ifndef DSHOT_FRAME_H
#define DSHOT_FRAME_H

#include <stdbool.h>
#include <stdint.h>

// Captured level durations for one frame, in timer ticks, as written by the capture DMA:
//   [0]        idle gap before the frame (ignored)
//   [1 + 2i]   high time of bit i   (i = 0..15)
//   [2 + 2i]   low time of bit i    (i = 0..14; bit 15's low time merges into the next gap)
#define DSHOT_CAPTURE_COUNT  32

#define DSHOT_VALUE_STOP          0
#define DSHOT_VALUE_COMMAND_MAX   47
#define DSHOT_VALUE_THROTTLE_MIN  48
#define DSHOT_VALUE_MAX           2047

typedef enum
{
  DSHOT_KIND_STOP,      // value 0
  DSHOT_KIND_COMMAND,   // value 1..47
  DSHOT_KIND_THROTTLE   // value 48..2047
} dshot_kind_t;

typedef struct
{
  dshot_kind_t kind;
  uint16_t     value;      // raw 11-bit value, 0..2047
  uint16_t     throttle;   // 0..1999, valid when kind == DSHOT_KIND_THROTTLE
  uint8_t      command;    // 1..47, valid when kind == DSHOT_KIND_COMMAND
  bool         telemetry;  // telemetry request bit
} dshot_frame_t;

// Turn 32 captured widths into the 16-bit frame. Fails (returns false) if the bit periods
// are outside [min_bit_ticks, max_bit_ticks] or inconsistent with each other, which is what
// a misaligned capture, a glitch or the wrong signal looks like.
// On success also returns the measured average bit period, for speed detection.
bool dshot_widths_to_raw(const uint16_t widths[DSHOT_CAPTURE_COUNT],
                         uint16_t min_bit_ticks, uint16_t max_bit_ticks,
                         uint16_t *raw, uint16_t *bit_ticks);

// 4-bit CRC over the upper 12 bits (value + telemetry bit). Normal (not bidirectional) DShot.
uint8_t dshot_crc(uint16_t value12);

// Check the CRC and split the frame into fields. Returns false on CRC mismatch.
bool dshot_parse(uint16_t raw, dshot_frame_t *out);

#endif
