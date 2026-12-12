/*
 * vc.c — Void0x14 Agent: minimal CDP istemcisi (C11, harici bagimlilik yok).
 *
 * Yonetim: yamalı Chrome CDP ucunu bayraksiz yayinlar (127.0.0.1:9222).
 * Bu ajan o ucu konusur; Python/Node/yogun kutuphane gerekmez.
 *
 * Kullanim:
 *   vc                      -> stdio uzerinden surekli komut modu
 *   vc exec <Method> [json] -> tek seferlik komut
 *   vc info                 -> uc kesfi + surum bilgisi
 *   vc targets              -> acik hedef listesi
 *
 * stdio komut modunda her satir bir CDP komutudur:
 *   {"id":1,"method":"Page.navigate","params":{"url":"https://x"}}
 * Yanitlar her satirda "CDP <json>" onekiyle yazilir; olaylar "EVT <json>" onekiyle.
 * Boylece kahin (veya herhangi bir kabuk araci) Chrome'a salt-okunur bir
 * hat uzerinden konusabilir.
 *
 * Protokol: once HTTP/1.1 GET /json/version ile tarayici seviyesi WebSocket
 * adresi cozulur, sonra RFC6455 el sikisigi (Sec-WebSocket-Key/Accept,
 * SHA-1 + base64) kurulur, sonra CDP mesajlari maskeli metin cerceveleriyle
 * gonderilir.
 *
 * Derleme: gcc -O2 -std=c11 -static -o vc vc.c   (veya -o vc vc.c)
 */

#define _GNU_SOURCE
#define _POSIX_C_SOURCE 200809L

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <unistd.h>

/* ------------------------------------------------------------------ */
/* SHA-1                                                                */
/* ------------------------------------------------------------------ */

typedef struct {
    uint32_t h[5];
    uint64_t len;
    unsigned char buf[64];
    size_t buflen;
} sha1_ctx;

static uint32_t rol(uint32_t v, int b) { return (v << b) | (v >> (32 - b)); }

static void sha1_block(sha1_ctx *c, const unsigned char *p) {
    uint32_t w[80], a, b, d, e, f, k, t;
    int i;
    for (i = 0; i < 16; i++)
        w[i] = ((uint32_t)p[i * 4] << 24) | ((uint32_t)p[i * 4 + 1] << 16) |
               ((uint32_t)p[i * 4 + 2] << 8) | (uint32_t)p[i * 4 + 3];
    for (; i < 80; i++) w[i] = rol(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1);
    a = c->h[0]; b = c->h[1]; t = c->h[2]; d = c->h[3]; e = c->h[4];
    for (i = 0; i < 80; i++) {
        if (i < 20)      { f = (b & t) | ((~b) & d); k = 0x5a827999; }
        else if (i < 40) { f = b ^ t ^ d;              k = 0x6ed9eba1; }
        else if (i < 60) { f = (b & t) | (b & d) | (t & d); k = 0x8f1bbcdc; }
        else             { f = b ^ t ^ d;                        k = 0xca62c1d6; }
        {
            uint32_t tmp = rol(a, 5) + f + e + k + w[i];
            e = d; d = t; t = rol(b, 30); b = a; a = tmp;
        }
    }
    c->h[0] += a; c->h[1] += b; c->h[2] += t; c->h[3] += d; c->h[4] += e;
}

static void sha1_init(sha1_ctx *c) {
    c->h[0] = 0x67452301; c->h[1] = 0xefcdab89; c->h[2] = 0x98badcfe;
    c->h[3] = 0x10325476; c->h[4] = 0xc3d2e1f0;
    c->len = 0; c->buflen = 0;
}

static void sha1_update(sha1_ctx *c, const unsigned char *d, size_t n) {
    c->len += (uint64_t)n * 8;
    while (n) {
        size_t take = 64 - c->buflen;
        if (take > n) take = n;
        memcpy(c->buf + c->buflen, d, take);
        c->buflen += take; d += take; n -= take;
        if (c->buflen == 64) { sha1_block(c, c->buf); c->buflen = 0; }
    }
}

