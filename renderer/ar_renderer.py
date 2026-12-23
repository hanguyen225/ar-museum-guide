"""WP2: OpenGL ES 3 AR renderer.

Draws the camera frame as a full-screen background, then for every tracked
marker draws 3D content locked to the marker's pose:
  - a glowing wireframe outline box (stands in for the exhibit outline)
  - translucent faces on that box
  - a lit, spinning "info pin" floating above it
or, for a marker with an exhibit package, the exhibit's own 3D model (OBJ, see
objmodel.py) placed by its model matrix, animated by the narration cues.
Camera intrinsics K give the projection matrix; rvec/tvec from solvePnP give
the model-view matrix (OpenCV -> OpenGL axis flip applied).
"""
import ctypes as C

import cv2
import numpy as np

import gles as G

BG_VS = """#version 300 es
layout(location=0) in vec2 pos;
out vec2 uv;
void main() {
    uv = vec2((pos.x + 1.0) * 0.5, (1.0 - pos.y) * 0.5);  // image row 0 = top
    gl_Position = vec4(pos, 0.0, 1.0);
}"""
BG_FS = """#version 300 es
precision mediump float;
uniform sampler2D tex;
in vec2 uv;
out vec4 color;
void main() { color = vec4(texture(tex, uv).rgb, 1.0); }
"""
MESH_VS = """#version 300 es
layout(location=0) in vec3 p;
layout(location=1) in vec3 n;
uniform mat4 mvp;
uniform mat4 mv;
out vec3 vn;
void main() {
    vn = normalize(mat3(mv) * n);
    gl_Position = mvp * vec4(p, 1.0);
}"""
MESH_FS = """#version 300 es
precision mediump float;
uniform vec4 col;
uniform float lit;
in vec3 vn;
out vec4 color;
void main() {
    vec3 L = normalize(vec3(0.3, 0.6, 1.0));        // light from behind the viewer, a bit above
    float d = 0.35 + 0.65 * abs(dot(normalize(vn), L));
    color = vec4(col.rgb * mix(1.0, d, lit), col.a);
}"""

FLIP = np.diag([1.0, -1.0, -1.0, 1.0])  # OpenCV camera (y down, z forward) -> OpenGL (y up, z back)


def projection_from_K(K, w, h, near=0.01, far=20.0):
    fx, fy, cx, cy = K[0, 0], K[1, 1], K[0, 2], K[1, 2]
    return np.array([
        [2 * fx / w, 0, 1 - 2 * cx / w, 0],
        [0, 2 * fy / h, 2 * cy / h - 1, 0],
        [0, 0, -(far + near) / (far - near), -2 * far * near / (far - near)],
        [0, 0, -1, 0]], np.float64)


def view_from_pose(rvec, tvec):
    M = np.eye(4)
    M[:3, :3] = cv2.Rodrigues(np.asarray(rvec, np.float64))[0]
    M[:3, 3] = np.ravel(tvec)
    return FLIP @ M


def _T(x, y, z):
    M = np.eye(4)
    M[:3, 3] = (x, y, z)
    return M


def _S(s):
    return np.diag([s, s, s, 1.0])


def _Rz(a):
    c, s = np.cos(a), np.sin(a)
    M = np.eye(4)
    M[:2, :2] = [[c, -s], [s, c]]
    return M


def _cube():
    """Unit box from (-0.5,-0.5,0) to (0.5,0.5,1): triangles with normals, plus edge lines."""
    v = np.array([[x, y, z] for z in (0, 1) for y in (-0.5, 0.5) for x in (-0.5, 0.5)], np.float32)
    faces = [((0, 1, 3, 2), (0, 0, -1)), ((4, 6, 7, 5), (0, 0, 1)), ((0, 4, 5, 1), (0, -1, 0)),
             ((2, 3, 7, 6), (0, 1, 0)), ((0, 2, 6, 4), (-1, 0, 0)), ((1, 5, 7, 3), (1, 0, 0))]
    tri = []
    for (a, b_, c, d), n in faces:
        for k in (a, b_, c, a, c, d):
            tri.append([*v[k], *n])
    edges = [(0, 1), (1, 3), (3, 2), (2, 0), (4, 5), (5, 7), (7, 6), (6, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
    lines = [[*v[k], 0, 0, 1] for e in edges for k in e]
    return np.array(tri, np.float32), np.array(lines, np.float32)


def _octahedron():
    P = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], np.float32)
    F = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
    tri = []
    for a, b_, c in F:
        n = np.cross(P[b_] - P[a], P[c] - P[a])
        n /= np.linalg.norm(n)
        for k in (a, b_, c):
            tri.append([*P[k], *n])
    return np.array(tri, np.float32)


class Mesh:
    def __init__(self, data, mode):
        self.mode, self.count = mode, len(data)
        self.vao = G.gen(G.glGenVertexArrays)
        G.glBindVertexArray(self.vao)
        vbo = G.gen(G.glGenBuffers)
        G.glBindBuffer(G.GL_ARRAY_BUFFER, vbo)
        data = np.ascontiguousarray(data, np.float32)
        G.glBufferData(G.GL_ARRAY_BUFFER, data.nbytes, data.ctypes.data, G.GL_STATIC_DRAW)
        stride = data.shape[1] * 4
        G.glVertexAttribPointer(0, 3 if data.shape[1] > 2 else 2, G.GL_FLOAT, 0, stride, None)
        G.glEnableVertexAttribArray(0)
        if data.shape[1] == 6:
            G.glVertexAttribPointer(1, 3, G.GL_FLOAT, 0, stride, C.c_void_p(12))
            G.glEnableVertexAttribArray(1)
        G.glBindVertexArray(0)

    def draw(self):
        G.glBindVertexArray(self.vao)
        G.glDrawArrays(self.mode, 0, self.count)


