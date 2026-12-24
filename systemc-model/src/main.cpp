// ====================================================================================================
// FILE: systemc-model/src/main.cpp  -  start of the simulation: read the settings, connect the parts, run, print results
// ====================================================================================================

// AR Museum Guide: SystemC timing model. Usage:  model key=value ...   (keys = Params in common.h)
// Prints one "name value" line per result; run_experiments.py calls it.
// Simulation of the sound
#include "audio.h"
// Simulation of the picture
#include "video.h"
// printf: formatted output
#include <cstdio>
// cerr: output of errors
#include <iostream>
// unique_ptr: deletes an object by itself when it is no longer needed
#include <memory>

// ----------------------------------------------------------------------------------------------------
// FUNCTION set_param(p, k, v): changes one setting, for example k = "cam_fps", v = "60". false = unknown name
// ----------------------------------------------------------------------------------------------------
static bool set_param(Params& p, const std::string& k, const std::string& v) {
    // "mode" is a text
    if (k == "mode") { p.mode = v; return true; }
    // All others are numbers
    double x = std::stod(v);
    // Table: name -> decimal number in Params
    const std::map<std::string, double*> d = {
        // simulation, camera, view
        {"sim_s", &p.sim_s}, {"cam_fps", &p.cam_fps}, {"cam_delay_ms", &p.cam_delay_ms}, {"view_ms", &p.view_ms},
        // drawing, tracker
        {"render_ms", &p.render_ms}, {"show_ms", &p.show_ms}, {"track_ms", &p.track_ms}, {"marker_ms", &p.marker_ms},
        // lock, screen connection
        {"jitter", &p.jitter}, {"gil", &p.gil}, {"cam_ms", &p.cam_ms}, {"spi_mhz", &p.spi_mhz}, {"chunk_overhead_us", &p.chunk_overhead_us},
        // sound
        {"alsa_ms", &p.alsa_ms}, {"stall_ms", &p.stall_ms}};
    // The same for whole numbers
    const std::map<std::string, int*> i = {{"queue", &p.queue}, {"markers", &p.markers}, {"pipe_pages", &p.pipe_pages}};
    // Is it in the first table? Change it
    if (auto it = d.find(k); it != d.end()) { *it->second = x; return true; }
    // Is it in the second table? Change it
    if (auto it = i.find(k); it != i.end()) { *it->second = static_cast<int>(x); return true; }
    // start value for the random numbers
    if (k == "seed") { p.seed = static_cast<unsigned>(x); return true; }
    // yes / no: wait for the position
    if (k == "pose_wait") { p.pose_wait = x != 0; return true; }
    // yes / no: without a screen process
    if (k == "same_process") { p.same_process = x != 0; return true; }
    // Unknown
    return false;
}

// out(k, v): prints one result as "name value"
static void out(const char* k, double v) { std::printf("%s %.4f\n", k, v); }

