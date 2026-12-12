#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define GL_VENDOR                           0x1F00
#define GL_RENDERER                         0x1F01
#define GL_VERSION                          0x1F02
#define GL_MAX_TEXTURE_SIZE                 0x0D33
#define GL_MAX_VIEWPORT_DIMS                0x0D3A
#define GL_MAX_RENDERBUFFER_SIZE            0x84E8
#define GL_MAX_CUBE_MAP_TEXTURE_SIZE        0x851C
#define GL_MAX_VERTEX_ATTRIBS               0x8869
#define GL_MAX_TEXTURE_IMAGE_UNITS          0x8872
#define GL_MAX_COMBINED_TEXTURE_IMAGE_UNITS 0x8B4D

typedef const unsigned char* (*glGetString_fn)(unsigned int name);
typedef void (*glGetIntegerv_fn)(unsigned int pname, int* data);
typedef void* (*getproc_fn)(const char* procname);
typedef void* (*dlsym_fn)(void*, const char*);

static glGetString_fn real_glGetString = NULL;
static glGetIntegerv_fn real_glGetIntegerv = NULL;
static getproc_fn real_glXGetProcAddress = NULL;
static getproc_fn real_glXGetProcAddressARB = NULL;
static getproc_fn real_eglGetProcAddress = NULL;

typedef struct {
    char vendor[128];
    char renderer[256];
    char version[128];
    int max_texture_size;
    int max_viewport_dim;
    int max_renderbuffer_size;
    int max_cube_map_texture_size;
    int max_vertex_attribs;
    int max_texture_image_units;
    int max_combined_texture_image_units;
    time_t last_mtime;
    int loaded;
} gpu_cfg_t;

static gpu_cfg_t g_cfg = {0};
static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;

static void get_cfg_path(char* out, size_t n) {
    const char* explicit_path = getenv("VOIDGPU_CONFIG");
    if (explicit_path && *explicit_path) {
        snprintf(out, n, "%s", explicit_path);
        return;
    }
    const char* disp = getenv("DISPLAY");
    if (!disp || !*disp) disp = "default";
    char safe[64];
    size_t j = 0;
    for (size_t i = 0; disp[i] && j + 1 < sizeof(safe); i++) {
        char c = disp[i];
        if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
            (c >= '0' && c <= '9') || c == '-' || c == '_') {
            safe[j++] = c;
        }
    }
    safe[j] = '\0';
    if (!safe[0]) snprintf(safe, sizeof(safe), "default");
    snprintf(out, n, "/run/user/%u/voidchrome-gpu/%s.env", (unsigned)getuid(), safe);
}

static void trim_nl(char* s) {
    size_t len = strlen(s);
    while (len > 0 && (s[len - 1] == '\n' || s[len - 1] == '\r')) {
        s[--len] = '\0';
    }
}

