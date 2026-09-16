/**
 * @file    bl_uart.c
 * @brief   Transport UART bootloadera — USART1, polling RXNE.
 *
 *  ZRODLO: CanBusCommon/bootloader/ — podmodul wspolny dla wszystkich wezlow.
 *  NIE edytowac kopii w repozytorium urzadzenia. Konfiguracja per plytka:
 *  bl_board.h.
 *
 *  Zapasowy kanal programowania, niezalezny od CAN. Piny wg CubeMX danego
 *  projektu (patrz bl_board.h). Nie ma limitu 8 B, wiec caly blok idzie jedna
 *  ramka (BL_OP_PROG_BLOCK) — prosciej i szybciej niz przez CAN.
 *
 *  Ramka:  0x55 0xAA | len(u16 LE) | payload[len] | crc16(u16 LE)
 *          payload[0] = opcode, payload[1] = arg, payload[2..] = dane.
 *          crc16 (CCITT-FALSE) liczony po 'payload'.
 *
 *  UART nie ma limitu 8 B, wiec programowanie idzie calym blokiem w jednej
 *  ramce (BL_OP_PROG_BLOCK: off u32 + len u16 + dane). Integralnosc gwarantuje
 *  crc16 ramki. Pozostale komendy (HELLO/ERASE/VERIFY/GO) jak po CAN.
 */
#include "bl.h"
#include <string.h>

static UART_HandleTypeDef *u;

#define UART_MAXPL  600u                 /* op+arg + off(4)+len(2) + blok(512) */
static uint8_t  s_pl[UART_MAXPL];
static uint16_t s_len;
static uint16_t s_idx;
static uint16_t s_crc_rx;
static uint8_t  s_state;

enum { S_55 = 0, S_AA, S_L0, S_L1, S_PL, S_C0, S_C1 };

void bl_uart_setup(UART_HandleTypeDef *huart)
{
    u = huart;
    s_state = S_55;
}

/* -1 gdy brak bajtu; czysci ewentualny overrun */
static int uart_getc(void)
{
    uint32_t isr = u->Instance->ISR;
    if (isr & USART_ISR_ORE) {
        u->Instance->ICR = USART_ICR_ORECF;
    }
    if (isr & USART_ISR_RXNE) {
        return (int)(u->Instance->RDR & 0xFFu);
    }
    return -1;
}

static void uart_send(const uint8_t *pl, uint16_t n)
{
    uint8_t hdr[4] = { 0x55u, 0xAAu, (uint8_t)(n & 0xFFu), (uint8_t)(n >> 8) };
    uint16_t crc = bl_crc16(pl, n);
    uint8_t tail[2] = { (uint8_t)(crc & 0xFFu), (uint8_t)(crc >> 8) };
    (void)HAL_UART_Transmit(u, hdr, 4, 50u);
    (void)HAL_UART_Transmit(u, (uint8_t *)pl, n, 200u);
    (void)HAL_UART_Transmit(u, tail, 2, 50u);
}

static void uart_reply(uint8_t op, uint8_t status)
{
    uint8_t r[2] = { op, status };
    uart_send(r, 2);
}

static void uart_dispatch(void)
{
    uint8_t  op = s_pl[0];
    uint8_t *d  = s_pl + 2;
    uint16_t dl = (s_len >= 2u) ? (uint16_t)(s_len - 2u) : 0u;

    switch (op) {
    case BL_OP_HELLO: {
        /* UWAGA: uklad przesuniety o bajt wzgledem HELLO po CAN — [0] to echo
         * opcode'u. Stale BL_HELLO_U_OFF_* sa osobne wlasnie po to, zeby nie
         * pomylic ich z wersja CAN (pomylka daje przesuniete o bajt odczyty,
         * ktore wygladaja jak poprawne dane). */
        uint8_t r[BL_HELLO_U_LEN_V11] = {0};
        r[BL_HELLO_U_OFF_OPCODE]    = BL_OP_HELLO;
        r[BL_HELLO_U_OFF_VER_MAJOR] = (uint8_t)BL_VER_MAJOR;
        r[BL_HELLO_U_OFF_VER_MINOR] = (uint8_t)BL_VER_MINOR;
        r[BL_HELLO_U_OFF_APP_VALID] = bl_app_valid() ? 1u : 0u;
        uint16_t bs = BL_BLOCK_SIZE;
        memcpy(r + BL_HELLO_U_OFF_BLOCK_SIZE, &bs, 2);
#if BL_VER_MINOR >= 1u
        uint16_t dt = BL_DEVICE_TYPE;
        memcpy(r + BL_HELLO_U_OFF_DEVICE_TYPE, &dt, 2);
        r[BL_HELLO_U_OFF_NODE_ID] = (uint8_t)BL_NODE_ID;
        uart_send(r, BL_HELLO_U_LEN_V11);
#else
        uart_send(r, BL_HELLO_U_LEN_V10);
#endif
        break;
    }

    case BL_OP_ERASE:
        uart_reply(op, bl_cmd_erase(0, 0));
        break;

    case BL_OP_PROG_BLOCK: {
        if (dl < 6u) { uart_reply(op, BL_ST_BAD_PARAM); break; }
        uint32_t off;
        uint16_t ln;
        memcpy(&off, d, 4);
        memcpy(&ln,  d + 4, 2);
        if (dl < (uint16_t)(6u + ln) || ln == 0u || (ln % 8u) ||
            (off % 8u) || (off + ln) > APP_MAX) {
            uart_reply(op, BL_ST_RANGE);
            break;
        }
        uart_reply(op, bl_flash_program(off, d + 6, ln) ? BL_ST_OK : BL_ST_FLASH);
        break;
    }

    case BL_OP_VERIFY: {
        if (dl < 8u) { uart_reply(op, BL_ST_BAD_PARAM); break; }
        uint32_t ln, cr;
        memcpy(&ln, d, 4);
        memcpy(&cr, d + 4, 4);
        uart_reply(op, bl_cmd_verify(ln, cr));
        break;
    }

    case BL_OP_GO:
        if (dl < 1u || d[0] != BL_GO_GUARD) { uart_reply(op, BL_ST_BAD_PARAM); break; }
        if (!bl_app_valid()) { uart_reply(op, BL_ST_NOAPP); break; }
        uart_reply(op, BL_ST_OK);
        HAL_Delay(5);
        bl_jump_to_app();                 /* nie wraca */
        break;

    default:
        uart_reply(op, BL_ST_BAD_PARAM);
        break;
    }
}

bool bl_uart_poll(void)
{
    int c;
    while ((c = uart_getc()) >= 0) {
        uint8_t b = (uint8_t)c;
        switch (s_state) {
        case S_55: if (b == 0x55u) s_state = S_AA; break;
        case S_AA: s_state = (b == 0xAAu) ? S_L0 : S_55; break;
        case S_L0: s_len = b; s_state = S_L1; break;
        case S_L1:
            s_len |= (uint16_t)b << 8;
            if (s_len == 0u || s_len > UART_MAXPL) { s_state = S_55; }
            else { s_idx = 0; s_state = S_PL; }
            break;
        case S_PL:
            s_pl[s_idx++] = b;
            if (s_idx >= s_len) s_state = S_C0;
            break;
        case S_C0: s_crc_rx = b; s_state = S_C1; break;
        case S_C1:
            s_crc_rx |= (uint16_t)b << 8;
            s_state = S_55;
            if (bl_crc16(s_pl, s_len) == s_crc_rx) {
                uart_dispatch();
                return true;               /* obsluzono kompletna ramke */
            }
            break;
        default: s_state = S_55; break;
        }
    }
    return false;
}
