# ====================================================================================================
# FILE: renderer/gles.py  -  our small connection from Python to OpenGL ES (the language of the graphics chip)
#
# OpenGL is a C library. With ctypes we call its functions directly, so no extra Python package is needed.
# EGL is the helper that starts OpenGL without a monitor or window ("headless").
# Parts: _load_gl = makes the gl... functions usable, create_context = starts OpenGL, compile_program = translates
#        shaders, OffscreenTarget = the picture inside the GPU that we draw into and read back
# Used by: ar_renderer.py
# "restype" = what a C function returns, "argtypes" = what it expects. ctypes needs both to call it correctly.
# ====================================================================================================

"""Minimal OpenGL ES 3 binding over EGL, using only ctypes (no extra packages).

Creates a headless (surfaceless) OpenGL ES 3.1 context on the Pi 4 GPU (Mesa
V3D) and renders into an off-screen framebuffer. All GL functions are fetched
with eglGetProcAddress, so libGLESv2 does not need to be installed.
"""
# ctypes: calls functions of C libraries (short name C)
import ctypes as C
# sys: things about the running Python itself (program arguments, import path, exit)
import sys

# Load the EGL library of the system
egl = C.CDLL("libEGL.so.1")
# eglGetProcAddress returns an address ...
egl.eglGetProcAddress.restype = C.c_void_p
# ... and expects a function name
egl.eglGetProcAddress.argtypes = [C.c_char_p]
# eglGetPlatformDisplay returns a "display" (here: the GPU without a monitor) ...
egl.eglGetPlatformDisplay.restype = C.c_void_p
# ... and expects the kind of platform, a native display and options
egl.eglGetPlatformDisplay.argtypes = [C.c_uint, C.c_void_p, C.c_void_p]
# eglInitialize: display, and two places for the version number
egl.eglInitialize.argtypes = [C.c_void_p, C.POINTER(C.c_int), C.POINTER(C.c_int)]
# eglBindAPI: which kind of OpenGL we want
egl.eglBindAPI.argtypes = [C.c_uint]
# eglQueryString returns text ...
egl.eglQueryString.restype = C.c_char_p
# ... and expects the display and what we want to know
egl.eglQueryString.argtypes = [C.c_void_p, C.c_int]
# eglChooseConfig: display, wishes, place for the result, how many, place for the number found
egl.eglChooseConfig.argtypes = [C.c_void_p, C.POINTER(C.c_int), C.POINTER(C.c_void_p), C.c_int, C.POINTER(C.c_int)]
# eglCreateContext returns a "context" (all settings of our OpenGL session) ...
egl.eglCreateContext.restype = C.c_void_p
# ... and expects display, configuration, a context to share with, options
egl.eglCreateContext.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p, C.POINTER(C.c_int)]
# eglMakeCurrent: use this context from now on
egl.eglMakeCurrent.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p]
# eglGetError returns an error number
egl.eglGetError.restype = C.c_int

# Fixed numbers from the EGL standard. "Surfaceless" = without any window
EGL_PLATFORM_SURFACELESS_MESA = 0x31DD
# We want OpenGL ES (the version for small devices)
EGL_OPENGL_ES_API = 0x30A0
# Option: main version
EGL_CONTEXT_MAJOR_VERSION = 0x3098
# Option: sub version
EGL_CONTEXT_MINOR_VERSION = 0x30FB
# Wish: what the configuration must be able to draw
EGL_RENDERABLE_TYPE = 0x3040
# Value for OpenGL ES 3
EGL_OPENGL_ES3_BIT = 0x40
# Wish: kind of window
EGL_SURFACE_TYPE = 0x3033
# Question: which extensions are there?
EGL_EXTENSIONS = 0x3055
# End of an option list
EGL_NONE = 0x3038

