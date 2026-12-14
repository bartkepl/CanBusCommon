/**
 * @file    wsc_can.c
 * @brief   Warstwa transportu CAN — patrz wsc_can.h.
 *
 *  ZRODLO: CanBusCommon/platforms/st/stm32l4/firmware — nie edytowac kopii w repozytorium wezla
 *  (ADR 0011). Konfiguracja plytki: wsc_port.h.
 *
 * Zrodlo: CanGnssNode 22dbe14 (z MPCC 351806e). Zmiany w CanGnssNode:
 * bez watchdoga (E1), TX_FRAMES przy TXOK (ADR 0008 pkt 4). Zmiany w sondzie:
 * filtry sprzetowe NODE = wlasny albo 0xFF (ADR 0002) zamiast accept-all —
 * ramki innych wezlow nie budza rdzenia. E2: odswiezanie IWDG w send_wait
 * przywrocone (jak MPCC) — baza wspolna z CanGnssNode.
 *
 * Tryb "sam na magistrali" (ADR 0013 CanBusCommon): przy trwalym braku ACK
 * (blad ACK w stanie error-passive) wezel anuluje skrzynki, porzuca zaleglosci
 * (TX_DROPPED) i nadaje najwyzej jedna ramke sondujaca na okres sondy (domyslnie
 * HEARTBEAT_PERIOD). Wyjscie: ramka potwierdzona (TXOK) albo odebrana.
 *
 * Bufory SPSC (single-producer/single-consumer):
 *   - RX: producent = ISR (HAL_CAN_RxFifo0MsgPendingCallback), konsument = petla glowna.
 *   - TX: producent/konsument = petla glowna (kolejka oprozniana w wsc_can_poll()).
 */
#include "wsc_can.h"
#include "wsc_port.h"
#include "wsc_watchdog.h"
#include <string.h>

#define WSC_RX_DEPTH WSC_CAN_RX_DEPTH   /* wsc_port.h, potega dwojki */
#define WSC_TX_DEPTH WSC_CAN_TX_DEPTH
#define WSC_RX_MASK  (WSC_RX_DEPTH - 1u)
#define WSC_TX_MASK  (WSC_TX_DEPTH - 1u)

/* Domyslne wartosci trybu "sam" — wezel moze je nadpisac w wsc_port.h. */
#ifndef WSC_CAN_ALONE_ENABLE
#define WSC_CAN_ALONE_ENABLE        1
#endif
#ifndef WSC_CAN_ALONE_PROBE_MS
#define WSC_CAN_ALONE_PROBE_MS      10000u   /* = domyslny HEARTBEAT_PERIOD */
#endif
#ifndef WSC_CAN_ALONE_PROBE_TMO_MS
#define WSC_CAN_ALONE_PROBE_TMO_MS  3u       /* proby sondy, potem ABRQ    */
#endif

#define WSC_LEC_ACK  3u                      /* ESR.LEC: Acknowledgment Error */
#define WSC_ALL_MAILBOXES (CAN_TX_MAILBOX0 | CAN_TX_MAILBOX1 | CAN_TX_MAILBOX2)

static CAN_HandleTypeDef *s_hcan;

static wsc_frame_t      s_rx[WSC_RX_DEPTH];
static volatile uint16_t s_rx_head;   /* zapis: ISR  */
static volatile uint16_t s_rx_tail;   /* zapis: main */

static wsc_frame_t      s_tx[WSC_TX_DEPTH];
static uint16_t          s_tx_head;
static uint16_t          s_tx_tail;

static volatile uint32_t s_tx_dropped;   /* kolejka nadawcza pelna          */
static volatile uint32_t s_rx_dropped;   /* bufor odbiorczy pelny           */
static volatile uint32_t s_rx_frames;    /* ramki odebrane (zapis: ISR)     */
static volatile uint32_t s_tx_frames;    /* ramki nadane (TXOK=1), ADR 0008 */
static uint32_t          s_busoff;
static bool              s_recovered;

static volatile bool     s_alone;          /* tryb "sam na magistrali"       */
static volatile bool     s_back;           /* jednorazowo: powrot z trybu    */
static bool              s_probe_active;   /* sonda w skrzynce               */
static uint32_t          s_probe_t0;       /* chwila ostatniej sondy/wejscia */
static uint32_t          s_probe_period = WSC_CAN_ALONE_PROBE_MS;
static uint32_t          s_alone_entries;

