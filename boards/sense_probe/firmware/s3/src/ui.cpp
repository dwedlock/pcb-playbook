// Screen (ST7789 on the shared SPI, reset by the expander), buttons, status LED, and asking the user.
#include <SPI.h>
#include <stdarg.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>
#include "bringup.h"

static Adafruit_ST7789 tft(&SPI, PIN_LCD_CS_N, PIN_LCD_DC, -1);
bool g_lcd_up = false;

bool button_down(int pin) { return digitalRead(pin) == LOW; }

static void lcd_text(int y, int h, uint16_t bg, uint16_t fg, int size, const char *text) {
    if (!g_lcd_up) return;
    tft.fillRect(0, y, 240, h, bg);
    tft.setTextWrap(true);
    tft.setTextColor(fg);
    tft.setTextSize(size);
    tft.setCursor(4, y + 4);
    tft.print(text);
}

void lcd_status(const char *text) { lcd_text(250, 70, ST77XX_BLACK, ST77XX_WHITE, 1, text); }

void say(const char *fmt, ...) {
    char buf[200];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    Serial.println(buf);
    lcd_status(buf);
}

int ask(const char *question, uint32_t timeout_ms) {
    Serial.printf("\nASK %s\n    OK (SW5) or y = yes, BACK (SW2) or n = no, s = skip (%u s)\n", question, (unsigned)(timeout_ms / 1000));
    if (g_lcd_up) {
        lcd_text(130, 120, ST77XX_BLUE, ST77XX_WHITE, 2, question);
        lcd_status("OK = yes   BACK = no");
    }
    while (Serial.available()) Serial.read();
    uint32_t t0 = millis();
    while (button_down(PIN_BTN_OK_N) || button_down(PIN_BTN_BACK_N)) {      // a press still held from before
        if (millis() - t0 > 3000) break;
        delay(10);
    }
    int ans = -1;
    while (millis() - t0 < timeout_ms) {
        rp_keepalive();    // the RP2350 keeps a test's outputs on while the person answers; the kick task goes on
        if (Serial.available()) {
            int c = tolower(Serial.read());
            if (c == 'y') { ans = 1; break; }
            if (c == 'n') { ans = 0; break; }
            if (c == 's') { ans = -1; break; }
        }
        if (button_down(PIN_BTN_OK_N)) { delay(30); if (button_down(PIN_BTN_OK_N)) { ans = 1; break; } }
        if (button_down(PIN_BTN_BACK_N)) { delay(30); if (button_down(PIN_BTN_BACK_N)) { ans = 0; break; } }
        delay(10);
    }
    uint32_t t1 = millis();
    while ((button_down(PIN_BTN_OK_N) || button_down(PIN_BTN_BACK_N)) && millis() - t1 < 3000) delay(10);
    Serial.printf("    answer: %s\n", ans == 1 ? "yes" : ans == 0 ? "no" : "skip");
    if (g_lcd_up) lcd_text(130, 120, ST77XX_BLACK, ST77XX_WHITE, 2, "");
    return ans;
}

void lcd_summary(int pass, int fail, int skip, int check, const char *fails) {
    if (!g_lcd_up) return;
    tft.fillScreen(fail ? ST77XX_RED : check ? ST77XX_ORANGE : ST77XX_GREEN);
    tft.setTextColor(ST77XX_BLACK);
    tft.setTextSize(3);
    tft.setCursor(8, 10);
    tft.print(fail ? "FAIL" : check ? "CHECK" : "PASS");
    tft.setTextSize(2);
    tft.setCursor(8, 50);
    tft.printf("pass  %d\nfail  %d\ncheck %d\nskip  %d\n\n", pass, fail, check, skip);
    tft.setTextSize(1);
    tft.print(fails);
    tft.setCursor(8, 300);
    tft.print("console has the part list; hold OK to rerun");
}

