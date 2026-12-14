/**
 * Testy modulow firmware niezaleznych od HAL — uruchamiane na PC
 * (tools/test_firmware.py). protocol_gen.h pochodzi z tests/protocol/device.yaml.
 *
 * Zakres: wsc_config (granice w dziedzinie typu), wsc_sched, wsc_timesync
 * (regula wyboru zrodla, zapis RTC do pelnej sekundy), wsc_cal (kolejnosc
 * kontroli CAL_POINT, wspolczynniki, wygasanie pary).
 */
#include <stdio.h>
#include <string.h>
#include <math.h>
#include "protocol_gen.h"
#include "wsc_config.h"
#include "wsc_sched.h"
#include "wsc_timesync.h"
#include "wsc_cal.h"

static int s_fail, s_count;

#define CHECK(cond, label) do { \
    ++s_count; \
    if (cond) { printf("  [ OK ] %s\n", label); } \
    else { printf("  [FAIL] %s  (%s:%d)\n", label, __FILE__, __LINE__); ++s_fail; } \
} while (0)

static int32_t fbits(float v) { int32_t b; memcpy(&b, &v, 4); return b; }
static float   fget(uint8_t id) { float v = NAN; (void)wsc_config_get_f32(id, &v); return v; }

/* ------------------------------------------------------------- wsc_config -- */
static void test_config(void)
{
    printf("\nwsc_config — granice w dziedzinie typu\n");
    wsc_config_init();                       /* slaby backend NVM -> domyslne */
    int32_t v = 0;
    CHECK(wsc_config_get(MPC_PARAM_ALARM_DOSE, &v) == MPC_OK && v == 100000,
          "wartosc domyslna u32 wczytana");
    CHECK(wsc_config_set(MPC_PARAM_ALARM_DOSE, 100000) == MPC_OK,
          "u32: zapis wartosci domyslnej przyjety (granica max 4000000000)");
    CHECK(wsc_config_set(MPC_PARAM_ALARM_DOSE, (int32_t)4000000000u) == MPC_OK,
          "u32: zapis rownej granicy 4000000000 przyjety");
    CHECK(wsc_config_set(MPC_PARAM_ALARM_DOSE, (int32_t)4000000001u) == MPC_ERR_OUT_OF_RANGE,
          "u32: 4000000001 odrzucone");
    CHECK(wsc_config_set(MPC_PARAM_CAL_DATE, (int32_t)4294967295u) == MPC_OK,
          "CAL_DATE u32: 4294967295 przyjete");
    CHECK(wsc_config_set(MPC_PARAM_OFFSET_T, -500) == MPC_OK
          && wsc_config_set(MPC_PARAM_OFFSET_T, -501) == MPC_ERR_OUT_OF_RANGE,
          "i16: porownanie ze znakiem (-500 tak, -501 nie)");
    CHECK(wsc_config_set(MPC_PARAM_GAIN, fbits(1.5f)) == MPC_OK
          && wsc_config_set(MPC_PARAM_GAIN, fbits(2.5f)) == MPC_ERR_OUT_OF_RANGE,
          "f32: porownanie jako float");
    CHECK(wsc_config_set(0xEE, 0) == MPC_ERR_BAD_PARAM, "nieznany parametr: ERR_BAD_PARAM");
}

/* -------------------------------------------------------------- wsc_sched -- */
static int s_runs;
static void task(void *ctx) { (void)ctx; ++s_runs; }

static void test_sched(void)
{
    printf("\nwsc_sched\n");
    wsc_sched_init();
    int t = wsc_sched_add(task, NULL, 100u);
    CHECK(t >= 0, "zadanie dodane");
    s_runs = 0;
    wsc_sched_run(100u); wsc_sched_run(150u); wsc_sched_run(200u);
    CHECK(s_runs == 2, "okres 100 ms: dwa wykonania w 200 ms");
    s_runs = 0;
    wsc_sched_run(0xFFFFFFF0u);               /* przepelnienie licznika tikow */
    wsc_sched_run(0x00000060u);
    CHECK(s_runs == 2, "roznica modulo 2^32 przy przepelnieniu tikow");
}

/* ----------------------------------------------------------- wsc_timesync -- */
static uint32_t s_rtc_val;
static int s_rtc_calls;
static bool rtc_set(uint32_t u) { s_rtc_val = u; ++s_rtc_calls; return true; }

static void sync_frame(uint8_t out[7], uint32_t unix_s, uint16_t ms, uint8_t q)
{
    memcpy(&out[MPC_TIME_SYNC_OFF_UNIX], &unix_s, 4);
    memcpy(&out[MPC_TIME_SYNC_OFF_MS], &ms, 2);
    out[MPC_TIME_SYNC_OFF_QUALITY] = q;
}

