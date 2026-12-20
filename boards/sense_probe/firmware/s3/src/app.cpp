// cs_probe everyday bench mode: the probe joins the bench Wi-Fi and serves a page of live readings:
// the meter, the bench supply, the target supply, the USB pass-through, the battery, the probe header's levels and the
// FLIR Lepton's picture. The Qwiic / Lepton socket's 3V3 is on in bench mode (so a
// plugged-in Lepton shows by itself) and so is the wideband RF detector's supply; the radios only listen; every other output is switched only by a signed, logged command (below).
//
// Wi-Fi settings are typed into the test page (USB) and kept in the S3's own settings store (NVS). They are never in
// the repository and never printed: no console line holds the password, in full or in part.
//   !net <name><TAB><password>   save and join        -> WIFI ... lines
//   !net?                        say the state again  -> WIFI none | connecting | connected ip=... | failed ...
//   !net-del                     erase the settings
//   !key <64 hex digits>         pair a browser: the key that signs its commands (kept in NVS, never printed)
//   !key-del                     forget the key: the page is read-only again
//
// Commands (v0.2): the page may switch the meter between volts and ohms (the ohms source is an output). Every command
// is signed and logged (CLAUDE.md): POST /api/cmd with cmd, and sig = HMAC-SHA256(key, nonce + "|" + cmd) in hex,
// where nonce is the one-time value in /api/state. A good command is carried out by the main task, changes the nonce
// and is logged (console line "CMD ...", and the last 40 at /api/log); a bad one is logged and refused.
// Commands (v0.3): the bench supply. "bench on <volts> <amps>", "bench set <volts> <amps>", "bench off", signed and
// logged the same way. Only after the bench supply test has passed on this board (bench.cpp, bench_app_on); off at
// power-up, at reset, during a test run, and by itself when its input goes away or faults (logged as "probe").
// "pd <5|9|12|15|20>" turns USB-C IN's sink on and asks the charger for that voltage (pd.cpp); "pd off" lets go.
// (The names hold none of the test console's keys r, b and w, so "!net?" is harmless on an older image.)
#include <ESPmDNS.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>
#include <esp_random.h>
#include <mbedtls/md.h>
#include "bringup.h"
#include "app_page.h"

#define APP_VERSION "0.4.17"
#define HOSTNAME "cs-probe"
#define LEP_MAX (160 * 120 * 2)

struct state_t {
    bool rp, meter_ok, bat_ok, pt_ok, vt_ok, bn_ok, lep;
    char rp_ver[40];
    float meter_v, meter_ma, vbias;
    int mode;                                  // 0 volts, 1 ohms
    float ohms;                                // ohms mode: the reading, -1 open or above the range
    float bn_v, bn_a, bn_ua;
    bool bn_on, bn_ready;
    int bn_src, bn_pg, bn_floor;               // source 1 USB-C IN, 2 the battery feed; lowest limit in mA
    float bn_set_v, bn_set_a;
    char bn_msg[72];                           // how the last bench command or trip ended
    radio_listen_t radio;
    pd_state_t pd;
    int det_mv;                                // the wideband detector's output, -1 unread (lower = stronger)
    float vt_v, vt_ma;
    float pt_v, pt_a, j3_v;
    float vsys, bat_ma, cell_v, soc;
    int chg, pg;
    int io, la;
    int lep_w, lep_h;
    uint32_t lep_seq, rounds;
    float lep_fps;
};

static state_t g_s;
static SemaphoreHandle_t g_mx;
static uint8_t *g_lep_rx, *g_lep_pub;
static int g_lep_len;
static volatile bool g_busy = true;            // a test run owns the board (and until bench mode starts)
static WebServer g_srv(80);
static bool g_srv_up;
static String g_ssid, g_pass;
static enum { W_NONE, W_CONNECTING, W_CONNECTED, W_FAILED } g_w = W_NONE, g_w_said = W_NONE;
static uint32_t g_w_since, g_w_retry;

// ------------------------------------------------------------------------------------------------ signed commands
static uint8_t g_key[32];
static bool g_paired;
static char g_nonce[17];
static volatile int g_mode_req = -1;           // set by the web task, carried out by the main task
static int g_mode;
static volatile int g_bn_req;                  // 1 on, 2 off, 3 new set points: set by the web task under g_mx
static float g_bn_req_v, g_bn_req_a;
static volatile int g_pd_req = -1;             // 0 off, else millivolts to ask the charger for
static bool g_bn_on;                           // main task only
static int g_bn_src;
static uint32_t g_bn_over_ms;
struct logrow_t { uint32_t ms; bool ok; char who[16]; char what[40]; };
static logrow_t g_log[40];
static int g_log_n;

static void new_nonce() { snprintf(g_nonce, sizeof g_nonce, "%08lx%08lx", (unsigned long)esp_random(), (unsigned long)esp_random()); }

