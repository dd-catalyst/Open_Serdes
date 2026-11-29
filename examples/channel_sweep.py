"""Generate the README comparison. Run python -m examples.channel_sweep at the repo root."""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from open_serdes import BOARDS, Link, simulate


def main():
    length_cm = np.arange(2, 31, 2)
    fig, (loss_ax, noise_ax) = plt.subplots(1, 2, figsize=(9.6, 3.8), constrained_layout=True)
    for name, label, color in (("fr4", "370HR", "#126286"), ("low-loss", "I-Tera MT40", "#b65b14")):
        loss = [-20 * np.log10(abs(BOARDS[name].response(28e9, cm / 100))) for cm in length_cm]
        loss_ax.plot(length_cm, loss, label=label, color=color, lw=2)
    results = [simulate(Link(length_m=cm / 100, symbols=8192)) for cm in length_cm]
    for source, label, style, color in (
        ("ctle", "CTLE", "-", "#126286"),
        ("vga", "VGA", "--", "#b65b14"),
        ("adc_thermal", "ADC white noise", ":", "#43375e"),
    ):
        penalty = [r["noise"][source]["predicted_penalty_db"] for r in results]
        noise_ax.plot(length_cm, penalty, label=label, ls=style, color=color, lw=2.3)
    loss_ax.set(title="Channel loss at 28 GHz", ylabel="Insertion loss (dB)")
    noise_ax.set(title="FFE noise penalty on FR-4", ylabel="Equal-cursor noise penalty (dB)")
    for ax in (loss_ax, noise_ax):
        ax.set_xlabel("Trace length (cm)")
        ax.grid(alpha=0.2)
        ax.legend(frameon=False)
    out = Path(__file__).resolve().parents[1] / "docs" / "channel-sweep.png"
    fig.savefig(out, dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
