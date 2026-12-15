#include "dshot.h"
extern TIM_HandleTypeDef htim2;


#define DSHOT300_ARR    299
#define DSHOT300_BIT_0  112		//"0" bit
#define DSHOT300_BIT_1  225		//"1" bit
#define DSHOT_FRAME_BITS 16

static uint16_t dshot_dma_buffer[DSHOT_FRAME_BITS + 1];

uint16_t dshot_prepare_packet(uint16_t throttle, uint8_t telemetry_req) {
    throttle &= 0x07FF;
    uint16_t packet = (throttle << 1) | (telemetry_req ? 1 : 0);

    uint16_t csum = packet ^ (packet >> 4) ^ (packet >> 8);

    csum &= 0x0F;

    return (packet << 4) | csum;
}

void dshot_prepare_dma_buffer(uint16_t packet) {
    // Loop 16 times (for the 16 bits of the frame)
    for (int i = 0; i < DSHOT_FRAME_BITS; i++) {

        // Check the bit from MSB (Most Significant Bit) to LSB.
        // (15 - i) means we check bit 15 first, then 14, down to 0.
        if (packet & (1 << (15 - i))) {
            // If the bit is a '1', put the long pulse width (225) in the DMA buffer
            dshot_dma_buffer[i] = DSHOT300_BIT_1;
        } else {
            // If the bit is a '0', put the short pulse width (112) in the DMA buffer
            dshot_dma_buffer[i] = DSHOT300_BIT_0;
        }
    }

    dshot_dma_buffer[DSHOT_FRAME_BITS] = 0;
}

void DShot_Init(void)
{
    __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_1, 0);
}

void DShot_Send(uint16_t throttle, uint8_t telemetry_req)
{
    uint16_t packet = dshot_prepare_packet(throttle, telemetry_req);
    dshot_prepare_dma_buffer(packet);

    HAL_TIM_PWM_Start_DMA(&htim2, TIM_CHANNEL_1,
                          dshot_dma_buffer,
                          DSHOT_FRAME_BITS + 1);

    HAL_Delay(1);
}

void HAL_TIM_PWM_PulseFinishedCallback(TIM_HandleTypeDef *htim)
{
    if (htim->Instance == TIM2) {
        HAL_TIM_PWM_Stop_DMA(htim, TIM_CHANNEL_1);
    }
}