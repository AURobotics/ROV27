#include "dshot_frame.h"

#define BITS_PER_FRAME  16

bool dshot_widths_to_raw(const uint16_t widths[DSHOT_CAPTURE_COUNT],
                         uint16_t min_bit_ticks, uint16_t max_bit_ticks,
                         uint16_t *raw, uint16_t *bit_ticks)
{
  // Bits 0..14 have a full high + low period; bit 15 only has its high time.
  uint32_t total = 0;
  for(int i = 0; i < BITS_PER_FRAME - 1; i++)
  {
    total += (uint32_t)widths[1 + 2 * i] + widths[2 + 2 * i];
  }
  uint32_t avg = total / (BITS_PER_FRAME - 1);

  if(avg < min_bit_ticks || avg > max_bit_ticks)
  {
    return false;
  }

  uint16_t bits = 0;
  for(int i = 0; i < BITS_PER_FRAME; i++)
  {
    uint32_t high = widths[1 + 2 * i];

    if(i < BITS_PER_FRAME - 1)
    {
      // every bit period must be within +-25% of the average
      uint32_t period = high + widths[2 + 2 * i];
      if(period * 4 < avg * 3 || period * 4 > avg * 5)
      {
        return false;
      }
    }

    if(high >= avg)
    {
      return false;   // a high time can never fill a whole bit
    }

    // 1 = ~75% high, 0 = ~37.5% high: threshold at half the bit period
    bits = (uint16_t)(bits << 1) | (high * 2 > avg ? 1 : 0);
  }

  *raw = bits;
  *bit_ticks = (uint16_t)avg;
  return true;
}

uint8_t dshot_crc(uint16_t value12)
{
  return (uint8_t)((value12 ^ (value12 >> 4) ^ (value12 >> 8)) & 0x0F);
}

bool dshot_parse(uint16_t raw, dshot_frame_t *out)
{
  uint16_t value12 = raw >> 4;

  if(dshot_crc(value12) != (raw & 0x0F))
  {
    return false;
  }

  out->value = value12 >> 1;
  out->telemetry = (value12 & 0x01) != 0;
  out->throttle = 0;
  out->command = 0;

  if(out->value == DSHOT_VALUE_STOP)
  {
    out->kind = DSHOT_KIND_STOP;
  }
  else if(out->value <= DSHOT_VALUE_COMMAND_MAX)
  {
    out->kind = DSHOT_KIND_COMMAND;
    out->command = (uint8_t)out->value;
  }
  else
  {
    out->kind = DSHOT_KIND_THROTTLE;
    out->throttle = out->value - DSHOT_VALUE_THROTTLE_MIN;
  }

  return true;
}
