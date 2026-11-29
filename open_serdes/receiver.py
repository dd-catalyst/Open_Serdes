"""Differential-voltage receiver model. Densities are one-sided."""
from dataclasses import dataclass, fields
import numpy as np


@dataclass(frozen=True)
class Receiver:
    ctle_zero_ghz: float = 5.0
    ctle_pole_ghz: float = 18.0
    ctle_bw_ghz: float = 36.0
    vga_gain_db: float = 0.0
    vga_bw_ghz: float = 38.0
    adc_bw_ghz: float = 40.0
    ctle_nv_sqrt_hz: float = 2.0
    vga_nv_sqrt_hz: float = 3.0
    adc_thermal_mv: float = 1.0
    adc_jitter_fs: float = 70.0
    adc_bits: int = 7
    adc_vpp: float = 1.0

    def __post_init__(self):
        if not all(np.isfinite(getattr(self, field.name)) for field in fields(self)):
            raise ValueError("receiver parameters must be finite")
        if min(self.ctle_zero_ghz, self.ctle_pole_ghz, self.ctle_bw_ghz,
               self.vga_bw_ghz, self.adc_bw_ghz, self.adc_vpp) <= 0:
            raise ValueError("frequencies and ADC full scale must be positive")
        if min(self.ctle_nv_sqrt_hz, self.vga_nv_sqrt_hz, self.adc_thermal_mv,
               self.adc_jitter_fs) < 0:
            raise ValueError("noise levels must be nonnegative")
        if not isinstance(self.adc_bits, int) or not 1 <= self.adc_bits <= 24:
            raise ValueError("adc_bits must be an integer between 1 and 24")

    def transfers(self, f_hz):
        s = 1j * f_hz / 1e9
        ctle = (1 + s / self.ctle_zero_ghz) / (
            (1 + s / self.ctle_pole_ghz) * (1 + s / self.ctle_bw_ghz))
        vga = 10 ** (self.vga_gain_db / 20) / (1 + s / self.vga_bw_ghz)
        track = 1 / (1 + s / self.adc_bw_ghz)
        return ctle * vga * track, vga * track

    @property
    def lsb(self):
        return self.adc_vpp / 2**self.adc_bits

    def digitize(self, samples):
        half = self.adc_vpp / 2
        limited = np.clip(samples, -half, half)
        code = np.clip(np.floor((limited + half) / self.lsb), 0, 2**self.adc_bits - 1)
        quantized = (code + 0.5) * self.lsb - half
        return quantized, limited - samples, quantized - limited


def noise_lags(path, density, sample_hz, n_time, osr, count):
    """Autocovariance at integer UI lags, including noise above baud Nyquist."""
    covariance = np.fft.irfft(np.abs(path)**2, n=n_time)
    return covariance[:count * osr:osr] * density**2 * sample_hz / 2


def design_ffe(pulse, offsets, symbol_variance, total_covariance):
    """Solve the stationary linear MMSE normal equations, then set cursor to one."""
    columns = np.stack([np.roll(pulse, lag) for lag in offsets], axis=1)
    target = columns[0]
    gram = symbol_variance * (columns.T @ columns) + total_covariance
    weights = np.linalg.lstsq(gram, symbol_variance * target, rcond=None)[0]
    cursor = weights @ target
    if cursor < 1e-12:
        raise ValueError("main cursor too small to normalize the FFE")
    return weights / cursor


def apply_ffe(samples, offsets, weights):
    result = np.zeros_like(samples)
    for lag, weight in zip(offsets, weights):
        result += weight * np.roll(samples, lag)
    return result
