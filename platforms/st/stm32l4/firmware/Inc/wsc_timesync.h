/**
 * @file    wsc_timesync.h
 * @brief   Odbiorca wspolnej osi czasu (SET_TIME_SYNC, zdolnosc TIME_SYNC).
 *
 *  ZRODLO: CanBusCommon/platforms/st/stm32l4/firmware — nie edytowac kopii w repozytorium wezla
 *  (ADR 0011). Pochodzenie: CanGnssNode node_timesync (E2).
 *
 *  Realizuje regule odbiorcy z docs/czas.md (rewizja 2.1):
 *   - ramka przyjmowana od MPC_TIME_SYNC_LEGACY_MIN_LEN (4 B); bez bajtu
 *     QUALITY (ramka 6 B) jakosc = 0;
 *   - czas przyjmowany ze zrodla o jakosci nie gorszej od biezacego albo gdy
 *     biezace zrodlo milczy dluzej niz dwa swoje okresy;
 *   - brak odpowiedzi na magistrale (to zadanie wolajacego);
 *   - ARG i chwila przyjecia dla GET_STATUS_EXT (TIME_SOURCE, TIME_AGE_S)
 *     i bitu TIME_SYNCED w HEARTBEAT (przez MPC_TIME_SYNC_VALID_S);
 *   - RTC z rozdzielczoscia 1 s: zapis odkladany do najblizszej pelnej
 *     sekundy na podstawie pola MS.
 *
 *  Zapis RTC idzie przez wywolanie zwrotne, wiec modul nie zalezy od ukladu
 *  zegara (MCP79410: wsc_mcp79410_set_unix).
 */
#ifndef WSC_TIMESYNC_H
#define WSC_TIMESYNC_H

#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

/** Zapis sekundy UNIX do RTC; false = blad (liczony w rtc_errors). */
typedef bool (*wsc_timesync_rtc_set_fn)(uint32_t unix_s);

void wsc_timesync_init(wsc_timesync_rtc_set_fn rtc_set);

/** Ramka SET_TIME_SYNC z magistrali (ARG = adres zrodla). */
void wsc_timesync_rx(uint8_t src, const uint8_t *data, uint8_t len, uint32_t now_ms);

/** Odlozony zapis RTC. Wolac w petli glownej. */
void wsc_timesync_run(uint32_t now_ms);

/** ARG ostatniej przyjetej synchronizacji; MPC_TIME_SOURCE_NONE = brak. */
uint8_t wsc_timesync_source(void);

/** Sekundy od przyjecia (nasycane); 0xFFFF = brak synchronizacji. */
uint16_t wsc_timesync_age_s(uint32_t now_ms);

/** Synchronizacja mlodsza niz MPC_TIME_SYNC_VALID_S (bit TIME_SYNCED). */
bool wsc_timesync_synced(uint32_t now_ms);

/** Czy od startu przyjeto jakakolwiek synchronizacje. */
bool wsc_timesync_ever(void);

/** Liczba nieudanych zapisow RTC. */
uint32_t wsc_timesync_rtc_errors(void);

#ifdef __cplusplus
}
#endif

#endif /* WSC_TIMESYNC_H */
