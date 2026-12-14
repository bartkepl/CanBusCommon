/**
 * @file    bl_flash.c
 * @brief   Operacje na flashu, CRC, metadane aplikacji, walidacja obrazu.
 *
 *  ZRODLO: CanBusCommon/platforms/st/stm32l4/bootloader/ — podmodul wspolny dla wszystkich wezlow.
 *  NIE edytowac kopii w repozytorium urzadzenia. Konfiguracja per plytka:
 *  bl_board.h.
 *
 *  STM32L4: program 64-bitowy (doubleword), strona 2 KB, single bank dla L432.
 *  Uzywa HAL_FLASH* (sterownik jest zlinkowany w projekcie).
 */
#include "bl.h"
#include <string.h>

/* ----------------------------------------------------------- CRC-32 (zlib) - */
static uint32_t s_crctab[256];

void bl_crc_init(void)
{
    for (uint32_t i = 0; i < 256u; i++) {
        uint32_t c = i;
        for (int k = 0; k < 8; k++) {
            c = (c & 1u) ? (0xEDB88320u ^ (c >> 1)) : (c >> 1);
        }
        s_crctab[i] = c;
    }
}

uint32_t bl_crc32(const void *data, uint32_t len)
{
    const uint8_t *p = (const uint8_t *)data;
    uint32_t c = 0xFFFFFFFFu;
    while (len--) {
        c = s_crctab[(c ^ *p++) & 0xFFu] ^ (c >> 8);
    }
    return c ^ 0xFFFFFFFFu;
}

/* ------------------------------------------------- CRC-16/CCITT-FALSE ------ */
uint16_t bl_crc16(const void *data, uint32_t len)
{
    const uint8_t *p = (const uint8_t *)data;
    uint16_t c = 0xFFFFu;
    while (len--) {
        c ^= (uint16_t)(*p++) << 8;
        for (int k = 0; k < 8; k++) {
            c = (c & 0x8000u) ? (uint16_t)((c << 1) ^ 0x1021u) : (uint16_t)(c << 1);
        }
    }
    return c;
}

/* ----------------------------------------------------------- kasowanie ----- */
/* Kasuje strony 7..126: metadane (7) + caly slot aplikacji (8..126).
 * NIE rusza stron BL (0..6) ani strony NVM aplikacji (127). */
bool bl_flash_erase_app(void)
{
    FLASH_EraseInitTypeDef e;
    uint32_t perr = 0;
    bool ok = true;

    HAL_FLASH_Unlock();
    __HAL_FLASH_CLEAR_FLAG(FLASH_FLAG_ALL_ERRORS);

    e.TypeErase = FLASH_TYPEERASE_PAGES;
    e.Banks     = FLASH_BANK_1;
    e.NbPages   = 1;
    for (uint32_t page = BL_META_PAGE; page <= APP_LAST_PAGE; page++) {
        e.Page = page;
        bl_iwdg_kick();
        if (HAL_FLASHEx_Erase(&e, &perr) != HAL_OK) {
            ok = false;
            break;
        }
    }
    HAL_FLASH_Lock();
    return ok;
}

/* ----------------------------------------------------------- programowanie - */
/* Zapisuje 'len' bajtow (wielokrotnosc 8) pod APP_BASE+app_off, doubleword po
 * doubleword, z weryfikacja odczytu. Strony musza byc wczesniej skasowane. */
bool bl_flash_program(uint32_t app_off, const uint8_t *data, uint32_t len)
{
    if ((app_off % 8u) != 0u || (len % 8u) != 0u) {
        return false;
    }
    if (app_off + len > APP_MAX) {
        return false;
    }

    uint32_t addr = APP_BASE + app_off;
    bool ok = true;

    HAL_FLASH_Unlock();
    __HAL_FLASH_CLEAR_FLAG(FLASH_FLAG_ALL_ERRORS);

    for (uint32_t i = 0; i < len; i += 8u) {
        uint64_t dw;
        memcpy(&dw, data + i, 8);
        if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_DOUBLEWORD, addr + i, dw) != HAL_OK) {
            ok = false;
            break;
        }
        if (*(volatile uint32_t *)(addr + i) != (uint32_t)dw ||
            *(volatile uint32_t *)(addr + i + 4u) != (uint32_t)(dw >> 32)) {
            ok = false;     /* weryfikacja odczytu */
            break;
        }
        bl_iwdg_kick();
    }
    HAL_FLASH_Lock();
    return ok;
}

