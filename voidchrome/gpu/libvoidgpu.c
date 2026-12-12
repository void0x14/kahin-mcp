#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define GL_VENDOR                                0x1F00
#define GL_RENDERER                              0x1F01
#define GL_VERSION                               0x1F02
#define GL_MAX_TEXTURE_SIZE                      0x0D33
#define GL_MAX_VIEWPORT_DIMS                     0x0D3A
#define GL_MAX_3D_TEXTURE_SIZE                   0x8073
#define GL_ALIASED_POINT_SIZE_RANGE              0x846D
#define GL_ALIASED_LINE_WIDTH_RANGE              0x846E
#define GL_MAX_RENDERBUFFER_SIZE                 0x84E8
#define GL_MAX_TEXTURE_MAX_ANISOTROPY_EXT        0x84FF
#define GL_MAX_CUBE_MAP_TEXTURE_SIZE             0x851C
#define GL_MAX_DRAW_BUFFERS                      0x8824
#define GL_MAX_VERTEX_ATTRIBS                    0x8869
#define GL_MAX_TEXTURE_IMAGE_UNITS               0x8872
#define GL_MAX_ARRAY_TEXTURE_LAYERS              0x88FF
#define GL_MAX_VERTEX_UNIFORM_BLOCKS             0x8A2B
#define GL_MAX_FRAGMENT_UNIFORM_BLOCKS           0x8A2C
#define GL_MAX_COMBINED_UNIFORM_BLOCKS           0x8A2E
#define GL_MAX_UNIFORM_BUFFER_BINDINGS           0x8A2F
#define GL_MAX_UNIFORM_BLOCK_SIZE                0x8A30
#define GL_MAX_COMBINED_VERTEX_UNIFORM_COMPONENTS   0x8A31
#define GL_MAX_COMBINED_FRAGMENT_UNIFORM_COMPONENTS 0x8A33
#define GL_MAX_FRAGMENT_UNIFORM_COMPONENTS       0x8B49
#define GL_MAX_VERTEX_UNIFORM_COMPONENTS         0x8B4A
#define GL_MAX_VARYING_COMPONENTS                0x8B4B
#define GL_MAX_VERTEX_TEXTURE_IMAGE_UNITS        0x8B4C
#define GL_MAX_COMBINED_TEXTURE_IMAGE_UNITS      0x8B4D
#define GL_MAX_COLOR_ATTACHMENTS                 0x8CDF
#define GL_MAX_SAMPLES                           0x8D57
#define GL_MAX_VERTEX_UNIFORM_VECTORS            0x8DFB
#define GL_MAX_VARYING_VECTORS                   0x8DFC
#define GL_MAX_FRAGMENT_UNIFORM_VECTORS          0x8DFD
#define GL_MAX_VERTEX_OUTPUT_COMPONENTS          0x9122
#define GL_MAX_FRAGMENT_INPUT_COMPONENTS         0x9125
#define GL_RGB                                   0x1907
#define GL_RGBA                                  0x1908
#define GL_UNSIGNED_BYTE                         0x1401

typedef const unsigned char* (*glGetString_fn)(unsigned int name);
typedef void (*glGetIntegerv_fn)(unsigned int pname, int* data);
typedef void (*glGetInteger64v_fn)(unsigned int pname, int64_t* data);
typedef void (*glGetFloatv_fn)(unsigned int pname, float* data);
typedef void (*glReadPixels_fn)(int x, int y, int width, int height, unsigned int format, unsigned int type, void* pixels);
typedef void* (*getproc_fn)(const char* procname);
typedef void* (*dlsym_fn)(void*, const char*);

static glGetString_fn real_glGetString = NULL;
static glGetIntegerv_fn real_glGetIntegerv = NULL;
static glGetInteger64v_fn real_glGetInteger64v = NULL;
static glGetFloatv_fn real_glGetFloatv = NULL;
static glReadPixels_fn real_glReadPixels = NULL;
static getproc_fn real_glXGetProcAddress = NULL;
static getproc_fn real_glXGetProcAddressARB = NULL;
static getproc_fn real_eglGetProcAddress = NULL;

