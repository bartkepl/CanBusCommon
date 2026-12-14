/**
 * @file    bl_can.c
 * @brief   Transport CAN bootloadera — czysty polling FIFO0, bez przerwan.
 *
 *  ZRODLO: CanBusCommon/platforms/st/stm32l4/bootloader/ — podmodul wspolny dla wszystkich wezlow.
 *  NIE edytowac kopii w repozytorium urzadzenia. Konfiguracja per plytka:
 *  bl_board.h.
 *
 *  Transfer blokowy: host wysyla PROG_START (offset+len), nastepnie ramki
 *  PROG_DATA (8 B = 1 doubleword, ARG = seq), a PROG_END z CRC16 wyzwala
 *  weryfikacje i zapis bloku do flasha. ACK/NAK per blok = naturalne
 *  zapobieganie przepelnieniu 3-glebokiego FIFO podczas operacji flash.
 */
#include "bl.h"
#include <string.h>

static CAN_HandleTypeDef *g;

/* bufor jednego bloku + bitmapa odebranych ramek */
static uint8_t  s_blk[BL_BLOCK_SIZE];
static uint32_t s_blk_off;
static uint16_t s_blk_len;
static uint8_t  s_blk_frames;
static uint64_t s_blk_seen;
static uint8_t  s_prog_active;

/* Uklad bitu o tolerancji zegara ~0,98 % (ADR 0009), niezaleznie od .ioc.
 *
 * Bootloader pracuje na MSI bez korekty z LSE (MCP79410 nie jest w nim
 * konfigurowany). Uklad CubeMX BS1 6 / BS2 1 / SJW 1 ma tolerancje
 * min(SJW/(20*NBT), min(PS1,PS2)/(2*(13*NBT-PS2))) = 1/206 ~ 0,48 % — tyle,
 * ile dokladnosc samego MSI, a caly margines przypada na wezel, bo adapter
 * hosta ma kwarc. BS1 5 / BS2 2 / SJW 2 (probkowanie 75 %) daje 2/204 ~ 0,98 %.
 *
 * Wymuszenie tylko wtedy, gdy PCLK1 jest calkowita wielokrotnoscia 4 MHz
 * (8 TQ x 500 kbit/s, bitrate standardu). W innym razie zostaje .ioc.
 * Wolane przed HAL_CAN_Start(): INRQ jest jeszcze ustawiony, zapis BTR
 * dozwolony. Bity trybu testowego (SILM, LBKM) zostaja nietkniete. */
#define BL_CAN_TQ_HZ  (8u * 500000u)

static void bl_can_bit_timing(void)
{
    const uint32_t pclk = HAL_RCC_GetPCLK1Freq();
    if (pclk == 0u || (pclk % BL_CAN_TQ_HZ) != 0u) {
        return;
    }
    const uint32_t presc = pclk / BL_CAN_TQ_HZ;
    if (presc > 1024u) {           /* pole BRP ma 10 bitow */
        return;
    }
    const uint32_t keep = g->Instance->BTR & (CAN_BTR_SILM | CAN_BTR_LBKM);
    g->Instance->BTR = keep | CAN_SJW_2TQ | CAN_BS1_5TQ | CAN_BS2_2TQ |
                       (presc - 1u);
    g->Init.Prescaler     = presc;
    g->Init.SyncJumpWidth = CAN_SJW_2TQ;
    g->Init.TimeSeg1      = CAN_BS1_5TQ;
    g->Init.TimeSeg2      = CAN_BS2_2TQ;
}

