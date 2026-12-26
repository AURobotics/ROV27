#ifndef COMMS_H
#define COMMS_H
#include "proto.h"
void comms_init(void);                 /* USART1: PA9 TX, PA10 RX, 115200 8N1 */
void comms_send(uint8_t id, const void *payload, uint32_t len);
/* Latest command; all zeros if none received for 300 ms. */
CmdVelMsg comms_get_cmd(void);
/* Returns 1 once for each new actuator command (only the latest is kept). */
int comms_get_actuator(ActuatorMsg *out);
#endif
