QCC=qcc -Vgcc_ntox86_64
CFLAGS=-O2 -Wall -Wextra -std=gnu11
BUILD=build

.PHONY: all clean
all: $(BUILD)/ref_device $(BUILD)/table_server $(BUILD)/client $(BUILD)/probe

.PHONY: pty
pty: $(addprefix $(BUILD)/,pty_pair pty_client pty_table fifo_pair ser_pair)

$(BUILD)/pty_%: pty_%.c | $(BUILD)
	$(QCC) $(CPPFLAGS) $(CFLAGS) $< $(LDFLAGS) -o $@

$(BUILD)/fifo_pair $(BUILD)/ser_pair: $(BUILD)/%: %.c | $(BUILD)
	$(QCC) $(CPPFLAGS) $(CFLAGS) $< $(LDFLAGS) -o $@

$(BUILD):
	mkdir -p $@

$(BUILD)/%.o: %.c | $(BUILD)
	$(QCC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@

$(BUILD)/server.o: model.h device.h
$(BUILD)/ref_device.o $(BUILD)/table_server.o: model.h
$(BUILD)/client.o $(BUILD)/probe.o $(BUILD)/bench_io.o: bench_io.h device.h

$(BUILD)/ref_device: $(BUILD)/ref_device.o $(BUILD)/server.o
	$(QCC) $(LDFLAGS) $^ -o $@

$(BUILD)/table_server: $(BUILD)/table_server.o $(BUILD)/server.o
	$(QCC) $(LDFLAGS) $^ -lcrypto -o $@

$(BUILD)/client: $(BUILD)/client.o $(BUILD)/bench_io.o
	$(QCC) $(LDFLAGS) $^ -o $@

$(BUILD)/probe: $(BUILD)/probe.o $(BUILD)/bench_io.o
	$(QCC) $(LDFLAGS) $^ -o $@

clean:
	rm -rf $(BUILD)