static void test_timesync(void)
{
    printf("\nwsc_timesync — odbiorca wspolnej osi czasu\n");
    uint8_t f[7];
    wsc_timesync_init(rtc_set);
    CHECK(wsc_timesync_source() == MPC_TIME_SOURCE_NONE && wsc_timesync_age_s(0) == 0xFFFFu,
          "przed synchronizacja: zrodlo NONE, wiek 0xFFFF");

    sync_frame(f, 1700000000u, 250u, 0u);
    wsc_timesync_rx(0xFE, f, 7, 1000u);
    wsc_timesync_run(1500u);
    CHECK(s_rtc_calls == 0, "MS = 250: zapis RTC odlozony do pelnej sekundy");
    wsc_timesync_run(1750u);
    CHECK(s_rtc_calls == 1 && s_rtc_val == 1700000001u,
          "zapis sekundy nastepnej po 750 ms");
    CHECK(wsc_timesync_source() == 0xFE, "zrodlo = ARG ramki (host 0xFE)");

    sync_frame(f, 1700000010u, 0u, MPC_TIME_SYNC_QUALITY_FIX | MPC_TIME_SYNC_QUALITY_PPS);
    wsc_timesync_rx(0x20, f, 7, 11000u);
    CHECK(wsc_timesync_source() == 0x20, "zrodlo lepszej jakosci (FIX|PPS) przejmuje");

    sync_frame(f, 1700000011u, 0u, 0u);
    wsc_timesync_rx(0xFE, f, 7, 12000u);
    CHECK(wsc_timesync_source() == 0x20, "gorsze zrodlo odrzucone, gdy biezace nadaje");

    wsc_timesync_rx(0xFE, f, 7, 11000u + 2u * 60000u + 1u);
    CHECK(wsc_timesync_source() == 0xFE, "gorsze zrodlo przyjete po milczeniu > 2 okresy");

    uint8_t legacy[4];
    const uint32_t u = 1700001000u;
    memcpy(legacy, &u, 4);
    wsc_timesync_init(rtc_set);
    wsc_timesync_rx(0x00, legacy, 4, 5000u);
    CHECK(wsc_timesync_source() == 0x00, "ramka 4 B (nadawca sprzed 2.1) przyjeta");
    CHECK(wsc_timesync_synced(5000u + (MPC_TIME_SYNC_VALID_S - 1u) * 1000u)
          && !wsc_timesync_synced(5000u + MPC_TIME_SYNC_VALID_S * 1000u),
          "TIME_SYNCED wygasa po valid_s");

    sync_frame(f, 1u, 1000u, 0u);
    wsc_timesync_init(rtc_set);
    wsc_timesync_rx(0x20, f, 7, 0u);
    CHECK(!wsc_timesync_ever(), "MS > 999: ladunek uszkodzony odrzucony");
}

/* ---------------------------------------------------------------- wsc_cal -- */
static float s_nom = 12000.0f;
static bool  s_nom_ready = true;
static int   s_changed_cb;
static bool nominal(uint8_t qty, float *avg, uint16_t *spread)
{
    (void)qty;
    *avg = s_nom;
    if (spread) { *spread = 7u; }
    return s_nom_ready;
}
static uint32_t rtc_unix(void) { return 1765584000u; }
static void changed_cb(uint8_t qty) { (void)qty; ++s_changed_cb; }

static const wsc_cal_port_t s_port = { nominal, rtc_unix, changed_cb, true };

static uint8_t cal(uint8_t qty, uint8_t point, int32_t ref, uint32_t now,
                   uint8_t *resp, uint8_t *rlen, uint8_t *nch)
{
    uint8_t d[5], ch[WSC_CAL_MAX_CHANGED];
    d[0] = point;
    memcpy(&d[1], &ref, 4);
    return wsc_cal_point(qty, d, 5, now, resp, rlen, ch, nch);
}