static void sha1_final(sha1_ctx *c, unsigned char out[20]) {
    unsigned char pad[72];
    size_t padlen = (c->buflen < 56) ? (56 - c->buflen) : (120 - c->buflen);
    uint64_t bits = c->len;
    int i;
    memset(pad, 0, sizeof pad);
    pad[0] = 0x80;
    sha1_update(c, pad, padlen);
    for (i = 0; i < 8; i++) pad[i] = (unsigned char)(bits >> (56 - i * 8));
    c->len -= 64; /* son 8 bayt sayilmasin */
    sha1_update(c, pad, 8);
    for (i = 0; i < 5; i++) {
        out[i * 4]     = (unsigned char)(c->h[i] >> 24);
        out[i * 4 + 1] = (unsigned char)(c->h[i] >> 16);
        out[i * 4 + 2] = (unsigned char)(c->h[i] >> 8);
        out[i * 4 + 3] = (unsigned char)(c->h[i]);
    }
}

/* ------------------------------------------------------------------ */
/* base64                                                               */
/* ------------------------------------------------------------------ */

static const char B64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static void b64_encode(const unsigned char *in, size_t n, char *out) {
    size_t i = 0, o = 0;
    while (i + 3 <= n) {
        uint32_t v = ((uint32_t)in[i] << 16) | ((uint32_t)in[i + 1] << 8) | in[i + 2];
        out[o++] = B64[(v >> 18) & 63]; out[o++] = B64[(v >> 12) & 63];
        out[o++] = B64[(v >> 6) & 63];  out[o++] = B64[v & 63];
        i += 3;
    }
    if (n - i == 1) {
        uint32_t v = (uint32_t)in[i] << 16;
        out[o++] = B64[(v >> 18) & 63]; out[o++] = B64[(v >> 12) & 63];
        out[o++] = '='; out[o++] = '=';
    } else if (n - i == 2) {
        uint32_t v = ((uint32_t)in[i] << 16) | ((uint32_t)in[i + 1] << 8);
        out[o++] = B64[(v >> 18) & 63]; out[o++] = B64[(v >> 12) & 63];
        out[o++] = B64[(v >> 6) & 63];  out[o++] = '=';
    }
    out[o] = '\0';
}

/* ------------------------------------------------------------------ */
/* yardimcilar                                                          */
/* ------------------------------------------------------------------ */

static void die(const char *msg) {
    fprintf(stderr, "vc: %s (%s)\n", msg, strerror(errno));
    exit(1);
}

static void *xmalloc(size_t n) {
    void *p = malloc(n);
    if (!p) die("out of memory");
    return p;
}

static int read_full(int fd, void *buf, size_t n) {
    unsigned char *p = buf;
    size_t got = 0;
    while (got < n) {
        ssize_t r = read(fd, p + got, n - got);
        if (r < 0) { if (errno == EINTR) continue; return -1; }
        if (r == 0) return 0;
        got += (size_t)r;
    }
    return 1;
}

static int write_full(int fd, const void *buf, size_t n) {
    const unsigned char *p = buf;
    size_t sent = 0;
    while (sent < n) {
        ssize_t w = write(fd, p + sent, n - sent);
        if (w < 0) { if (errno == EINTR) continue; return -1; }
        sent += (size_t)w;
    }
    return 1;
}

