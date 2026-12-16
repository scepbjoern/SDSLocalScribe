# Optional offline acoustic echo cancellation

Use `cohere_asr.echo.cancel_echo(microphone, reference, cancelled=...)` with two
finite mono float32 arrays decoded on the same 16 kHz timeline, including any
leading silence. Supply direct playback as the reference. The result is a new
float32 microphone array with the original sample count and timing. There is
no mixing, normalisation or clipping. Keep the original playback track separate.

The function raises `InterruptedError` on cancellation. Handle `EchoError.code`
before using the result. `invalid` includes malformed inputs and tracks shorter
than one second. `silent` covers constant or effectively silent inputs.
`unrelated` means too few matching windows. `ambiguous` includes conflicting
paths, an implausible delay, reversed or duplicate tracks and failed fits.
Rejection can also occur with genuine but weak, intermittent or narrow-band echoes.

## Method

* Probe up to 720 windows of 256 ms with spectrally weighted cross-correlation.
  Search around the last reliable delay, reject competing peaks, then estimate
  one affine delay curve by median pair slope and weighted inlier regression.
  Require at least three consistent windows, initial delay 0.5–384 ms and
  drift within ±350 ppm. These are acceptance bounds, not guaranteed coverage.
  Before subtraction, check reliable peaks more than five samples from the fit
  for a second delay curve with independent drift. Reject as `ambiguous` if
  5% of reliable windows (rounded up, minimum three, maximum eight) support
  that curve within two samples. An isolated outlier alone is insufficient.
  Only the playback copy is interpolated to follow the microphone clock.
* Fit a fixed impulse response around the dominant path, allowing 6 ms before
  and about 237 ms after it. Use constrained frequency-domain gradient steps
  with valid convolution samples, a sparsity penalty and 16 ms error weights
  to reduce the influence of near speech. Refine on well-explained frames
  when available. Training uses at most 96 windows. The output pass uses
  overlapping chunks with bounded scratch space.
* Reduce subtraction when the local projection of the microphone onto the
  predicted echo weakens. To avoid sending very quiet but recognisable echo
  to speech recognition, return exact zeros only for digital silence or
  close waveform agreement. Check residual power over 176 ms, individual
  16 ms frames and 16 frequency bands. Protect three neighbouring frames
  on either side of independent activity and interpolate the gains.

## Reproduction and interpretation

Run `python -B -m unittest tests.test_echo` and `python -B -m benchmarks.echo`
from the repository root with NumPy. Both use synthetic data in memory.
Independent pitched, noise-excited signals have changing envelopes and formants.
The room model includes colouration, three reflections and a decaying random tail.
The clock offset is simulated by linear interpolation before room convolution.

Let error be output minus clean near speech. Reduction is 10 log10 of echo
energy divided by error energy. During double-talk this penalises speech
distortion too. Target SNR uses near energy in the numerator. Level change
is 20 log10 of the projection coefficient onto clean near speech. A small
level change alone cannot establish intelligibility.

One local run with NumPy 2.5.5, 12 seconds per case, took 0.13–0.45 s per
call. The two double-talk columns use near gains 0.6 and 1.2.

| Delay and drift | Echo only | Reduction (dB) | Target SNR (dB) | Level change (dB) |
|---|---:|---:|---:|---:|
| 72 ms, direct copy | all zero | 27.80 / 22.00 | 25.82 / 26.04 | +0.020 / −0.004 |
| 18 ms, room | all zero | 22.87 / 18.64 | 21.02 / 22.81 | −0.077 / −0.066 |
| 72 ms, room, +90 ppm | all zero | 20.77 / 15.91 | 18.95 / 20.12 | −0.063 / −0.094 |
| 234 ms, room, −130 ppm | 43.25 dB | 23.90 / 18.73 | 22.08 / 22.94 | −0.026 / −0.041 |

For a four-second near passage between echo-only sections at 72 ms with
room response and no drift, the relative levels below refer to RMS in that
passage. The final column counts exact zeros within it.

| Near relative to echo (dB) | Target SNR (dB) | Level change (dB) | Zero samples |
|---:|---:|---:|---:|
| −6 | 62.61 | −0.001 | 0% |
| −12 | 56.29 | −0.001 | 0% |
| −18 | 49.86 | −0.002 | 0% |
| −24 | 40.76 | −0.006 | 0% |
| −30 | 9.83 | −0.389 | 5.41% |
| −36 | 4.12 | −3.968 | 49.22% |

The mixed-reference regression adds a microphone copy advanced by 50 ms
to direct playback with a 140 ms acoustic path. In one case the copy wins
37 of 44 reliable windows. Following that majority alone reduced near speech
by 28 dB. The competing-path check rejects this input, a drifting variant
and a case where the acoustic path wins instead. A contaminated reference
without enough distinct competing peaks can still pass this check.

These measurements describe these particular signals. Very quiet or correlated
near speech may be suppressed. Residual echo can remain intelligible to a
recogniser. Signal metrics do not measure speaker attribution. A moving speaker,
nonlinear processing, abrupt edits, long gaps, changing drift or a reference
containing near speech can defeat the assumptions. Review the processed
microphone and retain the originals.
