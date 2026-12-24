# Code tour: the 9 pieces worth showing

Open the file at the line given; the excerpt here is shortened. Each has: **what it does**, **why it is done
this way**, and **the question it answers**.

---

## 1. Newest-frame hand-off — `renderer/viewport.py:49`
```python
class LatestFrame:
    def _run(self):                         # camera thread
        while self.running:
            f = self.cam.capture_array()
            with self.cond:
                self.frame, self.n = f, self.n + 1
                self.cond.notify_all()
    def wait_new(self, last_seen):          # tracker / main thread
        with self.cond:
            while self.n == last_seen and self.running:
                self.cond.wait(0.5)
            return self.frame, self.n
```
- One slot, a frame counter and a condition variable. Readers wait until the counter moves, then take the newest.
- **Why:** a queue would grow when a stage is slow → the picture lags behind reality. Here slow stages skip frames.
- **Answers:** "How do you keep latency low?" "Why doesn't it lag over time?"

## 2. Tracker thread — `renderer/ar_tft.py:353`
```python
gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
corners, ids, _ = self.det.detectMarkers(gray)
...   # keep only IDs that have an exhibit, drop duplicate IDs, 4 largest markers
r = solve_marker(c, self.K, self.dist, self.size)
if r is not None:
    self.filt.update(i, *r)
```
- Runs beside the render loop; detection works on the full 640×480 image with the original calibration.
- **Answers:** "Where is OpenCV ArUco used?" "What if two markers have the same ID?" (ignored).

## 3. Pose from 4 corners — `tracker/pose.py:25–43`
```python
def marker_object_points(size):
    h = size / 2
    return np.array([[-h, h, 0], [h, h, 0], [h, -h, 0], [-h, -h, 0]], np.float32)

def solve_marker(corners, K, dist, size):
    ok, rvec, tvec = cv2.solvePnP(marker_object_points(size), corners.reshape(4, 2), K, dist,
                                  flags=cv2.SOLVEPNP_IPPE_SQUARE)
```
- The marker's corners in its own frame (z = 0, metres) + where they appear in the image + the camera's K and
  distortion → rotation and position of the marker relative to the camera (Perspective-n-Point).
- IPPE_SQUARE = solver specialised for a flat square; fast and stable.
- **Answers:** "How do you get 3D from a 2D image?" "Why do you need calibration?" (K and distortion are inputs).

## 4. Smoothing + flip guard — `tracker/pose.py:104`
```python
ang = 2 * np.arccos(np.clip(abs(np.dot(q, q0)), -1, 1))
a = self.alpha * (0.2 if ang > self.flip else 1.0)     # > 60° sudden turn: probably the IPPE flip
q = (1 - a) * q0 + a * q;  q /= np.linalg.norm(q)        # rotation: normalised lerp of quaternions
tvec = (1 - self.alpha) * t0 + self.alpha * tvec         # position: exponential filter, alpha 0.35
```
- Halves the jitter (2.37 → 1.18 mm); the flip guard handles the known ambiguity of flat markers seen at a steep
  angle; `active()` keeps a pose 0.3 s after loss.
- **Answers:** "Why doesn't the model shake?" "What is the cost?" (a little lag: α = 0.35 per frame).

## 5. Projection from calibration — `renderer/ar_renderer.py:107–141`
```python
FLIP = np.diag([1.0, -1.0, -1.0, 1.0])   # OpenCV camera (y down, z forward) -> OpenGL (y up, z back)

def projection_from_K(K, w, h, near=0.01, far=20.0):
    fx, fy, cx, cy = K[0, 0], K[1, 1], K[0, 2], K[1, 2]
    return np.array([[2*fx/w, 0, 1 - 2*cx/w, 0],
                     [0, 2*fy/h, 2*cy/h - 1, 0],
                     [0, 0, -(far+near)/(far-near), -2*far*near/(far-near)],
                     [0, 0, -1, 0]])

def view_from_pose(rvec, tvec):
    M = np.eye(4); M[:3, :3] = cv2.Rodrigues(rvec)[0]; M[:3, 3] = tvec
    return FLIP @ M
```
- The virtual camera gets the same focal length and centre as the real one → the model sits exactly on the marker.
- **Answers:** "How do the OpenCV pose and OpenGL fit together?" — the key AR question. Draw `diagrams/transforms.svg`.

