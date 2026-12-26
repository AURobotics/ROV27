/* Register-level USART1 so CubeMX does not need regenerating. */
#include <string.h>
#include "main.h"
#include "comms.h"

static volatile CmdVelMsg cmd;
static volatile uint32_t cmd_tick;
static volatile uint8_t cmd_seen;
static volatile ActuatorMsg act;
static volatile uint8_t act_new;
static uint8_t rx[PROTO_MAX + 8], rx_len, rx_bad;

void comms_init(void)
{
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_USART1_CLK_ENABLE();
    GPIO_InitTypeDef g = {0};
    g.Pin = GPIO_PIN_9;  g.Mode = GPIO_MODE_AF_PP;  g.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(GPIOA, &g);
    g.Pin = GPIO_PIN_10; g.Mode = GPIO_MODE_INPUT;  g.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(GPIOA, &g);
    USART1->BRR = (HAL_RCC_GetPCLK2Freq() + 115200 / 2) / 115200;
    USART1->CR1 = USART_CR1_UE | USART_CR1_TE | USART_CR1_RE | USART_CR1_RXNEIE;
    HAL_NVIC_SetPriority(USART1_IRQn, 1, 0);
    HAL_NVIC_EnableIRQ(USART1_IRQn);
}

void comms_send(uint8_t id, const void *payload, uint32_t len)
{
    static uint8_t seq;
    uint8_t raw[PROTO_MAX + 4], enc[PROTO_MAX + 6];
    if (len > PROTO_MAX) return;
    raw[0] = id;
    raw[1] = seq++;
    memcpy(&raw[2], payload, len);
    uint16_t crc = proto_crc16(raw, len + 2);
    raw[len + 2] = (uint8_t)crc;
    raw[len + 3] = (uint8_t)(crc >> 8);
    uint32_t n = cobs_encode(raw, len + 4, enc);
    enc[n++] = 0;
    for (uint32_t i = 0; i < n; i++) {
        while (!(USART1->SR & USART_SR_TXE)) {}
        USART1->DR = enc[i];
    }
}

static void handle_frame(void)
{
    uint8_t raw[sizeof(rx)];
    uint32_t n = cobs_decode(rx, rx_len, raw);
    if (n < 4 || proto_crc16(raw, n - 2) != (uint16_t)(raw[n - 2] | (raw[n - 1] << 8)))
        return;
    if (raw[0] == MSG_CMD_VEL && n - 4 == sizeof(CmdVelMsg)) {
        memcpy((void *)&cmd, &raw[2], sizeof(CmdVelMsg));
        cmd_tick = HAL_GetTick();
        cmd_seen = 1;
    } else if (raw[0] == MSG_ACTUATOR && n - 4 == sizeof(ActuatorMsg)) {
        memcpy((void *)&act, &raw[2], sizeof(ActuatorMsg));
        act_new = 1;
    }
}

void USART1_IRQHandler(void)
{
    uint32_t sr = USART1->SR;
    if (sr & (USART_SR_RXNE | USART_SR_ORE)) {
        uint8_t b = (uint8_t)USART1->DR;   /* also clears ORE */
        if (b == 0) {
            if (rx_len && !rx_bad) handle_frame();
            rx_len = rx_bad = 0;
        } else if (rx_len < sizeof(rx)) rx[rx_len++] = b;
        else rx_bad = 1;
    }
}

CmdVelMsg comms_get_cmd(void)
{
    CmdVelMsg c = {0};
    __disable_irq();
    if (cmd_seen && HAL_GetTick() - cmd_tick < 300) c = cmd;
    __enable_irq();
    return c;
}

int comms_get_actuator(ActuatorMsg *out)
{
    __disable_irq();
    int fresh = act_new;
    if (fresh) *out = act;
    act_new = 0;
    __enable_irq();
    return fresh;
}