static void key_load() {
    Preferences p;
    p.begin("cskey", true);
    g_paired = p.getBytes("k", g_key, 32) == 32;
    p.end();
}

static void log_cmd(bool ok, const char *who, const char *what) {   // under g_mx
    logrow_t &r = g_log[g_log_n++ % 40];
    r.ms = millis();
    r.ok = ok;
    strlcpy(r.who, who, sizeof r.who);
    strlcpy(r.what, what, sizeof r.what);
}

static bool sig_ok(const String &cmd, const String &sig) {
    if (!g_paired || sig.length() != 64) return false;
    String msg = String(g_nonce) + "|" + cmd;
    uint8_t mac[32];
    if (mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), g_key, 32, (const uint8_t *)msg.c_str(),
                        msg.length(), mac))
        return false;
    uint8_t diff = 0;
    for (int i = 0; i < 32; i++) {
        char h[3] = {sig[i * 2], sig[i * 2 + 1], 0};
        diff |= mac[i] ^ (uint8_t)strtoul(h, nullptr, 16);
    }
    return diff == 0;
}

// ------------------------------------------------------------------------------------------------ Wi-Fi
bool app_has_wifi() { return g_ssid.length() > 0; }

static void wifi_say() {
    switch (g_w) {
    case W_NONE: Serial.println("WIFI none"); break;
    case W_CONNECTING: Serial.printf("WIFI connecting ssid=%s\n", g_ssid.c_str()); break;
    case W_CONNECTED:
    {
        const uint8_t *b = WiFi.BSSID();       // which access point: its channel and the last two bytes of its address
        Serial.printf("WIFI connected ip=%s rssi=%d ch=%d ap=%02x%02x host=" HOSTNAME ".local ssid=%s\n",
                      WiFi.localIP().toString().c_str(), (int)WiFi.RSSI(), (int)WiFi.channel(), b ? b[4] : 0, b ? b[5] : 0,
                      g_ssid.c_str());
    }
        break;
    case W_FAILED:
        Serial.printf("WIFI failed reason=%s ssid=%s\n",
                      WiFi.status() == WL_NO_SSID_AVAIL ? "network-not-found" : "could-not-join-check-the-password",
                      g_ssid.c_str());
        break;
    }
    g_w_said = g_w;
}

static void wifi_start() {
    if (!app_has_wifi()) {
        g_w = W_NONE;
        return;
    }
    WiFi.persistent(false);                    // the settings live in our own store only
    WiFi.mode(WIFI_STA);
    WiFi.setHostname(HOSTNAME);
    WiFi.setAutoReconnect(true);
    WiFi.setScanMethod(WIFI_ALL_CHANNEL_SCAN); // several access points with one name: look at all of them and join
    WiFi.setSortMethod(WIFI_CONNECT_AP_BY_SIGNAL);   // the strongest (the default joins the first one found)
    WiFi.begin(g_ssid.c_str(), g_pass.c_str());
    g_w = W_CONNECTING;
    g_w_since = millis();
}

static void wifi_load() {
    Preferences p;
    p.begin("cswifi", true);
    g_ssid = p.getString("ssid", "");
    g_pass = p.getString("pass", "");
    p.end();
}

static void wifi_save(const String &ssid, const String &pass) {
    Preferences p;
    p.begin("cswifi", false);
    p.putString("ssid", ssid);
    p.putString("pass", pass);
    p.end();
    g_ssid = ssid;
    g_pass = pass;
}