static void reload_cfg_if_needed(void) {
    char path[256];
    get_cfg_path(path, sizeof(path));
    struct stat st;
    int has_file = (stat(path, &st) == 0);

    pthread_mutex_lock(&g_lock);
    if (has_file && g_cfg.loaded && st.st_mtime == g_cfg.last_mtime) {
        pthread_mutex_unlock(&g_lock);
        return;
    }
    if (!has_file && g_cfg.loaded) {
        pthread_mutex_unlock(&g_lock);
        return;
    }

    memset(&g_cfg, 0, sizeof(g_cfg));
    const char* ev = getenv("VOIDGPU_VENDOR");
    const char* er = getenv("VOIDGPU_RENDERER");
    const char* ever = getenv("VOIDGPU_VERSION");
    if (ev) snprintf(g_cfg.vendor, sizeof(g_cfg.vendor), "%s", ev);
    if (er) snprintf(g_cfg.renderer, sizeof(g_cfg.renderer), "%s", er);
    if (ever) snprintf(g_cfg.version, sizeof(g_cfg.version), "%s", ever);

    if (has_file) {
        FILE* f = fopen(path, "r");
        if (f) {
            char line[512];
            while (fgets(line, sizeof(line), f)) {
                trim_nl(line);
                if (!line[0] || line[0] == '#') continue;
                char* eq = strchr(line, '=');
                if (!eq) continue;
                *eq = '\0';
                const char* k = line;
                const char* v = eq + 1;
                if (strcmp(k, "VENDOR") == 0) snprintf(g_cfg.vendor, sizeof(g_cfg.vendor), "%s", v);
                else if (strcmp(k, "RENDERER") == 0) snprintf(g_cfg.renderer, sizeof(g_cfg.renderer), "%s", v);
                else if (strcmp(k, "VERSION") == 0) snprintf(g_cfg.version, sizeof(g_cfg.version), "%s", v);
                else if (strcmp(k, "MAX_TEXTURE_SIZE") == 0) g_cfg.max_texture_size = atoi(v);
                else if (strcmp(k, "MAX_VIEWPORT_DIM") == 0) g_cfg.max_viewport_dim = atoi(v);
                else if (strcmp(k, "MAX_RENDERBUFFER_SIZE") == 0) g_cfg.max_renderbuffer_size = atoi(v);
                else if (strcmp(k, "MAX_CUBE_MAP_TEXTURE_SIZE") == 0) g_cfg.max_cube_map_texture_size = atoi(v);
                else if (strcmp(k, "MAX_VERTEX_ATTRIBS") == 0) g_cfg.max_vertex_attribs = atoi(v);
                else if (strcmp(k, "MAX_TEXTURE_IMAGE_UNITS") == 0) g_cfg.max_texture_image_units = atoi(v);
                else if (strcmp(k, "MAX_COMBINED_TEXTURE_IMAGE_UNITS") == 0) g_cfg.max_combined_texture_image_units = atoi(v);
            }
            fclose(f);
            g_cfg.last_mtime = st.st_mtime;
        }
    }
    g_cfg.loaded = 1;
    pthread_mutex_unlock(&g_lock);
}

static const unsigned char* hooked_glGetString(unsigned int name) {
    reload_cfg_if_needed();
    if (name == GL_VENDOR && g_cfg.vendor[0]) return (const unsigned char*)g_cfg.vendor;
    if (name == GL_RENDERER && g_cfg.renderer[0]) return (const unsigned char*)g_cfg.renderer;
    if (name == GL_VERSION && g_cfg.version[0]) return (const unsigned char*)g_cfg.version;
    return real_glGetString ? real_glGetString(name) : NULL;
}

static void hooked_glGetIntegerv(unsigned int pname, int* data) {
    if (real_glGetIntegerv) real_glGetIntegerv(pname, data);
    if (!data) return;
    reload_cfg_if_needed();
    if (pname == GL_MAX_TEXTURE_SIZE && g_cfg.max_texture_size > 0 && *data > g_cfg.max_texture_size) {
        *data = g_cfg.max_texture_size;
    } else if (pname == GL_MAX_RENDERBUFFER_SIZE && g_cfg.max_renderbuffer_size > 0 && *data > g_cfg.max_renderbuffer_size) {
        *data = g_cfg.max_renderbuffer_size;
    } else if (pname == GL_MAX_CUBE_MAP_TEXTURE_SIZE && g_cfg.max_cube_map_texture_size > 0 && *data > g_cfg.max_cube_map_texture_size) {
        *data = g_cfg.max_cube_map_texture_size;
    } else if (pname == GL_MAX_VIEWPORT_DIMS && g_cfg.max_viewport_dim > 0) {
        if (data[0] > g_cfg.max_viewport_dim) data[0] = g_cfg.max_viewport_dim;
        if (data[1] > g_cfg.max_viewport_dim) data[1] = g_cfg.max_viewport_dim;
    } else if (pname == GL_MAX_VERTEX_ATTRIBS && g_cfg.max_vertex_attribs > 0 && *data > g_cfg.max_vertex_attribs) {
        *data = g_cfg.max_vertex_attribs;
    } else if (pname == GL_MAX_TEXTURE_IMAGE_UNITS && g_cfg.max_texture_image_units > 0 && *data > g_cfg.max_texture_image_units) {
        *data = g_cfg.max_texture_image_units;
    } else if (pname == GL_MAX_COMBINED_TEXTURE_IMAGE_UNITS && g_cfg.max_combined_texture_image_units > 0 && *data > g_cfg.max_combined_texture_image_units) {
        *data = g_cfg.max_combined_texture_image_units;
    }
}