# --- GL constants used by the renderer ---
# Fixed numbers from the OpenGL standard: which memories to clear (colour, depth)
GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT = 0x4000, 0x0100
# Switches: depth check, transparency, hiding back sides
GL_DEPTH_TEST, GL_BLEND, GL_CULL_FACE = 0x0B71, 0x0BE2, 0x0B44
# Mixing rule for transparent colours
GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA = 0x0302, 0x0303
# Kinds of shapes: lines, triangles
GL_LINES, GL_TRIANGLES = 0x0001, 0x0004
# Kinds of numbers: bytes, decimal numbers
GL_UNSIGNED_BYTE, GL_FLOAT = 0x1401, 0x1406
# Memory for points, "will not change"
GL_ARRAY_BUFFER, GL_STATIC_DRAW = 0x8892, 0x88E4
# The two kinds of shaders: for corners, for pixels
GL_VERTEX_SHADER, GL_FRAGMENT_SHADER = 0x8B31, 0x8B30
# Questions: did translating / connecting work?
GL_COMPILE_STATUS, GL_LINK_STATUS = 0x8B81, 0x8B82
# A flat picture (texture), texture unit 0
GL_TEXTURE_2D, GL_TEXTURE0 = 0x0DE1, 0x84C0
# How a texture is shrunk / enlarged
GL_TEXTURE_MIN_FILTER, GL_TEXTURE_MAG_FILTER = 0x2801, 0x2800
# What happens at the edges, and soft interpolation
GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE, GL_LINEAR = 0x2802, 0x2803, 0x812F, 0x2601
# Pixel formats: 3 or 4 colour values, 8 bits each
GL_RGB, GL_RGBA, GL_RGB8, GL_RGBA8 = 0x1907, 0x1908, 0x8051, 0x8058
# The picture we draw into, and its memory
GL_FRAMEBUFFER, GL_RENDERBUFFER = 0x8D40, 0x8D41
# Its parts: colour, depth
GL_COLOR_ATTACHMENT0, GL_DEPTH_STENCIL_ATTACHMENT = 0x8CE0, 0x821A
# Depth format, and the answer "picture is complete"
GL_DEPTH24_STENCIL8, GL_FRAMEBUFFER_COMPLETE = 0x88F0, 0x8CD5
# How rows of pixels are packed in memory
GL_UNPACK_ALIGNMENT, GL_PACK_ALIGNMENT = 0x0CF5, 0x0D05
# Questions: name of the GPU, versions
GL_RENDERER, GL_VERSION, GL_SHADING_LANGUAGE_VERSION = 0x1F01, 0x1F02, 0x8B8C
# Question: possible line widths
GL_ALIASED_LINE_WIDTH_RANGE = 0x846E