void app_console(const String &line_in) {
    String line = line_in;
    while (line.endsWith("\r") || line.endsWith("\n")) line.remove(line.length() - 1);
    if (line.startsWith("key ")) {             // the key is not printed, here or anywhere
        String h = line.substring(4);
        h.trim();
        bool hex = h.length() == 64;
        for (size_t i = 0; hex && i < 64; i++) hex = isxdigit((unsigned char)h[i]);
        if (!hex) {
            Serial.println("KEY error: 64 hex digits");
            return;
        }
        uint8_t k[32];
        for (int i = 0; i < 32; i++) {
            char b[3] = {h[i * 2], h[i * 2 + 1], 0};
            k[i] = (uint8_t)strtoul(b, nullptr, 16);
        }
        Preferences p;
        p.begin("cskey", false);
        p.putBytes("k", k, 32);
        p.end();
        xSemaphoreTake(g_mx, portMAX_DELAY);
        memcpy(g_key, k, 32);
        g_paired = true;
        new_nonce();
        log_cmd(true, "usb", "paired a browser");
        xSemaphoreGive(g_mx);
        Serial.println("KEY saved");
    } else if (line == "key-del") {
        Preferences p;
        p.begin("cskey", false);
        p.clear();
        p.end();
        xSemaphoreTake(g_mx, portMAX_DELAY);
        g_paired = false;
        memset(g_key, 0, 32);
        log_cmd(true, "usb", "pairing forgotten");
        xSemaphoreGive(g_mx);
        Serial.println("KEY forgotten");
    } else if (line == "bn-diag" || line == "bn-diag-bat") {   // fault finding on the bench supply (bench.cpp)
        app_pause();
        Serial.printf("CMD %s (usb)\n", line.c_str());
        if (!rp_alive()) rp_link_begin(3);       // the speed change in app_pause can lose the link: the meter needs it
        bench_diag(240, line == "bn-diag-bat");
        app_resume();
    } else if (line == "bn-map" || line == "bn-map-bat") {     // ripple against the set point, 1 to 5 V (bench.cpp)
        app_pause();
        Serial.printf("CMD %s (usb)\n", line.c_str());
        if (!rp_alive()) rp_link_begin(3);
        bench_map(line == "bn-map-bat");
        app_resume();
    } else if (line == "la-pat") {                              // a counter on the probe header for a logic analyser
        app_pause();
        Serial.printf("CMD %s (usb)\n", line.c_str());
        if (!rp_alive()) rp_link_begin(3);
        probe_pattern();
        app_resume();
    } else if (line == "pt-hold") {                             // pass-through held on for a limit-resistor reading (K20)
        app_pause();
        Serial.printf("CMD %s (usb)\n", line.c_str());
        if (!rp_alive()) rp_link_begin(3);
        pt_hold();
        app_resume();
    } else if (line.startsWith("bn-fine")) {                    // bn-fine[-bat] [start V]: 0.8 V in 50 mV steps, up, down, four ways
        bool bat = line.startsWith("bn-fine-bat");
        float lo = line.substring(bat ? 11 : 7).toFloat();     // 0 when no number follows
        app_pause();
        Serial.printf("CMD %s (usb)\n", line.c_str());
        if (!rp_alive()) rp_link_begin(3);
        bench_fine(bat, lo > 0 ? lo : 3.0f);
        app_resume();
    } else if (line == "net?") {
        wifi_say();
    } else if (line == "net-del") {
        WiFi.disconnect(true, true);
        wifi_save("", "");
        g_w = W_NONE;
        Serial.println("WIFI forgotten");
        wifi_say();
    } else if (line.startsWith("net ")) {
        int tab = line.indexOf('\t');
        String ssid = tab < 0 ? line.substring(4) : line.substring(4, tab);
        String pass = tab < 0 ? String() : line.substring(tab + 1);
        if (!ssid.length() || ssid.length() > 32 || pass.length() > 63) {
            Serial.println("WIFI error: a name of 1 to 32 characters and a password of up to 63");
            return;
        }
        wifi_save(ssid, pass);                 // the password is not printed, here or anywhere
        Serial.printf("WIFI saved ssid=%s\n", g_ssid.c_str());
        WiFi.disconnect(true);
        delay(100);
        wifi_start();
        wifi_say();
    } else {
        Serial.println("APP unknown command (!net <name><TAB><password>, !net?, !net-del)");
    }
}

// ------------------------------------------------------------------------------------------------ web server
static void h_root() {
    g_srv.sendHeader("Cache-Control", "no-cache");
    g_srv.send_P(200, "text/html; charset=utf-8", APP_PAGE, sizeof APP_PAGE - 1);
}

