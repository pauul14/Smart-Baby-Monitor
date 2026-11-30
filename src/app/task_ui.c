/*
 * task_ui.c - local indication: buzzer pattern and LEDs every 20 ms, LCD every 500 ms.
 *   blue LED : 1 Hz heartbeat in NORMAL; off otherwise
 *   red LED  : steady in ALERT, blinking 2 Hz in FAULT
 *   buzzer   : pattern of the highest-priority un-acknowledged alarm (bm_buzz_level),
 *              gated by the test-image mute (g_buzzer_muted)
 * LCD (240x240, same calm palette as the Android app): soft-grey background, header with page
 * indicator, key instructions first, a tinted rounded status card (state + MUTED/SOUND chip) and a
 * white rounded content card. Pages (LEFT/RIGHT keys): 1 room, 2 sensors & audio, 3 events & network.
 * Shows "STALE"/"FAULT"/"--" instead of numbers when a value is not current.
 * Drawing uses only lcd_fill_rect/lcd_text (no frame buffer); a page change refills the content card only.
 */
#include "app.h"
#include "board_io.h"
#include "bsp.h"
#include "bm_lcd.h"
#include "mini_printf.h"
#include <string.h>

/* RGB565 palette = Android DARK theme (android/app/src/main/res/values-night/colors.xml, charcoal/mint),
 * rounded to 5-6-5 bits. WCAG contrast of the quantised pairs actually drawn (docs/hardware/lcd_dark_palette.md):
 * text 12.7-15.2:1, secondary 6.9-8.2:1, accent 8.8-11.7:1, ok 7.3-8.1:1, warn 7.1-7.9:1, alert red 5.7-6.4:1. */
#define UI_BG        0x18E4u   /* #171C20 bg */
#define UI_CARD      0x2166u   /* #232B30 card */
#define UI_TEXT      0xEF9Du   /* #F1F4F2 text_primary */
#define UI_SECOND    0xADB6u   /* #AAB6B5 text_secondary */
#define UI_LINE      0x31E8u   /* #313B41 hairline */
#define UI_ACCENT    0xB6F9u   /* #B7DDCF accent (mint) */
#define UI_ACC_TINT  0x29A6u   /* #26352F accent_tint */
#define UI_OK        0x8E95u   /* #8FD3A9 ok */
#define UI_OK_TINT   0x29A6u   /* #26352F ok_tint */
#define UI_WARN      0xEDADu   /* #F2B66D warn */
#define UI_WARN_TINT 0x3984u   /* #3A3123 warn_tint */
#define UI_BAD       0xFC70u   /* #FF8F87 danger */
#define UI_BAD_TINT  0x3925u   /* #3D2629 danger_tint */

/* geometry (font cell = 6*scale x 8*scale) */
#define CARD_X   8
#define CARD_W   224
#define ST_Y     40            /* status card */
#define ST_H     34
#define CT_Y     80            /* content card */
#define CT_H     142
#define ROW_Y0   (CT_Y + 22)
#define ROW_H    24
#define VAL_X    104           /* values: scale 2, 10 cols -> ends at 224 (card edge 232) */
#define VAL_COLS 10

static unsigned isqrt_u(unsigned v)
{
    unsigned r = 0;
    while ((r + 1u) * (r + 1u) <= v) r++;
    return r;
}

/* Filled rounded rectangle from horizontal spans (2r+1 fills). */
static void fill_round_rect(int x, int y, int w, int h, int r, uint16_t c)
{
    for (int i = 0; i < r; i++) {
        unsigned dy = (unsigned)(2 * (r - i) - 1);
        int half = (int)isqrt_u((unsigned)(4 * r * r) - dy * dy) / 2;
        int inset = r - half;
        lcd_fill_rect(x + inset, y + i, w - 2 * inset, 1, c);
        lcd_fill_rect(x + inset, y + h - 1 - i, w - 2 * inset, 1, c);
    }
    lcd_fill_rect(x, y + r, w, h - 2 * r, c);
}

static const char *qtxt(uint8_t q) { return q == BM_Q_FAULT ? "FAULT" : q == BM_Q_STALE ? "STALE" : "--"; }

/* LED identification (open item docs/hardware/indicator_identification.md): each GPIO is
 * driven alone for 4 s and logged, so the operator can name the physical LED/colour per
 * pin. Runs at boot and on request (LEFT+RIGHT held together). Buzzer off meanwhile. */
volatile bool g_led_test_req;
#ifdef BM_BUZZER_MUTE_DEFAULT
volatile bool g_buzzer_muted = true;      /* boots muted in test images */
#define KEY_HINT "L/R page DN ack UP test L+DN mute"
#else
volatile bool g_buzzer_muted = false;     /* never set in product images */
#define KEY_HINT "L/R page  DOWN ack  UP test"
#endif

