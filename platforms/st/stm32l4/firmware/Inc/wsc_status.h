/**
 * @file    wsc_status.h
 * @brief   Status podsystemow (GET_STATUS) + alarm krytyczny.
 *
 *  ZRODLO: CanBusCommon/platforms/st/stm32l4/firmware — nie edytowac kopii w repozytorium wezla
 *  (ADR 0011). Konfiguracja plytki: wsc_port.h.
 *
 * Buduje 7-bajtowy obraz statusu (flagi SYS/ERR + bitmapy czujnikow), trzymany
 * w RAM i aktualizowany na biezaco (wsc_status_refresh). Odpytywany komenda
 * GET_STATUS — nie nadawany cyklicznie. Gdy pojawi sie blad krytyczny (narastajace
 * zbocze flagi ERR.CRITICAL), warstwa aplikacji wysyla osobny EVENT CRITICAL_ALARM.
 *
 * Uklad pola danych (MPC_STATUS_LEN bajtow) i znaczenie flag — protocol_gen.h
 * (sekcje MPC_STATUS_*).
 *
 * Zrodlo: MPCC 351806e. Zmiany bazy wspolnej (CanGeigerProbe, CanGnssNode):
 * modul nie zna czujnikow ani ADC wezla — stan czujnikow, ADC, I2C i VBAT
 * podaje wezel setterami (MPCC czytal wsc_sensors/wsc_adc bezposrednio);
 * okno inicjalizacji podawane w wsc_status_init.
 */
#ifndef WSC_STATUS_H
#define WSC_STATUS_H

#include <stdint.h>
#include <stdbool.h>
#include "protocol_gen.h"

#ifdef __cplusplus
extern "C" {
#endif

/** Zerowanie stanu modulu. grace_ms — okno po starcie, w ktorym brak danych
 *  z czujnikow nie jest jeszcze bledem (zwykle max(5000, 2 x MEASURE_PERIOD)). */
void wsc_status_init(uint32_t grace_ms);

/* --- Fakty "lepkie" ustawiane przez warstwe aplikacji --- */
/** Przyczyna ostatniego resetu (bitmapa BOOT.RESET_CAUSE). Ustawia/kasuje WDT_RESET. */
void wsc_status_set_reset_cause(uint8_t cause);
/** RTC MCP79410 obecny (wynik inicjalizacji). */
void wsc_status_set_rtc_ok(bool ok);
/** Konfiguracja zaladowana i wazna. */
void wsc_status_set_config_ok(bool ok);
/** Odnotuj blad NVM (lepki do nastepnego udanego zapisu). */
void wsc_status_note_nvm_error(bool err);
/** Odnotuj odzysk magistrali I2C (lepki). */
void wsc_status_note_i2c_recovered(void);
/** Magistrala I2C sprawna (ostatnia transakcja udana). */
void wsc_status_set_i2c_ok(bool ok);
/** Wewnetrzny ADC sprawny (ostatni skan kompletny). */
void wsc_status_set_adc_ok(bool ok);
/** VBAT ponizej progu (wezel bez pomiaru VBAT nie wola). */
void wsc_status_set_vbat_low(bool low);

/** Stan czujnikow: bitmapy pozycyjnie wg mpc_sensor_ids[] (bit i = pozycja i),
 *  liczba sprawnych, data_ok = co najmniej jedno zrodlo dostarcza dane. */
void wsc_status_set_sensors(uint16_t present, uint16_t fault, uint8_t nhealthy, bool data_ok);

/** Przeliczenie obrazu statusu z biezacego stanu podsystemow (tanie). */
void wsc_status_refresh(void);

/** Kopiuje biezacy 7-bajtowy obraz statusu do out. */
void wsc_status_snapshot(uint8_t out[MPC_STATUS_LEN]);

/** true jednorazowo na narastajacym zboczu warunku krytycznego; wypelnia
 *  out_sys_err = {bajt SYS, bajt ERR} do wyslania alarmu. */
bool wsc_status_take_alarm(uint8_t out_sys_err[2]);

#ifdef __cplusplus
}
#endif

#endif /* WSC_STATUS_H */