/* --------------------------------------------------------------------------- */
/* Filtr 32-bit w trybie maski: rejestr FxR = ExtId << 3 | IDE (bit 2).
 * Maska porownuje pole NODE [23:16] i bit IDE (tylko ramki rozszerzone). */
static void filter_node(uint32_t bank, uint8_t node)
{
    const uint32_t id   = ((uint32_t)node << 16 << 3) | CAN_ID_EXT;
    const uint32_t mask = (0xFFuL << 16 << 3) | CAN_ID_EXT;
    CAN_FilterTypeDef f;
    f.FilterBank           = bank;
    f.FilterMode           = CAN_FILTERMODE_IDMASK;
    f.FilterScale          = CAN_FILTERSCALE_32BIT;
    f.FilterIdHigh         = (uint16_t)(id >> 16);
    f.FilterIdLow          = (uint16_t)id;
    f.FilterMaskIdHigh     = (uint16_t)(mask >> 16);
    f.FilterMaskIdLow      = (uint16_t)mask;
    f.FilterFIFOAssignment = CAN_RX_FIFO0;
    f.FilterActivation     = ENABLE;
    f.SlaveStartFilterBank = 14;
    (void)HAL_CAN_ConfigFilter(s_hcan, &f);
}

void wsc_can_set_node(uint8_t node)
{
    if (s_hcan == NULL) {
        return;
    }
    filter_node(0u, node);
    filter_node(1u, 0xFFu);   /* rozgloszenia */
}

void wsc_can_init(CAN_HandleTypeDef *hcan, uint8_t node)
{
    s_hcan = hcan;
    s_rx_head = s_rx_tail = 0;
    s_tx_head = s_tx_tail = 0;
    s_tx_dropped = 0;
    s_rx_dropped = 0;
    s_rx_frames = 0;
    s_tx_frames = 0;
    s_busoff = 0;
    s_recovered = false;
    s_alone = false;
    s_back = false;
    s_probe_active = false;
    s_alone_entries = 0;

    wsc_can_set_node(node);

    (void)HAL_CAN_Start(hcan);
    (void)HAL_CAN_ActivateNotification(hcan, CAN_IT_RX_FIFO0_MSG_PENDING | CAN_IT_TX_MAILBOX_EMPTY);
}

/* --------------------------------------------------------------------------- */
bool wsc_can_send_wait(uint32_t ext_id, const uint8_t *data, uint8_t len,
                       uint32_t timeout_ms)
{
    /* Odpowiedz wieloramkowa potrafi miec kilkadziesiat segmentow, a kolejkowane
     * sa szybciej, niz magistrala zdazy je wyslac. Przy przepelnionej kolejce
     * wsc_can_send() porzuca nadmiar po cichu — odbiorca dostaje wtedy transfer
     * z luka, ktory wyglada jak dane, a nie jak blad transmisji.
     *
     * Dlatego nadawca odpowiedzi czeka na miejsce, oprozniajac kolejke w tym
     * czasie. Petla glowna i tak nie ma w tym momencie nic innego do zrobienia. */
    if (s_alone) {
        /* Nikt nie potwierdza ramek: czekanie na miejsce nic nie da. */
        return wsc_can_send(ext_id, data, len);
    }
    uint32_t t0 = HAL_GetTick();
    for (;;) {
        uint16_t next = (uint16_t)((s_tx_head + 1u) & WSC_TX_MASK);
        if (next != s_tx_tail) {
            break;                       /* jest miejsce */
        }
        if ((HAL_GetTick() - t0) >= timeout_ms) {
            s_tx_dropped++;              /* magistrala nie odbiera - porzuc */
            return false;
        }
        wsc_can_poll();
        wsc_watchdog_refresh();
    }
    return wsc_can_send(ext_id, data, len);
}

