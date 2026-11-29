"""Matched differential stripline, specified per metre."""
from dataclasses import dataclass
import numpy as np

C0 = 299_792_458.0
REFERENCE_HZ = 10e9
DB_PER_NEPER = 20 / np.log(10)


@dataclass(frozen=True)
class Board:
    dk: float
    df: float
    copper_db_per_m_at_1ghz: float = 2.0

    def __post_init__(self):
        if not all(np.isfinite([self.dk, self.df, self.copper_db_per_m_at_1ghz])):
            raise ValueError("board parameters must be finite")
        if self.dk < 1 or self.df < 0 or self.copper_db_per_m_at_1ghz < 0:
            raise ValueError("expected Dk >= 1, Df >= 0 and nonnegative copper loss")

    def response(self, frequency_hz, length_m):
        f = np.asarray(frequency_hz, dtype=float)
        if np.any(~np.isfinite(f)) or np.any(f < 0):
            raise ValueError("expected nonnegative finite frequencies")
        if not np.isfinite(length_m) or length_m < 0:
            raise ValueError("expected nonnegative finite length")
        # Uniform Debye relaxation strength per log pole frequency, integrated
        # analytically from 1 MHz to 10 THz. Match complex Dk at the anchor.
        def relaxation(freq):
            return np.log((1e13 + 1j * freq) / (1e6 + 1j * freq))

        anchor = relaxation(REFERENCE_HZ)
        strength = -self.dk * self.df / anchor.imag
        eps_inf = self.dk - strength * anchor.real
        if eps_inf <= 0:
            raise ValueError("loss tangent too large for the dielectric fit")
        eps = eps_inf + strength * relaxation(f)
        dielectric = 2j * np.pi * f * np.sqrt(eps) / C0
        copper = (1 + 1j) * self.copper_db_per_m_at_1ghz * np.sqrt(f / 1e9) / DB_PER_NEPER
        return np.exp(-length_m * (dielectric + copper))


BOARDS = {
    "fr4": Board(3.92, 0.025),
    "low-loss": Board(3.45, 0.0031),
    "ideal": Board(1.0, 0.0, 0.0),
}