# Short names for the C types: unsigned number, number, decimal number, address, byte
u, i, f, p, b = C.c_uint, C.c_int, C.c_float, C.c_void_p, C.c_ubyte
# Addresses of numbers
pu, pi_ = C.POINTER(C.c_uint), C.POINTER(C.c_int)
# Table of all OpenGL functions we use: name -> (what it returns, what it expects)
_SIG = {
    # returns a text, for example the name of the GPU
    "glGetString": (C.c_char_p, [u]),
    # returns the last error
    "glGetError": (u, []),
    # asks for a decimal value
    "glGetFloatv": (None, [u, p]),
    # which part of the picture is used
    "glViewport": (None, [i, i, i, i]),
    # background colour
    "glClearColor": (None, [f, f, f, f]),
    # clears the picture
    "glClear": (None, [u]),
    # switches something on
    "glEnable": (None, [u]),
    # switches something off
    "glDisable": (None, [u]),
    # mixing rule for transparency
    "glBlendFunc": (None, [u, u]),
    # write depth: yes / no
    "glDepthMask": (None, [b]),
    # thickness of lines
    "glLineWidth": (None, [f]),
    # how pixels are packed
    "glPixelStorei": (None, [u, i]),
    # waits until the GPU has finished
    "glFinish": (None, []),
    # creates an empty shader
    "glCreateShader": (u, [u]),
    # gives it the source text
    "glShaderSource": (None, [u, i, C.POINTER(C.c_char_p), p]),
    # translates it
    "glCompileShader": (None, [u]),
    # asks: did it work?
    "glGetShaderiv": (None, [u, u, pi_]),
    # gets the error text
    "glGetShaderInfoLog": (None, [u, i, p, C.c_char_p]),
    # creates an empty program (corner shader + pixel shader)
    "glCreateProgram": (u, []),
    # adds a shader to it
    "glAttachShader": (None, [u, u]),
    # connects both
    "glLinkProgram": (None, [u]),
    # asks: did it work?
    "glGetProgramiv": (None, [u, u, pi_]),
    # gets the error text
    "glGetProgramInfoLog": (None, [u, i, p, C.c_char_p]),
    # uses this program from now on
    "glUseProgram": (None, [u]),
    # finds the place of a uniform value by its name
    "glGetUniformLocation": (i, [u, C.c_char_p]),
    # sends a 4x4 matrix
    "glUniformMatrix4fv": (None, [i, i, b, p]),
    # sends 4 numbers (a colour)
    "glUniform4f": (None, [i, f, f, f, f]),
    # sends 1 decimal number
    "glUniform1f": (None, [i, f]),
    # sends 1 whole number
    "glUniform1i": (None, [i, i]),
    # creates memory for points
    "glGenBuffers": (None, [i, pu]),
    # makes it the active one
    "glBindBuffer": (None, [u, u]),
    # copies data into it
    "glBufferData": (None, [u, C.c_ssize_t, p, u]),
    # creates an arrangement object (VAO)
    "glGenVertexArrays": (None, [i, pu]),
    # makes it the active one
    "glBindVertexArray": (None, [u]),
    # describes how the points lie in memory
    "glVertexAttribPointer": (None, [u, i, u, b, i, p]),
    # switches a shader input on
    "glEnableVertexAttribArray": (None, [u]),
    # draws
    "glDrawArrays": (None, [u, i, i]),
    # creates a texture
    "glGenTextures": (None, [i, pu]),
    # makes it the active one
    "glBindTexture": (None, [u, u]),
    # chooses the texture unit
    "glActiveTexture": (None, [u]),
    # changes a texture setting
    "glTexParameteri": (None, [u, u, i]),
    # reserves memory for a texture
    "glTexImage2D": (None, [u, i, i, i, i, i, u, u, p]),
    # replaces the picture in a texture
    "glTexSubImage2D": (None, [u, i, i, i, i, i, u, u, p]),
    # creates a picture to draw into ("framebuffer")
    "glGenFramebuffers": (None, [i, pu]),
    # makes it the active one
    "glBindFramebuffer": (None, [u, u]),
    # creates memory for it
    "glGenRenderbuffers": (None, [i, pu]),
    # makes that memory the active one
    "glBindRenderbuffer": (None, [u, u]),
    # sets its size and format
    "glRenderbufferStorage": (None, [u, u, i, i]),
    # connects memory and picture
    "glFramebufferRenderbuffer": (None, [u, u, u, u]),
    # asks: is the picture complete?
    "glCheckFramebufferStatus": (u, [u]),
    # copies the finished pixels back to us
    "glReadPixels": (None, [i, i, i, i, u, u, p]),
}

# This file itself as an object, so that functions can be added to it
_mod = sys.modules[__name__]


# ----------------------------------------------------------------------------------------------------
# FUNCTION _load_gl(): gets every function of the table from the system
# ----------------------------------------------------------------------------------------------------
def _load_gl():
    # For every entry:
    for name, (res, args) in _SIG.items():
        # ask EGL where the function is in memory
        ptr = egl.eglGetProcAddress(name.encode())
        # Not found:
        if not ptr:
            # stop with an error
            raise RuntimeError(f"GL function {name} not found")
        # Add it to this file under its own name, so that gles.glClear(...) works
        setattr(_mod, name, C.CFUNCTYPE(res, *args)(ptr))


