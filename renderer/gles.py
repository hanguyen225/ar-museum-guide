"""Minimal OpenGL ES 3 binding over EGL, using only ctypes (no extra packages).

Creates a headless (surfaceless) OpenGL ES 3.1 context on the Pi 4 GPU (Mesa
V3D) and renders into an off-screen framebuffer. All GL functions are fetched
with eglGetProcAddress, so libGLESv2 does not need to be installed.
"""
import ctypes as C
import sys

egl = C.CDLL("libEGL.so.1")
egl.eglGetProcAddress.restype = C.c_void_p
egl.eglGetProcAddress.argtypes = [C.c_char_p]
egl.eglGetPlatformDisplay.restype = C.c_void_p
egl.eglGetPlatformDisplay.argtypes = [C.c_uint, C.c_void_p, C.c_void_p]
egl.eglInitialize.argtypes = [C.c_void_p, C.POINTER(C.c_int), C.POINTER(C.c_int)]
egl.eglBindAPI.argtypes = [C.c_uint]
egl.eglQueryString.restype = C.c_char_p
egl.eglQueryString.argtypes = [C.c_void_p, C.c_int]
egl.eglChooseConfig.argtypes = [C.c_void_p, C.POINTER(C.c_int), C.POINTER(C.c_void_p), C.c_int, C.POINTER(C.c_int)]
egl.eglCreateContext.restype = C.c_void_p
egl.eglCreateContext.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p, C.POINTER(C.c_int)]
egl.eglMakeCurrent.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p]
egl.eglGetError.restype = C.c_int

EGL_PLATFORM_SURFACELESS_MESA = 0x31DD
EGL_OPENGL_ES_API = 0x30A0
EGL_CONTEXT_MAJOR_VERSION = 0x3098
EGL_CONTEXT_MINOR_VERSION = 0x30FB
EGL_RENDERABLE_TYPE = 0x3040
EGL_OPENGL_ES3_BIT = 0x40
EGL_SURFACE_TYPE = 0x3033
EGL_EXTENSIONS = 0x3055
EGL_NONE = 0x3038

# --- GL constants used by the renderer ---
GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT = 0x4000, 0x0100
GL_DEPTH_TEST, GL_BLEND, GL_CULL_FACE = 0x0B71, 0x0BE2, 0x0B44
GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA = 0x0302, 0x0303
GL_LINES, GL_TRIANGLES = 0x0001, 0x0004
GL_UNSIGNED_BYTE, GL_FLOAT = 0x1401, 0x1406
GL_ARRAY_BUFFER, GL_STATIC_DRAW = 0x8892, 0x88E4
GL_VERTEX_SHADER, GL_FRAGMENT_SHADER = 0x8B31, 0x8B30
GL_COMPILE_STATUS, GL_LINK_STATUS = 0x8B81, 0x8B82
GL_TEXTURE_2D, GL_TEXTURE0 = 0x0DE1, 0x84C0
GL_TEXTURE_MIN_FILTER, GL_TEXTURE_MAG_FILTER = 0x2801, 0x2800
GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE, GL_LINEAR = 0x2802, 0x2803, 0x812F, 0x2601
GL_RGB, GL_RGBA, GL_RGB8, GL_RGBA8 = 0x1907, 0x1908, 0x8051, 0x8058
GL_FRAMEBUFFER, GL_RENDERBUFFER = 0x8D40, 0x8D41
GL_COLOR_ATTACHMENT0, GL_DEPTH_STENCIL_ATTACHMENT = 0x8CE0, 0x821A
GL_DEPTH24_STENCIL8, GL_FRAMEBUFFER_COMPLETE = 0x88F0, 0x8CD5
GL_UNPACK_ALIGNMENT, GL_PACK_ALIGNMENT = 0x0CF5, 0x0D05
GL_RENDERER, GL_VERSION, GL_SHADING_LANGUAGE_VERSION = 0x1F01, 0x1F02, 0x8B8C
GL_ALIASED_LINE_WIDTH_RANGE = 0x846E