static void h_state() {
    state_t s;
    xSemaphoreTake(g_mx, portMAX_DELAY);
    s = g_s;
    xSemaphoreGive(g_mx);
    static char b[2500];
    char ohm[24];
    if (s.ohms < 0) strcpy(ohm, "null");
    else snprintf(ohm, sizeof ohm, "%.3f", s.ohms);
    snprintf(b, sizeof b,
             "{\"fw\":\"" APP_VERSION "\",\"up\":%lu,\"busy\":%d,\"rounds\":%lu,\"rssi\":%d,"
             "\"rp\":{\"ok\":%d,\"ver\":\"%s\"},"
             "\"ctl\":{\"paired\":%d,\"nonce\":\"%s\"},"
             "\"meter\":{\"ok\":%d,\"mode\":\"%s\",\"ohms\":%s,\"v\":%.5f,\"ma\":%.2f,\"vbias\":%.4f},"
             "\"bench\":{\"ok\":%d,\"v\":%.4f,\"a\":%.5f,\"ua\":%.2f,\"ready\":%d,\"on\":%d,\"src\":%d,\"pg\":%d,"
             "\"set_v\":%.3f,\"set_a\":%.4f,\"floor_ma\":%d,\"msg\":\"%s\"},"
             "\"vio\":{\"ok\":%d,\"v\":%.4f,\"ma\":%.3f},"
             "\"pt\":{\"ok\":%d,\"v\":%.4f,\"a\":%.5f,\"j3\":%.2f},"
             "\"bat\":{\"ok\":%d,\"vsys\":%.4f,\"ma\":%.1f,\"cell\":%.4f,\"soc\":%.1f,\"chg\":%d,\"pg\":%d},"
             "\"pd\":{\"on\":%d,\"att\":%d,\"contract\":%d,\"want\":%.0f,\"v\":%.2f,\"a\":%.2f,\"caps\":\"%s\",\"msg\":\"%s\"},"
             "\"logic\":{\"io\":%d,\"la\":%d},"
             "\"radio\":{\"lora\":{\"ok\":%d,\"max\":%.1f,\"min\":%.1f,\"at\":%.2f,\"why\":\"%s\"},"
             "\"cc\":{\"ok\":%d,\"max\":%.1f,\"min\":%.1f,\"at\":%.2f},\"det\":{\"mv\":%d}},"
             "\"lep\":{\"on\":%d,\"w\":%d,\"h\":%d,\"seq\":%lu,\"fps\":%.2f}}",
             (unsigned long)(millis() / 1000), g_busy ? 1 : 0, (unsigned long)s.rounds, (int)WiFi.RSSI(),
             s.rp, s.rp_ver, g_paired ? 1 : 0, g_nonce, s.meter_ok, s.mode ? "ohms" : "volts", ohm, s.meter_v, s.meter_ma, s.vbias, s.bn_ok, s.bn_v, s.bn_a, s.bn_ua, s.bn_ready, s.bn_on, s.bn_src, s.bn_pg, s.bn_set_v, s.bn_set_a, s.bn_floor, s.bn_msg, s.vt_ok, s.vt_v,
             s.vt_ma, s.pt_ok, s.pt_v, s.pt_a, s.j3_v, s.bat_ok, s.vsys, s.bat_ma, s.cell_v, s.soc, s.chg, s.pg, s.pd.on, s.pd.attached, s.pd.contract,
             s.pd.want_mv / 1000.0, s.pd.mv / 1000.0, s.pd.ma / 1000.0, s.pd.caps, s.pd.msg, s.io,
             s.la, s.radio.lora_ok, s.radio.lora_max, s.radio.lora_min, s.radio.lora_at, s.radio.lora_why, s.radio.cc_ok,
             s.radio.cc_max, s.radio.cc_min, s.radio.cc_at, s.det_mv, s.lep, s.lep_w, s.lep_h, (unsigned long)s.lep_seq, s.lep_fps);
    g_srv.sendHeader("Cache-Control", "no-store");
    g_srv.send(200, "application/json", b);
}

// The picture: 8 bytes ('L' 'P', width, height, sequence: 16 bits each, low byte first), then the pixels, 16 bits each,
// high byte first, as the Lepton sends them.
static void h_lepton() {
    static uint8_t *out = (uint8_t *)ps_malloc(LEP_MAX + 8);
    int n = 0;
    xSemaphoreTake(g_mx, portMAX_DELAY);
    if (out && g_lep_pub && g_lep_len) {
        out[0] = 'L', out[1] = 'P';
        out[2] = g_s.lep_w & 0xFF, out[3] = g_s.lep_w >> 8;
        out[4] = g_s.lep_h & 0xFF, out[5] = g_s.lep_h >> 8;
        out[6] = g_s.lep_seq & 0xFF, out[7] = g_s.lep_seq >> 8 & 0xFF;
        memcpy(out + 8, g_lep_pub, g_lep_len);
        n = g_lep_len + 8;
    }
    xSemaphoreGive(g_mx);
    g_srv.sendHeader("Cache-Control", "no-store");
    if (n) g_srv.send_P(200, "application/octet-stream", (const char *)out, n);
    else g_srv.send(204, "text/plain", "");
}

