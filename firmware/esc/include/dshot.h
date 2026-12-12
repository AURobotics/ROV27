// DShot input on PB4 (TMR3_CH1): capture, decode, CRC check.
#ifndef DSHOT_H
#define DSHOT_H

#include <stdbool.h>
#include <stdint.h>
#include "dshot_frame.h"

typedef struct
{
  uint32_t good_frames;
  uint32_t crc_errors;      // timing fine, CRC wrong
  uint32_t timing_errors;   // bit periods out of range or inconsistent
  uint16_t bitrate_kbps;    // measured from the last good frame: ~150 / 300 / 600
} dshot_stats_t;

void dshot_init(void);

// Copy the newest CRC-good frame into *out. Returns true only if it arrived since the last call.
bool dshot_read(dshot_frame_t *out);

// millis() timestamp of the last CRC-good frame, for the signal-loss failsafe.
uint32_t dshot_last_frame_ms(void);

void dshot_get_stats(dshot_stats_t *out);

#endif
