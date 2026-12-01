/* USB-CDC controlled PPS source for a Raspberry Pi Pico (RP2040) test stand. */
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#include "hardware/sync.h"
#include "hardware/uart.h"
#include "pico/stdlib.h"

enum {
    PPS_PIN = 2,
    GPS_TX_PIN = 4,
    GPS_BAUD = 9600,
    PPS_HIGH_US = 100000,
    PPS_LOW_US = 900000,
    WEAK_SETTLE_US = 2000,
    DIRECT_READBACK_US = 2,
    OBSERVE_MS = 2200,
    TRACE_LIMIT = 4096,
    TRACE_EVENTS = GPIO_IRQ_EDGE_FALL | GPIO_IRQ_EDGE_RISE,
    GPS_DELAY_US = 150000,
    GPS_LATE_LIMIT_US = 250000
};

enum direct_fault {
    DIRECT_NO_FAULT,
    DIRECT_IDLE_HIGH,
    DIRECT_RISE_LOW,
    DIRECT_HELD_LOW,
    GPS_TX_LEVEL
};

/* Shared only with the alarm IRQ on this core. */
static volatile struct {
    bool armed;
    bool high;
    bool gps;
    bool weak;
    bool direct;
    bool event_was_low;
    bool event_pending;
    bool done;
    uint32_t remaining;
    uint32_t utc_epoch;
    uint32_t event_epoch;
    uint32_t event_tick;
    enum direct_fault fault;
} pulse;

static alarm_id_t alarm_id;
static uint32_t trace_edges[TRACE_LIMIT];
static volatile unsigned trace_count;
static volatile bool trace_truncated;
static uint32_t trace_start;

static void input_pin(uint pin) {
    gpio_init(pin);
    gpio_set_dir(pin, GPIO_IN);
    gpio_disable_pulls(pin);
}

static void stop_outputs(void) {
    uint32_t saved = save_and_disable_interrupts();
    pulse.armed = false;
    pulse.event_pending = false;
    pulse.done = false;
    restore_interrupts(saved);
    if (alarm_id > 0) {
        cancel_alarm(alarm_id);
        alarm_id = 0;
    }
    input_pin(PPS_PIN);
    input_pin(GPS_TX_PIN);
}

static void abort_direct_pulse(enum direct_fault fault) {
    gpio_set_dir(PPS_PIN, GPIO_IN);
    gpio_disable_pulls(PPS_PIN);
    pulse.high = false;
    pulse.armed = false;
    pulse.fault = fault;
    pulse.done = true;
}

static int64_t pulse_alarm(alarm_id_t id, void *unused) {
    (void)id;
    (void)unused;
    if (!pulse.armed) {
        return 0;
    }
    if (pulse.high) {
        if (pulse.weak) {
            gpio_pull_down(PPS_PIN);
        } else if (pulse.direct) {
            gpio_set_dir(PPS_PIN, GPIO_IN);
        } else {
            gpio_put(PPS_PIN, 0);
        }
        pulse.high = false;
        return -PPS_LOW_US;
    }
    if (pulse.remaining == 0) {
        pulse.armed = false;
        pulse.done = true;
        return 0;
    }
    if (pulse.weak) {
        pulse.event_was_low = !gpio_get(PPS_PIN);
        gpio_pull_up(PPS_PIN);
    } else if (pulse.direct) {
        if (gpio_get(PPS_PIN)) {
            abort_direct_pulse(DIRECT_IDLE_HIGH);
            return 0;
        }
        gpio_set_dir(PPS_PIN, GPIO_OUT);
        busy_wait_us_32(DIRECT_READBACK_US);
        if (!gpio_get(PPS_PIN)) {
            abort_direct_pulse(DIRECT_RISE_LOW);
            return 0;
        }
    } else {
        gpio_put(PPS_PIN, 1);
    }
    pulse.high = true;
    pulse.event_tick = time_us_32();
    pulse.event_epoch = pulse.utc_epoch++;
    pulse.event_pending = true;
    pulse.remaining--;
    return -PPS_HIGH_US;
}

static bool check_gps_tx(void) {
    gpio_set_drive_strength(GPS_TX_PIN, GPIO_DRIVE_STRENGTH_2MA);
    gpio_put(GPS_TX_PIN, 1);
    gpio_set_dir(GPS_TX_PIN, GPIO_OUT);
    busy_wait_us_32(DIRECT_READBACK_US);
    bool high = gpio_get(GPS_TX_PIN);
    bool low = false;
    if (high) {
        gpio_put(GPS_TX_PIN, 0);
        busy_wait_us_32(DIRECT_READBACK_US);
        low = !gpio_get(GPS_TX_PIN);
    }
    gpio_set_dir(GPS_TX_PIN, GPIO_IN);
    return high && low;
}

