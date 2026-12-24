// ====================================================================================================
// FILE: systemc-model/src/video.h  -  simulation of the PICTURE: camera -> tracker and main program -> screen
//
// The modules have the same names and tasks as the parts of the real program:
//   Scene = markers that appear,  LatestFrame / FrameFifo = the place between two threads,  Camera,  TrackerThread,
//   MainLoop,  Display = the screen process,  Panel = the screen itself
// It answers: how many pictures per second, how old is the picture you see, how long from marker to screen?
// TLM = the part of SystemC for data transfers ("send these bytes") without simulating every single wire.
// ====================================================================================================

// Camera -> tracker / main loop -> display process -> SPI -> ILI9341 panel, as in renderer/ar_tft.py.
// Include this file only once
#pragma once
// Settings, results, time functions
#include "common.h"
// deque: a queue
#include <deque>
// TLM: data transfers
#include <tlm>
// Connection of the side that sends
#include <tlm_utils/simple_initiator_socket.h>
// Connection of the side that receives
#include <tlm_utils/simple_target_socket.h>

// ----------------------------------------------------------------------------------------------------
// STRUCT Frame: one camera picture. Only facts about it are needed, not the pixels.
// ----------------------------------------------------------------------------------------------------
struct Frame {
    // Its number
    int seq = 0;
    // When was it taken?
    double mid_ms = 0;               // middle of the exposure: what the picture shows
    // Which marker event does it show? (-1 = none)
    int event = -1;                  // marker event visible in it (-1 = no marker)
};
// How a frame is printed as text (SystemC demands this)
inline std::ostream& operator<<(std::ostream& o, const Frame& f) { return o << "frame " << f.seq; }

// The printed marker / monitor: a marker appears at random moments and stays for 0.6 s.
// ----------------------------------------------------------------------------------------------------
// STRUCT Scene: when do markers appear?
// ----------------------------------------------------------------------------------------------------
struct Scene {
    // List of the times
    std::vector<double> on;
    // Constructor: makes the list
    Scene(double sim_ms, Rng& r) {
        // from second 1 on, every 1.3 to 1.5 seconds
        for (double t = 1000; t < sim_ms - 1000; t += 1300 + r.uniform(0, 200)) on.push_back(t);
    }
    // visible(t): which marker is visible at the time t?
    int visible(double t) const {
        // Find the last one that has appeared before t
        auto it = std::upper_bound(on.begin(), on.end(), t);
        // There is none: -1
        if (it == on.begin()) return -1;
        // Its number
        int k = static_cast<int>(it - on.begin()) - 1;
        // It stays for 600 ms
        return t - on[k] <= 600 ? k : -1;
    }
};

// ----------------------------------------------------------------------------------------------------
// INTERFACE frame_if: what every "place between two threads" must be able to do
// ----------------------------------------------------------------------------------------------------
struct frame_if : virtual sc_core::sc_interface {
    // put: store a picture
    virtual void put(const Frame&) = 0;
    // get: take a picture that is newer than last_seq
    virtual Frame get(int last_seq) = 0;     // blocks until there is a frame newer than last_seq
};

// viewport.LatestFrame: one slot, a new frame replaces the old one.
// ----------------------------------------------------------------------------------------------------
// CHANNEL LatestFrame: our solution, only one place; a new picture replaces the old one
// ----------------------------------------------------------------------------------------------------
struct LatestFrame : sc_core::sc_channel, frame_if {
    // The picture
    Frame f;
    // Signal "there is a new one"
    sc_core::sc_event ev;
    // Constructor
    explicit LatestFrame(sc_core::sc_module_name n) : sc_module(n) {}
    // put: replace it and give the signal
    void put(const Frame& x) override { f = x; ev.notify(sc_core::SC_ZERO_TIME); }
    // get:
    Frame get(int last) override {
        // nothing newer there: wait
        while (f.seq <= last) wait(ev);
        // return it
        return f;
    }
};