static const char *pattern_name(bm_buzz_pattern_t p)
{
    switch (p) {
    case BM_BUZ_CRY: return "cry";
    case BM_BUZ_FAULT: return "fault";
    case BM_BUZ_ENV: return "env";
    case BM_BUZ_PLACEMENT: return "placement";
    default: return "off";
    }
}

static void draw_frame(void)
{
    lcd_clear(UI_BG);
    lcd_text(10, 6, "Baby Monitor", 2, UI_TEXT, UI_BG);
    lcd_text(10, 27, KEY_HINT, 1, UI_ACCENT, UI_BG);                 /* key/action instructions first */
    lcd_text(24, 229, "Prototype - not a medical device", 1, UI_SECOND, UI_BG);
}

static void led_identification(bool lcd_ok, const char *trigger)
{
    static const struct { const char *name; bool r, b; } phases[] = {
        {"PF12_GPIO_LED_R_low_only", true, false}, {"PF11_GPIO_LED_B_low_only", false, true}, {"both_off", false, false}};
    buzzer_set(false);
    if (lcd_ok) fill_round_rect(30, 96, 180, 48, 12, UI_ACC_TINT);
    for (unsigned i = 0; i < sizeof phases / sizeof phases[0]; i++) {
        led_set(LED_RED, phases[i].r);
        led_set(LED_YELLOW, phases[i].b);
        bm_log("#LEDTEST,phase=%u,%s,trigger=%s", i + 1, phases[i].name, trigger);
        if (lcd_ok) {
            char msg[24];
            sig_snprintf(msg, sizeof msg, "LED TEST %u/3", i + 1);
            lcd_text_field(48, 112, msg, 12, 2, UI_ACCENT, UI_ACC_TINT);
        }
        vTaskDelay(pdMS_TO_TICKS(4000));
    }
}

/* ---- content card ---- */
static void card_rows(uint8_t page)
{
    static const char *const titles[3] = {"ROOM", "SENSORS & AUDIO", "EVENTS & NETWORK"};
    static const char *const labels[3][5] = {
        {"Crying", "Temperature", "Humidity", "Light", "Network"},
        {"P(cry)", "Audio", "Cover (prox)", "Tilt", NULL},
        {"Events", "Queued", "Network", "Last event", NULL}};
    fill_round_rect(CARD_X, CT_Y, CARD_W, CT_H, 12, UI_CARD);
    lcd_text(18, CT_Y + 8, titles[page], 1, UI_SECOND, UI_CARD);
    for (int r = 0; r < 5 && labels[page][r]; r++) {
        int y = ROW_Y0 + r * ROW_H;
        if (r > 0) lcd_fill_rect(18, y - 1, CARD_W - 20, 1, UI_LINE);
        lcd_text(18, y + 8, labels[page][r], 1, UI_SECOND, UI_CARD);
    }
}

static void val(int row, const char *s, uint16_t fg)
{
    lcd_text_field(VAL_X, ROW_Y0 + row * ROW_H + 4, s, VAL_COLS, 2, fg, UI_CARD);
}

static void q_value(int row, uint8_t q, const char *ok_text)
{
    if (q == BM_Q_OK) val(row, ok_text, UI_TEXT);
    else val(row, qtxt(q), q == BM_Q_FAULT || q == BM_Q_STALE ? UI_WARN : UI_SECOND);
}

