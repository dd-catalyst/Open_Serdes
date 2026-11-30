from dataclasses import asdict, dataclass
import numpy as np

from .channel import BOARDS, Board, C0
from .receiver import Receiver, apply_ffe, design_ffe, noise_lags

MODULATIONS = {"NRZ": 2, "PAM4": 4, "PAM6": 6, "PAM8": 8}


@dataclass(frozen=True)
class Link:
    baud_gbd: float = 56.0
    modulation: str = "PAM4"
    length_m: float = 0.10
    tx_vpp: float = 0.60
    tx_bw_ghz: float = 38.0
    symbols: int = 32768
    osr: int = 8
    pre_taps: int = 2
    post_taps: int = 6
    seed: int = 7

    def __post_init__(self):
        analog = (self.baud_gbd, self.tx_vpp, self.tx_bw_ghz, self.length_m)
        if not all(np.isfinite(analog)) or min(analog[:3]) <= 0 or self.length_m < 0:
            raise ValueError("invalid rate, swing, bandwidth or length")
        integers = (self.symbols, self.osr, self.pre_taps, self.post_taps, self.seed)
        if not all(isinstance(v, int) for v in integers):
            raise ValueError("symbol, sample, tap counts and seed must be integers")
        if self.modulation not in MODULATIONS:
            raise ValueError("modulation must be one of " + ", ".join(MODULATIONS))
        if self.symbols < 256 or self.osr < 2 or min(integers[2:]) < 0:
            raise ValueError("need >=256 symbols, >=2 samples/UI and nonnegative taps/seed")
        if self.pre_taps + self.post_taps + 1 >= self.symbols:
            raise ValueError("FFE span must fit within the record")


def _mean_square(samples):
    return float(np.mean(samples**2))


def _ratio_db(numerator, denominator):
    if min(numerator, denominator) <= 0:
        return None
    return float(10 * np.log10(numerator / denominator))


def error_counts(codes, detected, m):
    symbol_errors = int(np.count_nonzero(codes != detected))
    stats = {"symbol_errors": symbol_errors, "symbols_counted": codes.size,
             "observed_ser": symbol_errors / codes.size}
    if m == 6:
        # Six equiprobable symbols have no integral fixed-width payload mapping.
        return dict(stats, bits_counted=None, bit_errors=None, observed_ber=None)
    width = (m - 1).bit_length()
    gray = np.arange(m) ^ (np.arange(m) >> 1)
    popcount = np.array([bin(i).count("1") for i in range(m)])
    bit_errors = int(popcount[gray[codes] ^ gray[detected]].sum())
    bits = codes.size * width
    return dict(stats, bits_counted=bits, bit_errors=bit_errors, observed_ber=bit_errors / bits)