// What-if: a classic queue; when it is full the camera drops the new frame.
// ----------------------------------------------------------------------------------------------------
// CHANNEL FrameFifo: the other solution, for comparison: a queue
// ----------------------------------------------------------------------------------------------------
struct FrameFifo : sc_core::sc_channel, frame_if {
    // The queue
    std::deque<Frame> q;
    // Its length
    size_t depth;
    // Signal "there is a new one"
    sc_core::sc_event ev;
    // Constructor
    FrameFifo(sc_core::sc_module_name n, size_t d) : sc_module(n), depth(d) {}
    // put:
    void put(const Frame& x) override {
        // add it at the end if there is space, otherwise the picture is lost
        if (q.size() < depth) { q.push_back(x); ev.notify(sc_core::SC_ZERO_TIME); }
    }
    // get:
    Frame get(int) override {
        // empty: wait
        while (q.empty()) wait(ev);
        // the oldest picture
        Frame f = q.front();
        // remove it
        q.pop_front();
        // return it
        return f;
    }
};

// ----------------------------------------------------------------------------------------------------
// MODULE Camera: gives a picture to the main program and to the tracker 30 (or 60) times per second
// ----------------------------------------------------------------------------------------------------
SC_MODULE(Camera) {
    // Its two outputs: to the main program and to the tracker
    sc_core::sc_port<frame_if> to_main, to_tracker;
    // Settings
    const Params& p;
    // The Python lock
    Cpu& cpu;
    // The markers
    const Scene& scene;
    // Results
    Stats& st;
    // Needed by SystemC
    SC_HAS_PROCESS(Camera);
    // Constructor
    Camera(sc_core::sc_module_name n, const Params& p, Cpu& c, const Scene& s, Stats& st)
        // Remember everything and start run()
        : sc_module(n), p(p), cpu(c), scene(s), st(st) { SC_THREAD(run); }
    // run(): makes pictures
    void run() {
        // Time between two pictures, and exposure time
        const double T = 1000 / p.cam_fps, expo = std::min(33.3, T);
        // Picture 1, 2, 3, ...
        for (int i = 1;; ++i) {
            // when is the exposure finished?
            double end = i * T;                                   // end of exposure
            // when does the picture reach our program?
            double at = end + p.cam_delay_ms;                     // readout + ISP + libcamera
            // wait until then
            wait(ms(std::max(0.0, at - now_ms())));
            // copy it (working time)
            cpu.work(p.cam_ms);                                   // capture_array(): copy + Python overhead
            // New picture
            Frame f;
            // with its number
            f.seq = i;
            // taken in the middle of the exposure
            f.mid_ms = end - expo / 2;
            // which marker is on it?
            f.event = scene.visible(f.mid_ms);
            // give it to the main program
            to_main->put(f);
            // and to the tracker
            to_tracker->put(f);
            // write down the time
            st.add("camera", now_ms());
        }
    }
};

// ----------------------------------------------------------------------------------------------------
// STRUCT PoseStore: the last marker position found by the tracker
// ----------------------------------------------------------------------------------------------------
struct PoseStore {                       // Tracker.filt behind its lock
    // It belongs to this picture
    Frame f;
    // Signal "there is a new one"
    sc_core::sc_event ev;
};

// ----------------------------------------------------------------------------------------------------
// MODULE TrackerThread: finds the markers (class Tracker in renderer/ar_tft.py)
// ----------------------------------------------------------------------------------------------------
SC_MODULE(TrackerThread) {
    // Its input
    sc_core::sc_port<frame_if> in;
    // Settings
    const Params& p;
    // The Python lock
    Cpu& cpu;
    // Where the result goes
    PoseStore& poses;
    // Random numbers
    Rng rng;
    // Results
    Stats& st;
    // Needed by SystemC
    SC_HAS_PROCESS(TrackerThread);
    // Constructor
    TrackerThread(sc_core::sc_module_name n, const Params& p, Cpu& c, PoseStore& s, Stats& st)
        // Remember everything and start run()
        : sc_module(n), p(p), cpu(c), poses(s), rng(p.seed * 7 + 1), st(st) { SC_THREAD(run); }
    // run():
    void run() {
        // number of the last picture
        int last = 0;
        // For ever:
        while (true) {
            // wait for a newer picture
            Frame f = in->get(last);
            // remember its number
            last = f.seq;
            // stopwatch
            double t = now_ms();
            // work about 16.5 ms
            cpu.work(rng.around(p.track_ms, p.jitter));           // detectMarkers + solvePnP + filter
            // store the result
            poses.f = f;
            // signal "new position"
            poses.ev.notify(sc_core::SC_ZERO_TIME);
            // write down how long it took
            st.add("track_ms", now_ms() - t);
            // and when it was finished
            st.add("tracked", now_ms());
        }
    }
};