// POST /api/cmd (form fields cmd and sig): "meter volts", "meter ohms", "bench on <V> <A>", "bench set <V> <A>",
// "bench off".
static void h_cmd() {
    String cmd = g_srv.arg("cmd"), sig = g_srv.arg("sig");
    String who = g_srv.client().remoteIP().toString();
    int mode = cmd == "meter volts" ? 0 : cmd == "meter ohms" ? 1 : -1;
    int bn = 0;
    float v = 0, a = 0;
    if (cmd == "bench off") bn = 2;
    else if (cmd.length() < 32 && sscanf(cmd.c_str(), "bench on %f %f", &v, &a) == 2) bn = 1;
    else if (cmd.length() < 32 && sscanf(cmd.c_str(), "bench set %f %f", &v, &a) == 2) bn = 3;
    int pd = cmd == "pd off" ? 0 : cmd == "pd 5" ? 5000 : cmd == "pd 9" ? 9000 : cmd == "pd 12" ? 12000
           : cmd == "pd 15" ? 15000 : cmd == "pd 20" ? 20000 : -1;
    const char *why = nullptr;
    xSemaphoreTake(g_mx, portMAX_DELAY);
    bool signed_ok = sig_ok(cmd, sig);
    if (!signed_ok) why = "signature";
    else if (g_busy) why = "busy";
    else if (mode < 0 && !bn && pd < 0) why = "unknown command";
    else if (pd >= 0 && g_s.bn_on && g_s.bn_src == 1) why = "turn the bench supply off first";
    else if (bn == 1 || bn == 3) {
        if (!(v >= 0.8f && v <= 20.0f) || !(a >= 0.01f && a <= 3.0f)) why = "0.8 to 20 V and 0.01 to 3 A";
        else if (!g_s.bn_ready) why = "run the bench supply test on this board first";
        else if (bn == 3 && !g_s.bn_on) why = "the bench supply is off";
    }
    bool ok = !why;
    if (signed_ok) new_nonce();                // one use, whatever the command was
    log_cmd(ok, who.c_str(), cmd.substring(0, 39).c_str());
    if (ok && mode >= 0) g_mode_req = mode;
    if (ok && bn) g_bn_req_v = v, g_bn_req_a = a, g_bn_req = bn;
    if (ok && pd >= 0) g_pd_req = pd;
    xSemaphoreGive(g_mx);
    g_srv.sendHeader("Cache-Control", "no-store");
    if (ok) g_srv.send(200, "application/json", "{\"ok\":1}");
    else g_srv.send(signed_ok ? 409 : 403, "application/json", String("{\"ok\":0,\"why\":\"") + why + "\"}");
}

static void h_log() {
    String out = "[";
    xSemaphoreTake(g_mx, portMAX_DELAY);
    int n = min(g_log_n, 40);
    for (int i = 0; i < n; i++) {
        const logrow_t &r = g_log[(g_log_n - n + i) % 40];
        char row[120];
        snprintf(row, sizeof row, "%s{\"up_s\":%lu,\"ok\":%d,\"who\":\"%s\",\"what\":\"", i ? "," : "",
                 (unsigned long)(r.ms / 1000), r.ok, r.who);
        out += row;
        for (const char *c = r.what; *c; c++)
            if (*c >= 0x20 && *c != '"' && *c != '\\') out += *c;
        out += "\"}";
    }
    xSemaphoreGive(g_mx);
    out += "]";
    g_srv.sendHeader("Cache-Control", "no-store");
    g_srv.send(200, "application/json", out);
}

static void web_task(void *) {
    for (;;) {
        g_srv.handleClient();
        delay(2);
    }
}

static void web_start() {
    if (g_srv_up) return;
    g_srv.on("/", h_root);
    g_srv.on("/api/state", h_state);
    g_srv.on("/api/lepton", h_lepton);
    g_srv.on("/api/cmd", HTTP_POST, h_cmd);
    g_srv.on("/api/log", h_log);
    g_srv.onNotFound([]() { g_srv.send(404, "text/plain", "not here"); });
    g_srv.begin();
    MDNS.begin(HOSTNAME);
    MDNS.addService("http", "tcp", 80);
    xTaskCreatePinnedToCore(web_task, "web", 8192, nullptr, 1, nullptr, 0);
    g_srv_up = true;
}

static void wifi_step() {
    if (g_w == W_NONE) return;
    bool up = WiFi.status() == WL_CONNECTED;
    if (up && g_w != W_CONNECTED) {
        g_w = W_CONNECTED;
        web_start();
    } else if (!up && g_w == W_CONNECTED) {
        g_w = W_CONNECTING;                    // dropped: the radio reconnects by itself
        g_w_since = millis();
    } else if (!up && g_w == W_CONNECTING && millis() - g_w_since > 20000) {
        g_w = W_FAILED;
        g_w_retry = millis();
    } else if (!up && g_w == W_FAILED && millis() - g_w_retry > 30000) {
        g_w_retry = millis();
        WiFi.disconnect();
        WiFi.begin(g_ssid.c_str(), g_pass.c_str());
    }
    if (g_w != g_w_said) wifi_say();
}

// ------------------------------------------------------------------------------------------------ the bench supply
static void bn_say(bool on, const char *msg) { // main task: the state the page shows, and the console line
    g_bn_on = on;
    if (!on) g_bn_src = 0;
    xSemaphoreTake(g_mx, portMAX_DELAY);
    g_s.bn_on = on;
    g_s.bn_src = g_bn_src;
    strlcpy(g_s.bn_msg, msg, sizeof g_s.bn_msg);
    xSemaphoreGive(g_mx);
    Serial.printf("CMD bench %s\n", msg);
}

static void bn_trip(const char *why) {         // off by itself: logged like a command, as "probe"
    bench_off();
    char m[72];
    snprintf(m, sizeof m, "turned off: %s", why);
    xSemaphoreTake(g_mx, portMAX_DELAY);
    log_cmd(true, "probe", m);
    xSemaphoreGive(g_mx);
    bn_say(false, m);
}

