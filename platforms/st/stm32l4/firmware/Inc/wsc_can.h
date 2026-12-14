/**
 * @file    wsc_can.h
 * @brief   WeatherStationCan — warstwa transportu CAN (bxCAN, rozszerzone ID 29-bit).
 *
 *  ZRODLO: CanBusCommon/platforms/st/stm32l4/firmware — nie edytowac kopii w repozytorium wezla
 *  (ADR 0011). Konfiguracja plytki: wsc_port.h.
 *
 * Nieblokujaca: odbior w przerwaniu RX FIFO0 -> bufor pierscieniowy,
 * nadawanie przez kolejke programowa oprozniana w wsc_can_poll().
 */
#ifndef WSC_CAN_H
#define WSC_CAN_H

#include "main.h"        /* CAN_HandleTypeDef, stm32l4xx_hal.h */
#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint32_t id;          /* rozszerzony identyfikator 29-bit */
    uint8_t  dlc;         /* 0..8 */
    uint8_t  data[8];
} wsc_frame_t;

/** Konfiguruje filtry sprzetowe (NODE = node albo 0xFF, ADR 0002 sondy),
 *  startuje CAN i wlacza przerwania RX i TX. */
void wsc_can_init(CAN_HandleTypeDef *hcan, uint8_t node);

/** Przeladowanie filtrow po zmianie adresu wezla. */
void wsc_can_set_node(uint8_t node);

/** Kolejkuje ramke do wyslania (true = zakolejkowano). */
bool wsc_can_send(uint32_t ext_id, const uint8_t *data, uint8_t len);

/** Pobiera jedna odebrana ramke (false = brak). */
/** Nadanie z oczekiwaniem na miejsce w kolejce. Uzywac dla odpowiedzi
 *  wieloramkowych: porzucony segment dociera do hosta jako luka w danych,
 *  a nie jako blad transmisji. */
bool wsc_can_send_wait(uint32_t ext_id, const uint8_t *data, uint8_t len,
                       uint32_t timeout_ms);

bool wsc_can_recv(wsc_frame_t *out);

/** Oproznia kolejke TX do wolnych skrzynek; wywolywac cyklicznie w petli glownej. */
void wsc_can_poll(void);

/** Diagnostyka: liczba odrzuconych ramek (przepelnienie buforow). */
/** Suma obu przyczyn odrzucenia — zgodnosc z dotychczasowymi wywolaniami. */
uint32_t wsc_can_dropped(void);

/** Liczniki rozdzielone wg przyczyny: TX wskazuje wezel nadajacy szybciej, niz
 *  magistrala przyjmuje; RX — wezel nienadazajacy z obsluga ruchu. */
uint32_t wsc_can_tx_dropped(void);
uint32_t wsc_can_rx_dropped(void);
uint32_t wsc_can_rx_count(void);
uint32_t wsc_can_tx_count(void);

/** Zerowanie licznikow (komenda CLEAR_COUNTERS). */
void wsc_can_clear_counters(void);

/** Sprawdza stan bus-off i w razie potrzeby restartuje CAN. Wolac okresowo. */
void wsc_can_health(void);

/** Liczba odzyskow z bus-off. */
uint32_t wsc_can_busoff_count(void);

/** true (jednorazowo) po wykonaniu odzysku — do wyslania EVENT BUS_RECOVERED. */
bool wsc_can_take_recovered(void);

/* --- Tryb "sam na magistrali" (ADR 0013) -------------------------------------
 * Wejscie w wsc_can_health(): blad ACK w stanie error-passive przy ramce
 * w skrzynce. W trybie wsc_can_send() przyjmuje najwyzej jedna ramke na okres
 * sondy (sonda), pozostale odrzuca z TX_DROPPED; wsc_can_send_wait() nie czeka.
 * Wyjscie: ramka potwierdzona albo odebrana. Wylaczenie: WSC_CAN_ALONE_ENABLE 0
 * w wsc_port.h. */

/** true, gdy wezel jest w trybie "sam" — aplikacja moze wstrzymac telemetrie. */
bool wsc_can_alone(void);

/** true (jednorazowo) po wyjsciu z trybu "sam" — np. do natychmiastowego
 *  HEARTBEAT. Liczniki SEQ telemetrii nie sa cofane: strata widoczna jako luka. */
bool wsc_can_take_back(void);

/** Okres sondy w trybie "sam"; wolac z biezacym HEARTBEAT_PERIOD (ADR 0013).
 *  0 = wartosc domyslna WSC_CAN_ALONE_PROBE_MS. */
void wsc_can_set_probe_period(uint32_t ms);

/** Diagnostyka: ile razy wezel wszedl w tryb "sam". */
uint32_t wsc_can_alone_count(void);

#ifdef __cplusplus
}
#endif

#endif /* WSC_CAN_H */