typedef struct {
    char vendor[128];
    char renderer[256];
    char version[128];
    uint64_t seed;
    int max_texture_size;
    int max_viewport_dim;
    int max_renderbuffer_size;
    int max_cube_map_texture_size;
    int max_3d_texture_size;
    int max_array_texture_layers;
    int max_samples;
    int max_color_attachments;
    int max_draw_buffers;
    int max_vertex_attribs;
    int max_texture_image_units;
    int max_vertex_texture_image_units;
    int max_combined_texture_image_units;
    int max_vertex_uniform_vectors;
    int max_fragment_uniform_vectors;
    int max_varying_vectors;
    int max_uniform_buffer_bindings;
    int max_uniform_block_size;
    int max_vertex_uniform_blocks;
    int max_fragment_uniform_blocks;
    int max_combined_uniform_blocks;
    float max_point_size;
    float max_line_width;
    float max_anisotropy;
    time_t last_mtime;
    int loaded;
} gpu_cfg_t;

static gpu_cfg_t g_cfg = {0};
static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;

static inline uint64_t mix64(uint64_t x) {
    x ^= x >> 30;
    x *= 0xbf58476d1ce4e5b9ULL;
    x ^= x >> 27;
    x *= 0x94d049bb133111ebULL;
    x ^= x >> 31;
    return x;
}

static void get_cfg_path(char* out, size_t n) {
    const char* explicit_path = getenv("VOIDGPU_CONFIG");
    if (explicit_path && *explicit_path) {
        snprintf(out, n, "%s", explicit_path);
        return;
    }
    const char* disp = getenv("WAYLAND_DISPLAY");
    if (!disp || !*disp) disp = getenv("DISPLAY");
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
    const char* eseed = getenv("VOIDGPU_SEED");
    if (ev) snprintf(g_cfg.vendor, sizeof(g_cfg.vendor), "%s", ev);
    if (er) snprintf(g_cfg.renderer, sizeof(g_cfg.renderer), "%s", er);
    if (ever) snprintf(g_cfg.version, sizeof(g_cfg.version), "%s", ever);
    if (eseed && *eseed) g_cfg.seed = strtoull(eseed, NULL, 0);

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
                else if (strcmp(k, "SEED") == 0) g_cfg.seed = strtoull(v, NULL, 0);
                else if (strcmp(k, "MAX_TEXTURE_SIZE") == 0) g_cfg.max_texture_size = atoi(v);
                else if (strcmp(k, "MAX_VIEWPORT_DIM") == 0) g_cfg.max_viewport_dim = atoi(v);
                else if (strcmp(k, "MAX_RENDERBUFFER_SIZE") == 0) g_cfg.max_renderbuffer_size = atoi(v);
                else if (strcmp(k, "MAX_CUBE_MAP_TEXTURE_SIZE") == 0) g_cfg.max_cube_map_texture_size = atoi(v);
                else if (strcmp(k, "MAX_3D_TEXTURE_SIZE") == 0) g_cfg.max_3d_texture_size = atoi(v);
                else if (strcmp(k, "MAX_ARRAY_TEXTURE_LAYERS") == 0) g_cfg.max_array_texture_layers = atoi(v);
                else if (strcmp(k, "MAX_SAMPLES") == 0) g_cfg.max_samples = atoi(v);
                else if (strcmp(k, "MAX_COLOR_ATTACHMENTS") == 0) g_cfg.max_color_attachments = atoi(v);
                else if (strcmp(k, "MAX_DRAW_BUFFERS") == 0) g_cfg.max_draw_buffers = atoi(v);
                else if (strcmp(k, "MAX_VERTEX_ATTRIBS") == 0) g_cfg.max_vertex_attribs = atoi(v);
                else if (strcmp(k, "MAX_TEXTURE_IMAGE_UNITS") == 0) g_cfg.max_texture_image_units = atoi(v);
                else if (strcmp(k, "MAX_VERTEX_TEXTURE_IMAGE_UNITS") == 0) g_cfg.max_vertex_texture_image_units = atoi(v);
                else if (strcmp(k, "MAX_COMBINED_TEXTURE_IMAGE_UNITS") == 0) g_cfg.max_combined_texture_image_units = atoi(v);
                else if (strcmp(k, "MAX_VERTEX_UNIFORM_VECTORS") == 0) g_cfg.max_vertex_uniform_vectors = atoi(v);
                else if (strcmp(k, "MAX_FRAGMENT_UNIFORM_VECTORS") == 0) g_cfg.max_fragment_uniform_vectors = atoi(v);
                else if (strcmp(k, "MAX_VARYING_VECTORS") == 0) g_cfg.max_varying_vectors = atoi(v);
                else if (strcmp(k, "MAX_UNIFORM_BUFFER_BINDINGS") == 0) g_cfg.max_uniform_buffer_bindings = atoi(v);
                else if (strcmp(k, "MAX_UNIFORM_BLOCK_SIZE") == 0) g_cfg.max_uniform_block_size = atoi(v);
                else if (strcmp(k, "MAX_VERTEX_UNIFORM_BLOCKS") == 0) g_cfg.max_vertex_uniform_blocks = atoi(v);
                else if (strcmp(k, "MAX_FRAGMENT_UNIFORM_BLOCKS") == 0) g_cfg.max_fragment_uniform_blocks = atoi(v);
                else if (strcmp(k, "MAX_COMBINED_UNIFORM_BLOCKS") == 0) g_cfg.max_combined_uniform_blocks = atoi(v);
                else if (strcmp(k, "MAX_POINT_SIZE") == 0) g_cfg.max_point_size = (float)atof(v);
                else if (strcmp(k, "MAX_LINE_WIDTH") == 0) g_cfg.max_line_width = (float)atof(v);
                else if (strcmp(k, "MAX_ANISOTROPY") == 0) g_cfg.max_anisotropy = (float)atof(v);
            }
            fclose(f);
            g_cfg.last_mtime = st.st_mtime;
        }
    }
    g_cfg.loaded = 1;
    if (has_file) {
        char pid_path[280];
        snprintf(pid_path, sizeof(pid_path), "%s.pid", path);
        FILE* pf = fopen(pid_path, "w");
        if (pf) {
            fprintf(pf, "%d\n", (int)getpid());
            fclose(pf);
        }
    }
    pthread_mutex_unlock(&g_lock);
}

