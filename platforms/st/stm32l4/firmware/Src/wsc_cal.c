/**
 * @file    wsc_cal.c
 * @brief   Kalibracja torow liczona w wezle — patrz wsc_cal.h, ADR 0010.
 *
 *  ZRODLO: CanBusCommon/platforms/st/stm32l4/firmware — nie edytowac kopii w repozytorium wezla.
 *  Wspolczynniki zapisywane przez CAL_POINT trafiaja do konfiguracji w RAM;
 *  trwale po SAVE_CONFIG (jak kazdy WRITE_PARAM).
 */
#include "wsc_cal.h"
#include "wsc_config.h"
#include "protocol_gen.h"
#include <string.h>

#ifndef MPC_CAL_CHANNEL_COUNT
#error "wsc_cal wymaga device.yaml ze zdolnoscia CAL_POINT i sekcja calibration_channels"
#endif

#define MIN_SPAN_REL 0.05f   /* punkty A i B roznia sie co najmniej o 5 % */

typedef struct {
    bool     valid;
    float    ref;
    float    x;
    uint32_t t_ms;
} cal_pt_t;

static const wsc_cal_port_t *s_port;
static cal_pt_t s_pt_a[MPC_CAL_CHANNEL_COUNT];

static int find_ch(uint8_t qty)
{
    for (uint32_t i = 0; i < MPC_CAL_CHANNEL_COUNT; ++i) {
        if (mpc_cal_channels[i].qty == qty) { return (int)i; }
    }
    return -1;
}

static bool in_range_f32(uint8_t id, float v)
{
    const mpc_param_desc_t *pd = wsc_config_desc(id);
    if (pd == NULL) { return false; }
    float lo, hi;
    memcpy(&lo, &pd->min, 4);
    memcpy(&hi, &pd->max, 4);
    return v >= lo && v <= hi;
}

static int32_t f32_bits(float v)
{
    int32_t b;
    memcpy(&b, &v, 4);
    return b;
}

static float absf(float x) { return (x < 0.0f) ? -x : x; }

void wsc_cal_init(const wsc_cal_port_t *port)
{
    s_port = port;
    wsc_cal_reset();
}

void wsc_cal_reset(void)
{
    memset(s_pt_a, 0, sizeof(s_pt_a));
}

bool wsc_cal_coeffs(uint8_t qty, float *c0_units, float *c1)
{
    float c0 = 0.0f, k = 1.0f;
    const int i = find_ch(qty);
    if (i >= 0) {
        (void)wsc_config_get_f32(mpc_cal_channels[i].c0_id, &c0);
        (void)wsc_config_get_f32(mpc_cal_channels[i].c1_id, &k);
        c0 = c0 / mpc_cal_channels[i].scale;      /* SI -> jednostki wielkosci */
    }
    if (c0_units != NULL) { *c0_units = c0; }
    if (c1 != NULL)       { *c1 = k; }
    return i >= 0;
}

uint8_t wsc_cal_point(uint8_t qty, const uint8_t *data, uint8_t len, uint32_t now_ms,
                      uint8_t *resp, uint8_t *resp_len,
                      uint8_t changed[WSC_CAL_MAX_CHANGED], uint8_t *n_changed)
{
    *n_changed = 0u;
    *resp_len = 0u;

    /* 1. Argument i postac zadania. */
    const int ci = find_ch(qty);
    if (ci < 0 || data == NULL || len != MPC_CAL_POINT_REQ_LEN
        || data[MPC_CAL_POINT_REQ_OFF_POINT] > MPC_CAL_POINT_REQ_POINT_B) {
        return MPC_ERR_BAD_PARAM;
    }
    const mpc_cal_channel_t *ch = &mpc_cal_channels[ci];

    /* 2. Blokada kalibracji. */
    int32_t lock = 1;
    (void)wsc_config_get(MPC_PARAM_CAL_LOCK, &lock);
    if (lock != 0) { return MPC_ERR_READONLY; }

    /* 3. Gotowosc okna pomiarowego. */
    float x = 0.0f;
    uint16_t spread = 0u;
    if (s_port == NULL || s_port->nominal == NULL
        || !s_port->nominal(qty, &x, &spread)) {
        return MPC_ERR_NOT_READY;
    }
    int32_t ref_i;
    memcpy(&ref_i, &data[MPC_CAL_POINT_REQ_OFF_REF], 4);
    const float ref = (float)ref_i;

    cal_pt_t *a = &s_pt_a[ci];
    if (a->valid && (uint32_t)(now_ms - a->t_ms) > MPC_CAL_PAIR_EXPIRY_S * 1000u) {
        a->valid = false;                          /* para wygasla */
    }

    const int32_t x_i = (int32_t)((x >= 0.0f) ? (x + 0.5f) : (x - 0.5f));

    if (data[MPC_CAL_POINT_REQ_OFF_POINT] == MPC_CAL_POINT_REQ_POINT_A) {
        a->valid = true;
        a->ref = ref;
        a->x = x;
        a->t_ms = now_ms;
    } else {
        if (!a->valid) { return MPC_ERR_NOT_READY; }

        /* 4. Zakresy — nic nie jest zapisywane, gdy ktorykolwiek nie pasuje. */
        const float dx = x - a->x;
        const float span = (absf(x) > absf(a->x)) ? absf(x) : absf(a->x);
        if (absf(dx) < MIN_SPAN_REL * span || absf(dx) < 1.0f) {
            return MPC_ERR_OUT_OF_RANGE;
        }
        const float c1 = (ref - a->ref) / dx;
        const float c0 = (a->ref - c1 * a->x) * ch->scale;   /* jednostka SI */
        if (!in_range_f32(ch->c1_id, c1) || !in_range_f32(ch->c0_id, c0)) {
            return MPC_ERR_OUT_OF_RANGE;
        }
        const uint32_t when = (s_port->rtc_unix != NULL) ? s_port->rtc_unix() : 0u;

        (void)wsc_config_set(ch->c1_id, f32_bits(c1));
        (void)wsc_config_set(ch->c0_id, f32_bits(c0));
        (void)wsc_config_set(MPC_PARAM_CAL_DATE, (int32_t)when);
        changed[0] = ch->c1_id;
        changed[1] = ch->c0_id;
        changed[2] = MPC_PARAM_CAL_DATE;
        *n_changed = 3u;
        a->valid = false;
        if (s_port->changed != NULL) { s_port->changed(qty); }
    }

    memcpy(&resp[MPC_CAL_POINT_RESP_OFF_X], &x_i, 4);
    *resp_len = MPC_CAL_POINT_RESP_LEN_MIN;
    if (s_port->with_spread) {
        memcpy(&resp[MPC_CAL_POINT_RESP_OFF_SPREAD], &spread, 2);
        *resp_len = MPC_CAL_POINT_RESP_LEN;
    }
    return MPC_OK;
}
