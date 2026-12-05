/* Open playback the way the speech process does, and write one second of silence. */
#include <alsa/asoundlib.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(void) {
    snd_pcm_t *pcm = NULL;
    int rc = snd_pcm_open(&pcm, "plughw:0,1", SND_PCM_STREAM_PLAYBACK, 0);
    if (rc < 0) {
        fprintf(stderr, "open %s\n", snd_strerror(rc));
        return 1;
    }
    snd_pcm_hw_params_t *hw;
    snd_pcm_hw_params_alloca(&hw);
    snd_pcm_hw_params_any(pcm, hw);
    snd_pcm_hw_params_set_access(pcm, hw, SND_PCM_ACCESS_MMAP_INTERLEAVED);
    snd_pcm_hw_params_set_format(pcm, hw, SND_PCM_FORMAT_S16_LE);
    snd_pcm_hw_params_set_channels(pcm, hw, 2);
    unsigned rate = 48000;
    snd_pcm_hw_params_set_rate_near(pcm, hw, &rate, 0);
    snd_pcm_uframes_t period = 480;
    snd_pcm_uframes_t buffer = 2880;
    snd_pcm_hw_params_set_period_size_near(pcm, hw, &period, 0);
    snd_pcm_hw_params_set_buffer_size_near(pcm, hw, &buffer);
    rc = snd_pcm_hw_params(pcm, hw);
    if (rc < 0) {
        fprintf(stderr, "hw %s\n", snd_strerror(rc));
        return 2;
    }
    int16_t *silence = calloc(480 * 2, sizeof(int16_t));
    for (int i = 0; i < 100; i++) {
        snd_pcm_sframes_t n = snd_pcm_mmap_writei(pcm, silence, 480);
        if (n < 0) {
            n = snd_pcm_recover(pcm, (int)n, 1);
        }
        if (n < 0) {
            fprintf(stderr, "write %s\n", snd_strerror((int)n));
            return 3;
        }
    }
    snd_pcm_drain(pcm);
    snd_pcm_close(pcm);
    free(silence);
    printf("probe ok rate %u\n", rate);
    return 0;
}