static int lookup_int_limit(unsigned int pname, int64_t* out_val, int* is_pair) {
    *is_pair = 0;
    if (pname == GL_MAX_TEXTURE_SIZE && g_cfg.max_texture_size > 0) { *out_val = g_cfg.max_texture_size; return 1; }
    if (pname == GL_MAX_RENDERBUFFER_SIZE && g_cfg.max_renderbuffer_size > 0) { *out_val = g_cfg.max_renderbuffer_size; return 1; }
    if (pname == GL_MAX_CUBE_MAP_TEXTURE_SIZE && g_cfg.max_cube_map_texture_size > 0) { *out_val = g_cfg.max_cube_map_texture_size; return 1; }
    if (pname == GL_MAX_VIEWPORT_DIMS && g_cfg.max_viewport_dim > 0) { *out_val = g_cfg.max_viewport_dim; *is_pair = 1; return 1; }
    if (pname == GL_MAX_3D_TEXTURE_SIZE && g_cfg.max_3d_texture_size > 0) { *out_val = g_cfg.max_3d_texture_size; return 1; }
    if (pname == GL_MAX_ARRAY_TEXTURE_LAYERS && g_cfg.max_array_texture_layers > 0) { *out_val = g_cfg.max_array_texture_layers; return 1; }
    if (pname == GL_MAX_SAMPLES && g_cfg.max_samples > 0) { *out_val = g_cfg.max_samples; return 1; }
    if (pname == GL_MAX_COLOR_ATTACHMENTS && g_cfg.max_color_attachments > 0) { *out_val = g_cfg.max_color_attachments; return 1; }
    if (pname == GL_MAX_DRAW_BUFFERS && g_cfg.max_draw_buffers > 0) { *out_val = g_cfg.max_draw_buffers; return 1; }
    if (pname == GL_MAX_VERTEX_ATTRIBS && g_cfg.max_vertex_attribs > 0) { *out_val = g_cfg.max_vertex_attribs; return 1; }
    if (pname == GL_MAX_TEXTURE_IMAGE_UNITS && g_cfg.max_texture_image_units > 0) { *out_val = g_cfg.max_texture_image_units; return 1; }
    if (pname == GL_MAX_VERTEX_TEXTURE_IMAGE_UNITS && g_cfg.max_vertex_texture_image_units > 0) { *out_val = g_cfg.max_vertex_texture_image_units; return 1; }
    if (pname == GL_MAX_COMBINED_TEXTURE_IMAGE_UNITS && g_cfg.max_combined_texture_image_units > 0) { *out_val = g_cfg.max_combined_texture_image_units; return 1; }
    if (pname == GL_MAX_VERTEX_UNIFORM_VECTORS && g_cfg.max_vertex_uniform_vectors > 0) { *out_val = g_cfg.max_vertex_uniform_vectors; return 1; }
    if (pname == GL_MAX_VERTEX_UNIFORM_COMPONENTS && g_cfg.max_vertex_uniform_vectors > 0) { *out_val = (int64_t)g_cfg.max_vertex_uniform_vectors * 4; return 1; }
    if (pname == GL_MAX_FRAGMENT_UNIFORM_VECTORS && g_cfg.max_fragment_uniform_vectors > 0) { *out_val = g_cfg.max_fragment_uniform_vectors; return 1; }
    if (pname == GL_MAX_FRAGMENT_UNIFORM_COMPONENTS && g_cfg.max_fragment_uniform_vectors > 0) { *out_val = (int64_t)g_cfg.max_fragment_uniform_vectors * 4; return 1; }
    if (pname == GL_MAX_VARYING_VECTORS && g_cfg.max_varying_vectors > 0) { *out_val = g_cfg.max_varying_vectors; return 1; }
    if (pname == GL_MAX_VARYING_COMPONENTS && g_cfg.max_varying_vectors > 0) { *out_val = (int64_t)g_cfg.max_varying_vectors * 4; return 1; }
    if ((pname == GL_MAX_VERTEX_OUTPUT_COMPONENTS || pname == GL_MAX_FRAGMENT_INPUT_COMPONENTS) && g_cfg.max_varying_vectors > 0) {
        *out_val = (int64_t)g_cfg.max_varying_vectors * 4;
        return 1;
    }
    if (pname == GL_MAX_UNIFORM_BUFFER_BINDINGS && g_cfg.max_uniform_buffer_bindings > 0) { *out_val = g_cfg.max_uniform_buffer_bindings; return 1; }
    if (pname == GL_MAX_UNIFORM_BLOCK_SIZE && g_cfg.max_uniform_block_size > 0) { *out_val = g_cfg.max_uniform_block_size; return 1; }
    if (pname == GL_MAX_VERTEX_UNIFORM_BLOCKS && g_cfg.max_vertex_uniform_blocks > 0) { *out_val = g_cfg.max_vertex_uniform_blocks; return 1; }
    if (pname == GL_MAX_FRAGMENT_UNIFORM_BLOCKS && g_cfg.max_fragment_uniform_blocks > 0) { *out_val = g_cfg.max_fragment_uniform_blocks; return 1; }
    if (pname == GL_MAX_COMBINED_UNIFORM_BLOCKS && g_cfg.max_combined_uniform_blocks > 0) { *out_val = g_cfg.max_combined_uniform_blocks; return 1; }
    if (pname == GL_MAX_COMBINED_VERTEX_UNIFORM_COMPONENTS && g_cfg.max_vertex_uniform_blocks > 0 && g_cfg.max_uniform_block_size > 0 && g_cfg.max_vertex_uniform_vectors > 0) {
        *out_val = (int64_t)g_cfg.max_vertex_uniform_blocks * (g_cfg.max_uniform_block_size / 4) + (int64_t)g_cfg.max_vertex_uniform_vectors * 4;
        return 1;
    }
    if (pname == GL_MAX_COMBINED_FRAGMENT_UNIFORM_COMPONENTS && g_cfg.max_fragment_uniform_blocks > 0 && g_cfg.max_uniform_block_size > 0 && g_cfg.max_fragment_uniform_vectors > 0) {
        *out_val = (int64_t)g_cfg.max_fragment_uniform_blocks * (g_cfg.max_uniform_block_size / 4) + (int64_t)g_cfg.max_fragment_uniform_vectors * 4;
        return 1;
    }
    return 0;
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
    int64_t v = 0;
    int is_pair = 0;
    if (lookup_int_limit(pname, &v, &is_pair)) {
        data[0] = (int)v;
        if (is_pair) data[1] = (int)v;
    }
}

