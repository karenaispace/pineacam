/* Original short piano pieces. Not a recording of an existing song. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define RATE 48000

static float midi_freq(int midi) {
    return 440.0f * powf(2.0f, (midi - 69) / 12.0f);
}

static void add_note(float *buf, int frames, int start, int midi, float amp, float decay, float pan) {
    if (midi <= 0) {
        return;
    }
    float freq = midi_freq(midi);
    int length = (int)(RATE * 2.6f);
    float left = amp * (1.0f - pan);
    float right = amp * pan;
    for (int i = 0; i < length; i++) {
        int at = start + i;
        if (at >= frames) {
            break;
        }
        float t = (float)i / RATE;
        float env = expf(-decay * t);
        if (t < 0.006f) {
            env *= t / 0.006f;
        }
        float w = 2.0f * 3.14159265f * freq * t;
        float s = sinf(w) + 0.38f * sinf(2.003f * w) + 0.14f * sinf(3.0f * w) + 0.05f * sinf(4.01f * w);
        s *= env;
        buf[at * 2] += s * left;
        buf[at * 2 + 1] += s * right;
    }
}

static int samples_for(int bpm, int sixteenths) {
    return (int)((sixteenths / 4.0) * (60.0 / bpm) * RATE);
}

static void add_seq(float *buf, int frames, int bpm, const int *notes, int count, int origin, float amp, float decay, float pan) {
    int at = origin;
    for (int i = 0; i < count; i += 2) {
        add_note(buf, frames, at, notes[i], amp, decay, pan);
        at += samples_for(bpm, notes[i + 1]);
    }
}

static void add_bars(float *buf, int frames, int bpm, const int *chords, int bars, int origin, float amp, float decay, float pan) {
    int bar = samples_for(bpm, 16);
    for (int i = 0; i < bars; i++) {
        int at = origin + i * bar;
        add_note(buf, frames, at, chords[i * 3], amp * 0.55f, decay * 0.7f, pan * 0.4f);
        add_note(buf, frames, at, chords[i * 3 + 1], amp, decay, pan);
        add_note(buf, frames, at, chords[i * 3 + 2], amp, decay, pan);
    }
}

static void reverb(float *buf, int frames) {
    int delay = (int)(0.16f * RATE);
    for (int i = frames - 1; i >= delay; i--) {
        buf[i * 2] += 0.20f * buf[(i - delay) * 2];
        buf[i * 2 + 1] += 0.24f * buf[(i - delay) * 2 + 1];
    }
}

static int write_wav(const char *path, const float *buf, int frames) {
    float peak = 0.001f;
    for (int i = 0; i < frames * 2; i++) {
        float a = fabsf(buf[i]);
        if (a > peak) {
            peak = a;
        }
    }
    float scale = 0.30f * 32767.0f / peak;
    FILE *out = fopen(path, "wb");
    if (!out) {
        return 1;
    }
    int data_bytes = frames * 4;
    int riff = 36 + data_bytes;
    uint16_t channels = 2;
    uint32_t rate = RATE;
    uint16_t bits = 16;
    uint32_t byte_rate = RATE * 4;
    uint16_t block = 4;
    fwrite("RIFF", 1, 4, out);
    fwrite(&riff, 4, 1, out);
    fwrite("WAVEfmt ", 1, 8, out);
    uint32_t fmt = 16;
    uint16_t pcm = 1;
    fwrite(&fmt, 4, 1, out);
    fwrite(&pcm, 2, 1, out);
    fwrite(&channels, 2, 1, out);
    fwrite(&rate, 4, 1, out);
    fwrite(&byte_rate, 4, 1, out);
    fwrite(&block, 2, 1, out);
    fwrite(&bits, 2, 1, out);
    fwrite("data", 1, 4, out);
    fwrite(&data_bytes, 4, 1, out);
    for (int i = 0; i < frames * 2; i++) {
        float x = buf[i] * scale;
        if (x > 32767.0f) {
            x = 32767.0f;
        }
        if (x < -32768.0f) {
            x = -32768.0f;
        }
        int16_t s = (int16_t)x;
        fwrite(&s, 2, 1, out);
    }
    fclose(out);
    return 0;
}

static int render(const char *mood, const char *path) {
    int bpm;
    int bars;
    const int *melody;
    int melody_n;
    const int *chords;
    float mel_decay;
    if (strcmp(mood, "evening") == 0) {
        static const int mel[] = {
            69, 4, 72, 4, 71, 4, 69, 4, 67, 4, 69, 4, 64, 8, 65, 4, 67, 4, 69, 4, 72, 4,
            71, 4, 69, 4, 67, 4, 64, 4, 69, 4, 72, 4, 74, 4, 72, 4, 71, 8, 69, 4, 67, 4,
            65, 4, 64, 4, 62, 4, 60, 4, 57, 16};
        static const int ch[] = {57, 60, 64, 53, 57, 60, 48, 52, 55, 52, 56, 59,
                                  57, 60, 64, 53, 57, 60, 50, 53, 57, 52, 56, 59, 45, 52, 57};
        bpm = 54;
        bars = 9;
        melody = mel;
        melody_n = (int)(sizeof mel / sizeof mel[0]);
        chords = ch;
        mel_decay = 2.2f;
    } else if (strcmp(mood, "bright") == 0) {
        static const int mel[] = {
            67, 2, 71, 2, 74, 2, 79, 2, 78, 2, 76, 2, 74, 2, 71, 2, 72, 2, 76, 2, 79, 2, 84, 2,
            83, 2, 81, 2, 79, 2, 76, 2, 74, 2, 78, 2, 81, 2, 86, 2, 84, 2, 81, 2, 78, 2, 74, 2,
            67, 2, 71, 2, 74, 2, 79, 2, 74, 2, 71, 2, 67, 2, 62, 2};
        static const int ch[] = {55, 59, 62, 48, 52, 55, 50, 54, 57, 43, 55, 62};
        bpm = 104;
        bars = 4;
        melody = mel;
        melody_n = (int)(sizeof mel / sizeof mel[0]);
        chords = ch;
        mel_decay = 4.2f;
    } else {
        static const int mel[] = {
            64, 4, 67, 4, 72, 4, 76, 4, 74, 4, 72, 4, 69, 4, 67, 4, 69, 4, 72, 4, 76, 4, 67, 4,
            65, 4, 64, 4, 62, 4, 60, 4, 67, 4, 69, 4, 72, 4, 74, 4, 76, 4, 74, 4, 72, 4, 69, 4,
            67, 4, 65, 4, 64, 4, 62, 4, 60, 16};
        static const int ch[] = {60, 64, 67, 57, 60, 64, 53, 57, 60, 55, 59, 62, 60, 64, 67,
                                  57, 60, 64, 50, 53, 57, 55, 59, 62, 48, 52, 55};
        bpm = 66;
        bars = 9;
        melody = mel;
        melody_n = (int)(sizeof mel / sizeof mel[0]);
        chords = ch;
        mel_decay = 2.6f;
    }
    int repeats = strcmp(mood, "bright") == 0 ? 3 : 1;
    int total_bars = bars * repeats;
    int frames = samples_for(bpm, total_bars * 16) + RATE;
    float *buf = calloc((size_t)frames * 2, sizeof(float));
    if (!buf) {
        return 2;
    }
    int origin = 0;
    int cycle = samples_for(bpm, bars * 16);
    for (int r = 0; r < repeats; r++) {
        add_bars(buf, frames, bpm, chords, bars, origin, 0.34f, 1.5f, 0.32f);
        add_seq(buf, frames, bpm, melody, melody_n, origin, 0.52f, mel_decay, 0.68f);
        origin += cycle;
    }
    reverb(buf, frames);
    int rc = write_wav(path, buf, frames);
    free(buf);
    return rc;
}

int main(int argc, char **argv) {
    const char *mood = argc > 1 ? argv[1] : "calm";
    const char *path = argc > 2 ? argv[2] : "/tmp/desk_imp_piece.wav";
    if (strcmp(mood, "calm") != 0 && strcmp(mood, "evening") != 0 && strcmp(mood, "bright") != 0) {
        mood = "calm";
    }
    return render(mood, path);
}
