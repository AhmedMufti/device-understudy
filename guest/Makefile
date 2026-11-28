QCC=qcc -Vgcc_ntox86_64
CFLAGS=-O2 -Wall -Wextra -std=gnu11
BUILD=build

.PHONY: all clean
all: $(BUILD)/ref_device $(BUILD)/table_server

$(BUILD):
	mkdir -p $@

$(BUILD)/%.o: %.c | $(BUILD)
	$(QCC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@

$(BUILD)/server.o: model.h device.h
$(BUILD)/ref_device.o $(BUILD)/table_server.o: model.h

$(BUILD)/ref_device: $(BUILD)/ref_device.o $(BUILD)/server.o
	$(QCC) $(LDFLAGS) $^ -o $@

$(BUILD)/table_server: $(BUILD)/table_server.o $(BUILD)/server.o
	$(QCC) $(LDFLAGS) $^ -lcrypto -o $@

clean:
	rm -rf $(BUILD)