bool wsc_can_send(uint32_t ext_id, const uint8_t *data, uint8_t len)
{
    if (len > 8u) {
        len = 8u;
    }
    if (s_alone) {
        /* Jedna ramka sondujaca na okres sondy, reszta porzucona. */
        uint32_t now = HAL_GetTick();
        if (s_probe_active || (now - s_probe_t0) < s_probe_period) {
            s_tx_dropped++;
            return false;
        }
        s_probe_active = true;
        s_probe_t0 = now;
    }
    uint16_t next = (uint16_t)((s_tx_head + 1u) & WSC_TX_MASK);
    if (next == s_tx_tail) {           /* kolejka pelna */
        s_tx_dropped++;
        return false;
    }
    wsc_frame_t *slot = &s_tx[s_tx_head];
    slot->id  = ext_id;
    slot->dlc = len;
    if (data != NULL && len > 0u) {
        memcpy(slot->data, data, len);
    }
    s_tx_head = next;

    wsc_can_poll();                    /* sprobuj wyslac od razu */
    return true;
}

/* --------------------------------------------------------------------------- */
bool wsc_can_recv(wsc_frame_t *out)
{
    if (s_rx_head == s_rx_tail) {
        return false;                  /* pusto */
    }
    *out = s_rx[s_rx_tail];
    s_rx_tail = (uint16_t)((s_rx_tail + 1u) & WSC_RX_MASK);
    return true;
}

/* --------------------------------------------------------------------------- */
void wsc_can_poll(void)
{
    if (s_hcan == NULL) {
        return;
    }
    while (s_tx_head != s_tx_tail &&
           HAL_CAN_GetTxMailboxesFreeLevel(s_hcan) > 0u) {
        wsc_frame_t *slot = &s_tx[s_tx_tail];
        CAN_TxHeaderTypeDef th;
        th.StdId              = 0;
        th.ExtId              = slot->id;
        th.IDE                = CAN_ID_EXT;
        th.RTR                = CAN_RTR_DATA;
        th.DLC                = slot->dlc;
        th.TransmitGlobalTime = DISABLE;

        uint32_t mailbox;
        if (HAL_CAN_AddTxMessage(s_hcan, &th, slot->data, &mailbox) != HAL_OK) {
            break;                     /* sprobuj ponownie przy nastepnym poll */
        }
        s_tx_tail = (uint16_t)((s_tx_tail + 1u) & WSC_TX_MASK);
    }
}

/* --------------------------------------------------------------------------- */
uint32_t wsc_can_dropped(void)
{
    /* Suma obu przyczyn — zachowana dla zgodnosci z dotychczasowymi wywolaniami
     * (m.in. pole can_drop zdarzenia HEARTBEAT). */
    return s_tx_dropped + s_rx_dropped;
}

uint32_t wsc_can_tx_dropped(void) { return s_tx_dropped; }
uint32_t wsc_can_rx_dropped(void) { return s_rx_dropped; }
uint32_t wsc_can_rx_count(void)   { return s_rx_frames; }
uint32_t wsc_can_tx_count(void)   { return s_tx_frames; }

void wsc_can_clear_counters(void)
{
    s_tx_dropped = 0;
    s_rx_dropped = 0;
    s_rx_frames = 0;
    s_tx_frames = 0;
    s_busoff = 0;
}

static uint32_t pending_mailboxes(void)
{
    return 3u - HAL_CAN_GetTxMailboxesFreeLevel(s_hcan);
}

static void enter_alone(void)
{
    /* Ramki w skrzynkach i w kolejce sa juz nieaktualne — po powrocie odbiorcy
     * trafilyby na magistrale jako dane biezace. */
    s_tx_dropped += pending_mailboxes();
    (void)HAL_CAN_AbortTxRequest(s_hcan, WSC_ALL_MAILBOXES);
    s_tx_dropped += (uint16_t)((s_tx_head - s_tx_tail) & WSC_TX_MASK);
    s_tx_tail = s_tx_head;
    s_probe_active = false;
    s_probe_t0 = HAL_GetTick();
    s_alone_entries++;
    s_alone = true;
}

static void leave_alone(void)
{
    if (s_alone) {
        s_alone = false;
        s_probe_active = false;
        s_back = true;
    }
}

