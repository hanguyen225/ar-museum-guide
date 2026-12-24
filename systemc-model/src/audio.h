// ====================================================================================================
// FILE: systemc-model/src/audio.h  -  simulation of the SOUND: audio thread -> pipe -> aplay -> sound card -> jack
//
// It answers: how long after "play" can you hear something, and how far are the captions ahead of the voice?
// Parts: Pipe, SoundCard (= aplay + buffer + output), AudioThread (= class NarrationPlayer in renderer/narration.py)
// ====================================================================================================

// Narration path, as in renderer/narration.py:  audio thread -> Linux pipe -> aplay -> ALSA buffer -> jack.
// Include this file only once
#pragma once
// Settings, results, time functions
#include "common.h"
// deque: a queue
#include <deque>

// Bytes in one block of sound
constexpr int BLOCK_BYTES = 960 * 2;      // 960 samples, 16 bit mono, 48 kHz = 20 ms
// One block = 20 milliseconds
constexpr double BLOCK_MS = 20;
// Size of a memory page in Linux
constexpr int PAGE = 4096;

// One block; it only remembers which position of the narration it contains (-1 = silence)
struct Block { int track_ms = -1; };      // position in the narration, -1 = silence

// Linux pipe: a ring of pages. A small write is added to the last page only if all of it fits there,
// and a page is free again only after it was read completely (fs/pipe.c). So 2 blocks per 4096-byte page.
// ----------------------------------------------------------------------------------------------------
// MODULE Pipe: the pipe between our program and aplay
// ----------------------------------------------------------------------------------------------------
SC_MODULE(Pipe) {
    // One page: its blocks, and how many were written into it
    struct Page { std::deque<Block> b; int written = 0; };
    // The used pages
    std::deque<Page> pages;
    // How many pages there can be
    size_t max_pages;
    // Signals: "a page became free", "something was written"
    sc_core::sc_event freed, filled;
    // Constructor: name and number of pages
    Pipe(sc_core::sc_module_name n, int np) : sc_module(n), max_pages(np) {}
    // write(b): our program puts a block in
    void write(const Block& b) {
        // Does it still fit into the last page?
        bool fits = !pages.empty() && (pages.back().written + 1) * BLOCK_BYTES <= PAGE;
        // No:
        if (!fits) {
            // wait until there is a free page (here the program is slowed down)
            while (pages.size() >= max_pages) sc_core::wait(freed);
            // start a new page
            pages.emplace_back();
        }
        // Put the block into the last page
        pages.back().b.push_back(b);
        // Count it
        pages.back().written++;
        // Signal "something was written"
        filled.notify(sc_core::SC_ZERO_TIME);
    }
    // read(): aplay takes a block out
    Block read() {
        // Nothing there: wait
        while (pages.empty() || pages.front().b.empty()) sc_core::wait(filled);
        // The oldest block
        Block b = pages.front().b.front();
        // Remove it
        pages.front().b.pop_front();
        // Is the page empty now?
        if (pages.front().b.empty()) {
            // Then it is free again
            pages.pop_front();
            // Signal "a page became free"
            freed.notify(sc_core::SC_ZERO_TIME);
        }
        // Return the block
        return b;
    }
};