static int tcp_connect(int port) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in sa;
    struct timeval tv;
    int one = 1;
    if (fd < 0) die("socket");
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    /* hicbir okuma/yazma sonsuza kadar beklemesin */
    tv.tv_sec = 10; tv.tv_usec = 0;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
    memset(&sa, 0, sizeof sa);
    sa.sin_family = AF_INET;
    sa.sin_port = htons((uint16_t)port);
    sa.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (connect(fd, (struct sockaddr *)&sa, sizeof sa) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

/* HTTP GET /json/version -> govdeyi dondur (caller frees) */
static char *http_get_json(int port, const char *path, size_t *out_len) {
    int fd = tcp_connect(port);
    char req[256];
    char *buf = NULL;
    size_t cap = 65536, len = 0;
    ssize_t n;
    char *hdr_end, *cl;
    size_t body_off, body_len;

    if (fd < 0) return NULL;
    snprintf(req, sizeof req,
             "GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUser-Agent: vc/1\r\n"
             "Connection: close\r\n\r\n", path, port);
    if (write_full(fd, req, strlen(req)) < 0) { close(fd); return NULL; }

    buf = xmalloc(cap);
    /* 1) basliklar bitene kadar oku (EOF beklemiyoruz) */
    for (;;) {
        if (len + 1024 > cap) { cap *= 2; buf = realloc(buf, cap); if (!buf) die("oom"); }
        n = read(fd, buf + len, 1024);
        if (n <= 0) break;
        len += (size_t)n;
        hdr_end = memmem(buf, len, "\r\n\r\n", 4);
        if (hdr_end) break;
    }
    hdr_end = memmem(buf, len, "\r\n\r\n", 4);
    if (!hdr_end) { free(buf); close(fd); return NULL; }
    body_off = (size_t)(hdr_end - buf) + 4;

    /* 2) Content-Length kadar govdeyi oku */
    cl = memmem(buf, body_off, "Content-Length:", 15);
    if (cl) {
        char *p = cl + 15;
        long want;
        while (*p == ' ') p++;
        want = strtol(p, NULL, 10);
        if (want < 0) want = 0;
        while (len < body_off + (size_t)want) {
            if (len + 1024 > cap) { cap *= 2; buf = realloc(buf, cap); if (!buf) die("oom"); }
            n = read(fd, buf + len, 1024);
            if (n <= 0) break;
            len += (size_t)n;
        }
        body_len = (len > body_off) ? len - body_off : 0;
    } else {
        body_len = (len > body_off) ? len - body_off : 0;
    }
    close(fd);

    {
        char *body_out = xmalloc(body_len + 1);
        memcpy(body_out, buf + body_off, body_len);
        body_out[body_len] = '\0';
        *out_len = body_len;
        free(buf);
        return body_out;
    }
}

/* JSON icinde "key":"value" degerini bul (string degerler icin) */
static char *json_str(const char *json, const char *key) {
    char pat[128];
    const char *p;
    char *out;
    size_t i = 0;
    snprintf(pat, sizeof pat, "\"%s\"", key);
    p = strstr(json, pat);
    if (!p) return NULL;
    p += strlen(pat);
    while (*p == ' ' || *p == ':') p++;
    if (*p != '"') return NULL;
    p++;
    out = xmalloc(strlen(p) + 1);
    while (*p && *p != '"') {
        if (*p == '\\' && p[1]) { p++; }
        out[i++] = *p++;
    }
    out[i] = '\0';
    return out;
}

/* ------------------------------------------------------------------ */
/* WebSocket                                                            */
/* ------------------------------------------------------------------ */

#define WS_GUID "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

typedef struct {
    int fd;
    unsigned char *rbuf;
    size_t rlen, rcap;
} ws_t;

static int ws_fill(ws_t *w) __attribute__((unused));
static int ws_fill(ws_t *w) {
    ssize_t n;
    if (w->rcap - w->rlen < 65536) {
        w->rcap = w->rcap ? w->rcap * 2 : 131072;
        w->rbuf = realloc(w->rbuf, w->rcap);
        if (!w->rbuf) die("oom");
    }
    n = read(w->fd, w->rbuf + w->rlen, w->rcap - w->rlen);
    if (n <= 0) return -1;
    w->rlen += (size_t)n;
    return 0;
}

/* bir cerceve oku; opcode, sonuc bayt dizisi (caller frees) */
static int ws_read_frame(ws_t *w, int *opcode, unsigned char **payload, size_t *plen) {
    unsigned char hdr[2];
    unsigned char mask[4];
    uint64_t len;
    int masked, r;

    for (;;) {
        r = read_full(w->fd, hdr, 2);
        if (r <= 0) return -1;
        break;
    }
    *opcode = hdr[0] & 0x0f;
    masked = (hdr[1] & 0x80) ? 1 : 0;
    len = hdr[1] & 0x7f;
    if (len == 126) {
        unsigned char e[2];
        if (read_full(w->fd, e, 2) <= 0) return -1;
        len = ((uint64_t)e[0] << 8) | e[1];
    } else if (len == 127) {
        unsigned char e[8];
        int i;
        if (read_full(w->fd, e, 8) <= 0) return -1;
        len = 0;
        for (i = 0; i < 8; i++) len = (len << 8) | e[i];
    }
    if (masked && read_full(w->fd, mask, 4) <= 0) return -1;

    *payload = xmalloc((size_t)len + 1);
    if (len && read_full(w->fd, *payload, (size_t)len) <= 0) { free(*payload); return -1; }
    if (masked) {
        size_t i;
        for (i = 0; i < (size_t)len; i++) (*payload)[i] ^= mask[i % 4];
    }
    (*payload)[len] = '\0';
    *plen = (size_t)len;
    return 0;
}

static int ws_send_frame(ws_t *w, int opcode, const unsigned char *data, size_t len) {
    unsigned char hdr[14];
    unsigned char mask[4];
    unsigned char *masked;
    size_t hlen = 0, i;
    int fd = w->fd;

    if (len < 126) {
        hdr[hlen++] = (unsigned char)(0x80 | opcode);
        hdr[hlen++] = (unsigned char)(0x80 | len);
    } else if (len < 65536) {
        hdr[hlen++] = (unsigned char)(0x80 | opcode);
        hdr[hlen++] = (unsigned char)(0x80 | 126);
        hdr[hlen++] = (unsigned char)(len >> 8);
        hdr[hlen++] = (unsigned char)(len);
    } else {
        int j;
        hdr[hlen++] = (unsigned char)(0x80 | opcode);
        hdr[hlen++] = (unsigned char)(0x80 | 127);
        for (j = 7; j >= 0; j--) hdr[hlen++] = (unsigned char)(len >> (j * 8));
    }
    /* maske anahtari: /dev/urandom */
    {
        int rf = open("/dev/urandom", O_RDONLY);
        if (rf >= 0) {
            if (read_full(rf, mask, 4) <= 0) { memset(mask, 0x5a, 4); }
            close(rf);
        } else {
            memset(mask, 0x5a, 4);
        }
    }
    memcpy(hdr + hlen, mask, 4);
    hlen += 4;

    masked = xmalloc(len ? len : 1);
    for (i = 0; i < len; i++) masked[i] = data[i] ^ mask[i % 4];

    if (write_full(fd, hdr, hlen) < 0) { free(masked); return -1; }
    if (len && write_full(fd, masked, len) < 0) { free(masked); return -1; }
    free(masked);
    return 0;
}

static int ws_send_text(ws_t *w, const char *text) {
    return ws_send_frame(w, 0x1, (const unsigned char *)text, strlen(text));
}

/* WebSocket el sikisigi: ws://host:port/path */
static int ws_handshake(int port, const char *path, ws_t *w) {
    unsigned char key_raw[16];
    char key_b64[32], accept_b64[32];
    sha1_ctx ctx;
    unsigned char digest[20];
    char req[512];
    char *resp;
    int rf, one = 1;

    rf = open("/dev/urandom", O_RDONLY);
    if (rf >= 0) { if (read_full(rf, key_raw, 16) <= 0) memset(key_raw, 0x11, 16); close(rf); }
    else memset(key_raw, 0x11, 16);
    b64_encode(key_raw, 16, key_b64);

    w->fd = tcp_connect(port);
    if (w->fd < 0) return -1;
    setsockopt(w->fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    w->rbuf = NULL; w->rlen = 0; w->rcap = 0;

    snprintf(req, sizeof req,
             "GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\n"
             "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
             "Sec-WebSocket-Version: 13\r\n\r\n", path, port, key_b64);
    if (write_full(w->fd, req, strlen(req)) < 0) return -1;

    resp = xmalloc(8192);
    {
        size_t got = 0;
        for (;;) {
            ssize_t n;
            if (got + 1024 > 8192) break;
            n = read(w->fd, resp + got, 1024);
            if (n <= 0) break;
            got += (size_t)n;
            if (got >= 4 && memmem(resp, got, "\r\n\r\n", 4)) break;
        }
        resp[got] = '\0';
    }
    if (!strstr(resp, "101")) { free(resp); return -1; }

    sha1_init(&ctx);
    sha1_update(&ctx, (const unsigned char *)key_b64, strlen(key_b64));
    sha1_update(&ctx, (const unsigned char *)WS_GUID, strlen(WS_GUID));
    sha1_final(&ctx, digest);
    b64_encode(digest, 20, accept_b64);
    if (!strstr(resp, accept_b64)) { free(resp); return -1; }
    free(resp);
    return 0;
}

/* ------------------------------------------------------------------ */
/* CDP baglantisi                                                        */
/* ------------------------------------------------------------------ */

typedef struct {
    ws_t ws;
    int port;
    char *ws_path;
    char session_id[64];
} cdp_t;

static int cdp_connect(cdp_t *c, int port) {
    char *body = http_get_json(port, "/json/version", &(size_t){0});
    char *url;
    const char *path;
    if (!body) {
        fprintf(stderr, "vc: CDP ucu yok (127.0.0.1:%d) - Chrome yamalı mi?\n", port);
        return -1;
    }
    url = json_str(body, "webSocketDebuggerUrl");
    free(body);
    if (!url) { fprintf(stderr, "vc: webSocketDebuggerUrl bulunamadi\n"); return -1; }
    path = strstr(url, "/devtools/");
    if (!path) { fprintf(stderr, "vc: gecersiz webSocketDebuggerUrl: %s\n", url); free(url); return -1; }
    c->ws_path = strdup(path);
    free(url);
    c->session_id[0] = '\0';
    if (ws_handshake(port, c->ws_path, &c->ws) < 0) {
        fprintf(stderr, "vc: WebSocket el sikisigi basarisiz\n");
        return -1;
    }
    c->port = port;
    return 0;
}

/* ------------------------------------------------------------------ */
/* komut modu                                                           */
/* ------------------------------------------------------------------ */

static long g_id = 0;

static void emit(const char *tag, const char *json) {
    printf("%s %s\n", tag, json);
    fflush(stdout);
}

/* Sayfa-seviyesi domain'ler: bunlar bir hedefe attach edilmis oturum ister. */
static int is_page_scoped(const char *method) {
    static const char *doms[] = {
        "Page", "Runtime", "Network", "Input", "DOM", "CSS", "Accessibility",
        "Heap", "Log", "Inspector", "Emulation", "Debugger", "Performance",
        "Fetch", "Storage", "Security", "Audits", "Overlay", "Animation",
        "Console", "Profiler", "Media", "WebAudio", "IndexedDB", "CacheStorage",
        "ServiceWorker", "WebSocket", "DeviceOrientation", "DeviceMotion",
        "LayerTree", "DOMSnapshot", "HeadlessExperimental", "Memory",
        "Tethering", "Tracing", "Cast", "SystemInfo", "Bluetooth", "USB",
        "Sensors", "WebAuthn", "FederatedAuthentication", "WebMachineLearning",
        "Autofill", "InterestGroup", "PrivateMemory", "SharedArrayBuffer",
        "StorageBuckets", "FileSystem", "LowLatency", "PWA", "PrivacySandbox",
        "Extension", "Lens", "LanguageModel", "ComparisonReports", NULL
    };
    int i;
    size_t n = 0;
    while (method[n] && method[n] != '.') n++;
    for (i = 0; doms[i]; i++)
        if (strlen(doms[i]) == n && strncmp(doms[i], method, n) == 0) return 1;
    return 0;
}

/* Bir komut gonder, "id"si eslesen yaniti bekle. Yanit malloc'lanir. */
static char *cdp_send(cdp_t *c, const char *method, const char *params, int use_session) {
    char msg[16384];
    long id = ++g_id;
    unsigned char *payload;
    size_t plen;
    int opcode;
    char *resp = NULL;

    if (use_session && c->session_id[0]) {
        if (params && *params)
            snprintf(msg, sizeof msg,
                     "{\"id\":%ld,\"method\":\"%s\",\"params\":%s,\"sessionId\":\"%s\"}",
                     id, method, params, c->session_id);
        else
            snprintf(msg, sizeof msg,
                     "{\"id\":%ld,\"method\":\"%s\",\"sessionId\":\"%s\"}",
                     id, method, c->session_id);
    } else {
        if (params && *params)
            snprintf(msg, sizeof msg, "{\"id\":%ld,\"method\":\"%s\",\"params\":%s}", id, method, params);
        else
            snprintf(msg, sizeof msg, "{\"id\":%ld,\"method\":\"%s\"}", id, method);
    }

    if (ws_send_text(&c->ws, msg) < 0) { fprintf(stderr, "vc: gonderim basarisiz\n"); return NULL; }

    for (;;) {
        char idbuf[32];
        int match = 0;
        if (ws_read_frame(&c->ws, &opcode, &payload, &plen) < 0) {
            fprintf(stderr, "vc: baglanti kapandi\n");
            return NULL;
        }
        if (opcode == 0x9) { ws_send_frame(&c->ws, 0xA, payload, plen); free(payload); continue; }
        if (opcode == 0x8) { free(payload); return resp; }
        if (opcode == 0x1 || opcode == 0x2 || opcode == 0x0) {
            char *found = strstr((char *)payload, "\"id\":");
            if (found) {
                const char *p = found + 5;
                size_t i = 0;
                while (*p >= '0' && *p <= '9' && i < sizeof idbuf - 1) idbuf[i++] = *p++;
                idbuf[i] = '\0';
                match = (atol(idbuf) == id);
            }
            if (match) {
                resp = xmalloc(plen + 1);
                memcpy(resp, payload, plen);
                resp[plen] = '\0';
                free(payload);
                return resp;
            }
            emit("EVT", (char *)payload);
            free(payload);
            continue;
        }
        free(payload);
    }
}

/* Ilk sayfa hedefine baglan; sessionId doldurulur. */
static int attach_page(cdp_t *c) {
    char *resp = cdp_send(c, "Target.getTargets", NULL, 0);
    char *p, *sid;
    char target[128] = {0};
    if (!resp) return -1;
    /* "type":"page" olan girdinin KENDI targetId'sini al:
       targetId, type'tan ONCE gelir; geriye dogru ara. */
    p = strstr(resp, "\"type\":\"page\"");
    if (p) {
        /* "type":"page"den ONCE gelen son "targetId":" degerini al */
        const char *last = NULL, *scan = resp;
        while (scan < p) {
            const char *t = strstr(scan, "\"targetId\":\"");
            if (!t || t >= p) break;
            last = t;
            scan = t + 12;
        }
        if (last) {
            const char *v = last + 12;
            size_t i = 0;
            while (*v && *v != '"' && i < sizeof target - 1) target[i++] = *v++;
        }
    }
    free(resp);
    if (!target[0]) {
        fprintf(stderr, "vc: sayfa hedefi yok (acik sekme var mi?)\n");
        return -1;
    }
    {
        char params[256];
        snprintf(params, sizeof params, "{\"targetId\":\"%s\",\"flatten\":true}", target);
        resp = cdp_send(c, "Target.attachToTarget", params, 0);
    }
    if (!resp) return -1;
    sid = json_str(resp, "sessionId");
    free(resp);
    if (!sid) { fprintf(stderr, "vc: sessionId alinamadi\n"); return -1; }
    snprintf(c->session_id, sizeof c->session_id, "%s", sid);
    free(sid);
    return 0;
}

static int cmd_exec(cdp_t *c, const char *method, const char *params) {
    char *resp;
    int rc = 0;

    if (is_page_scoped(method) && !c->session_id[0]) {
        if (attach_page(c) < 0) return 1;
    }
    resp = cdp_send(c, method, params, is_page_scoped(method));
    if (!resp) return 1;
    emit("CDP", resp);
    if (strstr(resp, "\"error\"")) rc = 1;
    free(resp);
    return rc;
}

/* stdio modu: stdin'den komut oku, gonder, eslesen yaniti bekle.
   (Ic komutlar ve kullanici komutlari ayni soket uzerinden sirali gider;
    boylece "Target.getTargets" yaniti kaybolmaz.) */
static int cmd_loop(cdp_t *c) {
    char line[16384];
    while (fgets(line, sizeof line, stdin)) {
        size_t n = strlen(line);
        long id = 0;
        char *idp;
        while (n && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = '\0';
        if (!n) continue;

        idp = strstr(line, "\"id\":");
        if (idp) id = strtol(idp + 5, NULL, 10);

        /* sayfa-seviyesi komut ve sessionId yoksa: hedefe baglanip ekle */
        if (!strstr(line, "\"sessionId\"")) {
            char method[64] = {0};
            const char *m = strstr(line, "\"method\":\"");
            if (m) {
                size_t i = 0;
                m += 10;
                while (*m && *m != '"' && i < sizeof method - 1) method[i++] = *m++;
                method[i] = '\0';
            }
            if (method[0] && is_page_scoped(method)) {
                if (!c->session_id[0] && attach_page(c) < 0) continue;
                {
                    size_t L = strlen(line);
                    if (L && line[L - 1] == '}') {
                        char with[16640];
                        snprintf(with, sizeof with, "%.*s,\"sessionId\":\"%s\"}",
                                 (int)(L - 1), line, c->session_id);
                        if (ws_send_text(&c->ws, with) < 0) {
                            fprintf(stderr, "vc: gonderim basarisiz\n");
                            return 1;
                        }
                        goto wait_reply;
                    }
                }
            }
        }
        if (ws_send_text(&c->ws, line) < 0) {
            fprintf(stderr, "vc: gonderim basarisiz\n");
            return 1;
        }
    wait_reply:
        if (!id) continue;
        for (;;) {
            unsigned char *payload;
            size_t plen;
            int opcode, match = 0;
            char idbuf[32];
            if (ws_read_frame(&c->ws, &opcode, &payload, &plen) < 0) {
                fprintf(stderr, "vc: baglanti kapandi\n");
                return 1;
            }
            if (opcode == 0x9) { ws_send_frame(&c->ws, 0xA, payload, plen); free(payload); continue; }
            if (opcode == 0x8) { free(payload); return 0; }
            if (opcode == 0x1 || opcode == 0x2 || opcode == 0x0) {
                char *found = strstr((char *)payload, "\"id\":");
                if (found) {
                    const char *p = found + 5;
                    size_t i = 0;
                    while (*p >= '0' && *p <= '9' && i < sizeof idbuf - 1) idbuf[i++] = *p++;
                    idbuf[i] = '\0';
                    match = (atol(idbuf) == id);
                }
                emit(match ? "CDP" : "EVT", (char *)payload);
                free(payload);
                if (match) break;
                continue;
            }
            free(payload);
        }
    }
    return 0;
}

/* ------------------------------------------------------------------ */

static void usage(void) {
    fprintf(stderr,
        "kullanim:\n"
        "  vc                      stdio komut modu (her satir bir CDP komutu)\n"
        "  vc exec <Method> [json] tek seferlik komut\n"
        "  vc info                 uc/surum bilgisi\n"
        "  vc targets              acik hedef listesi\n"
        "  vc port <n>             farkli CDP portu\n");
}

int main(int argc, char **argv) {
    int port = 9222;
    const char *cmd = (argc > 1) ? argv[1] : NULL;
    cdp_t c;
    int rc = 0;

    memset(&c, 0, sizeof c);
    if (argc > 2 && strcmp(argv[1], "port") == 0 && argc > 2) {
        port = atoi(argv[2]);
        cmd = (argc > 3) ? argv[3] : NULL;
    }

    if (cmd && strcmp(cmd, "-h") == 0) { usage(); return 0; }
    if (cmd && strcmp(cmd, "--help") == 0) { usage(); return 0; }

    if (cdp_connect(&c, port) < 0) return 2;

    if (!cmd) {
        rc = cmd_loop(&c);
    } else if (strcmp(cmd, "exec") == 0) {
        const char *method = (argc > 2) ? argv[2] : NULL;
        const char *params = (argc > 3) ? argv[3] : NULL;
        if (!method) { usage(); rc = 2; }
        else rc = cmd_exec(&c, method, params);
    } else if (strcmp(cmd, "info") == 0) {
        rc = cmd_exec(&c, "Browser.getVersion", NULL);
    } else if (strcmp(cmd, "targets") == 0) {
        rc = cmd_exec(&c, "Target.getTargets", NULL);
    } else {
        usage();
        rc = 2;
    }

    close(c.ws.fd);
    free(c.ws.rbuf);
    free(c.ws_path);
    return rc;
}