const unsigned char* glGetString(unsigned int name) {
    if (!real_glGetString) real_glGetString = (glGetString_fn)dlsym(RTLD_NEXT, "glGetString");
    return hooked_glGetString(name);
}

void glGetIntegerv(unsigned int pname, int* data) {
    if (!real_glGetIntegerv) real_glGetIntegerv = (glGetIntegerv_fn)dlsym(RTLD_NEXT, "glGetIntegerv");
    hooked_glGetIntegerv(pname, data);
}

static void* wrap_proc(getproc_fn orig, const char* procname) {
    void* res = orig ? orig(procname) : NULL;
    if (!procname || !res) return res;
    if (strcmp(procname, "glGetString") == 0) {
        real_glGetString = (glGetString_fn)res;
        return (void*)hooked_glGetString;
    }
    if (strcmp(procname, "glGetIntegerv") == 0) {
        real_glGetIntegerv = (glGetIntegerv_fn)res;
        return (void*)hooked_glGetIntegerv;
    }
    return res;
}

static void* hooked_glXGetProcAddress(const char* p) { return wrap_proc(real_glXGetProcAddress, p); }
static void* hooked_glXGetProcAddressARB(const char* p) { return wrap_proc(real_glXGetProcAddressARB, p); }
static void* hooked_eglGetProcAddress(const char* p) { return wrap_proc(real_eglGetProcAddress, p); }

void* glXGetProcAddress(const char* p) {
    if (!real_glXGetProcAddress) real_glXGetProcAddress = (getproc_fn)dlsym(RTLD_NEXT, "glXGetProcAddress");
    return hooked_glXGetProcAddress(p);
}
void* glXGetProcAddressARB(const char* p) {
    if (!real_glXGetProcAddressARB) real_glXGetProcAddressARB = (getproc_fn)dlsym(RTLD_NEXT, "glXGetProcAddressARB");
    return hooked_glXGetProcAddressARB(p);
}
void* eglGetProcAddress(const char* p) {
    if (!real_eglGetProcAddress) real_eglGetProcAddress = (getproc_fn)dlsym(RTLD_NEXT, "eglGetProcAddress");
    return hooked_eglGetProcAddress(p);
}

void* dlsym(void* handle, const char* symbol) {
    static dlsym_fn real_dlsym = NULL;
    if (!real_dlsym) real_dlsym = (dlsym_fn)dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.34");
    if (!real_dlsym) real_dlsym = (dlsym_fn)dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.2.5");
    void* res = real_dlsym(handle, symbol);
    if (!symbol || !res || handle == RTLD_NEXT) return res;
    if (strcmp(symbol, "glXGetProcAddress") == 0) { real_glXGetProcAddress = (getproc_fn)res; return (void*)hooked_glXGetProcAddress; }
    if (strcmp(symbol, "glXGetProcAddressARB") == 0) { real_glXGetProcAddressARB = (getproc_fn)res; return (void*)hooked_glXGetProcAddressARB; }
    if (strcmp(symbol, "eglGetProcAddress") == 0) { real_eglGetProcAddress = (getproc_fn)res; return (void*)hooked_eglGetProcAddress; }
    if (strcmp(symbol, "glGetString") == 0) { real_glGetString = (glGetString_fn)res; return (void*)hooked_glGetString; }
    if (strcmp(symbol, "glGetIntegerv") == 0) { real_glGetIntegerv = (glGetIntegerv_fn)res; return (void*)hooked_glGetIntegerv; }
    return res;
}
