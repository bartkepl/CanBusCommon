/* Test trybu "sam na magistrali" w wsc_can (ADR 0013) na atrapie HAL. */
#include <stdio.h>
#include <string.h>
#include "main.h"
#include "wsc_can.h"

static uint32_t g_tick;
static CAN_TypeDef g_regs;
static CAN_HandleTypeDef g_hcan = { &g_regs };
static unsigned g_busy;         /* zajete skrzynki (0..3) */
static unsigned g_added;        /* ramki przekazane do skrzynek */
static unsigned g_aborts;
static int g_rx_pending;
static int fails, checks;

#define CHECK(c, msg) do { checks++; if (!(c)) { fails++; \
    printf("  [FAIL] %s (linia %d)\n", msg, __LINE__); } } while (0)

uint32_t HAL_GetTick(void) { return g_tick; }
void wsc_watchdog_refresh(void) {}
HAL_StatusTypeDef HAL_CAN_ConfigFilter(CAN_HandleTypeDef *h, const CAN_FilterTypeDef *f) { (void)h; (void)f; return HAL_OK; }
HAL_StatusTypeDef HAL_CAN_Start(CAN_HandleTypeDef *h) { (void)h; return HAL_OK; }
HAL_StatusTypeDef HAL_CAN_Stop(CAN_HandleTypeDef *h) { (void)h; return HAL_OK; }
HAL_StatusTypeDef HAL_CAN_ActivateNotification(CAN_HandleTypeDef *h, uint32_t it) { (void)h; (void)it; return HAL_OK; }
uint32_t HAL_CAN_GetTxMailboxesFreeLevel(CAN_HandleTypeDef *h) { (void)h; return 3u - g_busy; }
HAL_StatusTypeDef HAL_CAN_AddTxMessage(CAN_HandleTypeDef *h, const CAN_TxHeaderTypeDef *th,
                                       const uint8_t *d, uint32_t *mb)
{ (void)h; (void)th; (void)d; *mb = 1u; if (g_busy >= 3u) return HAL_ERROR; g_busy++; g_added++; return HAL_OK; }
HAL_StatusTypeDef HAL_CAN_AbortTxRequest(CAN_HandleTypeDef *h, uint32_t mbs) { (void)h; (void)mbs; g_busy = 0; g_aborts++; return HAL_OK; }
uint32_t HAL_CAN_GetRxFifoFillLevel(CAN_HandleTypeDef *h, uint32_t fifo) { (void)h; (void)fifo; return (uint32_t)g_rx_pending; }
HAL_StatusTypeDef HAL_CAN_GetRxMessage(CAN_HandleTypeDef *h, uint32_t fifo, CAN_RxHeaderTypeDef *rh, uint8_t *d)
{ (void)h; (void)fifo; memset(rh, 0, sizeof *rh); rh->IDE = CAN_ID_EXT; rh->ExtId = 0x0101u; rh->DLC = 8; memset(d, 0, 8); g_rx_pending--; return HAL_OK; }

void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *hcan);
void HAL_CAN_TxMailbox0CompleteCallback(CAN_HandleTypeDef *hcan);

static const uint8_t D[8] = {0};
#define NO_ACK_EP ((3u << CAN_ESR_LEC_Pos) | CAN_ESR_EPVF)

/* Magistrala bez odbiorcy: skrzynki zapchane, kolejka zapelniona. */
static void stall_bus(void)
{
    for (int i = 0; i < 20; i++) (void)wsc_can_send(0x100u + (uint32_t)i, D, 8);
    g_regs.ESR = NO_ACK_EP;
}

int main(void)
{
    printf("   wsc_can — tryb \"sam na magistrali\" (ADR 0013)\n");
    wsc_can_init(&g_hcan, 0x01);

    /* 1. Zwykla praca: brak bledu = brak trybu. */
    wsc_can_health();
    CHECK(!wsc_can_alone(), "bez bledow ACK wezel nie jest sam");

    /* 2. Error-passive bez ACK: wejscie, zaleglosci porzucone. */
    stall_bus();
    uint32_t drop0 = wsc_can_tx_dropped();
    wsc_can_health();
    CHECK(wsc_can_alone(), "EPVF + LEC=ACK + ramka w skrzynce -> tryb sam");
    CHECK(g_busy == 0u && g_aborts == 1u, "skrzynki anulowane (ABRQ)");
    CHECK(wsc_can_tx_dropped() - drop0 == 3u + 15u, "3 skrzynki + 15 w kolejce liczone jako TX_DROPPED");
    CHECK(wsc_can_alone_count() == 1u, "licznik wejsc");

    /* 3. W trybie: ramki przed uplywem okresu sondy odrzucane, bez czekania. */
    unsigned added = g_added;
    CHECK(!wsc_can_send(0x200u, D, 8), "ramka przed okresem sondy odrzucona");
    g_tick += 5000u;
    CHECK(!wsc_can_send_wait(0x201u, D, 8, 1000u), "send_wait w trybie sam wraca od razu");
    CHECK(g_tick == 5000u && g_added == added, "nic nie trafilo do skrzynek");

    /* 4. Po okresie sondy (domyslnie 10 s): jedna sonda, druga odrzucona. */
    g_tick = 10000u;
    CHECK(wsc_can_send(0x202u, D, 8), "pierwsza ramka po okresie = sonda");
    CHECK(g_added == added + 1u, "sonda w skrzynce");
    CHECK(!wsc_can_send(0x203u, D, 8), "druga ramka w tym okresie odrzucona");

    /* 5. Sonda bez ACK: po 3 ms przerwana, tryb trwa. */
    g_tick += 3u;
    wsc_can_health();
    CHECK(g_busy == 0u && wsc_can_alone(), "sonda bez ACK anulowana, tryb trwa");
    CHECK(!wsc_can_send(0x204u, D, 8), "kolejna sonda dopiero po okresie");

    /* 6. Sonda potwierdzona: koniec trybu, jednorazowa flaga powrotu. */
    g_tick += 10000u;
    CHECK(wsc_can_send(0x205u, D, 8), "nastepna sonda");
    g_regs.ESR = 0;
    HAL_CAN_TxMailbox0CompleteCallback(&g_hcan);
    CHECK(!wsc_can_alone(), "TXOK sondy konczy tryb");
    CHECK(wsc_can_take_back() && !wsc_can_take_back(), "take_back jednorazowo");

    /* 7. Wyjscie przez odbior ramki; okres sondy ustawiany z HEARTBEAT_PERIOD. */
    g_busy = 0;
    wsc_can_set_probe_period(2000u);
    stall_bus();
    wsc_can_health();
    CHECK(wsc_can_alone(), "ponowne wejscie");
    g_tick += 2000u;
    CHECK(wsc_can_send(0x300u, D, 8), "sonda po okresie 2 s (set_probe_period)");
    g_rx_pending = 1;
    HAL_CAN_RxFifo0MsgPendingCallback(&g_hcan);
    CHECK(!wsc_can_alone() && wsc_can_take_back(), "odebrana ramka konczy tryb");

    printf("   %d/%d sprawdzen\n", checks - fails, checks);
    return fails ? 1 : 0;
}