u, i, f, p, b = C.c_uint, C.c_int, C.c_float, C.c_void_p, C.c_ubyte
pu, pi_ = C.POINTER(C.c_uint), C.POINTER(C.c_int)
_SIG = {
    "glGetString": (C.c_char_p, [u]),
    "glGetError": (u, []),
    "glGetFloatv": (None, [u, p]),
    "glViewport": (None, [i, i, i, i]),
    "glClearColor": (None, [f, f, f, f]),
    "glClear": (None, [u]),
    "glEnable": (None, [u]),
    "glDisable": (None, [u]),
    "glBlendFunc": (None, [u, u]),
    "glDepthMask": (None, [b]),
    "glLineWidth": (None, [f]),
    "glPixelStorei": (None, [u, i]),
    "glFinish": (None, []),
    "glCreateShader": (u, [u]),
    "glShaderSource": (None, [u, i, C.POINTER(C.c_char_p), p]),
    "glCompileShader": (None, [u]),
    "glGetShaderiv": (None, [u, u, pi_]),
    "glGetShaderInfoLog": (None, [u, i, p, C.c_char_p]),
    "glCreateProgram": (u, []),
    "glAttachShader": (None, [u, u]),
    "glLinkProgram": (None, [u]),
    "glGetProgramiv": (None, [u, u, pi_]),
    "glGetProgramInfoLog": (None, [u, i, p, C.c_char_p]),
    "glUseProgram": (None, [u]),
    "glGetUniformLocation": (i, [u, C.c_char_p]),
    "glUniformMatrix4fv": (None, [i, i, b, p]),
    "glUniform4f": (None, [i, f, f, f, f]),
    "glUniform1f": (None, [i, f]),
    "glUniform1i": (None, [i, i]),
    "glGenBuffers": (None, [i, pu]),
    "glBindBuffer": (None, [u, u]),
    "glBufferData": (None, [u, C.c_ssize_t, p, u]),
    "glGenVertexArrays": (None, [i, pu]),
    "glBindVertexArray": (None, [u]),
    "glVertexAttribPointer": (None, [u, i, u, b, i, p]),
    "glEnableVertexAttribArray": (None, [u]),
    "glDrawArrays": (None, [u, i, i]),
    "glGenTextures": (None, [i, pu]),
    "glBindTexture": (None, [u, u]),
    "glActiveTexture": (None, [u]),
    "glTexParameteri": (None, [u, u, i]),
    "glTexImage2D": (None, [u, i, i, i, i, i, u, u, p]),
    "glTexSubImage2D": (None, [u, i, i, i, i, i, u, u, p]),
    "glGenFramebuffers": (None, [i, pu]),
    "glBindFramebuffer": (None, [u, u]),
    "glGenRenderbuffers": (None, [i, pu]),
    "glBindRenderbuffer": (None, [u, u]),
    "glRenderbufferStorage": (None, [u, u, i, i]),
    "glFramebufferRenderbuffer": (None, [u, u, u, u]),
    "glCheckFramebufferStatus": (u, [u]),
    "glReadPixels": (None, [i, i, i, i, u, u, p]),
}

_mod = sys.modules[__name__]


def _load_gl():
    for name, (res, args) in _SIG.items():
        ptr = egl.eglGetProcAddress(name.encode())
        if not ptr:
            raise RuntimeError(f"GL function {name} not found")
        setattr(_mod, name, C.CFUNCTYPE(res, *args)(ptr))


def create_context():
    """Headless OpenGL ES 3.1 context. Returns a dict with GL info."""
    dpy = egl.eglGetPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, None, None)
    if not dpy:
        raise RuntimeError("eglGetPlatformDisplay(surfaceless) failed")
    major, minor = C.c_int(), C.c_int()
    if not egl.eglInitialize(dpy, C.byref(major), C.byref(minor)):
        raise RuntimeError(f"eglInitialize failed 0x{egl.eglGetError():x}")
    exts = egl.eglQueryString(dpy, EGL_EXTENSIONS).decode()
    egl.eglBindAPI(EGL_OPENGL_ES_API)
    ctx_attr = (C.c_int * 5)(EGL_CONTEXT_MAJOR_VERSION, 3, EGL_CONTEXT_MINOR_VERSION, 1, EGL_NONE)
    config = None
    if "EGL_KHR_no_config_context" not in exts:
        cfg_attr = (C.c_int * 5)(EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_SURFACE_TYPE, 0, EGL_NONE)
        cfg, n = C.c_void_p(), C.c_int()
        egl.eglChooseConfig(dpy, cfg_attr, C.byref(cfg), 1, C.byref(n))
        config = cfg if n.value else None
    ctx = egl.eglCreateContext(dpy, config, None, ctx_attr)
    if not ctx:
        raise RuntimeError(f"eglCreateContext failed 0x{egl.eglGetError():x}")
    if not egl.eglMakeCurrent(dpy, None, None, ctx):
        raise RuntimeError(f"eglMakeCurrent failed 0x{egl.eglGetError():x}")
    _load_gl()
    return {
        "egl": f"{major.value}.{minor.value}",
        "renderer": glGetString(GL_RENDERER).decode(),  # noqa: F821 (loaded at runtime)
        "version": glGetString(GL_VERSION).decode(),  # noqa: F821
        "glsl": glGetString(GL_SHADING_LANGUAGE_VERSION).decode(),  # noqa: F821
    }