static void hooked_glGetInteger64v(unsigned int pname, int64_t* data) {
    if (real_glGetInteger64v) real_glGetInteger64v(pname, data);
    if (!data) return;
    reload_cfg_if_needed();
    int64_t v = 0;
    int is_pair = 0;
    if (lookup_int_limit(pname, &v, &is_pair)) {
        data[0] = v;
        if (is_pair) data[1] = v;
    }
}

static void hooked_glGetFloatv(unsigned int pname, float* data) {
    if (real_glGetFloatv) real_glGetFloatv(pname, data);
    if (!data) return;
    reload_cfg_if_needed();
    if (pname == GL_ALIASED_POINT_SIZE_RANGE && g_cfg.max_point_size > 0.0f) {
        data[0] = 1.0f;
        data[1] = g_cfg.max_point_size;
    } else if (pname == GL_ALIASED_LINE_WIDTH_RANGE && g_cfg.max_line_width > 0.0f) {
        data[0] = 1.0f;
        data[1] = g_cfg.max_line_width;
    } else if (pname == GL_MAX_TEXTURE_MAX_ANISOTROPY_EXT && g_cfg.max_anisotropy > 0.0f) {
        data[0] = g_cfg.max_anisotropy;
    }
}

static void hooked_glReadPixels(int x, int y, int width, int height, unsigned int format, unsigned int type, void* pixels) {
    if (real_glReadPixels) real_glReadPixels(x, y, width, height, format, type, pixels);
    if (!pixels || width <= 0 || height <= 0 || type != GL_UNSIGNED_BYTE) return;
    if (format != GL_RGBA && format != GL_RGB) return;
    reload_cfg_if_needed();
    uint64_t seed = g_cfg.seed;
    if (!seed) return;

    int bpp = (format == GL_RGBA) ? 4 : 3;
    unsigned char* p = (unsigned char*)pixels;
    size_t total = (size_t)width * (size_t)height;
    for (size_t i = 0; i < total; i++) {
        size_t off = i * (size_t)bpp;
        unsigned char r = p[off], g = p[off + 1], b = p[off + 2];
        unsigned char a = (bpp == 4) ? p[off + 3] : 255;
        if (a < 200) continue;
        if ((r <= 8 && g <= 8 && b <= 8) || (r >= 247 && g >= 247 && b >= 247)) continue;
        uint64_t h = mix64(seed ^ ((uint64_t)(i + 1) * 0x9e3779b97f4a7c15ULL));
        if ((h & 63ULL) == 0ULL) {
            unsigned ch = (unsigned)((h >> 8) % 3ULL);
            p[off + ch] ^= 1U;
        }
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

void glGetInteger64v(unsigned int pname, int64_t* data) {
    if (!real_glGetInteger64v) real_glGetInteger64v = (glGetInteger64v_fn)dlsym(RTLD_NEXT, "glGetInteger64v");
    hooked_glGetInteger64v(pname, data);
}

void glGetFloatv(unsigned int pname, float* data) {
    if (!real_glGetFloatv) real_glGetFloatv = (glGetFloatv_fn)dlsym(RTLD_NEXT, "glGetFloatv");
    hooked_glGetFloatv(pname, data);
}

void glReadPixels(int x, int y, int width, int height, unsigned int format, unsigned int type, void* pixels) {
    if (!real_glReadPixels) real_glReadPixels = (glReadPixels_fn)dlsym(RTLD_NEXT, "glReadPixels");
    hooked_glReadPixels(x, y, width, height, format, type, pixels);
}

static void* wrap_proc(getproc_fn orig, const char* procname) {
    void* res = orig ? orig(procname) : NULL;
    if (!procname || !res) return res;
    if (strcmp(procname, "glGetString") == 0) {
        if (res != (void*)hooked_glGetString && res != (void*)glGetString) real_glGetString = (glGetString_fn)res;
        return (void*)hooked_glGetString;
    }
    if (strcmp(procname, "glGetIntegerv") == 0) {
        if (res != (void*)hooked_glGetIntegerv && res != (void*)glGetIntegerv) real_glGetIntegerv = (glGetIntegerv_fn)res;
        return (void*)hooked_glGetIntegerv;
    }
    if (strcmp(procname, "glGetInteger64v") == 0) {
        if (res != (void*)hooked_glGetInteger64v && res != (void*)glGetInteger64v) real_glGetInteger64v = (glGetInteger64v_fn)res;
        return (void*)hooked_glGetInteger64v;
    }
    if (strcmp(procname, "glGetFloatv") == 0) {
        if (res != (void*)hooked_glGetFloatv && res != (void*)glGetFloatv) real_glGetFloatv = (glGetFloatv_fn)res;
        return (void*)hooked_glGetFloatv;
    }
    if (strcmp(procname, "glReadPixels") == 0) {
        if (res != (void*)hooked_glReadPixels && res != (void*)glReadPixels) real_glReadPixels = (glReadPixels_fn)res;
        return (void*)hooked_glReadPixels;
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

static int is_angle_or_self_lib(dlsym_fn real_dlsym, void* handle, void* sym_addr) {
    if (handle && handle != RTLD_DEFAULT && handle != RTLD_NEXT) {
        if (real_dlsym(handle, "eglAcquireExternalContextANGLE") != NULL) return 1;
        if (real_dlsym(handle, "glGetIntegervRobustANGLE") != NULL) return 1;
    }
    Dl_info info;
    if (sym_addr && dladdr(sym_addr, &info) && info.dli_fname) {
        if (strstr(info.dli_fname, "libvoidgpu.so") != NULL) return 1;
        if (strstr(info.dli_fname, "chrome") != NULL) return 1;
    }
    return 0;
}

void* dlsym(void* handle, const char* symbol) {
    static dlsym_fn real_dlsym = NULL;
    if (!real_dlsym) real_dlsym = (dlsym_fn)dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.34");
    if (!real_dlsym) real_dlsym = (dlsym_fn)dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.2.5");
    void* res = real_dlsym(handle, symbol);
    if (!res || handle == RTLD_NEXT || handle == RTLD_DEFAULT) return res;
    if (is_angle_or_self_lib(real_dlsym, handle, res)) return res;
    if (strcmp(symbol, "glXGetProcAddress") == 0) {
        if (res != (void*)hooked_glXGetProcAddress && res != (void*)glXGetProcAddress) real_glXGetProcAddress = (getproc_fn)res;
        return (void*)hooked_glXGetProcAddress;
    }
    if (strcmp(symbol, "glXGetProcAddressARB") == 0) {
        if (res != (void*)hooked_glXGetProcAddressARB && res != (void*)glXGetProcAddressARB) real_glXGetProcAddressARB = (getproc_fn)res;
        return (void*)hooked_glXGetProcAddressARB;
    }
    if (strcmp(symbol, "eglGetProcAddress") == 0) {
        if (res != (void*)hooked_eglGetProcAddress && res != (void*)eglGetProcAddress) real_eglGetProcAddress = (getproc_fn)res;
        return (void*)hooked_eglGetProcAddress;
    }
    if (strcmp(symbol, "glGetString") == 0) {
        if (res != (void*)hooked_glGetString && res != (void*)glGetString) real_glGetString = (glGetString_fn)res;
        return (void*)hooked_glGetString;
    }
    if (strcmp(symbol, "glGetIntegerv") == 0) {
        if (res != (void*)hooked_glGetIntegerv && res != (void*)glGetIntegerv) real_glGetIntegerv = (glGetIntegerv_fn)res;
        return (void*)hooked_glGetIntegerv;
    }
    if (strcmp(symbol, "glGetInteger64v") == 0) {
        if (res != (void*)hooked_glGetInteger64v && res != (void*)glGetInteger64v) real_glGetInteger64v = (glGetInteger64v_fn)res;
        return (void*)hooked_glGetInteger64v;
    }
    if (strcmp(symbol, "glGetFloatv") == 0) {
        if (res != (void*)hooked_glGetFloatv && res != (void*)glGetFloatv) real_glGetFloatv = (glGetFloatv_fn)res;
        return (void*)hooked_glGetFloatv;
    }
    if (strcmp(symbol, "glReadPixels") == 0) {
        if (res != (void*)hooked_glReadPixels && res != (void*)glReadPixels) real_glReadPixels = (glReadPixels_fn)res;
        return (void*)hooked_glReadPixels;
    }
    return res;
}