class ARRenderer:
    def __init__(self, K, w=640, h=480):
        self.info = G.create_context()
        self.w, self.h = w, h
        self.target = G.OffscreenTarget(w, h)
        self.P = projection_from_K(K, w, h)

        self.bg_prog = G.compile_program(BG_VS, BG_FS)
        self.mesh_prog = G.compile_program(MESH_VS, MESH_FS)
        self.u_mvp = G.glGetUniformLocation(self.mesh_prog, b"mvp")
        self.u_mv = G.glGetUniformLocation(self.mesh_prog, b"mv")
        self.u_col = G.glGetUniformLocation(self.mesh_prog, b"col")
        self.u_lit = G.glGetUniformLocation(self.mesh_prog, b"lit")

        self.quad = Mesh(np.array([[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]], np.float32), G.GL_TRIANGLES)
        tri, lines = _cube()
        self.box_tri = Mesh(tri, G.GL_TRIANGLES)
        self.box_lines = Mesh(lines, G.GL_LINES)
        self.pin = Mesh(_octahedron(), G.GL_TRIANGLES)

        self.tex = G.gen(G.glGenTextures)
        G.glBindTexture(G.GL_TEXTURE_2D, self.tex)
        for k, v in ((G.GL_TEXTURE_MIN_FILTER, G.GL_LINEAR), (G.GL_TEXTURE_MAG_FILTER, G.GL_LINEAR),
                     (G.GL_TEXTURE_WRAP_S, G.GL_CLAMP_TO_EDGE), (G.GL_TEXTURE_WRAP_T, G.GL_CLAMP_TO_EDGE)):
            G.glTexParameteri(G.GL_TEXTURE_2D, k, v)
        G.glPixelStorei(G.GL_UNPACK_ALIGNMENT, 1)
        # RGBA upload is ~4x faster than RGB on V3D (1.7 vs 6.5 ms at 640x480)
        G.glTexImage2D(G.GL_TEXTURE_2D, 0, G.GL_RGBA8, w, h, 0, G.GL_RGBA, G.GL_UNSIGNED_BYTE, None)
        G.glBlendFunc(G.GL_SRC_ALPHA, G.GL_ONE_MINUS_SRC_ALPHA)

    def load_mesh(self, data):
        """float32 rows [x y z nx ny nz] (objmodel.load_obj) -> GPU mesh for render() items."""
        return Mesh(data, G.GL_TRIANGLES)

    def _set(self, model_view, color, lit):
        mvp = self.P @ model_view
        # NumPy is row-major; GL expects column-major -> upload the transpose.
        G.glUniformMatrix4fv(self.u_mvp, 1, 0, np.ascontiguousarray(mvp.T, np.float32).ctypes.data)
        G.glUniformMatrix4fv(self.u_mv, 1, 0, np.ascontiguousarray(model_view.T, np.float32).ctypes.data)
        G.glUniform4f(self.u_col, *color)
        G.glUniform1f(self.u_lit, lit)

    def render(self, frame_bgr, items, t, raw=False):
        """items: list of (rvec, tvec, size_m, color_rgb) or (rvec, tvec, size_m, color_rgb, model)
        where model = {"mesh": load_mesh(...), "M": 4x4 model matrix in the marker frame}.
        Returns the composited BGR image, or with raw=True the GPU's RGBA buffer (rows
        bottom-up) for the fast TFT path."""
        self.target.bind()
        G.glClear(G.GL_COLOR_BUFFER_BIT | G.GL_DEPTH_BUFFER_BIT)

        # 1) camera background
        G.glDisable(G.GL_DEPTH_TEST)
        G.glUseProgram(self.bg_prog)
        G.glActiveTexture(G.GL_TEXTURE0)
        G.glBindTexture(G.GL_TEXTURE_2D, self.tex)
        rgba = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGBA)
        G.glTexSubImage2D(G.GL_TEXTURE_2D, 0, 0, 0, self.w, self.h, G.GL_RGBA, G.GL_UNSIGNED_BYTE, rgba.ctypes.data)
        self.quad.draw()

        # 2) 3D content per marker
        G.glEnable(G.GL_DEPTH_TEST)
        G.glUseProgram(self.mesh_prog)
        for rvec, tvec, s, col, *model in items:
            V = view_from_pose(rvec, tvec)
            if model and model[0]:
                # exhibit model: thin outline of the marker square + the lit model
                G.glLineWidth(2.0)
                self._set(V @ np.diag([s, s, 0.02 * s, 1.0]), (*col, 1.0), 0.0)
                self.box_lines.draw()
                self._set(V @ model[0]["M"], (*col, 1.0), 1.0)
                model[0]["mesh"].draw()
                continue
            box = V @ _S(s)
            G.glLineWidth(3.0)
            self._set(box, (*col, 1.0), 0.0)
            self.box_lines.draw()
            pin = V @ _T(0, 0, 1.45 * s) @ _Rz(1.5 * t) @ _S(0.28 * s) @ np.diag([1, 1, 1.4, 1])
            self._set(pin, (1.0, 0.8, 0.2, 1.0), 1.0)
            self.pin.draw()
        # translucent faces last, without writing depth, so they do not hide each other
        G.glEnable(G.GL_BLEND)
        G.glDepthMask(0)
        for rvec, tvec, s, col, *model in items:
            if model and model[0]:
                continue
            self._set(view_from_pose(rvec, tvec) @ _S(s), (*col, 0.22), 1.0)
            self.box_tri.draw()
        G.glDepthMask(1)
        G.glDisable(G.GL_BLEND)

        return self.target.read_raw() if raw else self.target.read_bgr()
