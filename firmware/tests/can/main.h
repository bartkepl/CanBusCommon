/* Atrapa HAL STM32 dla testu wsc_can na PC (tools/test_firmware.py).
 * Tylko to, czego uzywa wsc_can.c; zachowanie skrzynek i ESR sterowane z testu. */
#ifndef FAKE_MAIN_H
#define FAKE_MAIN_H
#include <stdint.h>

typedef enum { HAL_OK = 0, HAL_ERROR = 1 } HAL_StatusTypeDef;
#define ENABLE  1u
#define DISABLE 0u

typedef struct { volatile uint32_t ESR; } CAN_TypeDef;
typedef struct { CAN_TypeDef *Instance; } CAN_HandleTypeDef;

typedef struct {
    uint32_t FilterIdHigh, FilterIdLow, FilterMaskIdHigh, FilterMaskIdLow;
    uint32_t FilterFIFOAssignment, FilterBank, FilterMode, FilterScale;
    uint32_t FilterActivation, SlaveStartFilterBank;
} CAN_FilterTypeDef;
typedef struct {
    uint32_t StdId, ExtId, IDE, RTR, DLC, TransmitGlobalTime;
} CAN_TxHeaderTypeDef;
typedef struct {
    uint32_t StdId, ExtId, IDE, RTR, DLC, Timestamp, FilterMatchIndex;
} CAN_RxHeaderTypeDef;

#define CAN_ID_EXT              0x4u
#define CAN_RTR_DATA            0x0u
#define CAN_FILTERMODE_IDMASK   0x0u
#define CAN_FILTERSCALE_32BIT   0x1u
#define CAN_RX_FIFO0            0x0u
#define CAN_IT_RX_FIFO0_MSG_PENDING 0x2u
#define CAN_IT_TX_MAILBOX_EMPTY 0x1u
#define CAN_TX_MAILBOX0         0x1u
#define CAN_TX_MAILBOX1         0x2u
#define CAN_TX_MAILBOX2         0x4u
#define CAN_ESR_EPVF            0x2u
#define CAN_ESR_BOFF            0x4u
#define CAN_ESR_LEC_Pos         4u
#define CAN_ESR_LEC             (0x7u << CAN_ESR_LEC_Pos)

uint32_t HAL_GetTick(void);
HAL_StatusTypeDef HAL_CAN_ConfigFilter(CAN_HandleTypeDef *h, const CAN_FilterTypeDef *f);
HAL_StatusTypeDef HAL_CAN_Start(CAN_HandleTypeDef *h);
HAL_StatusTypeDef HAL_CAN_Stop(CAN_HandleTypeDef *h);
HAL_StatusTypeDef HAL_CAN_ActivateNotification(CAN_HandleTypeDef *h, uint32_t it);
uint32_t HAL_CAN_GetTxMailboxesFreeLevel(CAN_HandleTypeDef *h);
HAL_StatusTypeDef HAL_CAN_AddTxMessage(CAN_HandleTypeDef *h, const CAN_TxHeaderTypeDef *th,
                                       const uint8_t *d, uint32_t *mb);
HAL_StatusTypeDef HAL_CAN_AbortTxRequest(CAN_HandleTypeDef *h, uint32_t mbs);
uint32_t HAL_CAN_GetRxFifoFillLevel(CAN_HandleTypeDef *h, uint32_t fifo);
HAL_StatusTypeDef HAL_CAN_GetRxMessage(CAN_HandleTypeDef *h, uint32_t fifo,
                                       CAN_RxHeaderTypeDef *rh, uint8_t *d);
#endif