void wsc_can_health(void)
{
    if (s_hcan == NULL) {
        return;
    }
#if WSC_CAN_ALONE_ENABLE
    {
        const uint32_t esr = s_hcan->Instance->ESR;
        const uint32_t lec = (esr & CAN_ESR_LEC) >> CAN_ESR_LEC_Pos;
        if (!s_alone) {
            /* Error-passive i ostatni blad = brak ACK, przy ramce w skrzynce:
             * w tym stanie brak ACK nie podnosi TEC, wiec bez interwencji
             * retransmisja trwalaby bez konca (ISO 11898-1). */
            if ((esr & CAN_ESR_EPVF) && lec == WSC_LEC_ACK &&
                pending_mailboxes() > 0u) {
                enter_alone();
            }
        } else if (s_probe_active &&
                   (HAL_GetTick() - s_probe_t0) >= WSC_CAN_ALONE_PROBE_TMO_MS) {
            /* Sonda bez potwierdzenia: przerwij, nastepna za okres sondy. */
            if (pending_mailboxes() > 0u) {
                s_tx_dropped += pending_mailboxes();
                (void)HAL_CAN_AbortTxRequest(s_hcan, WSC_ALL_MAILBOXES);
            }
            s_tx_dropped += (uint16_t)((s_tx_head - s_tx_tail) & WSC_TX_MASK);
            s_tx_tail = s_tx_head;
            s_probe_active = false;
        }
    }
#endif
    if (s_hcan->Instance->ESR & CAN_ESR_BOFF) {
        /* bus-off (TEC>255): wymus restart (ABOM wylaczone w MX_CAN1_Init) */
        (void)HAL_CAN_Stop(s_hcan);
        (void)HAL_CAN_Start(s_hcan);
        (void)HAL_CAN_ActivateNotification(s_hcan, CAN_IT_RX_FIFO0_MSG_PENDING | CAN_IT_TX_MAILBOX_EMPTY);
        s_busoff++;
        s_recovered = true;
    }
}

uint32_t wsc_can_busoff_count(void)
{
    return s_busoff;
}

bool wsc_can_alone(void)
{
    return s_alone;
}

bool wsc_can_take_back(void)
{
    if (!s_back) {
        return false;
    }
    s_back = false;
    return true;
}

void wsc_can_set_probe_period(uint32_t ms)
{
    s_probe_period = (ms > 0u) ? ms : WSC_CAN_ALONE_PROBE_MS;
}

uint32_t wsc_can_alone_count(void)
{
    return s_alone_entries;
}

bool wsc_can_take_recovered(void)
{
    if (!s_recovered) {
        return false;
    }
    s_recovered = false;
    return true;
}

/* --------------------------------------------------------------------------- */
/* Callback HAL — wywolywany z CAN1_RX0_IRQHandler -> HAL_CAN_IRQHandler.       */
void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *hcan)
{
    CAN_RxHeaderTypeDef rh;
    uint8_t d[8];

    while (HAL_CAN_GetRxFifoFillLevel(hcan, CAN_RX_FIFO0) > 0u) {
        if (HAL_CAN_GetRxMessage(hcan, CAN_RX_FIFO0, &rh, d) != HAL_OK) {
            break;
        }
        if (rh.IDE != CAN_ID_EXT) {
            continue;                  /* protokol uzywa wylacznie ramek rozszerzonych */
        }
        uint16_t next = (uint16_t)((s_rx_head + 1u) & WSC_RX_MASK);
        if (next == s_rx_tail) {
            s_rx_dropped++;            /* bufor RX pelny — petla glowna nie nadaza */
            continue;
        }
        wsc_frame_t *slot = &s_rx[s_rx_head];
        slot->id  = rh.ExtId;
        slot->dlc = (uint8_t)rh.DLC;
        memcpy(slot->data, d, 8);
        s_rx_head = next;
        s_rx_frames++;
        leave_alone();                 /* ktos nadaje — wezel nie jest sam */
    }
}

/* --------------------------------------------------------------------------- */
/* TX_FRAMES liczone przy zakonczeniu nadania z TXOK = 1, a nie przy zleceniu: */
/* z automatyczna retransmisja (ADR 0008 CanBusCommon, pkt 4) zlecenie nie     */
/* oznacza nadania. HAL wywoluje *CompleteCallback tylko dla TXOK = 1.        */
/* Ramka potwierdzona konczy tez tryb "sam" (ADR 0013).                        */
void HAL_CAN_TxMailbox0CompleteCallback(CAN_HandleTypeDef *hcan) { (void)hcan; s_tx_frames++; leave_alone(); }
void HAL_CAN_TxMailbox1CompleteCallback(CAN_HandleTypeDef *hcan) { (void)hcan; s_tx_frames++; leave_alone(); }
void HAL_CAN_TxMailbox2CompleteCallback(CAN_HandleTypeDef *hcan) { (void)hcan; s_tx_frames++; leave_alone(); }
