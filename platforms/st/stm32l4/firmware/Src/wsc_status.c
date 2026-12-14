/**
 * @file    wsc_status.c
 * @brief   Status podsystemow + detekcja alarmu krytycznego — patrz wsc_status.h.
 *
 *  ZRODLO: CanBusCommon/platforms/st/stm32l4/firmware — nie edytowac kopii w repozytorium wezla
 *  (ADR 0011). Konfiguracja plytki: wsc_port.h.
 *
 * Zrodlo: MPCC 351806e; zmiany bazy wspolnej — patrz wsc_status.h.
 */
#include "wsc_status.h"
#include "main.h"
#include "wsc_clock.h"
#include "wsc_can.h"
#include <string.h>

static uint8_t  s_snap[MPC_STATUS_LEN];
static bool     s_rtc_ok;
static bool     s_config_ok;
static bool     s_nvm_error;
static bool     s_i2c_recovered;
static bool     s_i2c_ok;
static bool     s_adc_ok;
static bool     s_vbat_low;
static bool     s_wdt_reset;
static uint16_t s_present;
static uint16_t s_fault;
static uint8_t  s_nhealthy;
static bool     s_data_ok;
static bool     s_crit_prev;
static bool     s_alarm_pending;
static uint8_t  s_alarm_sys;
static uint8_t  s_alarm_err;
static uint32_t s_boot_tick;        /* znacznik startu — do okna inicjalizacji */
static uint32_t s_grace_ms;

void wsc_status_init(uint32_t grace_ms)
{
    memset(s_snap, 0, sizeof(s_snap));
    s_config_ok = true;             /* po wsc_config_init konfiguracja jest wazna */
    s_rtc_ok = s_nvm_error = s_i2c_recovered = s_wdt_reset = false;
    s_i2c_ok = s_adc_ok = s_vbat_low = false;
    s_present = s_fault = 0u;
    s_nhealthy = 0u;
    s_data_ok = false;
    s_crit_prev = false;
    s_alarm_pending = false;
    s_boot_tick = HAL_GetTick();
    s_grace_ms = grace_ms;
}

void wsc_status_set_reset_cause(uint8_t cause)
{
    s_wdt_reset = (cause & (MPC_EVT_BOOT_RESET_CAUSE_IWDG | MPC_EVT_BOOT_RESET_CAUSE_WWDG)) != 0u;
}
void wsc_status_set_rtc_ok(bool ok)        { s_rtc_ok = ok; }
void wsc_status_set_config_ok(bool ok)     { s_config_ok = ok; }
void wsc_status_note_nvm_error(bool err)   { s_nvm_error = err; }
void wsc_status_note_i2c_recovered(void)   { s_i2c_recovered = true; }
void wsc_status_set_i2c_ok(bool ok)        { s_i2c_ok = ok; }
void wsc_status_set_adc_ok(bool ok)        { s_adc_ok = ok; }
void wsc_status_set_vbat_low(bool low)     { s_vbat_low = low; }

void wsc_status_set_sensors(uint16_t present, uint16_t fault, uint8_t nhealthy, bool data_ok)
{
    s_present = present;
    s_fault = fault;
    s_nhealthy = nhealthy;
    s_data_ok = data_ok;
}

/* Czy FPU wlaczone (CP10/CP11 = pelny dostep w CPACR). */
static bool fpu_enabled(void)
{
    return (SCB->CPACR & (0xFu << 20)) == (0xFu << 20);
}

void wsc_status_refresh(void)
{
    /* --- bajt SYS (1 = sprawny/aktywny) --- */
    uint8_t sys = MPC_STATUS_SYS_CAN_OK;    /* sterownik CAN zawsze zainicjowany */
    if (wsc_clock_lse_active()) { sys |= MPC_STATUS_SYS_LSE_ACTIVE; }
    if (s_rtc_ok)               { sys |= MPC_STATUS_SYS_RTC_OK; }
    if (s_i2c_ok)               { sys |= MPC_STATUS_SYS_I2C_OK; }
    if (s_adc_ok)               { sys |= MPC_STATUS_SYS_ADC_OK; }
    if (fpu_enabled())          { sys |= MPC_STATUS_SYS_FPU_OK; }
    if (s_config_ok)            { sys |= MPC_STATUS_SYS_CONFIG_OK; }
    if (s_data_ok)              { sys |= MPC_STATUS_SYS_SENSORS_OK; }

    /* Po starcie czujniki potrzebuja czasu na pierwszy pomiar — w oknie
     * inicjalizacji "brak danych" nie jest jeszcze bledem. */
    const bool grace = (uint32_t)(HAL_GetTick() - s_boot_tick) < s_grace_ms;
    const bool no_sensors = (!s_data_ok) && !grace;

    /* --- bajt ERR (1 = problem); bit0 = krytyczny --- */
    uint8_t err = 0;
    if (s_fault != 0u)          { err |= MPC_STATUS_ERR_SENSOR_FAULT; }
    if (no_sensors)             { err |= MPC_STATUS_ERR_NO_SENSORS; }
    if (s_wdt_reset)            { err |= MPC_STATUS_ERR_WDT_RESET; }
    if (s_nvm_error)            { err |= MPC_STATUS_ERR_NVM_ERROR; }
    if (wsc_can_busoff_count()) { err |= MPC_STATUS_ERR_CAN_BUSOFF; }
    if (s_i2c_recovered)        { err |= MPC_STATUS_ERR_I2C_RECOVERED; }
    if (s_vbat_low)             { err |= MPC_STATUS_ERR_VBAT_LOW; }
    /* Warunek krytyczny: wezel "slepy" (po oknie inicjalizacji) lub awaria FPU. */
    const bool critical = no_sensors || (!fpu_enabled());
    if (critical)               { err |= MPC_STATUS_ERR_CRITICAL; }

    s_snap[MPC_STATUS_OFF_SYS] = sys;
    s_snap[MPC_STATUS_OFF_ERR] = err;
    s_snap[MPC_STATUS_OFF_PRESENT]     = (uint8_t)(s_present & 0xFFu);
    s_snap[MPC_STATUS_OFF_PRESENT + 1] = (uint8_t)(s_present >> 8);
    s_snap[MPC_STATUS_OFF_FAULT]       = (uint8_t)(s_fault & 0xFFu);
    s_snap[MPC_STATUS_OFF_FAULT + 1]   = (uint8_t)(s_fault >> 8);
    s_snap[MPC_STATUS_OFF_NHEALTHY]    = s_nhealthy;

    /* Detekcja narastajacego zbocza krytycznego -> jednorazowy alarm. */
    if (critical && !s_crit_prev) {
        s_alarm_pending = true;
        s_alarm_sys = sys;
        s_alarm_err = err;
    }
    s_crit_prev = critical;
}

void wsc_status_snapshot(uint8_t out[MPC_STATUS_LEN])
{
    memcpy(out, s_snap, MPC_STATUS_LEN);
}

bool wsc_status_take_alarm(uint8_t out_sys_err[2])
{
    if (!s_alarm_pending) { return false; }
    s_alarm_pending = false;
    out_sys_err[0] = s_alarm_sys;
    out_sys_err[1] = s_alarm_err;
    return true;
}