// The panel at the other end of the wire (TLM-2.0 target): takes pixel bytes at the SPI clock.
// ----------------------------------------------------------------------------------------------------
// MODULE Panel: the screen, the receiver of the bytes
// ----------------------------------------------------------------------------------------------------
SC_MODULE(Panel) {
    // Its connection
    tlm_utils::simple_target_socket<Panel> bus;
    // Settings
    const Params& p;
    // Counter of the bytes
    long long bytes = 0;
    // Needed by SystemC
    SC_HAS_PROCESS(Panel);
    // Constructor
    Panel(sc_core::sc_module_name n, const Params& p) : sc_module(n), bus("bus"), p(p) {
        // when bytes arrive, call b_transport
        bus.register_b_transport(this, &Panel::b_transport);
    }
    // b_transport(): bytes arrive
    void b_transport(tlm::tlm_generic_payload& tx, sc_core::sc_time& delay) {
        // Count them
        bytes += tx.get_data_length();
        // 8 bits per byte at this speed: how long does it take?
        delay += sc_core::sc_time(tx.get_data_length() * 8 / p.spi_mhz, sc_core::SC_US);
        // Answer "received"
        tx.set_response_status(tlm::TLM_OK_RESPONSE);
    }
};

// STRUCT Shot: what the main program gives to the screen process: a picture, and the marker position drawn into it
struct Shot { Frame picture, pose; };    // what the main loop hands to the display process
// How it is printed as text
inline std::ostream& operator<<(std::ostream& o, const Shot& s) { return o << s.picture; }

// ----------------------------------------------------------------------------------------------------
// MODULE Display: the screen process (_display_proc in renderer/tft_spi.py)
// ----------------------------------------------------------------------------------------------------
SC_MODULE(Display) {                     // tft_spi._display_proc: own process, own core, no GIL
    // Its connection to the screen
    tlm_utils::simple_initiator_socket<Display> bus;
    // "I am ready", to the main program (place for 1)
    sc_core::sc_fifo<bool> ready;
    // The picture, from the main program (place for 1)
    sc_core::sc_fifo<Shot> data;
    // Settings
    const Params& p;
    // The markers
    const Scene& scene;
    // Results
    Stats& st;
    // A piece of a picture
    std::vector<unsigned char> buf;
    // Last marker that was shown
    int last_event = -1;
    // Needed by SystemC
    SC_HAS_PROCESS(Display);
    // Constructor
    Display(sc_core::sc_module_name n, const Params& p, const Scene& s, Stats& st)
        // Remember everything
        : sc_module(n), bus("bus"), ready(1), data(1), p(p), scene(s), st(st), buf(p.chunk) {
        // Start run(), unless we test "without a screen process"
        if (!p.same_process) SC_THREAD(run);
    }
    // run():
    void run() {
        // For ever:
        while (true) {
            // say "ready"
            ready.write(true);
            // wait for a picture
            Shot s = data.read();
            // send it to the screen
            write_frame(s);
        }
    }
    // write_frame(s): sends one picture
    void write_frame(const Shot& s) {
        // stopwatch
        double t = now_ms();
        // in pieces of 4096 bytes:
        for (int left = p.frame_bytes; left > 0; left -= p.chunk) {
            // a transfer
            tlm::tlm_generic_payload tx;
            // it needs some extra time for the system call
            sc_core::sc_time d = sc_core::sc_time(p.chunk_overhead_us, sc_core::SC_US);   // system call + gap
            // "write"
            tx.set_command(tlm::TLM_WRITE_COMMAND);
            // the bytes
            tx.set_data_ptr(buf.data());
            // how many
            tx.set_data_length(std::min(left, p.chunk));
            // give it to the screen, which adds the time for the bytes
            bus->b_transport(tx, d);
            // let this time pass
            sc_core::wait(d);
        }
        // Write down: time for sending,
        st.add("spi_ms", now_ms() - t);
        // when it was visible,
        st.add("shown", now_ms());
        // how old the picture is now,
        st.add("picture_age_ms", now_ms() - s.picture.mid_ms);
        // and how many pictures the marker position is behind
        st.add("pose_lag_frames", s.picture.seq - s.pose.seq);
        // Is a new marker visible for the first time?
        if (s.pose.event > last_event) {
            // remember it
            last_event = s.pose.event;
            // time from "marker appears" to "visible on the screen"
            st.add("to_screen_ms", now_ms() - scene.on[last_event]);
        }
    }
};