/* ------------------------------------------------------------- metadane ---- */
bool bl_meta_write(uint32_t app_len, uint32_t app_crc32)
{
    FLASH_EraseInitTypeDef e;
    uint32_t perr = 0;
    bool ok;

    HAL_FLASH_Unlock();
    __HAL_FLASH_CLEAR_FLAG(FLASH_FLAG_ALL_ERRORS);

    /* skasuj strone metadanych (idempotentnie — moze byc juz czysta po ERASE) */
    e.TypeErase = FLASH_TYPEERASE_PAGES;
    e.Banks     = FLASH_BANK_1;
    e.NbPages   = 1;
    e.Page      = BL_META_PAGE;
    bl_iwdg_kick();
    if (HAL_FLASHEx_Erase(&e, &perr) != HAL_OK) {
        HAL_FLASH_Lock();
        return false;
    }

    /* bl_meta_t (little-endian): [magic][app_len][app_crc32][reserved] */
    uint64_t dw0 = ((uint64_t)app_len << 32) | (uint64_t)BL_META_MAGIC;
    uint64_t dw1 = ((uint64_t)0xFFFFFFFFu << 32) | (uint64_t)app_crc32;
    ok = (HAL_FLASH_Program(FLASH_TYPEPROGRAM_DOUBLEWORD, BL_META_ADDR,      dw0) == HAL_OK) &&
         (HAL_FLASH_Program(FLASH_TYPEPROGRAM_DOUBLEWORD, BL_META_ADDR + 8u, dw1) == HAL_OK);

    HAL_FLASH_Lock();
    return ok;
}

/* -------------------------------------------------------- walidacja app ---- */
bool bl_app_valid(void)
{
    const bl_meta_t *m = (const bl_meta_t *)BL_META_ADDR;

    if (m->magic != BL_META_MAGIC) {
        return false;
    }
    if (m->app_len == 0u || m->app_len > APP_MAX || (m->app_len % 8u) != 0u) {
        return false;
    }

    /* sanity wektora resetu: SP w SRAM1, PC w obszarze app i kciuk (Thumb) */
    uint32_t sp = *(volatile uint32_t *)APP_BASE;
    uint32_t pc = *(volatile uint32_t *)(APP_BASE + 4u);
    if (sp < 0x20000000u || sp > 0x2000C000u) {
        return false;
    }
    if (pc < APP_BASE || pc >= NVM_BASE || (pc & 1u) == 0u) {
        return false;
    }

#if BL_BOOT_FULL_CRC
    if (bl_crc32((const void *)APP_BASE, m->app_len) != m->app_crc32) {
        return false;
    }
#endif
    return true;
}

/* ------------------------------------------------- wspolne komendy --------- */
uint8_t bl_cmd_erase(uint32_t off, uint32_t len)
{
    (void)off;
    (void)len;       /* v1: kasuje caly slot aplikacji + metadane */
    return bl_flash_erase_app() ? BL_ST_OK : BL_ST_FLASH;
}

uint8_t bl_cmd_verify(uint32_t app_len, uint32_t app_crc32)
{
    if (app_len == 0u || app_len > APP_MAX || (app_len % 8u) != 0u) {
        return BL_ST_BAD_PARAM;
    }
    if (bl_crc32((const void *)APP_BASE, app_len) != app_crc32) {
        return BL_ST_CRC;
    }
    if (!bl_meta_write(app_len, app_crc32)) {
        return BL_ST_FLASH;
    }
    return BL_ST_OK;
}