void bl_can_setup(CAN_HandleTypeDef *hcan)
{
    g = hcan;

    /* Filtr: przyjmij wszystko (maska 0), kierunek FIFO0. */
    CAN_FilterTypeDef f;
    f.FilterBank           = 0;
    f.FilterMode           = CAN_FILTERMODE_IDMASK;
    f.FilterScale          = CAN_FILTERSCALE_32BIT;
    f.FilterIdHigh         = 0x0000;
    f.FilterIdLow          = 0x0000;
    f.FilterMaskIdHigh     = 0x0000;
    f.FilterMaskIdLow      = 0x0000;
    f.FilterFIFOAssignment = CAN_RX_FIFO0;
    f.FilterActivation     = ENABLE;
    f.SlaveStartFilterBank = 14;
    (void)HAL_CAN_ConfigFilter(g, &f);

    /* Automatyczna retransmisja obowiazkowa (ADR 0008), niezaleznie od .ioc.
     * Po HAL_CAN_Init() peryferium jest jeszcze w trybie inicjalizacji
     * (INRQ zdejmuje dopiero HAL_CAN_Start), wiec zapis MCR jest dozwolony. */
    CLEAR_BIT(g->Instance->MCR, CAN_MCR_NART);
    g->Init.AutoRetransmission = ENABLE;

    bl_can_bit_timing();

    (void)HAL_CAN_Start(g);          /* bez ActivateNotification — polling */
    s_prog_active = 0;
}

/* wyslij ramke RESPONSE (czeka krotko na wolna skrzynke) */
static void tx(uint8_t obj, uint8_t arg, const uint8_t *d, uint8_t len)
{
    CAN_TxHeaderTypeDef th;
    uint8_t buf[8] = {0};
    uint32_t mb;

    th.StdId              = 0;
    th.ExtId              = BL_ID(BL_FUNC_RESPONSE, BL_NODE_ID, obj, arg);
    th.IDE                = CAN_ID_EXT;
    th.RTR                = CAN_RTR_DATA;
    th.DLC                = len;
    th.TransmitGlobalTime = DISABLE;
    if (d != NULL && len > 0u) {
        memcpy(buf, d, len);
    }

    uint32_t t0 = HAL_GetTick();
    while (HAL_CAN_GetTxMailboxesFreeLevel(g) == 0u && (HAL_GetTick() - t0) < 50u) {
        bl_iwdg_kick();
    }
    (void)HAL_CAN_AddTxMessage(g, &th, buf, &mb);
}

static void reply(uint8_t obj, uint8_t status)
{
    uint8_t d = status;
    tx(obj, 0, &d, 1);
}

