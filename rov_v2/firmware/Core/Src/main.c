/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body
  ******************************************************************************
  */
/* USER CODE END Header */

/* Includes ------------------------------------------------------------------*/
#include "main.h"

/* USER CODE BEGIN Includes */
#include "BNO055.h"
#include "comms.h"
/* USER CODE END Includes */

/* Private variables ---------------------------------------------------------*/
I2C_HandleTypeDef hi2c1;

/* USER CODE BEGIN PV */

BNO055_CalibrationOffsets savedOffsets;

BNO055_EulerAngles eulerAngles;

BNO055_BodyRates bodyRates;

uint8_t calibrationSaved = 0;
uint8_t bnoReady = 0;

/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_I2C1_Init(void);

/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{
    /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
    HAL_Init();

    /* Configure the system clock */
    SystemClock_Config();

    /* Initialize all configured peripherals */
    MX_GPIO_Init();
    MX_I2C1_Init();

    /* USER CODE BEGIN 2 */

    /* Initialize BNO055 */
    comms_init();

    uint32_t last_imu = 0, last_hb = 0, last_try = 0;
    uint8_t imuOk = 0;

    while (1)
    {
        uint32_t now = HAL_GetTick();

        /* BNO055 needs ~650 ms after power-on, so keep retrying */
        if (!bnoReady && now - last_try >= 1000)
        {
            last_try = now;
            if (BNO055_init(&hi2c1) == HAL_OK)
            {
                bnoReady = 1;
                if (BNO055_LoadCalibrationFromFlash(&savedOffsets) == HAL_OK &&
                    BNO055_WriteCalibrationOffsets(&hi2c1, &savedOffsets) == HAL_OK)
                {
                    calibrationSaved = 1;
                }
            }
        }

        if (bnoReady && now - last_imu >= 20)   /* 50 Hz */
        {
            last_imu = now;
            if (calibrationSaved == 0)
            {
                BNO055_CalibrationTask(&hi2c1, &calibrationSaved);
            }
            imuOk = BNO055_ReadEulerAngles(&hi2c1, &eulerAngles) == HAL_OK &&
                    BNO055_ReadBodyRates(&hi2c1, &bodyRates) == HAL_OK;
            if (imuOk)
            {
                uint8_t calib = 0;
                BNO055_ReadRegister(&hi2c1, BNO055_CALIB_STAT, &calib);
                ImuMsg m = { eulerAngles.heading, eulerAngles.roll, eulerAngles.pitch,
                             bodyRates.x, bodyRates.y, bodyRates.z, calib };
                comms_send(MSG_IMU, &m, sizeof m);
            }
        }

        if (now - last_hb >= 200)               /* 5 Hz */
        {
            last_hb = now;
            HeartbeatMsg hb = { now, imuOk };
            comms_send(MSG_HEARTBEAT, &hb, sizeof hb);
        }

        /* TODO: feed comms_get_cmd() into the thruster mixer once ESC outputs exist */
        /* TODO: drive gripper / lights / servos from comms_get_actuator() */
    }
}

/**
  * @brief System Clock Configuration
  * @retval None
  */
void SystemClock_Config(void)
{
    RCC_OscInitTypeDef RCC_OscInitStruct = {0};
    RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

    RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;
    RCC_OscInitStruct.HSIState = RCC_HSI_ON;
    RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
    RCC_OscInitStruct.PLL.PLLState = RCC_PLL_NONE;

    if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
    {
        Error_Handler();
    }

    RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK |
                                  RCC_CLOCKTYPE_SYSCLK |
                                  RCC_CLOCKTYPE_PCLK1 |
                                  RCC_CLOCKTYPE_PCLK2;

    RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_HSI;
    RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
    RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV1;
    RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;

    if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_0) != HAL_OK)
    {
        Error_Handler();
    }
}

/**
  * @brief I2C1 Initialization Function
  * @param None
  * @retval None
  */
static void MX_I2C1_Init(void)
{
    hi2c1.Instance = I2C1;
    hi2c1.Init.ClockSpeed = 100000;
    hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
    hi2c1.Init.OwnAddress1 = 0;
    hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    hi2c1.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
    hi2c1.Init.OwnAddress2 = 0;
    hi2c1.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
    hi2c1.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;

    if (HAL_I2C_Init(&hi2c1) != HAL_OK)
    {
        Error_Handler();
    }
}

/**
  * @brief GPIO Initialization Function
  * @param None
  * @retval None
  */
static void MX_GPIO_Init(void)
{
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
}

/**
  * @brief  This function is executed in case of error occurrence.
  * @retval None
  */
void Error_Handler(void)
{
    __disable_irq();

    while (1)
    {
    }
}

#ifdef USE_FULL_ASSERT

void assert_failed(uint8_t *file, uint32_t line)
{
    /* User can add implementation here */
}

#endif