def gen(fn):
    v = C.c_uint()
    fn(1, C.byref(v))
    return v.value


def compile_program(vs_src, fs_src):
    def shader(kind, src):
        sh = glCreateShader(kind)  # noqa: F821
        s = C.c_char_p(src.encode())
        glShaderSource(sh, 1, C.byref(s), None)  # noqa: F821
        glCompileShader(sh)  # noqa: F821
        ok = C.c_int()
        glGetShaderiv(sh, GL_COMPILE_STATUS, C.byref(ok))  # noqa: F821
        if not ok.value:
            log = C.create_string_buffer(4096)
            glGetShaderInfoLog(sh, 4096, None, log)  # noqa: F821
            raise RuntimeError("shader compile error:\n" + log.value.decode())
        return sh

    prog = glCreateProgram()  # noqa: F821
    glAttachShader(prog, shader(GL_VERTEX_SHADER, vs_src))  # noqa: F821
    glAttachShader(prog, shader(GL_FRAGMENT_SHADER, fs_src))  # noqa: F821
    glLinkProgram(prog)  # noqa: F821
    ok = C.c_int()
    glGetProgramiv(prog, GL_LINK_STATUS, C.byref(ok))  # noqa: F821
    if not ok.value:
        log = C.create_string_buffer(4096)
        glGetProgramInfoLog(prog, 4096, None, log)  # noqa: F821
        raise RuntimeError("link error:\n" + log.value.decode())
    return prog


class OffscreenTarget:
    """Framebuffer with RGBA8 color + depth/stencil, read back as a NumPy image."""

    def __init__(self, w, h):
        import numpy as np
        self.w, self.h = w, h
        self.fbo = gen(glGenFramebuffers)  # noqa: F821
        glBindFramebuffer(GL_FRAMEBUFFER, self.fbo)  # noqa: F821
        for fmt, att in ((GL_RGBA8, GL_COLOR_ATTACHMENT0), (GL_DEPTH24_STENCIL8, GL_DEPTH_STENCIL_ATTACHMENT)):
            rb = gen(glGenRenderbuffers)  # noqa: F821
            glBindRenderbuffer(GL_RENDERBUFFER, rb)  # noqa: F821
            glRenderbufferStorage(GL_RENDERBUFFER, fmt, w, h)  # noqa: F821
            glFramebufferRenderbuffer(GL_FRAMEBUFFER, att, GL_RENDERBUFFER, rb)  # noqa: F821
        st = glCheckFramebufferStatus(GL_FRAMEBUFFER)  # noqa: F821
        if st != GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError(f"framebuffer incomplete 0x{st:x}")
        self.buf = np.empty((h, w, 4), np.uint8)
        glPixelStorei(GL_PACK_ALIGNMENT, 1)  # noqa: F821

    def bind(self):
        glBindFramebuffer(GL_FRAMEBUFFER, self.fbo)  # noqa: F821
        glViewport(0, 0, self.w, self.h)  # noqa: F821

    def read_raw(self):
        """RGBA rows bottom-up, exactly as the GPU has them (no copy, no flip)."""
        glReadPixels(0, 0, self.w, self.h, GL_RGBA, GL_UNSIGNED_BYTE, self.buf.ctypes.data)  # noqa: F821
        return self.buf

    def read_bgr(self):
        glReadPixels(0, 0, self.w, self.h, GL_RGBA, GL_UNSIGNED_BYTE, self.buf.ctypes.data)  # noqa: F821
        # GL rows start at the bottom; image rows start at the top. RGBA -> BGR for OpenCV.
        # (cv2 does both with NEON; a NumPy [::-1, :, 2::-1] copy took ~13 ms here.)
        import cv2
        return cv2.flip(cv2.cvtColor(self.buf, cv2.COLOR_RGBA2BGR), 0)
