/**
 * @file    bl.h
 * @brief   Wspolny bootloader CAN+UART dla wezlow STM32L432KCU6.
 *
 *  ZRODLO: CanBusCommon/bootloader/ — podmodul. NIE kopiowac do projektow.
 *  Per projekt definiuje sie WYLACZNIE bl_board.h (adres wezla, typ urzadzenia,
 *  opis pinow). Reszta jest wspolna, bo kod jest pin-agnostyczny: makra pinow
 *  (CAN_R_CTRL_Pin, CAN_S_Pin, ...) pochodza z main.h generowanego przez CubeMX.
 *
 *  ===========================================================================
 *   KONTRAKT WIRE v1.0 — ZAMROZONY NA ZAWSZE
 *  ===========================================================================
 *  Bootloader v1.0 pracuje w ZALANYM, NIEOTWIERALNYM egzemplarzu MPSWP. Nie ma
 *  dostepu do SWD, a bootloader nie aktualizuje sam siebie. Ponizsze wartosci
 *  nie moga sie zmienic NIGDY — kazdy host i kazdy przyszly wezel musi z nimi
 *  zostac zgodny:
 *
 *    opcode'y (OBJ)    0x70..0x78
 *    blok transferu    512 B / 64 ramki po 8 B
 *    CRC obrazu        CRC32 zlib/IEEE
 *    CRC bloku         CRC16/CCITT-FALSE
 *    magic SRAM2       0xB00710AD @ 0x10000000
 *    guard BL_OP_GO    0xA5
 *    okno "knock"      250 ms po kazdym zalaczeniu zasilania
 *    mapa pamieci      BL 16 KB @ 0x08000000, META @ 0x08003800,
 *                      APP @ 0x08004000, NVM @ 0x0803F800
 *
 *  Rozszerzenie v1.1 (tylko nowe wezly) wypelnia WOLNE bajty odpowiedzi HELLO
 *  — [3] oraz [6:7] — nie ruszajac zadnego pola v1.0. Host rozpoznaje po
 *  BL_VER_MINOR i ignoruje te bajty przy v1.0.
 *
 *  ===========================================================================
 *   ZASADA NIENARUSZALNA
 *  ===========================================================================
 *  Zadna procedura aktualizacji APLIKACJI nie zapisuje stron flasha 0..7
 *  (bootloader + metadane). To jedyna rzecz, ktora dzieli zalany modul od
 *  nieodwracalnego bricka.
 *
 *  Wejscie w tryb programowania — trzy niezalezne drogi (redundancja odzysku):
 *    1) komenda ENTER_BOOTLOADER z aplikacji -> magic w SRAM2 -> miekki reset,
 *    2) okno "knock" przy starcie (host wysyla BL_OP_HELLO) — dziala takze gdy
 *       aplikacja jest uszkodzona,
 *    3) brak waznej aplikacji (zla CRC/metadane) -> BL zostaje w trybie
 *       programowania w nieskonczonosc.
 *  Przerwana aktualizacja aplikacji NIE jest w stanie zablokowac wezla.
 */
#ifndef BL_H
#define BL_H

#include "main.h"          /* HAL + makra pinow z CubeMX */
#include "bl_board.h"      /* per projekt: BL_NODE_ID, BL_DEVICE_TYPE */
#include <stdint.h>
#include <stdbool.h>

/* ------------------------------------------------------------------ wersja - */
#define BL_VER_MAJOR  1u
#ifndef BL_VER_MINOR
#define BL_VER_MINOR  1u   /* 0 = wire v1.0 (zalany MPSWP); 1 = + pola HELLO */
#endif

/* --------------------------------------------------------- mapa pamieci ---- */
#define BL_FLASH_PAGE   2048u
#define BL_BASE         0x08000000u
#define BL_META_ADDR    0x08003800u           /* strona 7  - metadane aplikacji */
#define APP_BASE        0x08004000u           /* strona 8  - poczatek aplikacji */
#define NVM_BASE        0x0803F800u           /* strona 127 - NVM aplikacji      */
#define APP_MAX         (NVM_BASE - APP_BASE) /* 0x3B800 = 243712 B              */
#define BL_META_PAGE    7u
#define APP_FIRST_PAGE  8u
#define APP_LAST_PAGE   126u

