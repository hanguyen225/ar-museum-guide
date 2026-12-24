// ====================================================================================================
// FILE: systemc-model/src/common.h  -  things that all parts of the simulation use
//
// Params = all numbers that can be changed, Rng = random numbers, Stats = collects results, Cpu = the "Python lock"
// SystemC words:  sc_time = a time inside the simulation,  wait(t) = let simulated time pass (this does not really take
// that long),  SC_MODULE = one part of the system,  SC_THREAD = something that runs beside the others,
// sc_event = a signal "something has happened".  C++: struct / class = a group of data and functions.
// ====================================================================================================

// Shared parameters, random numbers, statistics and the Python-GIL model.
// Include this file only once
#pragma once
// The SystemC library
#include <systemc>
// min, max, sort
#include <algorithm>
// map: a table name -> value
#include <map>
// random numbers
#include <random>
// text
#include <string>
// lists
#include <vector>

// ms(5) = 5 milliseconds of simulated time
inline sc_core::sc_time ms(double v) { return sc_core::sc_time(v, sc_core::SC_MS); }
// a simulated time as a number of milliseconds
inline double to_ms(const sc_core::sc_time& t) { return t.to_seconds() * 1e3; }
// what time is it now in the simulation?
inline double now_ms() { return to_ms(sc_core::sc_time_stamp()); }

// Every number has a source; "calibrated" ones are fitted by run_experiments.py (see README.md).
// ----------------------------------------------------------------------------------------------------
// STRUCT Params: all settings with their normal values (they can be changed when starting the program)
// ----------------------------------------------------------------------------------------------------
struct Params {
    // run
    // simulate the picture or the sound?
    std::string mode = "video";      // video | audio
    // length of the simulation in seconds
    double sim_s = 60;
    // start value for the random numbers: the same value gives the same result
    unsigned seed = 1;
    // camera
    // pictures per second of the camera
    double cam_fps = 30;             // AR_FPS cap
    // delay until a picture reaches our program
    double cam_delay_ms = 60;        // calibrated: end of exposure -> camera thread wakes (+ monitor delay of the test)
    // frame hand-off between threads
    // 0 = keep only the newest picture (our solution), otherwise the length of a queue
    int queue = 0;                   // 0 = newest frame only (our design), N = FIFO of N frames
    // CPU work per frame, without contention (calibrated so the 30 fps case shows the measured times)
    // working time per picture: scale and turn, draw 3D, hand over to the screen, find markers
    double view_ms = 8.5, render_ms = 5.4, show_ms = 1.6, track_ms = 16.5;
    // additional drawing time per visible marker
    double marker_ms = 2.2;          // extra render time per visible marker (docs/CHECKPOINT_3B_SCREEN.md)
    // number of visible markers
    int markers = 0;
    // how much the times vary (8 %)
    double jitter = 0.08;            // spread of the stage times (tracker measured 14-19 ms)
    // part of the work during which no other Python thread can run
    double gil = 0.0;                // calibrated: share of the work that needs the Python GIL
    // work of the camera thread per picture
    double cam_ms = 0;               // calibrated: CPU work of the camera thread per frame (copying it out of picamera2)
    // how often Python switches between threads
    double gil_slice_ms = 0.5;       // sys.setswitchinterval(0.0005) in ar_tft.py
    // test: wait for the marker position of the same picture?
    bool pose_wait = false;          // what-if: draw only once the tracker has this frame's pose
    // test: no separate screen process?
    bool same_process = false;       // what-if: SPI write inside the main loop, no display process
    // SPI screen
    // speed of the screen connection
    double spi_mhz = 62.5;
    // size of a picture in bytes, and how many bytes are sent at once
    int frame_bytes = 320 * 240 * 2, chunk = 4096;   // RGB565; spidev writes 4096 bytes per call
    // extra time for every such piece, in microseconds
    double chunk_overhead_us = 23.4; // calibrated at 62.5 MHz
    // audio (renderer/narration.py)
    // size of the pipe for the sound: 16 x 4096 bytes
    int pipe_pages = 16;             // Linux default pipe: 16 pages of 4096 bytes
    // buffer of the sound card
    double alsa_ms = 100;            // aplay --buffer-time
    // test: the sound thread stops for this long
    double stall_ms = 0;             // what-if: the audio thread stands still this long, once
};

// ----------------------------------------------------------------------------------------------------
// STRUCT Rng: random numbers
// ----------------------------------------------------------------------------------------------------
struct Rng {
    // The generator
    std::mt19937 g;
    // Start it with a start value
    explicit Rng(unsigned s) : g(s) {}
    // around(mean, rel): a random number near `mean`
    double around(double mean, double rel) {
        // bell curve with this average and spread
        std::normal_distribution<double> d(mean, mean * rel);
        // take one, but never extremely small or big
        return std::max(0.3 * mean, std::min(1.9 * mean, d(g)));
    }
    // uniform(a, b): a random number between a and b, all equally likely
    double uniform(double a, double b) { return std::uniform_real_distribution<double>(a, b)(g); }
};

// ----------------------------------------------------------------------------------------------------
// STRUCT Stats: collects measured values under a name
// ----------------------------------------------------------------------------------------------------
struct Stats {
    // Table: name -> list of values
    std::map<std::string, std::vector<double>> v;
    // add(k, x): adds the value x to the list k
    void add(const std::string& k, double x) { v[k].push_back(x); }
    // mean(a): average of a list
    static double mean(const std::vector<double>& a) {
        // sum
        double s = 0;
        // add all values
        for (double x : a) s += x;
        // divide by the number (0 for an empty list)
        return a.empty() ? 0 : s / a.size();
    }
    // pct(a, p): value at the position p of the sorted list (0.5 = median, 0 = smallest, 1 = biggest)
    static double pct(std::vector<double> a, double p) {
        // Empty list: 0
        if (a.empty()) return 0;
        // Sort
        std::sort(a.begin(), a.end());
        // Take the value at this position
        return a[std::min(a.size() - 1, static_cast<size_t>(p * a.size()))];
    }
};

// CPU work of a Python thread: `share` of it holds the global interpreter lock (GIL), the rest (OpenCV, NumPy,
// OpenGL calls) runs in parallel. Threads hand the lock over every slice, like CPython's switch interval.
// ----------------------------------------------------------------------------------------------------
// CLASS Cpu: working time of a Python thread, with the "GIL"
// GIL = a lock inside Python: only the thread that holds it can run Python code. Work inside OpenCV or numpy is free.
// ----------------------------------------------------------------------------------------------------
class Cpu {
// Usable from outside:
public:
    // share = part of the work that needs the lock, slice = length of one piece of work
    Cpu(double share, double slice) : share_(std::min(share, 0.95)), slice_(slice) {}
    // work(t): work for t milliseconds
    void work(double t) {
        // As long as something is left:
        while (t > 1e-9) {
            // take one piece
            double s = std::min(slice_, t);
            // subtract it
            t -= s;
            // the free part: only time passes, others can work too
            sc_core::wait(ms(s * (1 - share_)));
            // the part with the lock:
            if (share_ > 0) {
                // wait until the lock is free and take it
                lock_.lock();
                // work
                sc_core::wait(ms(s * share_));
                // give it back
                lock_.unlock();
            }
        }
    }
// Only for this class:
private:
    // the two settings
    double share_, slice_;
    // the lock (sc_mutex: only one can have it)
    sc_core::sc_mutex lock_;
};