# ----------------------------------------------------------------------------------------------------
# FUNCTION create_context(): starts OpenGL without a monitor
# ----------------------------------------------------------------------------------------------------
def create_context():
    """Headless OpenGL ES 3.1 context. Returns a dict with GL info."""
    # Get the GPU as a "display" without a window
    dpy = egl.eglGetPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, None, None)
    # Did not work:
    if not dpy:
        # stop with an error
        raise RuntimeError("eglGetPlatformDisplay(surfaceless) failed")
    # Places for the version number
    major, minor = C.c_int(), C.c_int()
    # Start EGL
    if not egl.eglInitialize(dpy, C.byref(major), C.byref(minor)):
        # Error: show its number
        raise RuntimeError(f"eglInitialize failed 0x{egl.eglGetError():x}")
    # Which extensions does this EGL have?
    exts = egl.eglQueryString(dpy, EGL_EXTENSIONS).decode()
    # We want OpenGL ES
    egl.eglBindAPI(EGL_OPENGL_ES_API)
    # Options: version 3.1
    ctx_attr = (C.c_int * 5)(EGL_CONTEXT_MAJOR_VERSION, 3, EGL_CONTEXT_MINOR_VERSION, 1, EGL_NONE)
    # No special configuration
    config = None
    # Older systems need one:
    if "EGL_KHR_no_config_context" not in exts:
        # our wishes: OpenGL ES 3, no window
        cfg_attr = (C.c_int * 5)(EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_SURFACE_TYPE, 0, EGL_NONE)
        # places for the answer
        cfg, n = C.c_void_p(), C.c_int()
        # ask for one configuration
        egl.eglChooseConfig(dpy, cfg_attr, C.byref(cfg), 1, C.byref(n))
        # use it if there was one
        config = cfg if n.value else None
    # Create the context
    ctx = egl.eglCreateContext(dpy, config, None, ctx_attr)
    # Did not work:
    if not ctx:
        # stop with an error
        raise RuntimeError(f"eglCreateContext failed 0x{egl.eglGetError():x}")
    # Use it from now on
    if not egl.eglMakeCurrent(dpy, None, None, ctx):
        # or stop with an error
        raise RuntimeError(f"eglMakeCurrent failed 0x{egl.eglGetError():x}")
    # Now the OpenGL functions can be loaded
    _load_gl()
    # Tell the caller what we got:
    return {
        # version of EGL
        "egl": f"{major.value}.{minor.value}",
        # name of the GPU
        "renderer": glGetString(GL_RENDERER).decode(),  # noqa: F821 (loaded at runtime)
        # version of OpenGL
        "version": glGetString(GL_VERSION).decode(),  # noqa: F821
        # version of the shader language
        "glsl": glGetString(GL_SHADING_LANGUAGE_VERSION).decode(),  # noqa: F821
    }


# ----------------------------------------------------------------------------------------------------
# FUNCTION gen(fn): creates one new OpenGL object (all "glGen..." functions work the same way)
# ----------------------------------------------------------------------------------------------------
def gen(fn):
    # Place for its number
    v = C.c_uint()
    # Ask for 1 object
    fn(1, C.byref(v))
    # Return its number
    return v.value


# ----------------------------------------------------------------------------------------------------
# FUNCTION compile_program(vs_src, fs_src): source text of two shaders -> program for the GPU
# ----------------------------------------------------------------------------------------------------
def compile_program(vs_src, fs_src):
    # ------------------------------------------------------------------------------------------------
    # INNER FUNCTION shader(kind, src): translates one shader
    # ------------------------------------------------------------------------------------------------
    def shader(kind, src):
        # Create it
        sh = glCreateShader(kind)  # noqa: F821
        # The text as a C string
        s = C.c_char_p(src.encode())
        # Give it to OpenGL
        glShaderSource(sh, 1, C.byref(s), None)  # noqa: F821
        # Translate
        glCompileShader(sh)  # noqa: F821
        # Place for the answer
        ok = C.c_int()
        # Did it work?
        glGetShaderiv(sh, GL_COMPILE_STATUS, C.byref(ok))  # noqa: F821
        # No:
        if not ok.value:
            # space for the error text
            log = C.create_string_buffer(4096)
            # get it
            glGetShaderInfoLog(sh, 4096, None, log)  # noqa: F821
            # and stop with it
            raise RuntimeError("shader compile error:\n" + log.value.decode())
        # Return the shader
        return sh

    # An empty program
    prog = glCreateProgram()  # noqa: F821
    # Add the translated corner shader
    glAttachShader(prog, shader(GL_VERTEX_SHADER, vs_src))  # noqa: F821
    # Add the translated pixel shader
    glAttachShader(prog, shader(GL_FRAGMENT_SHADER, fs_src))  # noqa: F821
    # Connect them
    glLinkProgram(prog)  # noqa: F821
    # Place for the answer
    ok = C.c_int()
    # Did it work?
    glGetProgramiv(prog, GL_LINK_STATUS, C.byref(ok))  # noqa: F821
    # No:
    if not ok.value:
        # space for the error text
        log = C.create_string_buffer(4096)
        # get it
        glGetProgramInfoLog(prog, 4096, None, log)  # noqa: F821
        # and stop with it
        raise RuntimeError("link error:\n" + log.value.decode())
    # Return the program
    return prog


