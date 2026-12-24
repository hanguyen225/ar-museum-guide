# ====================================================================================================
# FILE: renderer/ar_renderer.py  -  DRAWS THE 3D MODELS on top of the camera picture, with the graphics chip (GPU)
#
# Idea: the camera picture is drawn first as a flat background. Then every model is moved, turned and scaled with
# 4x4 matrices so that it stands exactly on its marker.
#   model matrix      where the model stands relative to the marker (content.py)
#   view matrix       where the marker is relative to the camera (from the tracker)
#   projection matrix how the camera lens turns 3D points into pixels (from the calibration)
#   mvp               all three multiplied: model point -> place on the screen
#
# Words: shader = small program that runs inside the GPU; vertex = corner point; fragment = pixel; mesh = 3D model made
# of triangles; texture = picture inside the GPU; uniform = value sent from Python to a shader; normal = direction
# a surface points to (needed for light).
# Used by: ar_tft.py, ar_live.py, content_preview.py.  Uses: gles.py (access to the OpenGL functions)
# ====================================================================================================

"""WP2: OpenGL ES 3 AR renderer.

Draws the camera frame as a full-screen background, then for every tracked
marker draws 3D content locked to the marker's pose:
  - a glowing wireframe outline box (stands in for the exhibit outline)
  - translucent faces on that box
  - a lit, spinning "info pin" floating above it
Markers that belong to an exhibit package (renderer/content.py) instead get that
exhibit's own 3D model, lit and coloured, plus a thin frame around the marker.
Camera intrinsics K give the projection matrix; rvec/tvec from solvePnP give
the model-view matrix (OpenCV -> OpenGL axis flip applied).
"""
# ctypes: needed here only to pass a byte position to OpenGL (short name C)
import ctypes as C

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np

# gles.py: our own small connection to OpenGL ES (short name G)
import gles as G

# ----------------------------------------------------------------------------------------------------
# SHADER 1a: background, for each corner of a rectangle that covers the whole screen
#   version 300 es            language version of the shader
#   in vec2 pos               input: corner position, from -1 to 1
#   out vec2 uv               output: which place of the camera picture belongs to this corner (0 to 1)
#   uv = ...                  converts -1..1 into 0..1 and turns y around, because row 0 of a picture is at the top
#   gl_Position = ...         the corner stays where it is
# ----------------------------------------------------------------------------------------------------
BG_VS = """#version 300 es
layout(location=0) in vec2 pos;
out vec2 uv;
void main() {
    uv = vec2((pos.x + 1.0) * 0.5, (1.0 - pos.y) * 0.5);  // image row 0 = top
    gl_Position = vec4(pos, 0.0, 1.0);
}"""
# ----------------------------------------------------------------------------------------------------
# SHADER 1b: background, for each pixel
#   precision mediump float   medium accuracy is enough
#   uniform sampler2D tex     the camera picture
#   in vec2 uv                position in that picture (from shader 1a)
#   color = texture(...)      the pixel gets the colour of the camera picture; 1.0 = not transparent
# ----------------------------------------------------------------------------------------------------
BG_FS = """#version 300 es
precision mediump float;
uniform sampler2D tex;
in vec2 uv;
out vec4 color;
void main() { color = vec4(texture(tex, uv).rgb, 1.0); }
"""
# ----------------------------------------------------------------------------------------------------
# SHADER 2a: 3D models, for each corner of a triangle
#   in vec3 p, in vec3 n      position of the corner and its normal
#   uniform mat4 mvp, mv      the matrices described at the top (mv = without the projection)
#   vn = normalize(...)       turn the normal like the model (mat3 = only the rotation part)
#   gl_Position = mvp * p     where the corner lands on the screen
# ----------------------------------------------------------------------------------------------------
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
# ----------------------------------------------------------------------------------------------------
# SHADER 2b: 3D models, for each pixel
#   uniform vec4 col          colour and transparency of the model
#   uniform float lit         1 = with light and shadow, 0 = plain colour (used for lines)
#   vec3 L                    direction of the light
#   float d = ...             brightness: 0.35 basic light + up to 0.65 if the surface faces the light
#   color = ...               colour x brightness; mix() chooses between "1.0" and "d" with the value lit
# ----------------------------------------------------------------------------------------------------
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

