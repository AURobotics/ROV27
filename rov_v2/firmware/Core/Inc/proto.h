/* Frame: COBS( id | seq | payload | crc16 LE ) 0x00. Must match firmware_bridge.py */
#ifndef PROTO_H
#define PROTO_H
#include <stdint.h>

#define MSG_CMD_VEL   0x01  /* Pi -> STM32 */
#define MSG_ACTUATOR  0x02
#define MSG_IMU       0x81  /* STM32 -> Pi */
#define MSG_HEARTBEAT 0x82
#define PROTO_MAX     32    /* max payload */

typedef struct __attribute__((packed)) { int16_t x, y, z, roll, pitch, yaw; } CmdVelMsg; /* -1000..1000 */
typedef struct __attribute__((packed)) { uint8_t id; int16_t value; } ActuatorMsg; /* -1000..1000 */
typedef struct __attribute__((packed)) {
    int16_t heading, roll, pitch;  /* deg * 16 */
    int16_t gx, gy, gz;            /* dps * 16 */
    uint8_t calib;                 /* BNO055 CALIB_STAT */
} ImuMsg;
typedef struct __attribute__((packed)) { uint32_t uptime_ms; uint8_t imu_ok; } HeartbeatMsg;

static inline uint16_t proto_crc16(const uint8_t *d, uint32_t n)
{
    uint16_t c = 0xFFFF;
    while (n--) {
        c ^= (uint16_t)(*d++) << 8;
        for (int i = 0; i < 8; i++)
            c = (c & 0x8000) ? (uint16_t)((c << 1) ^ 0x1021) : (uint16_t)(c << 1);
    }
    return c;
}

/* n < 254 only; out needs n + 1 bytes */
static inline uint32_t cobs_encode(const uint8_t *in, uint32_t n, uint8_t *out)
{
    uint32_t code = 0, w = 1;
    for (uint32_t i = 0; i < n; i++) {
        if (in[i]) out[w++] = in[i];
        else { out[code] = (uint8_t)(w - code); code = w++; }
    }
    out[code] = (uint8_t)(w - code);
    return w;
}

/* returns decoded length, 0 on error */
static inline uint32_t cobs_decode(const uint8_t *in, uint32_t n, uint8_t *out)
{
    uint32_t i = 0, w = 0;
    while (i < n) {
        uint8_t c = in[i];
        if (!c || i + c > n) return 0;
        for (uint8_t k = 1; k < c; k++) out[w++] = in[i + k];
        i += c;
        if (c < 0xFF && i < n) out[w++] = 0;
    }
    return w;
}
#endif