## 6. Render pass — `renderer/ar_renderer.py:364`
```python
G.glDisable(G.GL_DEPTH_TEST); G.glUseProgram(self.bg_prog)          # 1) camera picture as background
G.glTexSubImage2D(G.GL_TEXTURE_2D, 0, 0, 0, self.w, self.h, G.GL_RGBA, G.GL_UNSIGNED_BYTE, rgba.ctypes.data)
self.quad.draw()
G.glEnable(G.GL_DEPTH_TEST); G.glUseProgram(self.mesh_prog)         # 2) each exhibit's model
for rvec, tvec, s, col, ex in shown:
    V = view_from_pose(rvec, tvec)
    self._set(V @ ex.model_matrix(t, s), (*ex.color, 1.0), 1.0)
    self.models[ex.marker_id].draw()
return self.target.read_raw()                                        # glReadPixels -> to the screen
```
- Real OpenGL ES 3.1 on the GPU (the GPU load on the status bar stays low: the GPU is not the bottleneck).
- The GL context: `renderer/gles.py:242` — EGL surfaceless, no X/Wayland desktop needed.
- **Answers:** "Where is OpenGL ES?" "Is it really GPU rendering?" (the log prints `V3D 4.2 | OpenGL ES 3.1 Mesa`).

## 7. Audio master clock — `renderer/narration.py:276` and `:148`
```python
def position(self):                       # seconds actually HEARD
    p = self.pos / RATE
    lag = ALSA_BUFFER_S if (self.playing and self.proc) else 0.0
    return max(0.0, p - lag)

# audio thread
blk = tr[self.pos:self.pos + BLOCK]; self.pos += len(blk)     # 20 ms of PCM
self.proc.stdin.write(blk.tobytes())     # blocks once the 100 ms ALSA buffer is full = real-time pacing
```
- The sound card decides the pace, so the clock cannot drift from the audio. Captions read `position()` (and a model's
  optional spin, off in the demo).
- **Answers:** "How is it synchronized?" "What happens on pause?" (writes silence; clock and captions stop).

## 8. Guide state machine — `renderer/narration.py:373`
```python
if st in ("IDLE", "TRACKING"):
    ...
    elif now - self.since >= self.DWELL:          # 0.4 s looking -> start (or resume saved position)
        self._start(target, now)
elif st == "PLAYING":
    if self.player.ended():                       self.state = "DONE"
    elif not cur_vis and now - self.last_seen > self.GRACE:   # 1 s away -> pause
        self.player.pause(); self.state = "LOST"
elif st == "LOST":
    if cur_vis: self.player.resume(); self.state = "PLAYING"
    elif now - self.since > self.FORGET: ...      # 20 s -> forget
```
- Same states as the Week 1 design (`diagrams/state_machine.svg`). Times are constants on the class.
- **Answers:** "What if I look away?" "What if two exhibits are in view?" (nearest one with narration wins).

## 9. Screen in its own process — `renderer/tft_spi.py:313` and `:216`
```python
def gl_to_panel565(rgba_bottom_up):        # GPU image -> panel bytes
    img = cv2.rotate(rgba_bottom_up, cv2.ROTATE_90_CLOCKWISE)   # COUNTERCLOCKWISE if SCREEN_ROTATE = 180
    return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR565).view(np.uint16).byteswap().tobytes()

class TFTProcess:      # own process on core 3; the main process is moved to cores 0-2
    def show_gl(self, rgba_bottom_up):
        data = gl_to_panel565(rgba_bottom_up)
        self.conn.recv()              # wait for 'ready' from the display process
        self.conn.send_bytes(data)    # 150 KB over a pipe, < 1 ms
```
- 320×240×2 bytes = 150 KB per frame: ~20 ms at 62.5 MHz (AR view, 30 fps) or ~15.7 ms at 83.3 MHz
  (camera-only view, 60 fps). Our module only works between 55.6 and 83.4 MHz (measured), so 62.5 MHz is the middle.
- **Answers:** "Why a separate process?" (GIL made SPI writes 30–200 ms) "Why your own driver?" (kernel fbtft could not
  orient this module; `tft_spi.py:16` docstring).

---

### Also good to know where they are
- Exhibit placement (table / wall / auto): `renderer/content.py:115` (`update_up`) and `:86` (`_base`).
- OBJ loader (vectorised, 11.3 s → 1.7 s): `renderer/content.py:263`.
- Status bar values (temp, CPU, GPU, under-voltage): `renderer/osd.py` top comment lists every source file.
- Authoring tool input checks: `authoring/server.py:140` (`validate`).
- Calibration: `calib/calibrate.py`, result `calib/camera.yaml`.