# OpenCV and OpenGL disagree about the axes: y and z point the other way. This matrix changes their signs
FLIP = np.diag([1.0, -1.0, -1.0, 1.0])  # OpenCV camera (y down, z forward) -> OpenGL (y up, z back)


# ----------------------------------------------------------------------------------------------------
# FUNCTION projection_from_K(K, w, h, near, far): camera matrix K -> projection matrix for OpenGL
# near / far = nearest and farthest distance that is drawn (1 cm to 20 m)
# ----------------------------------------------------------------------------------------------------
def projection_from_K(K, w, h, near=0.01, far=20.0):
    # Focal lengths and picture centre from K
    fx, fy, cx, cy = K[0, 0], K[1, 1], K[0, 2], K[1, 2]
    # The 4x4 matrix; the formulas come from comparing the pixel formula of K with OpenGL's range -1..1
    return np.array([
        # Row 1: x on the screen
        [2 * fx / w, 0, 1 - 2 * cx / w, 0],
        # Row 2: y on the screen
        [0, 2 * fy / h, 2 * cy / h - 1, 0],
        # Row 3: depth, used to decide what is in front
        [0, 0, -(far + near) / (far - near), -2 * far * near / (far - near)],
        # Row 4: makes OpenGL divide by the distance, so far things look smaller
        [0, 0, -1, 0]], np.float64)


# ----------------------------------------------------------------------------------------------------
# FUNCTION view_from_pose(rvec, tvec): position of a marker -> 4x4 matrix "marker to camera"
# ----------------------------------------------------------------------------------------------------
def view_from_pose(rvec, tvec):
    # Start with the "do nothing" matrix
    M = np.eye(4)
    # Upper left 3x3 part = rotation of the marker
    M[:3, :3] = cv2.Rodrigues(np.asarray(rvec, np.float64))[0]
    # Right column = position of the marker
    M[:3, 3] = np.ravel(tvec)
    # Change to the axes of OpenGL
    return FLIP @ M


# ----------------------------------------------------------------------------------------------------
# FUNCTION _T(x, y, z): matrix that moves something
# ----------------------------------------------------------------------------------------------------
def _T(x, y, z):
    # Start with "do nothing"
    M = np.eye(4)
    # Put the shift into the right column
    M[:3, 3] = (x, y, z)
    # Return it
    return M


# ----------------------------------------------------------------------------------------------------
# FUNCTION _S(s): matrix that makes something s times bigger
# ----------------------------------------------------------------------------------------------------
def _S(s):
    # The scale stands on the diagonal
    return np.diag([s, s, s, 1.0])


# ----------------------------------------------------------------------------------------------------
# FUNCTION _Rz(a): matrix that turns around the z axis by the angle a (in radians)
# ----------------------------------------------------------------------------------------------------
def _Rz(a):
    # Cosine and sine of the angle
    c, s = np.cos(a), np.sin(a)
    # Start with "do nothing"
    M = np.eye(4)
    # The usual 2D rotation in the x/y part
    M[:2, :2] = [[c, -s], [s, c]]
    # Return it
    return M


# ----------------------------------------------------------------------------------------------------
# FUNCTION _cube(): the corner points of a box with side 1, standing on the marker (placeholder for unknown markers)
# ----------------------------------------------------------------------------------------------------
def _cube():
    """Unit box from (-0.5,-0.5,0) to (0.5,0.5,1): triangles with normals, plus edge lines."""
    # The 8 corners: every combination of low/high z, y and x
    v = np.array([[x, y, z] for z in (0, 1) for y in (-0.5, 0.5) for x in (-0.5, 0.5)], np.float32)
    # The 6 sides: four corner numbers each, and the direction the side points to (normal)
    faces = [((0, 1, 3, 2), (0, 0, -1)), ((4, 6, 7, 5), (0, 0, 1)), ((0, 4, 5, 1), (0, -1, 0)),
             ((2, 3, 7, 6), (0, 1, 0)), ((0, 2, 6, 4), (-1, 0, 0)), ((1, 5, 7, 3), (1, 0, 0))]
    # List of triangle corners
    tri = []
    # For each side with the corners a, b, c, d and the normal n:
    for (a, b_, c, d), n in faces:
        # make two triangles, a-b-c and a-c-d
        for k in (a, b_, c, a, c, d):
            # add position + normal of each corner
            tri.append([*v[k], *n])
    # The 12 edges as pairs of corner numbers
    edges = [(0, 1), (1, 3), (3, 2), (2, 0), (4, 5), (5, 7), (7, 6), (6, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
    # Two points per edge; the normal (0, 0, 1) is only a filler, because lines get no light
    lines = [[*v[k], 0, 0, 1] for e in edges for k in e]
    # Return triangles and lines as arrays of 32-bit numbers
    return np.array(tri, np.float32), np.array(lines, np.float32)


# ----------------------------------------------------------------------------------------------------
# FUNCTION _octahedron(): a diamond shape with 8 sides, the turning "pin" above unknown markers
# ----------------------------------------------------------------------------------------------------
def _octahedron():
    # Its 6 corners
    P = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], np.float32)
    # Its 8 triangles
    F = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
    # List of triangle corners
    tri = []
    # For each triangle:
    for a, b_, c in F:
        # the cross product of two edges is perpendicular to the triangle = its normal
        n = np.cross(P[b_] - P[a], P[c] - P[a])
        # make the normal 1 long
        n /= np.linalg.norm(n)
        # for its three corners:
        for k in (a, b_, c):
            # add position + normal
            tri.append([*P[k], *n])
    # Return them as an array
    return np.array(tri, np.float32)


