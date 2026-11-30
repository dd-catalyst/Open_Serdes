import unittest
from dataclasses import replace

import numpy as np

from open_serdes import BOARDS, Board, Link, Receiver, simulate
from open_serdes.channel import C0
from open_serdes.receiver import apply_ffe, design_ffe, noise_lags
from open_serdes.simulation import error_counts


class TransmissionLineTests(unittest.TestCase):
    def test_material_anchor(self):
        f, length = 10e9, 0.1
        board = BOARDS["fr4"]
        gamma = 2j * np.pi * f * np.sqrt(board.dk * (1 - 1j * board.df)) / C0
        expected_il = 20 / np.log(10) * gamma.real * length
        expected_il += board.copper_db_per_m_at_1ghz * np.sqrt(f / 1e9) * length
        self.assertAlmostEqual(-20 * np.log10(abs(board.response(f, length))), expected_il)

    def test_lossless_delay_and_cascade(self):
        f = np.linspace(0, 112e9, 777)
        ideal = Board(4, 0, 0)
        np.testing.assert_allclose(ideal.response(f, 0.11), np.exp(-2j * np.pi * f * 0.22 / C0))
        for board in BOARDS.values():
            response = board.response(f, 0.1)
            self.assertTrue(np.all(np.abs(response) <= 1 + 1e-14))
            np.testing.assert_allclose(response**2, board.response(f, 0.2))
            np.testing.assert_array_equal(board.response(f, 0), 1)


class ReceiverTests(unittest.TestCase):
    def test_quantizer_limits_and_ramp(self):
        receiver = Receiver(adc_bits=3, adc_vpp=2)
        x = np.array([-2, -1, 0, 0.995, 1, 1.125])
        out, overload, quant = receiver.digitize(x)
        np.testing.assert_allclose(out, [-0.875, -0.875, 0.125, 0.875, 0.875, 0.875])
        np.testing.assert_allclose(overload, [1, 0, 0, 0, 0, -0.125])
        np.testing.assert_allclose(x + overload + quant, out)
        ramp = np.linspace(-1, 1, 16384, endpoint=False)
        error = receiver.digitize(ramp)[2]
        self.assertAlmostEqual(np.sqrt(np.mean(error**2)), receiver.lsb / np.sqrt(12), places=7)

    def test_ctle_boost_only_shapes_upstream_source(self):
        rx = Receiver()
        f = np.array([0., 28e9])
        ctle, vga = rx.transfers(f)
        new_ctle, new_vga = replace(rx, ctle_zero_ghz=2.5).transfers(f)
        np.testing.assert_array_equal(vga, new_vga)
        self.assertGreater(abs(new_ctle[1]), abs(ctle[1]))
        self.assertAlmostEqual(abs(new_ctle[0]), 1)

    def test_bandwidth_and_baud_rate_covariance(self):
        # First-order lowpass integrated only up to the waveform grid Nyquist.
        fs, pole, n = 100e9, 7e9, 65536
        f = np.fft.rfftfreq(n, 1 / fs)
        path = 1 / (1 + 1j * f / pole)
        cov = noise_lags(path, 1e-9, fs, n, 4, 2)
        self.assertAlmostEqual(cov[0] / (1e-18 * pole * np.arctan(fs / (2 * pole))), 1, places=7)
        flat = noise_lags(np.ones_like(f), 1e-9, fs, n, 4, 2)
        np.testing.assert_allclose(flat, [1e-18 * fs / 2, 0])
        # A difference filter suppresses positively correlated adjacent samples.
        self.assertGreater(cov[1], 0)
        w = np.array([1., -1.])
        self.assertLess(w @ cov[np.array([[0, 1], [1, 0]])] @ w, 2 * cov[0])

    def test_ffe_alignment_and_normalization(self):
        pulse = np.zeros(100)
        pulse[[99, 0, 1]] = [0.15, 0.8, 0.35]
        offsets = np.arange(-2, 5)
        w = design_ffe(pulse, offsets, 1, np.eye(7) * 0.001)
        equalized = apply_ffe(pulse, offsets, w)
        self.assertAlmostEqual(equalized[0], 1)
        self.assertLess(sum(equalized[1:]**2), 0.01 * sum((pulse[1:] / pulse[0])**2))