/* --- zadanie wejscia w BL z aplikacji: slowo w SRAM2 (BL startup nie rusza
 *     SRAM2, wiec przezywa miekki reset). Czytane TYLKO po software-reset. ---- */
#define BL_BOOT_REQ_ADDR   0x10000000u
#define BL_BOOT_REQ_MAGIC  0xB00710ADu

/* --------------------------------------- naglowek metadanych aplikacji ----- */
#define BL_META_MAGIC  0x314D4C42u            /* "BLM1" */
typedef struct {
    uint32_t magic;
    uint32_t app_len;
    uint32_t app_crc32;
    uint32_t reserved;
} bl_meta_t;

/* ----------------------------------------- adresacja CAN (29-bit ext id) ---- */
#define BL_FUNC_SHIFT 24u
#define BL_NODE_SHIFT 16u
#define BL_OBJ_SHIFT  8u
#define BL_ARG_SHIFT  0u
#define BL_FUNC_REQUEST   0x08u
#define BL_FUNC_RESPONSE  0x09u
#define BL_NODE_BROADCAST 0xFFu
/* BL_NODE_ID pochodzi z bl_board.h — jest WKOMPILOWANY w obraz i niezalezny
 * od NODE_ID aplikacji. Dla zalanego MPSWP wynosi 0x01 i jest niezmienialny. */

#define BL_ID(func, node, obj, arg)                                     \
    ( ((uint32_t)(func) << BL_FUNC_SHIFT) | ((uint32_t)(node) << BL_NODE_SHIFT) | \
      ((uint32_t)(obj)  << BL_OBJ_SHIFT)  | ((uint32_t)(arg)) )
#define BL_ID_FUNC(id) (((uint32_t)(id) >> BL_FUNC_SHIFT) & 0x1Fu)
#define BL_ID_NODE(id) (((uint32_t)(id) >> BL_NODE_SHIFT) & 0xFFu)
#define BL_ID_OBJ(id)  (((uint32_t)(id) >> BL_OBJ_SHIFT)  & 0xFFu)
#define BL_ID_ARG(id)  ((uint32_t)(id) & 0xFFu)

/* ----------------------------------- opcode'y bootloadera (pole OBJ) -------- */
/* Zakres 0x70..0x7F jest zarezerwowany globalnie w
 * CanBusCommon/protocol/registry/opcode_ranges.yaml — walidator nie przepusci
 * opcode'u aplikacji, ktory by tu wszedl. */
enum {
    BL_OP_HELLO      = 0x70u,  /* handshake + knock */
    BL_OP_ERASE      = 0x71u,  /* skasuj slot aplikacji + metadane */
    BL_OP_PROG_START = 0x72u,  /* CAN: rozpocznij blok (off u32, len u16) */
    BL_OP_PROG_DATA  = 0x73u,  /* CAN: 8 B danych, ARG = seq */
    BL_OP_PROG_END   = 0x74u,  /* CAN: koniec bloku + crc16 -> program */
    BL_OP_VERIFY     = 0x75u,  /* app_len u32 + app_crc32 u32 -> zapis metadanych */
    BL_OP_GO         = 0x76u,  /* skok do aplikacji (data[0]=0xA5) */
    BL_OP_PROG_BLOCK = 0x78u,  /* UART: caly blok w jednej ramce (off,len,dane) */
};
#define BL_OP_FIRST 0x70u
#define BL_OP_LAST  0x78u

/* ----------------------------------- kody statusu (jak protocol + BL) ------ */
enum {
    BL_ST_OK        = 0x00u,
    BL_ST_BAD_PARAM = 0x02u,
    BL_ST_RANGE     = 0x03u,
    BL_ST_CRC       = 0x09u,
    BL_ST_FLASH     = 0x20u,
    BL_ST_SEQ       = 0x21u,  /* brakujaca ramka w bloku (NAK) */
    BL_ST_STATE     = 0x22u,
    BL_ST_NOAPP     = 0x24u,
};