# ----------------------------------------------------------------------------------------------------
# CLASS Mesh: one 3D shape that is stored inside the GPU
# ----------------------------------------------------------------------------------------------------
class Mesh:
    # ------------------------------------------------------------------------------------------------
    # __init__(data, mode): sends the points to the GPU once
    # data = one row per point (x y z nx ny nz), mode = triangles or lines
    # ------------------------------------------------------------------------------------------------
    def __init__(self, data, mode):
        # Remember the kind of shape and the number of points
        self.mode, self.count = mode, len(data)
        # VAO = an object that remembers how the data is arranged
        self.vao = G.gen(G.glGenVertexArrays)
        # Make it the active one
        G.glBindVertexArray(self.vao)
        # VBO = a piece of GPU memory
        vbo = G.gen(G.glGenBuffers)
        # Make it the active one
        G.glBindBuffer(G.GL_ARRAY_BUFFER, vbo)
        # 32-bit numbers, one after the other in memory
        data = np.ascontiguousarray(data, np.float32)
        # Copy them into the GPU; STATIC = they will not change
        G.glBufferData(G.GL_ARRAY_BUFFER, data.nbytes, data.ctypes.data, G.GL_STATIC_DRAW)
        # Number of bytes from one point to the next (4 bytes per number)
        stride = data.shape[1] * 4
        # Input 0 of the shader = position: 3 numbers (2 for the flat background), at the start of each row
        G.glVertexAttribPointer(0, 3 if data.shape[1] > 2 else 2, G.GL_FLOAT, 0, stride, None)
        # Switch input 0 on
        G.glEnableVertexAttribArray(0)
        # If the rows also contain a normal:
        if data.shape[1] == 6:
            # input 1 of the shader = normal: 3 numbers, starting 12 bytes later
            G.glVertexAttribPointer(1, 3, G.GL_FLOAT, 0, stride, C.c_void_p(12))
            # switch input 1 on
            G.glEnableVertexAttribArray(1)
        # Done, no active VAO
        G.glBindVertexArray(0)

    # ------------------------------------------------------------------------------------------------
    # draw(): draws this shape
    # ------------------------------------------------------------------------------------------------
    def draw(self):
        # Make its data the active one
        G.glBindVertexArray(self.vao)
        # Draw all its points
        G.glDrawArrays(self.mode, 0, self.count)