# ----------------------------------------------------------------------------------------------------
# CLASS OffscreenTarget: the picture inside the GPU that we draw into
# ----------------------------------------------------------------------------------------------------
class OffscreenTarget:
    """Framebuffer with RGBA8 color + depth/stencil, read back as a NumPy image."""

    # ------------------------------------------------------------------------------------------------
    # __init__(w, h): creates it
    # ------------------------------------------------------------------------------------------------
    def __init__(self, w, h):
        # numpy is only needed here
        import numpy as np
        # Its size
        self.w, self.h = w, h
        # Create the picture object
        self.fbo = gen(glGenFramebuffers)  # noqa: F821
        # Make it the active one
        glBindFramebuffer(GL_FRAMEBUFFER, self.fbo)  # noqa: F821
        # It needs two memories: colours, and depth
        for fmt, att in ((GL_RGBA8, GL_COLOR_ATTACHMENT0), (GL_DEPTH24_STENCIL8, GL_DEPTH_STENCIL_ATTACHMENT)):
            # Create the memory
            rb = gen(glGenRenderbuffers)  # noqa: F821
            # make it the active one
            glBindRenderbuffer(GL_RENDERBUFFER, rb)  # noqa: F821
            # set format and size
            glRenderbufferStorage(GL_RENDERBUFFER, fmt, w, h)  # noqa: F821
            # and connect it with the picture
            glFramebufferRenderbuffer(GL_FRAMEBUFFER, att, GL_RENDERBUFFER, rb)  # noqa: F821
        # Is everything complete?
        st = glCheckFramebufferStatus(GL_FRAMEBUFFER)  # noqa: F821
        # No:
        if st != GL_FRAMEBUFFER_COMPLETE:
            # stop with an error
            raise RuntimeError(f"framebuffer incomplete 0x{st:x}")
        # Space in normal memory for the finished picture (4 values per pixel)
        self.buf = np.empty((h, w, 4), np.uint8)
        # Rows are packed without gaps
        glPixelStorei(GL_PACK_ALIGNMENT, 1)  # noqa: F821

    # ------------------------------------------------------------------------------------------------
    # bind(): from now on everything is drawn into this picture
    # ------------------------------------------------------------------------------------------------
    def bind(self):
        # Make it the active one
        glBindFramebuffer(GL_FRAMEBUFFER, self.fbo)  # noqa: F821
        # Use its whole area
        glViewport(0, 0, self.w, self.h)  # noqa: F821

    # ------------------------------------------------------------------------------------------------
    # read_raw(): copies the finished picture into normal memory (the fast way)
    # ------------------------------------------------------------------------------------------------
    def read_raw(self):
        """RGBA rows bottom-up, exactly as the GPU has them (no copy, no flip)."""
        # Copy all pixels
        glReadPixels(0, 0, self.w, self.h, GL_RGBA, GL_UNSIGNED_BYTE, self.buf.ctypes.data)  # noqa: F821
        # Return them; the first row is the BOTTOM of the picture
        return self.buf

    # ------------------------------------------------------------------------------------------------
    # read_bgr(): the same as a normal OpenCV picture
    # ------------------------------------------------------------------------------------------------
    def read_bgr(self):
        # Copy all pixels
        glReadPixels(0, 0, self.w, self.h, GL_RGBA, GL_UNSIGNED_BYTE, self.buf.ctypes.data)  # noqa: F821
        # GL rows start at the bottom; image rows start at the top. RGBA -> BGR for OpenCV.
        # (cv2 does both with NEON; a NumPy [::-1, :, 2::-1] copy took ~13 ms here.)
        # OpenCV is only needed here
        import cv2
        # Change the colour order and turn it the right way up
        return cv2.flip(cv2.cvtColor(self.buf, cv2.COLOR_RGBA2BGR), 0)