static void bn_step() {                        // a signed command from the page: carried out here, on the main task
    xSemaphoreTake(g_mx, portMAX_DELAY);
    int req = g_bn_req;
    float v = g_bn_req_v, a = g_bn_req_a;
    g_bn_req = 0;
    xSemaphoreGive(g_mx);
    if (!req) return;
    char m[72];
    const char *why = nullptr;
    if (req == 2) {
        bool ok = bench_off();
        bn_say(false, ok ? "off" : "off (the DAC or an expander did not answer: check it)");
        return;
    }
    if (req == 3 && !g_bn_on) return;
    if (req == 1 && g_bn_on) req = 3;          // already on: the new set points only
    int src = g_bn_src;
    why = req == 1 ? bench_app_on(v, &a, &src) : bench_app_set(v, &a, src);
    if (why) {
        snprintf(m, sizeof m, "not on: %s", why);
        bn_say(false, m);
        return;
    }
    g_bn_src = src;
    g_bn_over_ms = 0;
    xSemaphoreTake(g_mx, portMAX_DELAY);
    g_s.bn_set_v = v, g_s.bn_set_a = a;
    xSemaphoreGive(g_mx);
    snprintf(m, sizeof m, "on %.2f V, limit %.3f A, from %s", v, a, src == 1 ? "USB-C IN" : "the battery feed");
    bn_say(true, m);
}

// ------------------------------------------------------------------------------------------------ the readings round
static float shunt_a(uint8_t addr, float ohms, bool *ok) {
    int16_t raw = 0;
    if (!ina_shunt_raw(addr, &raw)) {
        *ok = false;
        return 0;
    }
    return raw * 2.5e-6f / ohms;
}

static void read_i2c() {
    state_t s;
    memset(&s, 0, sizeof s);
    s.bat_ok = s.pt_ok = s.vt_ok = s.bn_ok = true;
    bool ua_ok = true;
    s.vsys = ina_bus_v(ADDR_U_BAT_INA);
    s.bat_ma = shunt_a(ADDR_U_BAT_INA, 0.005f, &s.bat_ok) * 1000;
    s.bat_ok &= s.vsys >= 0;
    uint16_t vcell = 0, soc = 0;
    uint8_t st = 0;
    if (i2c_read16be(ADDR_U_GAUGE, 0x02, &vcell)) s.cell_v = vcell * 78.125e-6f;
    if (i2c_read16be(ADDR_U_GAUGE, 0x04, &soc)) s.soc = soc / 256.0f;
    s.chg = s.pg = -1;
    if (i2c_read8(ADDR_U_CHG, 0x08, &st)) {
        s.chg = st >> 3 & 3;
        s.pg = st >> 2 & 1;
    }
    s.pt_v = ina_bus_v(ADDR_U_PT_INA);
    s.pt_a = shunt_a(ADDR_U_PT_INA, 0.010f, &s.pt_ok);
    s.pt_ok &= s.pt_v >= 0;
    s.vt_v = ina_bus_v(ADDR_U_VT_INA);
    s.vt_ma = shunt_a(ADDR_U_VT_INA, 0.100f, &s.vt_ok) * 1000;
    s.vt_ok &= s.vt_v >= 0;
    s.bn_v = ina_bus_v(ADDR_U_BN_INA);
    s.bn_a = shunt_a(ADDR_U_BN_INA, 0.010f, &s.bn_ok);
    s.bn_ua = shunt_a(ADDR_U_BN_UA, 10.0f, &ua_ok) * 1e6f;
    s.bn_ok &= s.bn_v >= 0;
    xSemaphoreTake(g_mx, portMAX_DELAY);
    g_s.bat_ok = s.bat_ok, g_s.vsys = s.vsys, g_s.bat_ma = s.bat_ma, g_s.cell_v = s.cell_v, g_s.soc = s.soc;
    g_s.chg = s.chg, g_s.pg = s.pg;
    g_s.pt_ok = s.pt_ok, g_s.pt_v = s.pt_v, g_s.pt_a = s.pt_a;
    g_s.vt_ok = s.vt_ok, g_s.vt_v = s.vt_v, g_s.vt_ma = s.vt_ma;
    g_s.bn_ok = s.bn_ok, g_s.bn_v = s.bn_v, g_s.bn_a = s.bn_a, g_s.bn_ua = s.bn_ua;
    g_s.bn_pg = bench_app_pg();
    g_s.rounds++;
    xSemaphoreGive(g_mx);
    if (g_bn_on && g_bn_src == 2) {            // on the battery feed: the pack's 2 A budget and the system rail
        if (s.bat_ok && s.vsys < 3.0f) bn_trip("the system rail fell under 3.0 V");
        else if (s.bat_ok && fabsf(s.bat_ma) > 2000) {
            if (!g_bn_over_ms) g_bn_over_ms = millis();
            else if (millis() - g_bn_over_ms > 1000) bn_trip("battery current above 2 A for a second");
        } else g_bn_over_ms = 0;
    }
}