static void send_rmc(uint32_t epoch, uint32_t edge_tick) {
    time_t seconds = (time_t)epoch;
    struct tm utc;
    if (gmtime_r(&seconds, &utc) == NULL) {
        printf("ERR UTC\n");
        return;
    }
    char clock[7], date[7], sentence[90];
    if (!strftime(clock, sizeof clock, "%H%M%S", &utc)
            || !strftime(date, sizeof date, "%d%m%y", &utc)) {
        printf("ERR UTC\n");
        return;
    }
    int len = snprintf(sentence, sizeof sentence, "$GPRMC,%s.00,A,2233.0000,N,11400.0000,E,0.0,0.0,%s,,,A",
                       clock, date);
    if (len < 1 || (size_t)len > sizeof sentence - 6) {
        printf("ERR RMC\n");
        return;
    }
    uint8_t checksum = 0;
    for (int i = 1; i < len; ++i) {
        checksum ^= (uint8_t)sentence[i];
    }
    int tail = snprintf(sentence + len, sizeof sentence - (size_t)len, "*%02X\r\n", (unsigned)checksum);
    if (tail == 5) {
        uint32_t delay_us = time_us_32() - edge_tick;
        uart_write_blocking(uart1, (const uint8_t *)sentence, (size_t)(len + tail));
        uart_tx_wait_blocking(uart1);
        printf("RMC %" PRIu32 " %" PRIu32 " %s", epoch, delay_us, sentence);
    }
}

static void trace_edge(uint gpio, uint32_t events) {
    if (gpio != PPS_PIN) {
        return;
    }
    if (trace_count == TRACE_LIMIT) {
        trace_truncated = true;
        gpio_set_irq_enabled(PPS_PIN, TRACE_EVENTS, false);
        return;
    }
    unsigned level = events == GPIO_IRQ_EDGE_RISE || (events == TRACE_EVENTS && gpio_get(PPS_PIN));
    trace_edges[trace_count++] = ((time_us_32() - trace_start) << 1) | level;
}

static void trace_input(bool pull_down) {
    if (pull_down) {
        gpio_pull_down(PPS_PIN);
        sleep_ms(10);
    }
    unsigned start_level = gpio_get(PPS_PIN);
    trace_count = 0;
    trace_truncated = false;
    trace_start = time_us_32();
    gpio_set_irq_enabled_with_callback(PPS_PIN, TRACE_EVENTS, true, trace_edge);
    sleep_ms(OBSERVE_MS);
    gpio_set_irq_enabled(PPS_PIN, TRACE_EVENTS, false);
    gpio_disable_pulls(PPS_PIN);
    printf("TRACE %u %u %u %u\n", OBSERVE_MS, start_level, trace_count, (unsigned)trace_truncated);
    for (unsigned i = 0; i < trace_count; ++i) {
        printf("T %" PRIu32 " %u\n", trace_edges[i] >> 1, (unsigned)(trace_edges[i] & 1u));
    }
    printf("TRACE_DONE\n");
}

static void handle_command(const char *line) {
    if (!strcmp(line, "PING")) {
        printf("T100-PPS/1 RP2040 GP2=pps GP4=gprmc GPS-GUARD PPS-BIAS TRACE WEAK DIRECT %s\n",
               pulse.armed ? "RUN" : "IDLE");
        return;
    }
    if (!strcmp(line, "STOP")) {
        stop_outputs();
        printf("OK STOP\n");
        return;
    }
    if (pulse.armed || pulse.done) {
        printf("ERR BUSY\n");
        return;
    }
    if (!strcmp(line, "OBSERVE") || !strcmp(line, "OBSERVE GPS")) {
        uint pin = !strcmp(line, "OBSERVE GPS") ? GPS_TX_PIN : PPS_PIN;
        unsigned high = 0, transitions = 0;
        bool last = gpio_get(pin);
        for (unsigned i = 0; i < OBSERVE_MS; ++i) {
            bool now = gpio_get(pin);
            high += now;
            transitions += now != last;
            last = now;
            sleep_ms(1);
        }
        printf("OBS %u %u %u\n", OBSERVE_MS, high, transitions);
        return;
    }
    if (!strcmp(line, "TRACE") || !strcmp(line, "TRACE_DOWN")) {
        trace_input(!strcmp(line, "TRACE_DOWN"));
        return;
    }
    char mode[7], extra;
    unsigned count, delay_ms;
    uint32_t epoch;
    if (sscanf(line, "RUN %6s %u %u %" SCNu32 " %c", mode, &count, &delay_ms, &epoch, &extra) != 4
            || (strcmp(mode, "PPS") && strcmp(mode, "GPS") && strcmp(mode, "WEAK") && strcmp(mode, "DIRECT"))
            || count < 1 || count > 20 || delay_ms < 200 || delay_ms > 5000
            || epoch < 946684800u || epoch > 2145916800u - count) {
        printf("ERR USE RUN PPS|GPS|WEAK|DIRECT count[1..20] delay_ms[200..5000] utc_epoch\n");
        return;
    }
    pulse.weak = !strcmp(mode, "WEAK");
    pulse.gps = !strcmp(mode, "GPS");
    pulse.direct = pulse.gps || !strcmp(mode, "DIRECT");
    pulse.fault = DIRECT_NO_FAULT;
    if (pulse.weak || pulse.direct) {
        if (pulse.gps) {
            gpio_pull_down(PPS_PIN);
            sleep_us(WEAK_SETTLE_US);
        }
        if (gpio_get(PPS_PIN)) {
            gpio_disable_pulls(PPS_PIN);
            printf("ERR GP2_IDLE_HIGH\n");
            return;
        }
        gpio_pull_down(PPS_PIN);
        if (pulse.direct) {
            gpio_set_drive_strength(PPS_PIN, GPIO_DRIVE_STRENGTH_2MA);
            gpio_put(PPS_PIN, 1);
        }
    } else {
        gpio_set_drive_strength(PPS_PIN, GPIO_DRIVE_STRENGTH_4MA);
        gpio_put(PPS_PIN, 0);
        gpio_set_dir(PPS_PIN, GPIO_OUT);
    }
    if (pulse.gps) {
        if (!check_gps_tx()) {
            printf("OK RUN %s %u\n", mode, count);
            abort_direct_pulse(GPS_TX_LEVEL);
            return;
        }
        gpio_set_function(GPS_TX_PIN, GPIO_FUNC_UART);
    }
    pulse.utc_epoch = epoch;
    pulse.remaining = count;
    pulse.high = false;
    pulse.armed = true;
    alarm_id = add_alarm_in_ms(delay_ms, pulse_alarm, NULL, false);
    if (alarm_id <= 0) {
        stop_outputs();
        printf("ERR ALARM\n");
        return;
    }
    printf("OK RUN %s %u\n", mode, count);
}

