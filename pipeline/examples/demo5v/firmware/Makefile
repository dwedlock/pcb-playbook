# demo5v firmware. Needs arm-none-eabi-gcc (Arm GNU Toolchain), make, python 3 and git.
#   python fetch_deps.py     (once: TinyUSB and the CMSIS headers, pinned)
#   make                     build/demo5v_fw.bin, .hex, .elf
#   make test                the board arithmetic, on this PC (gcc)
DEPS    := deps
TUSB    := $(DEPS)/tinyusb/src
BUILD   := build
NAME    := demo5v_fw
CROSS   ?= arm-none-eabi-
CC      := $(CROSS)gcc
OBJCOPY := $(CROSS)objcopy
SIZE    := $(CROSS)size
PYTHON  ?= python3

CPU     := -mcpu=cortex-m0 -mthumb
CFLAGS  := $(CPU) -Os -g3 -std=gnu11 -Wall -Wextra -Wno-unused-parameter -ffunction-sections -fdata-sections \
           -fno-common -ffile-prefix-map=$(CURDIR)/= -fdebug-prefix-map=$(CURDIR)=. -DSTM32F072xB -DCFG_TUSB_MCU=OPT_MCU_STM32F0 \
           -Isrc -I$(TUSB) -I$(DEPS)/cmsis_device_f0/Include -I$(DEPS)/CMSIS_5/CMSIS/Core/Include
LDFLAGS := $(CPU) -Tstm32f072cb.ld -nostartfiles -Wl,--gc-sections -Wl,-Map=$(BUILD)/$(NAME).map \
           --specs=nano.specs --specs=nosys.specs

APP_SRC := src/main.c src/hw.c src/model.c src/supply.c src/console.c src/selftest.c src/cal.c \
           src/usb_descriptors.c src/startup.c
TUSB_SRC := $(TUSB)/tusb.c $(TUSB)/common/tusb_fifo.c $(TUSB)/device/usbd.c $(TUSB)/class/cdc/cdc_device.c \
            $(TUSB)/portable/st/stm32_fsdev/dcd_stm32_fsdev.c $(TUSB)/portable/st/stm32_fsdev/fsdev_common.c
OBJ := $(patsubst %.c,$(BUILD)/%.o,$(APP_SRC) $(TUSB_SRC))

all: $(BUILD)/$(NAME).bin

$(BUILD)/%.o: %.c
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@

# TinyUSB is not ours: build it without our warning flags' noise
$(BUILD)/$(DEPS)/%.o: CFLAGS += -Wno-sign-compare -Wno-unused-function

$(BUILD)/$(NAME).elf: $(OBJ) stm32f072cb.ld
	$(CC) $(LDFLAGS) $(OBJ) -lm -o $@
	$(SIZE) $@

$(BUILD)/$(NAME).bin: $(BUILD)/$(NAME).elf tools/add_crc.py
	$(OBJCOPY) -O binary $< $@
	$(PYTHON) tools/add_crc.py $@ $(BUILD)/crc.bin
	$(OBJCOPY) --update-section .fw_crc=$(BUILD)/crc.bin $<
	$(OBJCOPY) -O ihex $< $(BUILD)/$(NAME).hex
	$(OBJCOPY) -O binary $< $(BUILD)/check.bin && cmp $(BUILD)/check.bin $@ && rm $(BUILD)/check.bin

test:
	@mkdir -p $(BUILD)
	gcc -std=c11 -Wall -Wextra -O1 -Isrc pc_tests/test_model.c src/model.c -lm -o $(BUILD)/test_model
	./$(BUILD)/test_model

clean:
	rm -rf $(BUILD)

.PHONY: all test clean