void task_ui(void *arg)
{
    (void)arg;
    lcd_info_t li;
    bool lcd_ok = lcd_init(&li);
    bm_log("#LCD,ok=%d,id=0x%04x", lcd_ok ? 1 : 0, li.id);
    if (lcd_ok) {
        lcd_backlight(true);
        draw_frame();
    }
    led_identification(lcd_ok, "boot");
    TickType_t wake = xTaskGetTickCount();
    uint32_t n = 0, prev_us = bm_time_us();
    uint8_t last_page = 0xFF;
    int last_kind = -1;                        /* 0 normal, 1 alert, 2 fault */
    bool frame_dirty = true;
    bm_buzz_pattern_t last_pat = BM_BUZ_OFF;
    bool last_muted = g_buzzer_muted;
    bm_log("#BUZ,pattern=off,muted=%d,t=%lu", last_muted ? 1 : 0, (unsigned long)bm_time_ms());
    for (;;) {
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(20));
        if (g_led_test_req) {
            g_led_test_req = false;
            led_identification(lcd_ok, "keys");
            wake = xTaskGetTickCount();
            prev_us = bm_time_us();
            frame_dirty = true;
        }
        uint32_t t_us = bm_time_us(), now = bm_time_ms();
        uint32_t period = t_us - prev_us;
        prev_us = t_us;
        if (n > 5 && period > g_t_ui.period_max_us) g_t_ui.period_max_us = period;
        app_state_t st;
        xSemaphoreTake(g_state_mtx, portMAX_DELAY);
        st = g_state;
        xSemaphoreGive(g_state_mtx);

        bool muted = g_buzzer_muted;
        if (st.pattern != last_pat || muted != last_muted) {   /* would-be buzzer state, logged even when muted */
            bm_log("#BUZ,pattern=%s,muted=%d,t=%lu", pattern_name(st.pattern), muted ? 1 : 0, (unsigned long)now);
            last_pat = st.pattern;
            last_muted = muted;
        }
        buzzer_set(!muted && bm_buzz_level(st.pattern, now));
        bool fault = strcmp(st.state, "fault") == 0, alert = strcmp(st.state, "alert") == 0;
        led_set(LED_RED, alert || (fault && (now % 500u) < 250u));
        led_set(LED_YELLOW, !alert && !fault && (now % 1000u) < 100u);

        if (lcd_ok && n % 25u == 0u) {
            char v[24];
            uint8_t page = (uint8_t)(st.page % 3u);
            int kind = fault ? 2 : alert ? 1 : 0;
            if (frame_dirty) {
                draw_frame();
                frame_dirty = false;
                last_page = 0xFF;
                last_kind = -1;
            }
            static const uint16_t tint[3] = {UI_OK_TINT, UI_BAD_TINT, UI_WARN_TINT};   /* normal, alert, fault */
            static const uint16_t ink[3] = {UI_OK, UI_BAD, UI_WARN};
            if (kind != last_kind) {
                fill_round_rect(CARD_X, ST_Y, CARD_W, ST_H, 10, tint[kind]);
                last_kind = kind;
            }
            if (page != last_page) {
                card_rows(page);
                sig_snprintf(v, sizeof v, "%u/3", (unsigned)page + 1u);
                lcd_text(214, 10, v, 1, UI_SECOND, UI_BG);
                last_page = page;
            }
            uint16_t bg = tint[kind];                                   /* matches the status card fill */
            lcd_text_field(18, ST_Y + 9, fault ? "FAULT" : alert ? "ALERT" : "NORMAL", 7, 2, ink[kind], bg);
            /* chip: mute indication has priority; SOUND only when the buzzer really sounds */
            const char *chip = muted ? (st.any_sounding ? "MUTED (ALARM)" : "BUZZER MUTED")
                                     : (st.any_sounding ? "SOUND" : "");
            lcd_text_field(140, ST_Y + 13, chip, 14, 1, muted ? UI_WARN : UI_BAD, bg);

            if (page == 0) {
                const env_msg_t *e = &st.env;
                if (st.cry_active) val(0, "CRYING?", UI_BAD);
                else val(0, st.audio_ok ? "quiet" : "NO AUDIO", st.audio_ok ? UI_TEXT : UI_WARN);
                sig_snprintf(v, sizeof v, "%.1f C", (double)e->temp_c);
                q_value(1, e->q_temp, v);
                sig_snprintf(v, sizeof v, "%.0f %%", (double)e->rh_pct);
                q_value(2, e->q_rh, v);
                sig_snprintf(v, sizeof v, "%.0f lx", (double)e->lux);
                q_value(3, e->q_light, v);
                val(4, st.net_up ? "online" : "OFFLINE", st.net_up ? UI_OK : UI_WARN);
            } else if (page == 1) {
                sig_snprintf(v, sizeof v, "%.2f", (double)st.cry_prob);
                val(0, v, UI_TEXT);
                val(1, st.audio_ok ? "ok" : "FAULT", st.audio_ok ? UI_TEXT : UI_WARN);
                sig_snprintf(v, sizeof v, "%u", (unsigned)st.env.prox);
                q_value(2, st.env.q_prox, v);
                sig_snprintf(v, sizeof v, "%.0f deg", (double)st.env.tilt_deg);
                q_value(3, st.env.q_imu, v);
            } else {
                sig_snprintf(v, sizeof v, "%lu", (unsigned long)st.events_total);
                val(0, v, UI_TEXT);
                sig_snprintf(v, sizeof v, "%lu", (unsigned long)(g_evq.count));
                val(1, v, UI_TEXT);
                val(2, st.net_up ? "online" : "OFFLINE", st.net_up ? UI_OK : UI_WARN);
                /* last event text can be up to 23 chars: small font on its own line under the label */
                lcd_text_field(18, ROW_Y0 + 3 * ROW_H + 20, st.last_event, 33, 1, UI_TEXT, UI_CARD);
            }
        }
        uint32_t work = bm_time_us() - t_us;
        if (work > g_t_ui.work_max_us) g_t_ui.work_max_us = work;
        g_t_ui.loops++;
        n++;
    }
}