// ----------------------------------------------------------------------------------------------------
// MODULE SoundCard: the program aplay and the sound card
// ----------------------------------------------------------------------------------------------------
SC_MODULE(SoundCard) {                    // aplay + the ALSA ring buffer + the DAC
    // The pipe it reads from
    Pipe& pipe;
    // How many blocks fit into the buffer
    size_t cap;
    // The buffer; the first block is the one that is playing
    std::deque<Block> ring;               // front = being played
    // Signals: "there is space", "start playing"
    sc_core::sc_event space, start;
    // Is it playing?
    bool running = false;
    // Position of the narration that can be heard now
    int heard_ms = -1;                    // narration position now at the jack
    // Times: when it was heard, first sound, end of the sound, time without sound
    double heard_at = 0, first_real = -1, last_real_end = -1, silent_ms = 0;
    // How often the buffer was empty
    int underruns = 0;
    // Needed by SystemC, because this module has its own constructor
    SC_HAS_PROCESS(SoundCard);
    // Constructor
    SoundCard(sc_core::sc_module_name n, Pipe& pi, const Params& p)
        // Size of the buffer: 100 ms / 20 ms = 5 blocks
        : sc_module(n), pipe(pi), cap(std::max(1, static_cast<int>(p.alsa_ms / BLOCK_MS))) {
        // Two things run beside each other: aplay ...
        SC_THREAD(aplay);
        // ... and the output
        SC_THREAD(dac);
    }
    // aplay(): moves blocks from the pipe into the buffer
    void aplay() {
        // For ever:
        while (true) {
            // take a block (or wait for one)
            Block b = pipe.read();
            // buffer full: wait for space
            while (ring.size() >= cap) wait(space);
            // put it in
            ring.push_back(b);
            // When the buffer is full for the first time, playing starts
            if (!running && ring.size() >= cap) start.notify(sc_core::SC_ZERO_TIME);   // aplay starts on a full buffer
        }
    }
    // dac(): plays the blocks (DAC = digital to analog converter)
    void dac() {
        // For ever:
        while (true) {
            // what time is it?
            double t0 = now_ms();
            // Wait for the start
            wait(start);
            // Add up the silence after an interruption
            if (underruns) silent_ms += now_ms() - t0;
            // Playing
            running = true;
            // As long as there are blocks:
            while (!ring.empty()) {
                // the first one
                Block b = ring.front();
                // remember which position is heard
                heard_ms = b.track_ms;
                // and when
                heard_at = now_ms();
                // Is this the first block of the voice? Remember the time
                if (b.track_ms >= 0 && first_real < 0) first_real = now_ms();
                // Let 20 ms pass
                wait(ms(BLOCK_MS));
                // Remember when the voice was heard last
                if (b.track_ms >= 0) last_real_end = now_ms();
                // Remove the block
                ring.pop_front();
                // Signal "there is space"
                space.notify(sc_core::SC_ZERO_TIME);
                // Give aplay the chance to fill it, before looking again
                wait(sc_core::SC_ZERO_TIME);
                // (a wait of zero time lets the others go first)
                wait(sc_core::SC_ZERO_TIME);
                wait(sc_core::SC_ZERO_TIME);          // let aplay refill before we look
            }
            // The buffer is empty: stopped
            running = false;
            // Count this interruption
            underruns++;
        }
    }
};

// ----------------------------------------------------------------------------------------------------
// MODULE AudioThread: our own sound thread and the visitor who starts and pauses
// ----------------------------------------------------------------------------------------------------
SC_MODULE(AudioThread) {                  // NarrationPlayer._run, plus the guide's play() and pause()
    // The pipe
    Pipe& pipe;
    // The sound card (to compare)
    SoundCard& card;
    // Settings
    const Params& p;
    // Results
    Stats& st;
    // Is the narration playing?
    bool playing = false;
    // Position in milliseconds
    int pos_ms = 0;
    // Start at 3 s, pause at 13 s
    double t_play = 3000, t_pause = 13000;
    // Needed by SystemC
    SC_HAS_PROCESS(AudioThread);
    // Constructor
    AudioThread(sc_core::sc_module_name n, Pipe& pi, SoundCard& c, const Params& p, Stats& st)
        // Remember everything
        : sc_module(n), pipe(pi), card(c), p(p), st(st) {
        // Three things run beside each other: the sound thread,
        SC_THREAD(run);
        // the visitor,
        SC_THREAD(control);
        // and a measurement
        SC_THREAD(probe);
    }
    // run(): the sound thread
    void run() {
        // Is no interruption wanted? Then behave as if it had already happened
        bool stalled = p.stall_ms <= 0;
        // For ever:
        while (true) {
            // test: after 8 seconds stop for a moment
            if (!stalled && now_ms() >= 8000) { stalled = true; wait(ms(p.stall_ms)); }
            // a new block (silence)
            Block b;
            // Is it playing? Then it gets the current position
            if (playing) { b.track_ms = pos_ms; pos_ms += static_cast<int>(BLOCK_MS); }   // counted before the write
            // Write it into the pipe (waits if the pipe is full)
            pipe.write(b);
        }
    }
    // control(): the visitor
    void control() {
        // Wait 3 seconds
        wait(ms(t_play + 7));
        // Remember the exact time
        t_play = now_ms();
        // Start
        playing = true;
        // Wait until 13 seconds
        wait(ms(t_pause + 3 - now_ms()));
        // Remember the exact time
        t_pause = now_ms();
        // Pause
        playing = false;
    }
    // position(): what our program believes, the same formula as in narration.py: written - 100 ms
    double position() const { return std::max(0.0, pos_ms - 100.0); }        // the program's master clock
    // probe(): the measurement
    void probe() {                        // every 33 ms, like the caption code: clock error against the real sound
        // For ever:
        while (true) {
            // 30 times per second:
            wait(ms(33.3));
            // while something can be heard:
            if (playing && card.heard_ms >= 0)
                // how far is our clock ahead of the real sound?
                st.add("clock_ahead_ms", position() - (card.heard_ms + now_ms() - card.heard_at));
        }
    }
};
