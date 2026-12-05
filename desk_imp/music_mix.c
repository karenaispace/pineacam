#define _GNU_SOURCE
#include <dlfcn.h>
#include <string.h>

/* The speech process opens plughw:0,1 directly, which allows only one
   client. Send that playback open through the dmix device in asound.conf
   so a second client can play music on the same speaker. Capture is left
   on the hardware device. Do not redirect hw:0,1: dmix opens that name. */

typedef int (*snd_pcm_open_fn)(void **, const char *, int, int);

int snd_pcm_open(void **pcm, const char *name, int stream, int mode) {
    static snd_pcm_open_fn real_open;
    if (!real_open) {
        real_open = (snd_pcm_open_fn)dlsym(RTLD_NEXT, "snd_pcm_open");
    }
    if (stream == 0 && name && strcmp(name, "plughw:0,1") == 0) {
        name = "music_out";
    }
    return real_open(pcm, name, stream, mode);
}