static void test_cal(void)
{
    printf("\nwsc_cal — CAL_POINT (rewizja 2.2)\n");
    uint8_t resp[8], rlen, nch;
    const uint8_t Q = MPC_QTY_SUPPLY_VOLTAGE;
    wsc_config_load_defaults();
    wsc_cal_init(&s_port);

    /* Kolejnosc normatywna: BAD_PARAM przed READONLY (CAL_LOCK domyslnie 1). */
    CHECK(cal(0x00, 0, 0, 0, resp, &rlen, &nch) == MPC_ERR_BAD_PARAM,
          "ARG spoza torow: ERR_BAD_PARAM mimo CAL_LOCK = 1");
    uint8_t ch[3];
    uint8_t d4[4] = {0};
    CHECK(wsc_cal_point(Q, d4, 4, 0, resp, &rlen, ch, &nch) == MPC_ERR_BAD_PARAM,
          "dlugosc 4 B: ERR_BAD_PARAM");
    CHECK(cal(Q, 2, 0, 0, resp, &rlen, &nch) == MPC_ERR_BAD_PARAM, "POINT = 2: ERR_BAD_PARAM");
    CHECK(cal(Q, 0, 9000, 0, resp, &rlen, &nch) == MPC_ERR_READONLY,
          "CAL_LOCK = 1: ERR_READONLY");

    (void)wsc_config_set(MPC_PARAM_CAL_LOCK, 0);
    s_nom_ready = false;
    CHECK(cal(Q, 0, 9000, 0, resp, &rlen, &nch) == MPC_ERR_NOT_READY,
          "okno niepelne: ERR_NOT_READY");
    s_nom_ready = true;
    CHECK(cal(Q, 1, 24000, 0, resp, &rlen, &nch) == MPC_ERR_NOT_READY,
          "punkt B bez A: ERR_NOT_READY");

    /* Tor: nominal = 0.98 * prawdziwa - 50 mV  =>  c1 = 1/0.98, c0 = 50/0.98 mV */
    s_nom = 0.98f * 9000.0f - 50.0f;
    CHECK(cal(Q, 0, 9000, 1000, resp, &rlen, &nch) == MPC_OK && rlen == 6 && nch == 0,
          "punkt A: OK, odpowiedz 6 B (X, SPREAD), bez zmian parametrow");
    int32_t x; uint16_t sp;
    memcpy(&x, &resp[MPC_CAL_POINT_RESP_OFF_X], 4);
    memcpy(&sp, &resp[MPC_CAL_POINT_RESP_OFF_SPREAD], 2);
    CHECK(x == 8770 && sp == 7, "X = srednia nominalna zaokraglona, SPREAD z portu");
    CHECK(fabsf(fget(MPC_PARAM_CAL_VIN_C1) - 1.0f) < 1e-6f, "punkt A nie zmienia C1");

    s_nom = 0.98f * 24000.0f - 50.0f;
    s_changed_cb = 0;
    CHECK(cal(Q, 1, 24000, 2000, resp, &rlen, &nch) == MPC_OK && nch == 3 && s_changed_cb == 1,
          "punkt B: OK, trzy parametry zmienione, wywolanie zwrotne");
    const float c1 = fget(MPC_PARAM_CAL_VIN_C1), c0 = fget(MPC_PARAM_CAL_VIN_C0);
    CHECK(fabsf(c1 - 1.0f / 0.98f) < 1e-4f, "C1 = 1/0.98");
    CHECK(fabsf(c0 - 0.05f / 0.98f) < 1e-5f, "C0 w jednostce SI (V): 0.051");
    int32_t date = 0;
    (void)wsc_config_get(MPC_PARAM_CAL_DATE, &date);
    CHECK((uint32_t)date == 1765584000u, "CAL_DATE z RTC");
    float k0, k1;
    CHECK(wsc_cal_coeffs(Q, &k0, &k1) && fabsf(k0 - 50.0f / 0.98f) < 1e-2f,
          "wsc_cal_coeffs: C0 w jednostkach wielkosci (mV)");

    /* Za blisko i poza zakresem: nic nie zapisane. */
    s_nom = 10000.0f;
    (void)cal(Q, 0, 10000, 3000, resp, &rlen, &nch);
    s_nom = 10100.0f;
    CHECK(cal(Q, 1, 10100, 3100, resp, &rlen, &nch) == MPC_ERR_OUT_OF_RANGE
          && fabsf(fget(MPC_PARAM_CAL_VIN_C1) - c1) < 1e-6f,
          "punkty za blisko (1 %): ERR_OUT_OF_RANGE, C1 bez zmian");
    s_nom = 10000.0f;
    (void)cal(Q, 0, 10000, 4000, resp, &rlen, &nch);
    s_nom = 20000.0f;
    CHECK(cal(Q, 1, 40000, 4100, resp, &rlen, &nch) == MPC_ERR_OUT_OF_RANGE
          && fabsf(fget(MPC_PARAM_CAL_VIN_C1) - c1) < 1e-6f,
          "C1 = 3 poza zakresem: ERR_OUT_OF_RANGE, nic nie zapisane");

    /* Wygasanie pary A. */
    s_nom = 9000.0f;
    (void)cal(Q, 0, 9000, 10000, resp, &rlen, &nch);
    s_nom = 24000.0f;
    CHECK(cal(Q, 1, 24000, 10000u + MPC_CAL_PAIR_EXPIRY_S * 1000u + 1u, resp, &rlen, &nch)
          == MPC_ERR_NOT_READY, "para A wygasa po pair_expiry_s");

    static const wsc_cal_port_t no_spread = { nominal, rtc_unix, NULL, false };
    wsc_cal_init(&no_spread);
    CHECK(cal(Q, 0, 9000, 0, resp, &rlen, &nch) == MPC_OK && rlen == 4,
          "port bez rozrzutu: odpowiedz 4 B");
}

int main(void)
{
    test_config();
    test_sched();
    test_timesync();
    test_cal();
    printf("\nWYNIK: %d z %d kontroli nie przeszlo\n", s_fail, s_count);
    return s_fail ? 1 : 0;
}