// ----------------------------------------------------------------------------------------------------
// MODULE MainLoop: the main loop (function main in renderer/ar_tft.py)
// ----------------------------------------------------------------------------------------------------
SC_MODULE(MainLoop) {                    // ar_tft.main(): picture, poses, 3D, captions, hand-off
    // Its input
    sc_core::sc_port<frame_if> in;
    // Settings
    const Params& p;
    // The Python lock
    Cpu& cpu;
    // The marker positions
    PoseStore& poses;
    // The screen process
    Display& disp;
    // The markers
    const Scene& scene;
    // Random numbers
    Rng rng;
    // Results
    Stats& st;
    // Needed by SystemC
    SC_HAS_PROCESS(MainLoop);
    // Constructor
    MainLoop(sc_core::sc_module_name n, const Params& p, Cpu& c, PoseStore& s, Display& d, const Scene& sc, Stats& st)
        // Remember everything and start run()
        : sc_module(n), p(p), cpu(c), poses(s), disp(d), scene(sc), rng(p.seed * 13 + 5), st(st) { SC_THREAD(run); }
    // run():
    void run() {
        // last picture, last marker
        int last = 0, last_event = -1;
        // For ever:
        while (true) {
            // wait for a newer picture
            Frame f = in->get(last);
            // remember its number
            last = f.seq;
            // time 1
            double t1 = now_ms();
            // scale and turn the picture (about 8.5 ms)
            cpu.work(rng.around(p.view_ms, p.jitter));            // scale + rotate the camera picture
            // time 2
            double t2 = now_ms();
            // test: wait for the position of exactly this picture
            if (p.pose_wait) while (poses.f.seq < f.seq) wait(poses.ev);
            // take the newest position that is there
            Shot s{f, poses.f};                                   // trk.poses(): whatever is ready now
            // Is a new marker in it for the first time?
            if (s.pose.event > last_event) {
                // remember it
                last_event = s.pose.event;
                // time from "marker appears" to "position known"
                st.add("to_pose_ms", now_ms() - scene.on[last_event]);
            }
            // time 2b
            double t2b = now_ms();
            // draw the 3D models (longer with more markers)
            cpu.work(rng.around(p.render_ms + p.marker_ms * p.markers, p.jitter));
            // time 3
            double t3 = now_ms();
            // convert the picture for the screen
            cpu.work(rng.around(p.show_ms, p.jitter));            // convert to RGB565, copy into the pipe
            // test: without a screen process?
            if (p.same_process) {
                // then send it ourselves and wait until it is finished
                disp.write_frame(s);
            // normal case:
            } else {
                // wait until the screen process is ready
                disp.ready.read();
                // and hand the picture over
                disp.data.write(s);
            }
            // Write down how long each step took:
            st.add("view_ms", t2 - t1);
            // drawing,
            st.add("render_ms", t3 - t2b);
            // and handing over
            st.add("show_ms", now_ms() - t3);
        }
    }
};