static void test_lcd() {
    if (!exp_set(EXP_LCD_RST_N, false)) {
        result(T_LCD, R_FAIL, "expander not ready (it drives the screen reset)");
        return;
    }
    delay(5);
    exp_set(EXP_LCD_RST_N, true);              // out of reset
    delay(150);
    SPI.end();                                 // the pin tests detach the bus; begin() alone would not reattach it
    SPI.begin(PIN_SPI_SCK_S, PIN_SPI_MISO, PIN_SPI_MOSI_S, -1);
    tft.init(240, 320);
    tft.setSPISpeed(20000000);
    tft.setRotation(0);
    g_lcd_up = true;
    const uint16_t bars[] = {ST77XX_RED, ST77XX_GREEN, ST77XX_BLUE, ST77XX_WHITE};
    for (int i = 0; i < 4; i++) tft.fillRect(i * 60, 0, 60, 120, bars[i]);
    tft.fillRect(0, 120, 240, 200, ST77XX_BLACK);
    pinMode(PIN_LCD_BL, OUTPUT);
    digitalWrite(PIN_LCD_BL, HIGH);
    int a = ask("Screen: red, green, blue, white bars, backlight on?");
    if (a == 1) result(T_LCD, R_PASS, "bars and backlight seen");
    else if (a == 0) result(T_LCD, R_FAIL, "not seen (ribbon " REF_J_LCD " seated? backlight switch " REF_Q_LCD_BL " and " REF_R_LCD_LEDA "; screen reset from the expander " REF_U_EXP ")");
    else result(T_LCD, R_SKIP, "skipped (or no answer in time)");
}

static void test_buttons() {
    struct { const char *name; int pin; } b[] = {{"UP", PIN_BTN_UP_N}, {"OK", PIN_BTN_OK_N}, {"DOWN", PIN_BTN_DOWN_N},
                                                 {"BACK", PIN_BTN_BACK_N}};
    for (auto &x : b) pinMode(x.pin, INPUT_PULLUP);
    String bad, skipped;
    for (auto &x : b) {
        char q[48];
        snprintf(q, sizeof q, "Press %s (s to skip)", x.name);
        say("%s", q);
        if (g_lcd_up) lcd_text(130, 120, ST77XX_BLUE, ST77XX_WHITE, 3, q);
        uint32_t t0 = millis();
        int hit = -1;
        while (millis() - t0 < 30000 && hit < 0) {
            rp_keepalive();
            if (Serial.available() && tolower(Serial.read()) == 's') break;
            for (int i = 0; i < 4; i++)
                if (button_down(b[i].pin)) { delay(30); if (button_down(b[i].pin)) hit = i; }
            delay(5);
        }
        if (hit < 0) skipped += String(skipped.length() ? ", " : "") + x.name;
        else if (b[hit].pin != x.pin) bad += String(x.name) + " asked, " + b[hit].name + " went low; ";
        uint32_t t1 = millis();
        while ((button_down(PIN_BTN_UP_N) || button_down(PIN_BTN_OK_N) || button_down(PIN_BTN_DOWN_N) ||
                button_down(PIN_BTN_BACK_N)) && millis() - t1 < 5000) delay(10);
        delay(50);
    }
    if (g_lcd_up) lcd_text(130, 120, ST77XX_BLACK, ST77XX_WHITE, 2, "");
    if (bad.length()) result(T_BUTTONS, R_FAIL, "%s", bad.c_str());
    else if (skipped.length()) result(T_BUTTONS, R_SKIP, "not pressed: %s", skipped.c_str());
    else result(T_BUTTONS, R_PASS, "UP, OK, DOWN, BACK each on their own pin");
}

static void test_led() {
    for (int rep = 0; rep < 2; rep++) {
        rgbLedWrite(PIN_LED_DATA, 40, 0, 0);
        delay(700);
        rgbLedWrite(PIN_LED_DATA, 0, 40, 0);
        delay(700);
        rgbLedWrite(PIN_LED_DATA, 0, 0, 40);
        delay(700);
    }
    rgbLedWrite(PIN_LED_DATA, 0, 0, 0);
    int a = ask("Status LED: red, then green, then blue (twice)?");
    if (a == 1) result(T_LED_RGB, R_PASS, "red, green, blue seen");
    else if (a == 0) result(T_LED_RGB, R_FAIL, "not seen in that order (" REF_D_LED " orientation, " REF_R_LED_DI ", 3V3)");
    else result(T_LED_RGB, R_SKIP, "skipped (or no answer in time)");
}

void tests_ui() {
    test_lcd();
    test_buttons();
    test_led();
}