int main(void) {
    input_pin(PPS_PIN);
    input_pin(GPS_TX_PIN);
    uart_init(uart1, GPS_BAUD);
    uart_set_format(uart1, 8, 1, UART_PARITY_NONE);
    stdio_init_all();
    char line[96];
    size_t used = 0;
    bool overflow = false;
    for (;;) {
        for (unsigned i = 0; i < sizeof line; ++i) {
            int ch = getchar_timeout_us(0);
            if (ch < 0) {
                break;
            }
            if (ch == '\r' || ch == '\n') {
                if (used && !overflow) {
                    line[used] = '\0';
                    handle_command(line);
                }
                if (overflow) {
                    printf("ERR LINE\n");
                }
                used = 0;
                overflow = false;
            } else if (ch >= 0x20 && ch <= 0x7e && used < sizeof line - 1) {
                line[used++] = (char)ch;
            } else {
                overflow = true;
            }
        }
        if (pulse.direct && pulse.armed && pulse.high) {
            uint32_t saved = save_and_disable_interrupts();
            if (pulse.armed && pulse.high && !gpio_get(PPS_PIN)) {
                abort_direct_pulse(DIRECT_HELD_LOW);
            }
            restore_interrupts(saved);
        }
        if (pulse.event_pending) {
            uint32_t saved = save_and_disable_interrupts();
            uint32_t tick = pulse.event_tick;
            uint32_t epoch = pulse.event_epoch;
            bool gps = pulse.gps;
            bool weak = pulse.weak;
            bool was_low = pulse.event_was_low;
            uint32_t elapsed = time_us_32() - tick;
            if ((gps && elapsed < GPS_DELAY_US) || (weak && elapsed < WEAK_SETTLE_US)) {
                restore_interrupts(saved);
            } else {
                pulse.event_pending = false;
                restore_interrupts(saved);
                if (gps && elapsed <= GPS_DELAY_US + GPS_LATE_LIMIT_US) {
                    send_rmc(epoch, tick);
                } else if (gps) {
                    printf("ERR GPS_LATE %" PRIu32 "\n", epoch);
                }
                if (weak) {
                    printf("LEVEL %" PRIu32 " %u %u\n", epoch, (unsigned)was_low,
                           (unsigned)(elapsed < PPS_HIGH_US && gpio_get(PPS_PIN)));
                }
                printf("EDGE %" PRIu32 " %" PRIu32 "\n", epoch, tick);
            }
        }
        if (pulse.done) {
            enum direct_fault fault = pulse.fault;
            stop_outputs();
            if (fault != DIRECT_NO_FAULT) {
                const char *reason = "GP2_ALREADY_HIGH";
                if (fault == DIRECT_RISE_LOW) {
                    reason = "GP2_RISE_STAYED_LOW";
                } else if (fault == DIRECT_HELD_LOW) {
                    reason = "GP2_FELL_WHILE_DRIVEN";
                } else if (fault == GPS_TX_LEVEL) {
                    reason = "GP4_DRIVE_LEVEL";
                }
                printf("FAULT %s\n", reason);
            }
            printf("DONE\n");
        }
        sleep_us(200);
    }
}
