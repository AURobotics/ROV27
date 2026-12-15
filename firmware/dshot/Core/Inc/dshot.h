#ifndef DSHOT_H
#define DSHOT_H
#include <stdint.h>

#include "main.h"

#ifdef __cplusplus
extern "C" {
#endif

void DShot_Init(void);
void DShot_Send(uint16_t throttle, uint8_t telemetry_req);
uint16_t dshot_prepare_packet(uint16_t throttle, uint8_t telemetry_req);
void dshot_prepare_dma_buffer(uint16_t packet);

#ifdef __cplusplus
}
#endif

#endif