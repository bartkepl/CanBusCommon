/**
 * @file    wsc_cal.h
 * @brief   Kalibracja torow liczona w wezle: komenda CAL_POINT (0x23)
 *          i parametr CAL_DATE (0x0D) — rewizja 2.2, ADR 0010.
 *
 *  ZRODLO: CanBusCommon/platforms/st/stm32l4/firmware — nie edytowac kopii w repozytorium wezla
 *  (ADR 0011). Pochodzenie: CanGeigerProbe node_cal (ADR 0004 sondy),
 *  uogolnione na tablice mpc_cal_channels[] z generatora.
 *
 *  Model toru: y = C1 * y_nom + C0. C0 w jednostce SI wielkosci, C1 bez
 *  wymiaru; oba to parametry kalibracyjne f32 wskazane w device.yaml
 *  (calibration_channels). Tor pracuje w jednostkach wielkosci (wartosc
 *  skalowana z rejestru, np. mV) — przeliczenie przez pole scale tablicy.
 *
 *  Kolejnosc kontroli NORMATYWNA (common.yaml, CAL_POINT):
 *    1. MPC_ERR_BAD_PARAM     ARG spoza torow, dlugosc != 5 B, POINT > 1
 *    2. MPC_ERR_READONLY      CAL_LOCK = 1
 *    3. MPC_ERR_NOT_READY     okno niepelne/nasycone, B bez A, para wygasla
 *    4. MPC_ERR_OUT_OF_RANGE  punkty za blisko, wspolczynnik poza zakresem
 *                             (nic nie jest zapisywane)
 *
 *  Wymaga: wsc_config (parametry, CAL_LOCK), protocol_gen.h wygenerowany
 *  z device.yaml deklarujacym zdolnosc CAL_POINT.
 */
#ifndef WSC_CAL_H
#define WSC_CAL_H

#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

/** Liczba parametrow zmienianych przez punkt B: C1, C0, CAL_DATE. */
#define WSC_CAL_MAX_CHANGED 3u

typedef struct {
    /** Srednia nominalna (bez korekcji) okna toru `qty` w jednostkach
     *  wielkosci. false = okno niepelne albo nasycone. `spread` (rozrzut
     *  max - min) moze byc NULL; wezel bez rozrzutu odpowiada 4 B. */
    bool (*nominal)(uint8_t qty, float *avg, uint16_t *spread);
    /** Czas UNIX z RTC; 0, gdy zegar nie byl ustawiany od startu. */
    uint32_t (*rtc_unix)(void);
    /** Opcjonalnie: wspolczynniki toru zmienione (przeladowanie korekcji). */
    void (*changed)(uint8_t qty);
    /** 1 = odpowiedz z polem SPREAD (6 B), 0 = sama X (4 B). */
    bool with_spread;
} wsc_cal_port_t;

void wsc_cal_init(const wsc_cal_port_t *port);

/**
 * Obsluga CAL_POINT.
 *  qty, data, len  — ARG i dane zadania;
 *  now_ms          — biezacy tick (wygasanie pary A/B);
 *  resp, resp_len  — dane odpowiedzi OK (bufor >= MPC_CAL_POINT_RESP_LEN);
 *  changed, n      — id zmienionych parametrow (zdarzenia CONFIG_CHANGED).
 * Zwraca kod statusu MPC_OK / MPC_ERR_*.
 */
uint8_t wsc_cal_point(uint8_t qty, const uint8_t *data, uint8_t len, uint32_t now_ms,
                      uint8_t *resp, uint8_t *resp_len,
                      uint8_t changed[WSC_CAL_MAX_CHANGED], uint8_t *n_changed);

/** Wspolczynniki toru z konfiguracji: c0 w jednostkach WIELKOSCI, c1.
 *  false = qty nie jest torem kalibrowanym (wtedy c0 = 0, c1 = 1). */
bool wsc_cal_coeffs(uint8_t qty, float *c0_units, float *c1);

/** Porzucenie zapamietanych punktow A (np. po LOAD_DEFAULTS). */
void wsc_cal_reset(void);

#ifdef __cplusplus
}
#endif

#endif /* WSC_CAL_H */
