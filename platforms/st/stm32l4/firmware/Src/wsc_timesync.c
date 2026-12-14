/**
 * @file    wsc_timesync.c
 * @brief   Odbiorca wspolnej osi czasu — patrz wsc_timesync.h.
 *
 *  ZRODLO: CanBusCommon/platforms/st/stm32l4/firmware — nie edytowac kopii w repozytorium wezla.
 */
#include "wsc_timesync.h"
#include "protocol_gen.h"
#include <string.h>

/* Okres zrodla przyjmowany, zanim zmierzy sie odstep miedzy jego ramkami. */
#define DEFAULT_PERIOD_MS   60000u

static wsc_timesync_rtc_set_fn s_rtc_set;

static bool     s_have;            /* przyjeto co najmniej jedna synchronizacje */
static uint8_t  s_src;
static uint8_t  s_rank;
static uint32_t s_t_accept;        /* tick przyjecia ostatniej ramki             */
static uint32_t s_period_ms;       /* zmierzony odstep ramek biezacego zrodla    */

static bool     s_write_pending;
static uint32_t s_write_at;
static uint32_t s_write_unix;
static uint32_t s_rtc_err;

/* Porzadek jakosci (czas.md, wybor zrodla): FIX > bez FIX, PPS > bez PPS,
 * bez HOLDOVER > HOLDOVER. Host nadaje QUALITY = 0. */
static uint8_t rank_of(uint8_t q)
{
    uint8_t r = 0u;
    if (q & MPC_TIME_SYNC_QUALITY_FIX)              { r |= 0x04u; }
    if (q & MPC_TIME_SYNC_QUALITY_PPS)              { r |= 0x02u; }
    if ((q & MPC_TIME_SYNC_QUALITY_HOLDOVER) == 0u) { r |= 0x01u; }
    return r;
}

void wsc_timesync_init(wsc_timesync_rtc_set_fn rtc_set)
{
    s_rtc_set = rtc_set;
    s_have = false;
    s_src = MPC_TIME_SOURCE_NONE;
    s_rank = 0u;
    s_t_accept = 0u;
    s_period_ms = DEFAULT_PERIOD_MS;
    s_write_pending = false;
    s_rtc_err = 0u;
}

void wsc_timesync_rx(uint8_t src, const uint8_t *data, uint8_t len, uint32_t now_ms)
{
    if (data == NULL || len < MPC_TIME_SYNC_LEGACY_MIN_LEN) { return; }

    uint32_t unix_s;
    memcpy(&unix_s, &data[MPC_TIME_SYNC_OFF_UNIX], 4);
    uint16_t ms = 0u;
    if (len >= MPC_TIME_SYNC_LEN_BASE) {
        memcpy(&ms, &data[MPC_TIME_SYNC_OFF_MS], 2);
        if (ms > 999u) { return; }                  /* uszkodzony ladunek */
    }
    const uint8_t q = (len >= MPC_TIME_SYNC_LEN) ? data[MPC_TIME_SYNC_OFF_QUALITY] : 0u;
    const uint8_t rank = rank_of(q);

    if (s_have) {
        const uint32_t silent = (uint32_t)(now_ms - s_t_accept);
        const bool cur_silent = silent > 2u * s_period_ms;
        if (rank < s_rank && !cur_silent && src != s_src) {
            return;                                 /* biezace zrodlo lepsze */
        }
        if (src == s_src && silent > 0u) {
            s_period_ms = (silent < 1000u) ? 1000u : silent;
        } else if (src != s_src) {
            s_period_ms = DEFAULT_PERIOD_MS;
        }
    } else {
        s_period_ms = DEFAULT_PERIOD_MS;
    }

    s_have = true;
    s_src = src;
    s_rank = rank;
    s_t_accept = now_ms;

    /* RTC liczy pelne sekundy: zapis sekundy nastepnej w chwili jej
     * poczatku. Przy MS = 0 zapis od razu. */
    if (ms == 0u) {
        s_write_unix = unix_s;
        s_write_at = now_ms;
    } else {
        s_write_unix = unix_s + 1u;
        s_write_at = now_ms + (1000u - ms);
    }
    s_write_pending = true;
}

void wsc_timesync_run(uint32_t now_ms)
{
    if (!s_write_pending || (int32_t)(now_ms - s_write_at) < 0) { return; }
    s_write_pending = false;
    if (s_rtc_set != NULL && !s_rtc_set(s_write_unix)) { s_rtc_err++; }
}

uint8_t wsc_timesync_source(void)
{
    return s_have ? s_src : MPC_TIME_SOURCE_NONE;
}

uint16_t wsc_timesync_age_s(uint32_t now_ms)
{
    if (!s_have) { return 0xFFFFu; }
    const uint32_t age = (uint32_t)(now_ms - s_t_accept) / 1000u;
    return (age >= 0xFFFFu) ? 0xFFFFu : (uint16_t)age;
}

bool wsc_timesync_synced(uint32_t now_ms)
{
    return s_have && ((uint32_t)(now_ms - s_t_accept) / 1000u) < MPC_TIME_SYNC_VALID_S;
}

bool wsc_timesync_ever(void) { return s_have; }

uint32_t wsc_timesync_rtc_errors(void) { return s_rtc_err; }