/* -------------------------------------------- parametry transferu ---------- */
#define BL_BLOCK_SIZE    512u
#define BL_BLOCK_FRAMES  (BL_BLOCK_SIZE / 8u)   /* 64 */
#define BL_KNOCK_MS      250u
#define BL_GO_GUARD      0xA5u

/* --------------------------- uklad odpowiedzi BL_OP_HELLO (8 B) ------------ */
/*  [0] ver_major   [1] ver_minor   [2] app_valid   [3] node_id      (v1.1)
 *  [4:5] block_size u16 LE         [6:7] device_type u16 LE         (v1.1)
 *  Host przy ver_minor == 0 ignoruje [3] i [6:7] — tak zachowuje sie zalany
 *  MPSWP, ktory zwraca tam zera. */
#define BL_HELLO_OFF_VER_MAJOR   0u
#define BL_HELLO_OFF_VER_MINOR   1u
#define BL_HELLO_OFF_APP_VALID   2u
#define BL_HELLO_OFF_NODE_ID     3u
#define BL_HELLO_OFF_BLOCK_SIZE  4u
#define BL_HELLO_OFF_DEVICE_TYPE 6u

/* --------------------------- uklad odpowiedzi HELLO po UART ---------------- */
/*  UWAGA: NIE jest to ten sam uklad co po CAN — wszystko jest przesuniete o
 *  jeden bajt, bo [0] to echo opcode'u (ramka UART nie niesie opcode'u w ID).
 *  Pomylenie tych dwoch zestawow offsetow daje przesuniete o bajt odczyty,
 *  ktore wygladaja jak poprawne dane — dlatego maja osobne nazwy.
 *
 *  Ramka UART jest dlugosciowa, wiec v1.1 moze ja WYDLUZYC bez lamania hosta
 *  czytajacego wg v1.0 (czyta swoje 8 B i ignoruje reszte). */
#define BL_HELLO_U_OFF_OPCODE      0u
#define BL_HELLO_U_OFF_VER_MAJOR   1u
#define BL_HELLO_U_OFF_VER_MINOR   2u
#define BL_HELLO_U_OFF_APP_VALID   3u
#define BL_HELLO_U_OFF_BLOCK_SIZE  4u
#define BL_HELLO_U_OFF_DEVICE_TYPE 6u
#define BL_HELLO_U_OFF_NODE_ID     8u
#define BL_HELLO_U_LEN_V10         8u
#define BL_HELLO_U_LEN_V11         9u

/* pelny CRC aplikacji przy KAZDYM starcie (kosztuje ~0.3 s). Domyslnie 0 — boot
 * polega na fladze waznosci w metadanych + sanity wektora resetu. */
#ifndef BL_BOOT_FULL_CRC
#define BL_BOOT_FULL_CRC 0
#endif

/* ============================================================== API ======== */
/* punkt wejscia — wolany z main() w USER CODE 2, nigdy nie wraca */
void bl_core_run(CAN_HandleTypeDef *hcan, UART_HandleTypeDef *huart);

/* flash / crc / metadane (bl_flash.c) */
void     bl_crc_init(void);
uint32_t bl_crc32(const void *data, uint32_t len);     /* zlib/IEEE — jak zlib.crc32 */
uint16_t bl_crc16(const void *data, uint32_t len);     /* CRC-16/CCITT-FALSE */
bool     bl_flash_erase_app(void);
bool     bl_flash_program(uint32_t app_off, const uint8_t *data, uint32_t len);
bool     bl_meta_write(uint32_t app_len, uint32_t app_crc32);
bool     bl_app_valid(void);

/* wspolne komendy (zwracaja kod statusu BL_ST_*) */
uint8_t  bl_cmd_erase(uint32_t off, uint32_t len);
uint8_t  bl_cmd_verify(uint32_t app_len, uint32_t app_crc32);

/* sterowanie (bl_core.c) */
void     bl_iwdg_kick(void);
void     bl_jump_to_app(void);                         /* nie wraca jesli app ok */

/* transporty — zwracaja true gdy obsluzyly kompletna komende BL */
void     bl_can_setup(CAN_HandleTypeDef *hcan);
bool     bl_can_poll(void);
void     bl_uart_setup(UART_HandleTypeDef *huart);
bool     bl_uart_poll(void);

#endif /* BL_H */