def simulate(link=Link(), receiver=Receiver(), board: Board = BOARDS["fr4"], *, include_plots=False):
    """Simulate one periodic IID record and return JSON-compatible SI-unit results."""
    baud = link.baud_gbd * 1e9
    fs = baud * link.osr
    n = link.symbols
    nt = n * link.osr
    if link.length_m * np.sqrt(board.dk) / C0 * baud >= n / 2:
        raise ValueError("increase record length to resolve channel flight time")
    freq = np.fft.rfftfreq(nt, 1 / fs)
    channel = board.response(freq, link.length_m)
    ctle_path, vga_path = receiver.transfers(freq)
    tx = 1 / (1 + 1j * freq / (link.tx_bw_ghz * 1e9))
    signal_path = tx * channel * ctle_path
    # A real periodic record has one real coefficient at the grid Nyquist.
    if nt % 2 == 0:
        for path in (signal_path, ctle_path, vga_path):
            path[-1] = path[-1].real
    hold = np.zeros(nt)
    hold[:link.osr] = 1
    pulse_spectrum = np.fft.rfft(hold) * signal_path
    pulse_os = np.fft.irfft(pulse_spectrum, n=nt)
    peak = int(np.argmax(np.abs(pulse_os)))
    sample_at = (peak + np.arange(n) * link.osr) % nt
    pulse = pulse_os[sample_at]
    slope_pulse = np.fft.irfft(2j * np.pi * freq * pulse_spectrum, n=nt)[sample_at]

    m = MODULATIONS[link.modulation]
    levels = np.linspace(-link.tx_vpp / 2, link.tx_vpp / 2, m)
    symbol_variance = np.mean(levels**2)
    offsets = np.arange(-link.pre_taps, link.post_taps + 1)
    lag = np.abs(offsets[:, None] - offsets)
    identity = np.eye(len(offsets))
    paths = {"ctle": (ctle_path, receiver.ctle_nv_sqrt_hz * 1e-9),
             "vga": (vga_path, receiver.vga_nv_sqrt_hz * 1e-9)}
    covariance = {
        name: noise_lags(path, density, fs, nt, link.osr, len(offsets))[lag]
        for name, (path, density) in paths.items()
    }
    sigma_t = receiver.adc_jitter_fs * 1e-15
    covariance["adc_thermal"] = identity * (receiver.adc_thermal_mv * 1e-3)**2
    covariance["adc_aperture"] = identity * sigma_t**2 * symbol_variance * (slope_pulse @ slope_pulse)
    covariance["adc_quantization"] = identity * receiver.lsb**2 / 12
    weights = design_ffe(pulse, offsets, symbol_variance, sum(covariance.values()))

    rng = np.random.default_rng(link.seed)
    codes = rng.integers(m, size=n)
    symbols = levels[codes]
    waveform = np.fft.rfft(np.repeat(symbols, link.osr)) * signal_path
    clean_os = np.fft.irfft(waveform, n=nt)
    clean = clean_os[sample_at]
    if include_plots:
        # Center each two-UI trace at the actual ADC sampling phase.
        centers = sample_at[np.linspace(0, n - 1, min(192, n), dtype=int)]
        eye_offsets = np.arange(-link.osr, link.osr + 1)
        eye_indices = (centers[:, None] + eye_offsets) % nt
        eye = clean_os[eye_indices]
    del clean_os
    sources = {}
    for name, (path, density) in paths.items():
        white = rng.normal(0, density * np.sqrt(fs / 2), nt)
        filtered = np.fft.irfft(np.fft.rfft(white) * path, n=nt)
        sources[name] = filtered[sample_at]
        if include_plots:
            eye += filtered[eye_indices]
        del filtered
    sources["adc_thermal"] = rng.normal(0, receiver.adc_thermal_mv * 1e-3, n)
    slope = np.fft.irfft(2j * np.pi * freq * waveform, n=nt)[sample_at]
    sources["adc_aperture"] = slope * rng.normal(0, sigma_t, n)
    adc_input = clean + sum(sources.values())
    digitized, overload, rounding = receiver.digitize(adc_input)
    sources["adc_quantization"] = rounding
    sources["adc_clipping"] = overload

    budget = {}
    for name, trace in sources.items():
        after = apply_ffe(trace, offsets, weights)
        item = {"adc_rms_mv": 1e3 * np.sqrt(_mean_square(trace)),
                "decision_rms_mv": 1e3 * np.sqrt(_mean_square(after)),
                "measured_penalty_db": _ratio_db(_mean_square(after) * pulse[0]**2,
                                                 _mean_square(trace))}
        if name in covariance:
            cov = covariance[name]
            power = float(weights @ cov @ weights)
            item.update(predicted_adc_rms_mv=1e3 * np.sqrt(cov[0, 0]),
                        predicted_decision_rms_mv=1e3 * np.sqrt(max(0, power)),
                        predicted_penalty_db=_ratio_db(power * pulse[0]**2, cov[0, 0]))
        budget[name] = item

    output = apply_ffe(digitized, offsets, weights)
    clean_output = apply_ffe(clean, offsets, weights)
    detected = np.searchsorted((levels[:-1] + levels[1:]) / 2, output)
    nyquist_gain = np.abs(board.response(baud / 2, link.length_m))
    if nyquist_gain == 0:
        raise ValueError("channel gain underflows at baud Nyquist")
    result = {
        "link": asdict(link), "receiver": asdict(receiver), "board": asdict(board),
        "nyquist_ghz": baud / 2e9, "nyquist_il_db": float(-20 * np.log10(nyquist_gain)),
        "sampling_peak_ui": peak / link.osr, "adc_main_cursor_v_per_v": float(pulse[0]),
        "ffe_offsets_ui": offsets.tolist(), "ffe_weights": weights.tolist(),
        "ffe_white_penalty_db": _ratio_db((weights @ weights) * pulse[0]**2, 1),
        "noise": budget, "adc_clip_fraction": float(np.mean(np.abs(adc_input) > receiver.adc_vpp / 2)),
        "residual_isi_rms_mv": 1e3 * np.sqrt(_mean_square(clean_output - symbols)),
        "combined_rx_error_rms_mv": 1e3 * np.sqrt(_mean_square(output - clean_output)),
        "decision_sndr_db": _ratio_db(_mean_square(symbols), _mean_square(output - symbols)),
        **error_counts(codes, detected, m),
    }
    if include_plots:
        thresholds = (levels[:-1] + levels[1:]) / 2
        counts, edges = np.histogram(output, bins=128)
        result["plots"] = {
            "eye_time_ui": (eye_offsets / link.osr).tolist(),
            "eye_voltage_v": eye.tolist(),
            "decision_edges_v": edges.tolist(),
            "decision_counts": counts.tolist(),
            "thresholds_v": thresholds.tolist(),
        }
    return result