bool bl_can_poll(void)
{
    if (HAL_CAN_GetRxFifoFillLevel(g, CAN_RX_FIFO0) == 0u) {
        return false;
    }

    CAN_RxHeaderTypeDef rh;
    uint8_t d[8];
    if (HAL_CAN_GetRxMessage(g, CAN_RX_FIFO0, &rh, d) != HAL_OK) {
        return false;
    }
    if (rh.IDE != CAN_ID_EXT) {
        return false;
    }
    if (BL_ID_FUNC(rh.ExtId) != BL_FUNC_REQUEST) {
        return false;
    }
    uint8_t node = BL_ID_NODE(rh.ExtId);
    if (node != BL_NODE_ID && node != BL_NODE_BROADCAST) {
        return false;
    }

    uint8_t obj = (uint8_t)BL_ID_OBJ(rh.ExtId);
    uint8_t arg = (uint8_t)BL_ID_ARG(rh.ExtId);

    switch (obj) {
    case BL_OP_HELLO: {
        uint8_t r[8] = {0};
        /* --- pola v1.0: uklad ZAMROZONY (zalany MPSWP) --- */
        r[BL_HELLO_OFF_VER_MAJOR] = (uint8_t)BL_VER_MAJOR;
        r[BL_HELLO_OFF_VER_MINOR] = (uint8_t)BL_VER_MINOR;
        r[BL_HELLO_OFF_APP_VALID] = bl_app_valid() ? 1u : 0u;
        uint16_t bs = BL_BLOCK_SIZE;
        memcpy(r + BL_HELLO_OFF_BLOCK_SIZE, &bs, 2);
#if BL_VER_MINOR >= 1u
        /* --- v1.1: wypelnia WOLNE bajty [3] i [6:7], nie ruszajac pol v1.0 ---
         * node_id    : przy odpytaniu broadcastem host wie, ktory wezel odpowiedzial
         * device_type: zabezpieczenie przed wgraniem obrazu do niewlasciwego typu
         *              urzadzenia (np. firmware MPCC do stacji pogodowej)
         * Host czytajacy wg v1.0 ignoruje te bajty - zalany MPSWP zwraca tam zera. */
        r[BL_HELLO_OFF_NODE_ID] = (uint8_t)BL_NODE_ID;
        uint16_t dt = BL_DEVICE_TYPE;
        memcpy(r + BL_HELLO_OFF_DEVICE_TYPE, &dt, 2);
#endif
        tx(BL_OP_HELLO, 0, r, 8);
        break;
    }

    case BL_OP_ERASE:
        reply(BL_OP_ERASE, bl_cmd_erase(0, 0));
        break;

    case BL_OP_PROG_START: {
        if (rh.DLC < 6u) { reply(obj, BL_ST_BAD_PARAM); break; }
        uint32_t off;
        uint16_t ln;
        memcpy(&off, d, 4);
        memcpy(&ln,  d + 4, 2);
        if ((off % 8u) || ln == 0u || ln > BL_BLOCK_SIZE || (ln % 8u) ||
            (off + ln) > APP_MAX) {
            reply(obj, BL_ST_RANGE);
            break;
        }
        s_blk_off    = off;
        s_blk_len    = ln;
        s_blk_frames = (uint8_t)(ln / 8u);
        s_blk_seen   = 0;
        s_prog_active = 1;
        memset(s_blk, 0xFF, sizeof s_blk);
        reply(obj, BL_ST_OK);
        break;
    }

    case BL_OP_PROG_DATA:
        if (s_prog_active && arg < s_blk_frames) {
            memcpy(s_blk + (uint32_t)arg * 8u, d, 8);
            s_blk_seen |= (1ull << arg);
        }
        break;                                  /* brak odpowiedzi (strumien) */

    case BL_OP_PROG_END: {
        if (!s_prog_active) { reply(obj, BL_ST_STATE); break; }
        uint64_t full = (s_blk_frames >= 64u) ? ~0ull
                                              : ((1ull << s_blk_frames) - 1ull);
        if (s_blk_seen != full) {
            uint8_t miss = 0;
            while (miss < s_blk_frames && (s_blk_seen & (1ull << miss))) { miss++; }
            uint8_t r[2] = { BL_ST_SEQ, miss };
            tx(obj, 0, r, 2);                   /* NAK: pierwsza brakujaca ramka */
            s_prog_active = 0;
            break;
        }
        uint16_t crc;
        memcpy(&crc, d, 2);
        if (bl_crc16(s_blk, s_blk_len) != crc) {
            reply(obj, BL_ST_CRC);
            s_prog_active = 0;
            break;
        }
        if (!bl_flash_program(s_blk_off, s_blk, s_blk_len)) {
            reply(obj, BL_ST_FLASH);
            s_prog_active = 0;
            break;
        }
        s_prog_active = 0;
        reply(obj, BL_ST_OK);
        break;
    }

    case BL_OP_VERIFY: {
        if (rh.DLC < 8u) { reply(obj, BL_ST_BAD_PARAM); break; }
        uint32_t ln, cr;
        memcpy(&ln, d, 4);
        memcpy(&cr, d + 4, 4);
        reply(obj, bl_cmd_verify(ln, cr));
        break;
    }

    case BL_OP_GO:
        if (rh.DLC < 1u || d[0] != BL_GO_GUARD) { reply(obj, BL_ST_BAD_PARAM); break; }
        if (!bl_app_valid()) { reply(obj, BL_ST_NOAPP); break; }
        reply(obj, BL_ST_OK);
        HAL_Delay(5);                           /* pozwol wyslac ACK */
        bl_jump_to_app();                       /* nie wraca */
        break;

    default:
        /* Opcode spoza obslugiwanych przez BL (0x70..0x76) — czyli zapytanie APLIKACJI
         * (GET_STATUS, READ_SENSOR, GET_TIME... cyklicznie slane przez GUI).
         * IGNORUJ: nie odpowiadaj i NIE traktuj jako "knock". Inaczej zwykly
         * polling magistrali zatrzymywalby BL w trybie programowania (~1/5
         * startow aplikacja nie wstawala). Okno knock ma reagowac TYLKO na
         * komendy bootloadera (host chcacy wgrac wysyla BL_OP_HELLO). */
        return false;
    }

    return true;     /* obsluzono komende BL (opcode 0x70..0x76) */
}