class LinkTests(unittest.TestCase):
    def test_gray_bit_errors_for_every_pam8_pair(self):
        labels = ["000", "001", "011", "010", "110", "111", "101", "100"]
        for i, tx in enumerate(labels):
            for j, rx in enumerate(labels):
                counts = error_counts(np.array([i]), np.array([j]), 8)
                self.assertEqual(counts["bits_counted"], 3)
                self.assertEqual(counts["bit_errors"], sum(a != b for a, b in zip(tx, rx)))

    def test_new_modes_and_plots(self):
        for modulation, m in (("PAM6", 6), ("PAM8", 8)):
            link = Link(modulation=modulation, length_m=0.25, symbols=4096)
            result = simulate(link, include_plots=True)
            plots = result.pop("plots")
            self.assertEqual(result, simulate(link))
            self.assertGreater(result["observed_ser"], 0)
            self.assertEqual(result["observed_ser"], result["symbol_errors"] / link.symbols)
            if m == 6:
                self.assertTrue(all(result[k] is None for k in ("observed_ber", "bits_counted", "bit_errors")))
            else:
                self.assertEqual(result["bits_counted"], link.symbols * 3)
                self.assertLessEqual(result["bit_errors"], 3 * result["symbol_errors"])
            levels = np.linspace(-link.tx_vpp / 2, link.tx_vpp / 2, m)
            np.testing.assert_allclose(plots["thresholds_v"], (levels[1:] + levels[:-1]) / 2)
            self.assertEqual(sum(plots["decision_counts"]), link.symbols)
            self.assertEqual(np.shape(plots["eye_voltage_v"]), (192, 2 * link.osr + 1))

    def test_statistical_budget_matches_waveform(self):
        result = simulate()
        for source in ("ctle", "vga", "adc_thermal", "adc_aperture", "adc_quantization"):
            budget = result["noise"][source]
            for plane in ("adc", "decision"):
                key = plane + "_rms_mv"
                self.assertAlmostEqual(budget[key] / budget["predicted_" + key], 1, delta=0.04)
        self.assertAlmostEqual(result["noise"]["adc_thermal"]["predicted_penalty_db"],
                               result["ffe_white_penalty_db"])
        self.assertGreater(result["noise"]["ctle"]["predicted_penalty_db"],
                           result["ffe_white_penalty_db"] + 0.3)

    def test_one_tap_and_disabled_sources(self):
        link = Link(pre_taps=0, post_taps=0, symbols=4097, osr=3, modulation="NRZ")
        rx = Receiver(adc_jitter_fs=0, adc_thermal_mv=0, ctle_nv_sqrt_hz=0, vga_nv_sqrt_hz=0)
        result = simulate(link, rx)
        self.assertEqual(result["bits_counted"], 4097)
        self.assertAlmostEqual(result["ffe_white_penalty_db"], 0)
        self.assertEqual(result["noise"]["vga"]["decision_rms_mv"], 0)
        self.assertIsNone(result["noise"]["adc_thermal"]["measured_penalty_db"])

    def test_clipped_and_lossy_links(self):
        link = Link(length_m=0.2)
        result = simulate(link)
        self.assertGreater(result["bit_errors"], 0)
        self.assertLessEqual(result["bit_errors"], 2 * result["symbol_errors"])
        overloaded = simulate(replace(link, symbols=1024), Receiver(adc_vpp=0.1))
        self.assertGreater(overloaded["adc_clip_fraction"], 0.1)
        self.assertGreater(overloaded["noise"]["adc_clipping"]["decision_rms_mv"], 0)


if __name__ == "__main__":
    unittest.main()
