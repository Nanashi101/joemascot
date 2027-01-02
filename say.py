"""Turns text into sound with Piper. Joe starts it with Piper's own Python, see speaking.py, so it can't use the rest of Joe.

It reads one line of JSON, and writes the sound, sentence after sentence, as raw 16 bit samples."""
import json
import os
import sys

from piper import PiperVoice, SynthesisConfig

os.nice(5)
wanted = json.loads(sys.stdin.readline())
voice = PiperVoice.load(wanted["model"])
calm = SynthesisConfig(noise_scale=wanted["noise"], noise_w_scale=wanted["rhythm"], volume=.85)
try:
    for part in wanted["parts"]:
        for sentence in voice.synthesize(part, syn_config=calm):
            sys.stdout.buffer.write(sentence.audio_int16_bytes)
            sys.stdout.buffer.write(bytes(sentence.sample_rate // 4 * 2))  # a short breath
            sys.stdout.buffer.flush()
except BrokenPipeError:  # he was told to be quiet
    os._exit(0)
