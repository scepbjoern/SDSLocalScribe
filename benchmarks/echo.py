"""Synthetic offline echo measurements. Run python -m benchmarks.echo from the repository root."""

from time import perf_counter

import numpy as np

from cohere_asr.echo import cancel_echo

RATE = 16000


def speech(seconds, seed):
    """Independent changing pitch, syllable envelopes, formants and breath noise."""
    rng = np.random.default_rng(seed)
    t = np.arange(round(seconds * RATE)) / RATE

    def contour(lo, hi):
        knots = np.arange(0, seconds + 0.2, 0.13)
        return np.interp(t, knots, rng.uniform(lo, hi, len(knots)))

    phase = 2 * np.pi * np.cumsum(contour(95, 230)) / RATE
    source = np.maximum(0, np.cos(phase)) ** 16 + 0.11 * rng.standard_normal(len(t))
    impulse_t = np.arange(280) / RATE
    response = sum(np.sin(2 * np.pi * hz * impulse_t) * np.exp(-decay * impulse_t)
                   for hz, decay in [(rng.uniform(400, 800), 370), (1600, 620), (3200, 950)])
    signal = np.convolve(source, response, mode="same")
    signal *= contour(0.15, 1) * (0.6 + 0.4 * np.sin(2 * np.pi * t * 4.3 + seed))
    return (0.06 * signal / np.std(signal)).astype(np.float32)


def playback(reference, delay_ms=72, ppm=0, room=True):
    t = np.arange(len(reference))
    delayed = np.interp(t * (1 - ppm * 1e-6) - delay_ms * 16, t, reference, left=0, right=0)
    if room:
        response = np.random.default_rng(41).normal(size=2000) * 0.022 * np.exp(-t[:2000] / 510)
        response[[0, 81, 253, 763]] = [1, -0.37, 0.24, 0.16]
        response = np.convolve(response, [0.28, 0.55, 0.25, -0.12])
        delayed = np.convolve(delayed, response)[:len(t)]
    return (0.75 * delayed).astype(np.float32)


def db_ratio(a, b):
    if not np.any(b):
        return np.inf
    return 10 * np.log10(np.mean(a.astype(float)**2) / np.mean(b.astype(float)**2))


def quiet_case(level_db):
    reference = speech(12, 13)
    echo = playback(reference)
    near = speech(12, 72)
    region = slice(4 * RATE, 8 * RATE)
    target = np.zeros_like(near)
    gain = 10**((level_db + db_ratio(echo[region], near[region])) / 20)
    target[region] = near[region] * gain
    return reference, echo, target, region


def early_reflections(ppm, spacing, level_db=-18, saturation=0.55):
    """Two similarly strong, differently coloured arrivals plus soft compression."""
    reference = speech(18, 32)
    direct = playback(reference, delay_ms=97, ppm=ppm)
    shifted = np.pad(direct[:-spacing], (spacing, 0))
    combined = direct + np.convolve(shifted, [0.07, 0.92, 0.05], mode="same")
    echo = 0.38 * np.tanh(combined / saturation)
    echo += np.random.default_rng(912).normal(0, 0.00055, len(echo))
    near = speech(18, 54)
    region = slice(6 * RATE, 12 * RATE)
    near[:region.start] = near[region.stop:] = 0
    near *= 10**((level_db + db_ratio(echo[region], near[region])) / 20)
    return reference, echo.astype(np.float32), near, region


def short_interjections(level_db):
    """Two short near bursts with a changing reflection and background noise."""
    reference = speech(14, 49)
    direct = playback(reference, delay_ms=115, ppm=18)
    t = np.arange(len(reference)) / RATE
    noise = np.random.default_rng(4).normal(0, 0.0008, len(t))
    reflection = np.pad(direct[:-130], (130, 0))
    echo = (direct + 0.18 * np.sin(t * 5) * reflection + noise).astype(np.float32)
    target = speech(14, 54)
    target *= 10**((level_db + db_ratio(echo, target)) / 20)
    region = (np.abs(t - 4.5) < 0.08) | (np.abs(t - 9.2) < 0.20)
    target[~region] = 0
    return reference, echo, target, region


def measure():
    print("delay_ms ppm room near_gain reduction_dB target_SNR_dB near_level_change_dB seconds")
    reference = speech(12, 13)
    near = speech(12, 72)
    for delay, ppm, room in [(72, 0, False), (18, 0, True), (72, 90, True), (234, -130, True)]:
        echo = playback(reference, delay, ppm, room)
        for gain in [0, 0.6, 1.2]:
            target = near * gain
            start = perf_counter()
            clean = cancel_echo(echo + target, reference)
            elapsed = perf_counter() - start
            error = clean - target
            quality = "-"
            if gain:
                scale = np.sum(clean * target) / np.sum(target**2)
                quality = f"{db_ratio(target, error):.2f} {20*np.log10(scale):+.3f}"
            print(delay, ppm, room, gain, f"{db_ratio(echo, error):.2f}", quality, f"{elapsed:.3f}")
    print("near_to_echo_dB target_SNR_dB near_level_change_dB near_zero_pct echo_zero_pct")
    for level in [-6, -12, -18, -24, -30, -36]:
        reference, echo, target, region = quiet_case(level)
        clean = cancel_echo(echo + target, reference)
        scale = np.sum(clean * target) / np.sum(target**2)
        outside = np.r_[clean[:3*RATE], clean[9*RATE:]]
        print(level, f"{db_ratio(target[region], (clean - target)[region]):.2f}",
              f"{20*np.log10(scale):+.3f}", f"{100*np.mean(clean[region] == 0):.2f}",
              f"{100*np.mean(outside == 0):.2f}")
    print("case reduction_dB echo_zero_pct target_SNR_dB near_level_change_dB near_zero_pct")
    for ppm, spacing in [(-21, 5), (55, 6), (0, 4), (-85, 7)]:
        report(f"early({ppm},{spacing})", early_reflections(ppm, spacing), slice(0, 5 * RATE))
    report("strong_compression", early_reflections(-21, 5, saturation=0.21), slice(0, 5 * RATE))
    for level in [0, -6, -12, -18]:
        case = short_interjections(level)
        report(f"bursts({level})", case, ~case[-1])


def report(label, case, outside):
    reference, echo, target, region = case
    clean = cancel_echo(echo + target, reference)
    scale = np.sum(clean * target) / np.sum(target**2)
    change = f"{20*np.log10(scale):+.3f}" if scale > 0 else "absent"
    print(label, f"{db_ratio(echo[outside], clean[outside]):.2f}",
          f"{100*np.mean(clean[outside] == 0):.2f}",
          f"{db_ratio(target[region], (clean - target)[region]):.2f}",
          change, f"{100*np.mean(clean[region] == 0):.2f}")


if __name__ == "__main__":
    measure()