// ----------------------------------------------------------------------------------------------------
// FUNCTION sc_main: SystemC starts here (instead of the usual main)
// ----------------------------------------------------------------------------------------------------
int sc_main(int argc, char** argv) {
    // Settings with their normal values
    Params p;
    // For every typed word, for example cam_fps=60:
    for (int k = 1; k < argc; ++k) {
        // the word
        std::string a = argv[k];
        // position of the "="
        auto e = a.find('=');
        // No "=", or an unknown name?
        if (e == std::string::npos || !set_param(p, a.substr(0, e), a.substr(e + 1))) {
            // error message
            std::cerr << "unknown parameter: " << a << "\n";
            // end with an error number
            return 2;
        }
    }
    // Results
    Stats st;
    // Random numbers
    Rng rng(p.seed);

    // SOUND wanted?
    if (p.mode == "audio") {
        // Create the pipe,
        Pipe pipe("pipe", p.pipe_pages);
        // the sound card,
        SoundCard card("card", pipe, p);
        // and the sound thread
        AudioThread th("audio", pipe, card, p, st);
        // Simulate 17 seconds
        sc_core::sc_start(ms(17000));
        // Result: time from "play" to the first sound
        out("play_to_sound_ms", card.first_real - th.t_play);
        // how far our clock is ahead of the sound
        out("clock_ahead_ms", Stats::mean(st.v["clock_ahead_ms"]));
        // how long the sound continues after "pause"
        out("pause_tail_ms", card.last_real_end - th.t_pause);
        // how often the sound was interrupted
        out("underruns", card.underruns);
        // how long it was silent because of that
        out("silent_ms", card.silent_ms);
        // Finished
        return 0;
    }

    // PICTURE: make the list of marker events
    Scene scene(p.sim_s * 1000, rng);
    // The Python lock
    Cpu cpu(p.gil, p.gil_slice_ms);
    // Place for the marker position
    PoseStore poses;
    // The two places for pictures (to the main program, to the tracker)
    std::unique_ptr<sc_core::sc_channel> cm, ct;
    // and how the others see them
    frame_if *im, *it;
    // Is a queue wanted?
    if (p.queue > 0) {
        // create two queues
        auto a = new FrameFifo("frames_main", p.queue), b = new FrameFifo("frames_tracker", p.queue);
        // and use them
        cm.reset(a); ct.reset(b); im = a; it = b;
    // Normal case:
    } else {
        // create two places for the newest picture
        auto a = new LatestFrame("frames_main"), b = new LatestFrame("frames_tracker");
        // and use them
        cm.reset(a); ct.reset(b); im = a; it = b;
    }
    // Create the parts: camera,
    Camera cam("camera", p, cpu, scene, st);
    // tracker,
    TrackerThread trk("tracker", p, cpu, poses, st);
    // screen,
    Panel panel("panel", p);
    // screen process,
    Display disp("display", p, scene, st);
    // main loop
    MainLoop loop("main_loop", p, cpu, poses, disp, scene, st);
    // Connect the screen process with the screen,
    disp.bus.bind(panel.bus);
    // the camera with the main program
    cam.to_main(*im);
    // and with the tracker,
    cam.to_tracker(*it);
    // the main program with its input,
    loop.in(*im);
    // the tracker with its input
    trk.in(*it);
    // RUN the simulation
    sc_core::sc_start(ms(p.sim_s * 1000));

    // rate(k): how often per second did k happen?
    auto rate = [&](const char* k) {     // events per second between the first and the last one
        // list of the times
        const auto& t = st.v[k];
        // number of steps / time between the first and the last
        return t.size() < 2 ? 0.0 : (t.size() - 1) * 1000.0 / (t.back() - t.front());
    };
    // Print: pictures per second of the camera,
    out("camera_fps", rate("camera"));
    // of the screen,
    out("screen_fps", rate("shown"));
    // and of the tracker
    out("tracker_hz", rate("tracked"));
    // For these values ...
    for (const char* k : {"view_ms", "render_ms", "show_ms", "track_ms", "spi_ms", "picture_age_ms", "pose_lag_frames"})
        // ... print the average
        out(k, Stats::mean(st.v[k]));
    // For the two reaction times ...
    for (const char* k : {"to_pose_ms", "to_screen_ms"}) {
        // ... the median,
        out((std::string(k) + "_median").c_str(), Stats::pct(st.v[k], 0.5));
        // the shortest
        out((std::string(k) + "_min").c_str(), Stats::pct(st.v[k], 0.0));
        // and the longest
        out((std::string(k) + "_max").c_str(), Stats::pct(st.v[k], 1.0));
    }
    // Number of markers that appeared
    out("events", st.v["to_pose_ms"].size());
    // Bytes per picture (as a check: must be 153,600)
    out("bytes_per_frame", st.v["shown"].empty() ? 0 : double(panel.bytes) / st.v["shown"].size());
    // Finished
    return 0;
}