# ----------------------------------------------------------------------------------------------------
# CLASS ARRenderer: draws one complete picture
# ----------------------------------------------------------------------------------------------------
class ARRenderer:
    # ------------------------------------------------------------------------------------------------
    # __init__(K, w, h): prepares everything that is needed only once
    # ------------------------------------------------------------------------------------------------
    def __init__(self, K, w=640, h=480):
        # Start OpenGL; info = name and version of the graphics chip
        self.info = G.create_context()
        # Picture size
        self.w, self.h = w, h
        # A picture inside the GPU that we draw into (no monitor needed)
        self.target = G.OffscreenTarget(w, h)
        # The projection matrix of our camera
        self.P = projection_from_K(K, w, h)

        # Translate the two background shaders into a GPU program
        self.bg_prog = G.compile_program(BG_VS, BG_FS)
        # The same for the two model shaders
        self.mesh_prog = G.compile_program(MESH_VS, MESH_FS)
        # Ask where the value "mvp" is stored in that program ...
        self.u_mvp = G.glGetUniformLocation(self.mesh_prog, b"mvp")
        # ... and "mv" ...
        self.u_mv = G.glGetUniformLocation(self.mesh_prog, b"mv")
        # ... and the colour ...
        self.u_col = G.glGetUniformLocation(self.mesh_prog, b"col")
        # ... and the light switch
        self.u_lit = G.glGetUniformLocation(self.mesh_prog, b"lit")

        # Two triangles that cover the whole screen, for the camera picture
        self.quad = Mesh(np.array([[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]], np.float32), G.GL_TRIANGLES)
        # The placeholder box
        tri, lines = _cube()
        # Its sides
        self.box_tri = Mesh(tri, G.GL_TRIANGLES)
        # Its edges
        self.box_lines = Mesh(lines, G.GL_LINES)
        # The diamond above it
        self.pin = Mesh(_octahedron(), G.GL_TRIANGLES)
        # Here the real exhibits will be stored
        self.models = {}                       # marker id -> Mesh of that exhibit's model

        # Create a texture for the camera picture
        self.tex = G.gen(G.glGenTextures)
        # Make it the active one
        G.glBindTexture(G.GL_TEXTURE_2D, self.tex)
        # Its settings: soft enlarging and shrinking (LINEAR) ...
        for k, v in ((G.GL_TEXTURE_MIN_FILTER, G.GL_LINEAR), (G.GL_TEXTURE_MAG_FILTER, G.GL_LINEAR),
                     # ... and no repeating at the edges
                     (G.GL_TEXTURE_WRAP_S, G.GL_CLAMP_TO_EDGE), (G.GL_TEXTURE_WRAP_T, G.GL_CLAMP_TO_EDGE)):
            # Set each of them
            G.glTexParameteri(G.GL_TEXTURE_2D, k, v)
        # Rows of pixels are packed without gaps
        G.glPixelStorei(G.GL_UNPACK_ALIGNMENT, 1)
        # RGBA upload is ~4x faster than RGB on V3D (1.7 vs 6.5 ms at 640x480)
        # Reserve the memory for the texture (still empty)
        G.glTexImage2D(G.GL_TEXTURE_2D, 0, G.GL_RGBA8, w, h, 0, G.GL_RGBA, G.GL_UNSIGNED_BYTE, None)
        # How transparent colours are mixed: new x alpha + old x (1 - alpha)
        G.glBlendFunc(G.GL_SRC_ALPHA, G.GL_ONE_MINUS_SRC_ALPHA)

    # ------------------------------------------------------------------------------------------------
    # add_exhibit(exhibit): sends the 3D model of one exhibit to the GPU
    # ------------------------------------------------------------------------------------------------
    def add_exhibit(self, exhibit):
        """Upload an exhibit's model to the GPU once (content.Exhibit)."""
        # Store it under its marker ID
        self.models[exhibit.marker_id] = Mesh(exhibit.triangles, G.GL_TRIANGLES)

    # ------------------------------------------------------------------------------------------------
    # _set(model_view, color, lit): sends the values for the next shape to the shader
    # ------------------------------------------------------------------------------------------------
    def _set(self, model_view, color, lit):
        # Complete matrix: projection x (view and model)
        mvp = self.P @ model_view
        # NumPy is row-major; GL expects column-major -> upload the transpose.
        # Send it (".T" swaps rows and columns, because OpenGL stores matrices the other way round)
        G.glUniformMatrix4fv(self.u_mvp, 1, 0, np.ascontiguousarray(mvp.T, np.float32).ctypes.data)
        # Send the matrix without the projection, needed for the light
        G.glUniformMatrix4fv(self.u_mv, 1, 0, np.ascontiguousarray(model_view.T, np.float32).ctypes.data)
        # Send the colour (red, green, blue, alpha)
        G.glUniform4f(self.u_col, *color)
        # Light on or off
        G.glUniform1f(self.u_lit, lit)

    # ------------------------------------------------------------------------------------------------
    # render(frame_bgr, items, t, raw): draws one picture
    # frame_bgr = camera picture (with name tags), items = visible markers, t = time in seconds (for turning models)
    # ------------------------------------------------------------------------------------------------
    def render(self, frame_bgr, items, t, raw=False):
        """items: list of (rvec, tvec, size_m, color_rgb[, exhibit]). Without an exhibit (or None) a marker
        gets the placeholder box + pin; with one, the exhibit's model (see add_exhibit).
        Returns the composited BGR image, or with raw=True the GPU's RGBA buffer (rows bottom-up)."""
        # Give every item 5 parts; no exhibit = None
        items = [it if len(it) == 5 else (*it, None) for it in items]
        # Markers without a model: placeholder box
        plain = [it for it in items if it[4] is None or it[4].marker_id not in self.models]
        # Markers with a model
        shown = [it for it in items if it[4] is not None and it[4].marker_id in self.models]
        # Draw into our picture in the GPU
        self.target.bind()
        # Clear colours and depth
        G.glClear(G.GL_COLOR_BUFFER_BIT | G.GL_DEPTH_BUFFER_BIT)

        # 1) camera background
        # The background is behind everything: no depth check
        G.glDisable(G.GL_DEPTH_TEST)
        # Use the background shaders
        G.glUseProgram(self.bg_prog)
        # Texture unit 0 ...
        G.glActiveTexture(G.GL_TEXTURE0)
        # ... holds our camera texture
        G.glBindTexture(G.GL_TEXTURE_2D, self.tex)
        # Change the colour order to RGBA (faster for this GPU)
        rgba = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGBA)
        # Copy the camera picture into the texture
        G.glTexSubImage2D(G.GL_TEXTURE_2D, 0, 0, 0, self.w, self.h, G.GL_RGBA, G.GL_UNSIGNED_BYTE, rgba.ctypes.data)
        # Draw it
        self.quad.draw()

        # 2) 3D content per marker
        # From now on nearer things cover farther things
        G.glEnable(G.GL_DEPTH_TEST)
        # Use the model shaders
        G.glUseProgram(self.mesh_prog)
        # For every marker with an exhibit:
        for rvec, tvec, s, col, ex in shown:
            # where is the marker?
            V = view_from_pose(rvec, tvec)
            # Lines 2 pixels thick
            G.glLineWidth(2.0)                    # thin frame on the marker: shows what is tracked
            # A flat frame with the size of the marker, plain colour ...
            self._set(V @ _S(s) @ np.diag([1, 1, 0.001, 1]), (*col, 1.0), 0.0)
            # ... shows which marker was recognised
            self.box_lines.draw()
            # Matrix of the model (place, size, rotation), its colour, with light
            self._set(V @ ex.model_matrix(t, s), (*ex.color, 1.0), 1.0)
            # Draw the model
            self.models[ex.marker_id].draw()
        # For every marker without an exhibit:
        for rvec, tvec, s, col, _ in plain:
            # where is the marker?
            V = view_from_pose(rvec, tvec)
            # A box as big as the marker
            box = V @ _S(s)
            # Lines 3 pixels thick
            G.glLineWidth(3.0)
            # Plain colour
            self._set(box, (*col, 1.0), 0.0)
            # Draw the edges of the box
            self.box_lines.draw()
            # The diamond: above the box, turning with the time, small and a little stretched
            pin = V @ _T(0, 0, 1.45 * s) @ _Rz(1.5 * t) @ _S(0.28 * s) @ np.diag([1, 1, 1.4, 1])
            # Yellow, with light
            self._set(pin, (1.0, 0.8, 0.2, 1.0), 1.0)
            # Draw it
            self.pin.draw()
        # translucent faces last, without writing depth, so they do not hide each other
        # Now the transparent sides of the boxes: switch mixing on
        G.glEnable(G.GL_BLEND)
        # Do not write depth, so that they do not hide each other
        G.glDepthMask(0)
        # For every marker without an exhibit:
        for rvec, tvec, s, col, _ in plain:
            # same box, 22 % visible
            self._set(view_from_pose(rvec, tvec) @ _S(s), (*col, 0.22), 1.0)
            # draw its sides
            self.box_tri.draw()
        # Write depth again
        G.glDepthMask(1)
        # Mixing off
        G.glDisable(G.GL_BLEND)

        # Read the finished picture back: raw (fast, for the small screen) or as a normal OpenCV picture
        return self.target.read_raw() if raw else self.target.read_bgr()
