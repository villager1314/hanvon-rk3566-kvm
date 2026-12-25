CC = aarch64-linux-gnu-gcc
all: api empty run
%: %.S
	$(CC) -nostdlib -static -Wl,-z,noexecstack -Wl,-e,_start -o $@ $<