static uint32_t g_rp_try;

static void rp_open() {                        // the link, then the fast speed when the image knows it
    g_rp_try = millis();
    String r;
    bool up = rp_link_begin(2);
    char ver[40] = "";
    if (up && rp_cmd("HELLO", &r, 500)) sscanf(r.c_str(), "HELLO cs_probe_rp %39s", ver);
    if (up) rp_set_baud(921600);
    xSemaphoreTake(g_mx, portMAX_DELAY);
    g_s.rp = rp_alive();
    strlcpy(g_s.rp_ver, ver, sizeof g_s.rp_ver);
    xSemaphoreGive(g_mx);
}

static int g_rp_miss;
static float g_ron = 17.0f, g_ohm_zero = 0;    // ohms: source relay on-resistance and lead zero (NVS, from meter_short)

static void read_rp() {
    if (!rp_alive()) {
        if (millis() - g_rp_try > 5000) rp_open();
        return;
    }
    String r;
    int req = g_mode_req;                      // a signed command from the page: carried out here, on the main task
    if (req >= 0) {
        g_mode_req = -1;
        bool done = req == 1 || rp_cmd("OHMS 0", &r, 500);   // ohms: MOHM below closes the relays itself
        if (done) g_mode = req;
        Serial.printf("CMD meter %s %s\n", req ? "ohms" : "volts", done ? "done" : "FAILED (no answer from the RP2350)");
    }
    long sock = 0, sh = 0, vb = 0, ppm = 0;
    float ohms = -1;
    bool m;
    if (g_mode == 1) {
        m = rp_cmd("MOHM", &r, 800) && sscanf(r.c_str(), "MOHM %ld %ld", &ppm, &sh) == 2;
        // R / (Rref + RON) of full scale; the board's own RON and lead zero from the meter-short test when it has run
        if (m && ppm < 980000) ohms = max(0.0f, ppm / 1e6f * (9980.0f + g_ron) - g_ohm_zero);
    } else {
        m = rp_cmd("METER", &r, 800) && sscanf(r.c_str(), "METER %ld %ld %ld", &sock, &sh, &vb) == 3;
    }
    int io = -1, la = -1;
    bool l = rp_cmd("IOR", &r, 500) && sscanf(r.c_str(), "IOR %d %d", &io, &la) == 2;
    float j3 = pt_vin_v();
    int det = rp_adc_mv(0);
    if (g_bn_on) {
        if (rp_get("OUT_FAULT_N") == 0) bn_trip("an input switch reports a fault (OUT_FAULT_N low)");
        else if (g_bn_src == 1 && j3 >= 0 && j3 < 4.0f) bn_trip("USB-C IN went away");
        else if (g_bn_src == 1 && j3 > 21.5f) bn_trip("USB-C IN above 21.5 V");
    }
    if (!l && j3 < 0) {
        if (++g_rp_miss >= 3) {                // gone (reloaded, or back at 115200 after a pause): open the link again
            g_rp_miss = 0;
            rp_open();
        }
    } else {
        g_rp_miss = 0;
    }
    xSemaphoreTake(g_mx, portMAX_DELAY);
    g_s.rp = rp_alive();
    g_s.meter_ok = m;
    g_s.mode = g_mode;
    g_s.ohms = ohms;
    if (m) g_s.meter_ma = sh / 1e6f / 0.025f * 1000;
    if (m && g_mode == 0) g_s.meter_v = sock / 1e6f, g_s.vbias = vb / 1e6f;
    g_s.io = io, g_s.la = la, g_s.j3_v = j3, g_s.det_mv = det;
    xSemaphoreGive(g_mx);
}

// The Lepton: its CCI answers at 0x2A on the sockets' channel once the port's 3V3 is on. Its chip select is low only
// while a picture is read and high for at least 200 ms between pictures, which is also how the Lepton is told to start
// a fresh one.
static bool g_lep_on;
static uint32_t g_lep_check, g_lep_cs_ms, g_lep_last_ms;
static int g_lep_fail;

static void lep_set(bool on) {
    g_lep_on = on;
    xSemaphoreTake(g_mx, portMAX_DELAY);
    g_s.lep = on;
    if (!on) g_s.lep_fps = 0;
    xSemaphoreGive(g_mx);
}

