/**
 * @file    bl_core.c
 * @brief   Logika startu bootloadera, okno "knock", skok do aplikacji, petla.
 *
 *  ZRODLO: CanBusCommon/bootloader/ — podmodul wspolny dla wszystkich wezlow.
 *  NIE edytowac kopii w repozytorium urzadzenia. Konfiguracja per plytka:
 *  bl_board.h.
 *
 *  Wolane z main() (USER CODE 2) jako bl_core_run(&hcan1, &huart1) — nie wraca.
 *  Decyzja startowa:
 *    - jesli software-reset i magic w SRAM2 == BL_BOOT_REQ_MAGIC -> tryb prog,
 *    - jesli aplikacja niewazna (metadane/sanity)               -> tryb prog,
 *    - inaczej krotkie okno "knock" na CAN+UART; brak knocku     -> skok do app.
 */
#include "bl.h"

static CAN_HandleTypeDef *g_hcan;
static UART_HandleTypeDef *g_huart;

void bl_iwdg_kick(void)
{
    IWDG->KR = 0x0000AAAAu;     /* reload; nieszkodliwe gdy IWDG nie wystartowal */
}

/* Terminacja 120R ON + transceiver w tryb normalny. Przypisanie pinow pochodzi
 * z CubeMX (main.h), wiec ten kod jest pin-agnostyczny i wspolny dla wszystkich
 * wezlow — patrz bl_board.h danego projektu.
 *
 * UWAGA: terminacja jest zalaczana BEZWARUNKOWO na czas pracy bootloadera. Dla
 * wezla w SRODKU magistrali oznacza to trzecie zakonczenie na czas programowania. */
static void enable_bus(void)
{
    HAL_GPIO_WritePin(CAN_R_CTRL_GPIO_Port, CAN_R_CTRL_Pin, GPIO_PIN_SET);   /* 120R ON */
    HAL_GPIO_WritePin(CAN_S_GPIO_Port,      CAN_S_Pin,      GPIO_PIN_RESET); /* tryb normalny */
}

void bl_jump_to_app(void)
{
    uint32_t sp = *(volatile uint32_t *)APP_BASE;
    uint32_t pc = *(volatile uint32_t *)(APP_BASE + 4u);

    /* uporzadkuj periferia (timeouty HAL wymagaja jeszcze dzialajacego SysTick) */
    (void)HAL_CAN_Stop(g_hcan);
    (void)HAL_CAN_DeInit(g_hcan);
    (void)HAL_UART_DeInit(g_huart);

    __disable_irq();
    SysTick->CTRL = 0;
    SysTick->LOAD = 0;
    SysTick->VAL  = 0;
    SCB->ICSR = SCB_ICSR_PENDSTCLR_Msk;     /* skasuj ewentualny pending SysTick */
    for (int i = 0; i < 8; i++) {
        NVIC->ICER[i] = 0xFFFFFFFFu;
        NVIC->ICPR[i] = 0xFFFFFFFFu;
    }

    SCB->VTOR = APP_BASE;
    __set_MSP(sp);
    __DSB();
    __ISB();
    /* KRYTYCZNE: aplikacja zaklada PRIMASK=0 (stan po resecie). Po teardownie z
     * __disable_irq trzeba ODBLOKOWAC przerwania — inaczej SysTick aplikacji nie
     * tyka, pierwszy HAL_Delay w aplikacji wisi i app nie wstaje. */
    __enable_irq();
    ((void (*)(void))pc)();
    while (1) { }                /* nie powinno tu dojsc */
}

void bl_core_run(CAN_HandleTypeDef *hcan, UART_HandleTypeDef *huart)
{
    g_hcan  = hcan;
    g_huart = huart;

    enable_bus();
    bl_crc_init();

    /* powod resetu + zadanie wejscia w BL z aplikacji (tylko po software-reset,
     * by nie czytac niezainicjowanego SRAM2 po zimnym starcie).
     * UWAGA: NIE kasujemy flag RCC->CSR (brak RMVF) — skok do aplikacji jest
     * "miekki" (bez resetu), wiec to aplikacja (read_reset_cause -> RMVF) ma
     * odczytac i wyczyscic prawdziwa przyczyne resetu. Skasowanie tutaj dawalo
     * w evencie BOOT "przyczyna: —". */
    uint8_t forced = 0;
    if (RCC->CSR & RCC_CSR_SFTRSTF) {
        volatile uint32_t *req = (volatile uint32_t *)BL_BOOT_REQ_ADDR;
        if (*req == BL_BOOT_REQ_MAGIC) {
            *req = 0u;
            forced = 1;
        }
    }

    uint8_t app_ok = bl_app_valid() ? 1u : 0u;

    bl_can_setup(hcan);
    bl_uart_setup(huart);

    /* normalny start z wazna aplikacja: krotkie okno na knock, potem skok */
    if (!forced && app_ok) {
        uint32_t t0 = HAL_GetTick();
        uint8_t stay = 0;
        while ((HAL_GetTick() - t0) < BL_KNOCK_MS) {
            bl_iwdg_kick();
            if (bl_can_poll() || bl_uart_poll()) {
                stay = 1;
                break;
            }
        }
        if (!stay) {
            bl_jump_to_app();           /* nie wraca */
        }
    }

    /* tryb programowania — obsluga w nieskonczonosc */
    for (;;) {
        bl_iwdg_kick();
        bl_can_poll();
        bl_uart_poll();
    }
}
