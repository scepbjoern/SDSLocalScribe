"""Offline mono acoustic echo cancellation for synchronised 16 kHz tracks."""

import numpy as np


class EchoError(ValueError):
    """The tracks cannot be processed with sufficient confidence."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _check(cancelled):
    if cancelled is not None and cancelled():
        raise InterruptedError()


_WINDOW = 4096
_SEARCH = 6144
_MAX_DRIFT = 0.00035
_TAPER = np.hanning(_WINDOW)


def _probe(mic, ref, start, centre):
    # Generalised cross-correlation. A spectral floor limits the influence
    # of narrow-band noise and bins outside the playback passband.
    x = ref[start:start + _WINDOW].astype(float)
    x = (x - x.mean()) * _TAPER
    if np.max(np.abs(x)) < 1e-5:
        return None
    n = _WINDOW + 2 * _SEARCH
    offset = start + centre - _SEARCH
    y = np.zeros(n)
    a, b = max(0, offset), min(len(mic), offset + n)
    if a >= b:
        return None
    y[a-offset:b-offset] = mic[a:b]
    y -= y.mean()

    def whiten(z):
        f = np.fft.rfft(z, n)
        power = np.abs(f)**2
        return f / np.sqrt(power + 0.002 * power.mean() + 1e-18)

    corr = np.abs(np.fft.irfft(whiten(x).conj() * whiten(y)))[:2 * _SEARCH + 1]
    i = int(corr.argmax())
    peak = corr[i]
    if peak < 0.045 or i == 0 or i == 2 * _SEARCH:
        return None
    # Sub-sample interpolation around the strongest path.
    left, right = corr[i-1], corr[i+1]
    shift = 0.5 * (right - left) / (2 * peak - left - right + 1e-18)
    corr[max(0, i-32):i+33] = 0
    return start + _WINDOW / 2, centre + i - _SEARCH + shift, peak, corr.max() / peak


def _competing_path(t, delays, lag, slope, cancelled):
    # A mixed reference may lead the microphone during near speech, yet
    # follow a different stable delay during playback. A majority fit alone
    # can then subtract the near voice. Test distant peaks for a second line
    # with its own clock drift. Require more support on longer recordings.
    distant = np.abs(delays - lag - slope * t) > 5
    needed = min(8, max(3, int(np.ceil(0.05 * len(t)))))
    times, offsets = t[distant], delays[distant]
    for i in range(len(times) - needed + 1):
        _check(cancelled)
        dt = times[i+1:] - times[i]
        dy = offsets[i+1:] - offsets[i]
        slopes = np.clip(dy / dt, -_MAX_DRIFT, _MAX_DRIFT)
        # Count the anchor itself plus later peaks within two samples.
        errors = dy - slopes[:, None] * dt
        if np.any(np.count_nonzero(np.abs(errors) < 2, axis=1) >= needed - 1):
            return True
    return False


def _alignment(mic, ref, cancelled):
    end = min(len(mic), len(ref)) - _WINDOW
    centres = []
    centre = 0
    for start in np.linspace(0, end, min(720, 1 + end // _WINDOW), dtype=int):
        _check(cancelled)
        point = _probe(mic, ref, start, centre)
        if point is not None:
            centres.append(point)
            if point[3] < 0.8:
                centre = round(point[1])
    if len(centres) < 3:
        raise EchoError("unrelated")
    points = np.array(centres)
    good = points[points[:, 3] < 0.8]
    if len(good) < max(3, 0.5 * len(points)):
        raise EchoError("ambiguous")
    t, delays, strength, _ = good.T
    # Median pair slope followed by an inlier-only weighted fit.
    i, j = np.triu_indices(len(t), 1)
    slope = np.median((delays[j] - delays[i]) / (t[j] - t[i]))
    lag = np.median(delays - t * slope)
    for tolerance in (5, 2):
        mask = np.abs(delays - lag - slope * t) < tolerance
        if mask.sum() < max(3, 0.75 * len(good)):
            raise EchoError("ambiguous")
        tx = t[mask]
        w = strength[mask]**2
        mid = np.average(tx, weights=w)
        slope = np.sum(w * (tx - mid) * delays[mask]) / np.sum(w * (tx - mid)**2)
        lag = np.average(delays[mask], weights=w) - slope * mid
    if abs(slope) > _MAX_DRIFT or not 8 <= lag <= _SEARCH:
        raise EchoError("ambiguous")
    if _competing_path(t, delays, lag, slope, cancelled):
        raise EchoError("ambiguous")
    if abs(slope) * np.ptp(tx) < 0.18:
        slope = 0
        lag = np.median(delays[mask])
    return round(lag), slope, tx


_STEP = 4096
_SIZE = 2 * _STEP
_HISTORY = 3840


def _aligned(ref, start, lag, slope):
    # Only resample the reference. Include overlap for linear convolution.
    a = start - _HISTORY - lag
    if not slope:
        block = np.zeros(_SIZE)
        lo, hi = max(0, a), min(a + _SIZE, len(ref))
        if hi > lo:
            block[lo-a:hi-a] = ref[lo:hi]
        return block
    t = (np.arange(_SIZE) + a) / (1 + slope)
    lo = max(0, int(t[0]))
    hi = min(len(ref), int(t[-1]) + 2)
    if hi <= lo:
        return np.zeros(_SIZE)
    return np.interp(t, np.arange(lo, hi), ref[lo:hi], left=0, right=0)


def _estimate(mic, ref, lag, slope, times, cancelled):
    # Fit a single room response from a bounded sample of reliable windows.
    starts = np.unique(np.clip(np.rint(times * (1 + slope) + lag - _STEP / 2).astype(int),
                               0, len(mic) - _STEP))
    starts = starts[np.linspace(0, len(starts) - 1, min(96, len(starts)), dtype=int)]
    x = np.fft.rfft([_aligned(ref, i, lag, slope) for i in starts])
    power = np.abs(x)**2
    target = np.array([mic[i:i+_STEP] for i in starts], dtype=float)
    residual = np.zeros((len(starts), _SIZE))
    valid = slice(_HISTORY, _HISTORY + _STEP)
    h = np.zeros(_SIZE)
    # Prefer a sparse tail over fitting unrelated speech. Allow more energy
    # in the direct path and the first 53 ms of reflections.
    penalty = np.full(_SIZE, 3.0)
    penalty[:850] = 0.8
    penalty[:10] = penalty[-10:] = 0.2
    reliable = None
    for iteration in range(36):
        _check(cancelled)
        error = target - np.fft.irfft(x * np.fft.rfft(h))[:, valid]
        # Begin with broad support, then downweight 16 ms stretches of
        # double-talk using the remaining error as a near-end estimate.
        energy = np.mean(error.reshape(len(error), -1, 256)**2, axis=2)
        floor = (4 if iteration < 8 else 0.2) * np.median(energy)
        weight = 1 / (energy + floor + 1e-20)
        # With enough well-explained frames, refine the long tail on
        # these alone. Otherwise keep the robust double-talk fit.
        if iteration in (15, 22, 28):
            ratios = np.mean(energy, axis=1) / (np.mean(target**2, axis=1) + 1e-20)
            matches = ratios < min(0.05**2, 16 * np.quantile(ratios, 0.2))
            if matches.sum() >= 6:
                reliable = np.broadcast_to(matches[:, None], weight.shape)
        if reliable is not None:
            weight = reliable
        elif iteration == 24:
            break
        residual[:, valid] = error * np.repeat(weight, 256, axis=1)
        weight = weight.mean(axis=1)
        gradient = np.sum(x.conj() * np.fft.rfft(residual), axis=0)
        scale = np.sum(power * weight[:, None], axis=0)
        update = np.fft.irfft(gradient / (scale + 0.002 * scale.mean()))
        noise = np.median(np.abs(update[3900:7500]))
        h += 1.3 * update
        h[3800:-96] = 0
        h = np.sign(h) * np.maximum(0, np.abs(h) - penalty * noise)
    response = np.fft.rfft(h)
    prediction = np.fft.irfft(x * response)[:, valid]
    if np.sum((target - prediction)**2) >= np.sum(target**2):
        raise EchoError("ambiguous")
    return response


def _clean_block(mic, echo):
    """Compare the predicted acoustic waveform with the microphone every 16 ms."""
    def frames(a):
        return np.pad(a, (0, -len(a) % 256)).reshape(-1, 256).astype(float)

    def local(power):
        return np.convolve(power, np.ones(11), mode="same")

    def ramp(values):
        return np.interp(np.arange(len(mic)), np.arange(len(values)) * 256 + 128, values)

    m, e = frames(mic), frames(echo)
    energy = local(np.sum(e**2, axis=1))
    # If the estimated echo disappears (e.g. a muted speaker), avoid
    # introducing an inverted copy. Only scale the prediction.
    projection = local(np.sum(m * e, axis=1)) / (energy + 1e-20)
    amount = np.clip((projection - 0.25) / 0.45, 0, 1)
    clean = mic - ramp(amount) * echo

    # Quiet but intelligible echo can still trigger speech recognition.
    # Require agreement across the neighbourhood AND in individual frames
    # and frequency bands. Extend evidence of independent speech both ways.
    def bands(a):
        power = np.abs(np.fft.rfft(a * np.hanning(256)))[:, :128]**2
        return power.reshape(len(a), 16, 8).sum(axis=2) / 128

    diff = m - e
    residual = np.sum(diff**2, axis=1)
    support = np.sum(m**2, axis=1) + 0.25 * energy / 11
    protect = ((local(residual) >= 0.025**2 * energy)
               | (residual >= 0.04**2 * support)
               | np.any(bands(diff) > 0.12**2 * (bands(m) + 0.008 * support[:, None]), axis=1))
    keep = np.convolve(protect, np.ones(7), mode="same") > 0
    result = clean * ramp(keep)
    # Preserve digital silence even at edges of active playback.
    result[np.repeat(~np.any(m, axis=1), 256)[:len(mic)]] = 0
    return result


def _subtract(mic, ref, lag, slope, times, cancelled):
    response = _estimate(mic, ref, lag, slope, times, cancelled)
    output = np.empty_like(mic)
    # Process bounded chunks with enough overlap for the local decisions.
    chunk = 32 * _STEP
    for start in range(0, len(mic), chunk):
        _check(cancelled)
        lo = max(0, start - _STEP)
        hi = min(len(mic), start + chunk + _STEP)
        echo = np.empty(hi - lo)
        for i in range(lo, hi, _STEP):
            x = _aligned(ref, i, lag, slope)
            block = echo[i-lo:i-lo+_STEP]
            prediction = np.fft.irfft(np.fft.rfft(x) * response)
            block[:] = prediction[_HISTORY:_HISTORY+len(block)]
        clean = _clean_block(mic[lo:hi], echo)
        if not np.all(np.abs(clean) <= np.finfo(np.float32).max):
            raise EchoError("invalid")
        output[start:start+chunk] = clean[start-lo:start-lo+chunk]
    _check(cancelled)
    return output


def cancel_echo(microphone: np.ndarray, reference: np.ndarray, *, cancelled=None) -> np.ndarray:
    """Estimate and subtract only the acoustic copy on the microphone timeline."""
    _check(cancelled)
    for track in (microphone, reference):
        if (not isinstance(track, np.ndarray) or track.dtype != np.float32
                or track.ndim != 1 or len(track) < 16000):
            raise EchoError("invalid")
        low, high = np.inf, -np.inf
        for start in range(0, len(track), 262144):
            _check(cancelled)
            block = track[start:start + 262144]
            if not np.isfinite(block).all():
                raise EchoError("invalid")
            low = min(low, float(block.min()))
            high = max(high, float(block.max()))
        if high - low < 1e-5:
            raise EchoError("silent")
    lag, slope, times = _alignment(microphone, reference, cancelled)
    return _subtract(microphone, reference, lag, slope, times, cancelled)
