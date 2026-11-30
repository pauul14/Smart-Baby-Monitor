/*
 * board_pins.h - RT-Spark (Spark-1, schematic Rev HW1.1) pin map.
 *
 * Source evidence:
 *   - Vendor schematic SCH_Spark-1_V1_0.pdf (KiCad, Rev HW1.1, 2023-06-10),
 *     SHA-256 1442c30c314f6a230f87c8a4ee92c383731de2694737e7e733b11add17457d3f,
 *     downloaded from rt-thread.org (local copy .ref/schematic/, not committed).
 *     "Sheet n" = title-block Id n/10.
 *   - Pin map previously verified on this board in pauul14/RT-Spark-Smart-Item-Guardian
 *     (commit dd82fd1, src/bsp/board_pins.h); hardware status per pin is recorded in
 *     docs/hardware/inventory.md. I2S3/ES8388 audio and RW007 control pins were added
 *     for this project from sheets 3, 9 and 10.
 */
#ifndef BOARD_PINS_H
#define BOARD_PINS_H

#include "stm32f4xx_hal.h"

/* ---- Clocks (sheet 5): HSE 8 MHz crystal X2 (PH0/PH1), LSE 32.768 kHz X1 ---- */

/* ---- Console: ST-LINK/V2.1 virtual COM port -> USART1 (sheet 12) ---------- */
#define CONSOLE_UART            USART1
#define CONSOLE_TX_PORT         GPIOA
#define CONSOLE_TX_PIN          GPIO_PIN_9      /* USART1_TX AF7 */
#define CONSOLE_RX_PORT         GPIOA
#define CONSOLE_RX_PIN          GPIO_PIN_10     /* USART1_RX AF7 */

/* ---- LED D4 (sheet 6): cathode on GPIO, anode to 3V3 via 2K => active LOW -- */
#define LED_R_PORT              GPIOF
#define LED_R_PIN               GPIO_PIN_12
#define LED_B_PORT              GPIOF
#define LED_B_PIN               GPIO_PIN_11     /* schematic net GPIO_LED_B; lights YELLOW (operator, HW-03 E 2026-11-19); vendor README: green */

/* ---- Active buzzer BUZ1 via SS8050 (sheet 6): HIGH = sound --------------- */
#define BUZZER_PORT             GPIOB
#define BUZZER_PIN              GPIO_PIN_0

/* ---- Keys SW2..SW5 to GND, no external pull-up (sheet 6): LOW = pressed --- */
#define KEY_UP_PORT             GPIOC
#define KEY_UP_PIN              GPIO_PIN_5
#define KEY_DOWN_PORT           GPIOC
#define KEY_DOWN_PIN            GPIO_PIN_1
#define KEY_LEFT_PORT           GPIOC
#define KEY_LEFT_PIN            GPIO_PIN_0
#define KEY_RIGHT_PORT          GPIOC
#define KEY_RIGHT_PIN           GPIO_PIN_4

/* ---- I2C2 (sheet 5, 5.1K pull-ups): ICM20608 0x68, AP3216C 0x1E, ES8388 0x10 */
#define I2C2_SCL_PORT           GPIOF
#define I2C2_SCL_PIN            GPIO_PIN_1      /* AF4 */
#define I2C2_SDA_PORT           GPIOF
#define I2C2_SDA_PIN            GPIO_PIN_0      /* AF4 */
#define ICM20608_I2C_ADDR       0x68u
#define AP3216C_I2C_ADDR        0x1Eu
#define ES8388_I2C_ADDR         0x10u
#define ICM_INT_PORT            GPIOG
#define ICM_INT_PIN             GPIO_PIN_12
#define APS_INT_PORT            GPIOG
#define APS_INT_PIN             GPIO_PIN_13

/* ---- AHT21 on software I2C (sheet 5/6): PE0 SCL, PE1 SDA, addr 0x38 ------- */
#define AHT_SCL_PORT            GPIOE
#define AHT_SCL_PIN             GPIO_PIN_0
#define AHT_SDA_PORT            GPIOE
#define AHT_SDA_PIN             GPIO_PIN_1
#define AHT21_I2C_ADDR          0x38u

/* ---- LCD ST7789V3 240x240, FSMC 8-bit (sheet 8): NE3 PG10, A18 PD13 -------- */
#define LCD_CMD_ADDR            (0x6803FFFEu)   /* A18 = 0 -> command */
#define LCD_DATA_ADDR           (0x68040000u)   /* A18 = 1 -> data    */
#define LCD_RST_PORT            GPIOD
#define LCD_RST_PIN             GPIO_PIN_3
#define LCD_BL_PORT             GPIOF
#define LCD_BL_PIN              GPIO_PIN_9      /* HIGH = backlight on */

/* ---- SPI2 bus shared by W25Q64 flash and RW007 Wi-Fi (sheets 3, 7, 10) ----- */
#define SPI2_SCK_PORT           GPIOB
#define SPI2_SCK_PIN            GPIO_PIN_13     /* AF5; also RW007 CLK/BOOT0 strap */
#define SPI2_MISO_PORT          GPIOC
#define SPI2_MISO_PIN           GPIO_PIN_2      /* AF5 */
#define SPI2_MOSI_PORT          GPIOC
#define SPI2_MOSI_PIN           GPIO_PIN_3      /* AF5 */
#define FLASH_CS_PORT           GPIOB
#define FLASH_CS_PIN            GPIO_PIN_12     /* W25Q64 (JEDEC EF4017 measured) */
#define WIFI_CS_PORT            GPIOF
#define WIFI_CS_PIN             GPIO_PIN_10     /* RW007 nCS/BOOT1 strap: HIGH at reset */
#define WIFI_INT_PORT           GPIOG
#define WIFI_INT_PIN            GPIO_PIN_11     /* RW007 INT/BUSY */
#define WIFI_RST_PORT           GPIOG
#define WIFI_RST_PIN            GPIO_PIN_15     /* RW007 nRST */

/* ---- I2S3 to ES8388 codec (sheets 3 and 9) ------------------------------- */
/* MCLK PC7 (I2S3_MCK AF6), BCLK PB3 (I2S3_CK AF6, JTDO/SWO), LRCK PA15
 * (I2S3_WS AF6, JTDI), DACDAT PB5 (I2S3_SD AF6), ADCDAT PB4 (I2S3ext_SD AF7,
 * NJTRST). Flashing uses SWD only, so the JTAG-only pins may be re-assigned;
 * SWO trace output is then unavailable.
 * Microphone M1 (B4012AP422-003 electret) feeds ES8388 LINPUT2/RINPUT2 via
 * MIC_P/MIC_N with bias from VMIC (sheet 9). Physical fitting of M1 on this
 * board is NOT yet verified. */
#define I2S3_MCK_PORT           GPIOC
#define I2S3_MCK_PIN            GPIO_PIN_7
#define I2S3_CK_PORT            GPIOB
#define I2S3_CK_PIN             GPIO_PIN_3
#define I2S3_WS_PORT            GPIOA
#define I2S3_WS_PIN             GPIO_PIN_15
#define I2S3_SD_PORT            GPIOB
#define I2S3_SD_PIN             GPIO_PIN_5
#define I2S3_EXT_SD_PORT        GPIOB
#define I2S3_EXT_SD_PIN         GPIO_PIN_4

/* ---- RS485 SP3485 RE/DE (sheet 11): held LOW = receive, never drives the bus */
#define RS485_DE_PORT           GPIOG
#define RS485_DE_PIN            GPIO_PIN_8

#endif /* BOARD_PINS_H */