static void read_lepton() {
    if (!rp_alive() || !exp_ready() || !g_lep_rx) return;
    if (!g_lep_on) {
        if (millis() - g_lep_check < 3000) return;
        g_lep_check = millis();
        uint16_t st = 0;
        int old = i2c_use(1);
        bool booted = i2c_read_reg16(0x2A, 0x0002, &st) && (st & 0x07) == 0x06;
        i2c_use(old);
        if (!booted) return;
        g_lep_fail = 0;
        g_lep_cs_ms = millis();
        lep_set(true);
    }
    if (millis() - g_lep_cs_ms < 200) return;
    exp2_set(EXP2_LEP_CS_N, false);
    delay(2);
    String r;
    int w = 0, h = 0, n = 0, got = 0;
    if (rp_cmd("LEPF 700", &r, 1500) && sscanf(r.c_str(), "LEPF %d %d %d", &w, &h, &n) == 3 && n > 0 && n <= LEP_MAX)
        got = rp_read_raw(g_lep_rx, n, 500 + (uint32_t)n * 12000u / rp_baud());
    exp2_set(EXP2_LEP_CS_N, true);
    g_lep_cs_ms = millis();
    if (!n || got != n) {
        if (++g_lep_fail >= 8) lep_set(false); // unplugged, or not a Lepton: look for it again
        return;
    }
    g_lep_fail = 0;
    xSemaphoreTake(g_mx, portMAX_DELAY);
    memcpy(g_lep_pub, g_lep_rx, n);
    g_lep_len = n;
    g_s.lep_w = w, g_s.lep_h = h;
    g_s.lep_seq++;
    if (g_lep_last_ms) g_s.lep_fps = 1000.0f / (millis() - g_lep_last_ms);
    g_lep_last_ms = millis();
    xSemaphoreGive(g_mx);
}

static void pd_step() {                        // every pass of the loop: a charger wants its answers within milliseconds
    int req = g_pd_req;
    if (req >= 0) {
        g_pd_req = -1;
        if (req) pd_begin(req);
        else pd_end();
        Serial.printf("CMD pd %s\n", req ? String(req / 1000).c_str() : "off");
    }
    pd_service();
    pd_state_t p;
    pd_get(&p);
    xSemaphoreTake(g_mx, portMAX_DELAY);
    g_s.pd = p;
    xSemaphoreGive(g_mx);
}

static void read_radio() {
    radio_listen_t r;
    radio_listen(&r);
    xSemaphoreTake(g_mx, portMAX_DELAY);
    g_s.radio = r;
    xSemaphoreGive(g_mx);
}

// ------------------------------------------------------------------------------------------------ entry points
void app_begin() {
    g_mx = xSemaphoreCreateMutex();
    g_lep_rx = (uint8_t *)ps_malloc(LEP_MAX);
    g_lep_pub = (uint8_t *)ps_malloc(LEP_MAX);
    wifi_load();
    key_load();
    new_nonce();
    Preferences p;
    if (p.begin("cs_probe", true)) {
        g_ron = p.getInt("ohm_ron_mohm", 17000) / 1000.0f;
        g_ohm_zero = p.getInt("ohm_zero_mohm", 0) / 1000.0f;
        p.end();
    }
}

void app_pause() {
    g_busy = true;
    if (exp_ready()) {
        exp2_set(EXP2_LEP_CS_N, true);
        exp_set(EXP_QW_EN, false);
        exp_set(EXP_RFDET_EN, false);
    }
    if (rp_alive()) {
        String r;
        rp_cmd("OHMS 0", &r, 500);             // the meter back to volts: the tests start from every output off
        rp_set_baud(115200);
    }
    g_mode = 0;
    g_mode_req = -1;
    g_bn_req = 0;
    g_pd_req = -1;
    pd_end();                                  // the tests set the sink up themselves
    if (g_bn_on) {
        bench_off();
        bn_say(false, "off: a test run started");
    }
    lep_set(false);
}

void app_resume() {
    if (exp_ready()) exp_set(EXP_QW_EN, true); // the Qwiic / Lepton socket's 3V3: on in bench mode
    if (exp_ready()) exp_set(EXP_RFDET_EN, true);   // the wideband detector's supply: on in bench mode (receive only)
    radio_listen_reset();
    g_lep_check = 0;
    rp_open();
    int floor_ma = 10;
    bool ready = bench_app_ready(&floor_ma);
    xSemaphoreTake(g_mx, portMAX_DELAY);
    g_s.bn_ready = ready, g_s.bn_floor = floor_ma, g_s.bn_on = false, g_s.bn_src = 0;
    xSemaphoreGive(g_mx);
    if (app_has_wifi() && WiFi.status() != WL_CONNECTED) wifi_start();   // the radio test turns the radio off
    g_busy = false;
    Serial.println("APP cs_probe bench mode " APP_VERSION ": live readings and signed controls on the Wi-Fi page. r = run the tests, e = bench supply tests only.");
    wifi_say();
}

void app_loop() {
    if (!g_mx || g_busy) return;
    static int step;
    wifi_step();
    pd_step();
    bn_step();
    switch (step++ % 4) {
    case 3: read_radio(); break;
    case 0: read_i2c(); break;
    case 1: read_rp(); break;
    case 2: read_lepton(); break;
    }
}
