# Baffa-1 - emulador fiel ao esquematico
#   make              -> build/baffa1emu          (U_ESCAPE_1 desabilitado, como na placa)
#   make ESCAPE1=1    -> build-esc1/baffa1emu     (U_ESCAPE_1 ligado como no desenho)
#   make test         -> teste do 74181 + boot da BIOS/kernel
CXX ?= g++
CXXFLAGS ?= -O2 -std=c++17 -Wall -Wextra
ESCAPE1 ?= 0
ifeq ($(ESCAPE1),0)
BUILD = build
else
BUILD = build-esc1
endif
DEFS = -DBAFFA1_ENABLE_U_ESCAPE_1=$(ESCAPE1)
INC = -Iinclude
SRC = src/microword.cpp src/controller_board.cpp src/alu_board.cpp src/register_board.cpp \
      src/memory_board.cpp src/intclk_board.cpp src/devices.cpp src/machine.cpp
OBJ = $(patsubst src/%.cpp,$(BUILD)/%.o,$(SRC))

ifeq ($(OS),Windows_NT)
EXE = .exe
endif

all: $(BUILD)/baffa1emu$(EXE)

$(BUILD)/%.o: src/%.cpp include/baffa1/*.h | $(BUILD)
	$(CXX) $(CXXFLAGS) $(DEFS) $(INC) -c $< -o $@

$(BUILD)/console.o: src/console.cpp src/console.h | $(BUILD)
	$(CXX) $(CXXFLAGS) -c $< -o $@

$(BUILD)/baffa1emu$(EXE): $(OBJ) $(BUILD)/console.o src/main.cpp
	$(CXX) $(CXXFLAGS) $(DEFS) $(INC) src/main.cpp $(OBJ) $(BUILD)/console.o -o $@

$(BUILD)/test_alu$(EXE): tests/test_alu.cpp include/baffa1/ttl.h | $(BUILD)
	$(CXX) $(CXXFLAGS) $(INC) $< -o $@

test: $(BUILD)/baffa1emu$(EXE) $(BUILD)/test_alu$(EXE)
	./$(BUILD)/test_alu$(EXE)
	BIN=$(BUILD)/baffa1emu$(EXE) sh tests/boot_test.sh

disk: $(BUILD)/baffa1emu$(EXE)
	./$(BUILD)/baffa1emu$(EXE) --mkdisk sw/data.dsk sw/boot.obj@0 sw/kernel.obj@1

$(BUILD):
	mkdir -p $(BUILD)

clean:
	rm -rf build build-esc1

.PHONY: all test disk clean
