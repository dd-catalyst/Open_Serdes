"""Local desktop simulator. Tk and Matplotlib are only loaded in GUI mode."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import tkinter as tk
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
import numpy as np

from . import BOARDS, simulate
from .simulation import MODULATIONS


class SimulatorWindow:
    def __init__(self, root, link, receiver, board, preset):
        self.root = root
        self.link = link
        self.receiver = receiver
        self.boards = dict(BOARDS)
        if board != BOARDS[preset]:
            preset = "Configured"
            self.boards[preset] = board
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.fields = {}
        self.future = None
        self.board_name = tk.StringVar(value=preset)
        self.modulation = tk.StringVar(value=link.modulation)
        self.status = tk.StringVar()
        self.metrics = tk.StringVar()

        root.title("Open_Serdes | Link simulator")
        root.geometry("1150x760")
        root.minsize(850, 620)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)
        controls = ttk.Frame(root, padding=12)
        controls.grid(row=0, column=0, sticky="ns")
        ttk.Label(controls, text="Link simulator", font=("Segoe UI", 17, "bold")).pack(anchor="w", pady=(2, 12))
        tabs = ttk.Notebook(controls)
        tabs.pack(fill="x")
        link_tab, analog_tab, adc_tab = (ttk.Frame(tabs, padding=8) for _ in range(3))
        for page, title in ((link_tab, "Link"), (analog_tab, "Analog"), (adc_tab, "ADC / FFE")):
            tabs.add(page, text=title)
        self._select(link_tab, "Modulation", self.modulation, MODULATIONS)
        self._select(link_tab, "Channel", self.board_name, self.boards)
        self._entries(link_tab, link, [
            ("baud_gbd", "Symbol rate (GBd)"), ("length_m", "Length (m)"),
            ("tx_vpp", "TX swing (Vpp)"), ("tx_bw_ghz", "TX bandwidth (GHz)"),
            ("symbols", "Symbols"), ("osr", "Samples per UI"), ("seed", "Random seed")])
        self._entries(analog_tab, receiver, [
            ("ctle_zero_ghz", "CTLE zero (GHz)"), ("ctle_pole_ghz", "CTLE pole (GHz)"),
            ("ctle_bw_ghz", "CTLE bandwidth (GHz)"), ("ctle_nv_sqrt_hz", "CTLE noise (nV/√Hz)"),
            ("vga_gain_db", "VGA gain (dB)"), ("vga_bw_ghz", "VGA bandwidth (GHz)"),
            ("vga_nv_sqrt_hz", "VGA noise (nV/√Hz)")])
        self._entries(adc_tab, receiver, [
            ("adc_bits", "ADC resolution (bits)"), ("adc_vpp", "ADC range (Vpp)"),
            ("adc_thermal_mv", "Thermal noise (mV rms)"), ("adc_jitter_fs", "Aperture jitter (fs rms)"),
            ("adc_bw_ghz", "Track bandwidth (GHz)")])
        self._entries(adc_tab, link, [("pre_taps", "FFE precursor taps"), ("post_taps", "FFE postcursor taps")])
        self.run_button = ttk.Button(controls, text="Run simulation", command=self.run)
        self.run_button.pack(fill="x", pady=(14, 6))
        ttk.Label(controls, textvariable=self.status, wraplength=225).pack(anchor="w")

        results = ttk.Frame(root, padding=(0, 12, 12, 8))
        results.grid(row=0, column=1, sticky="nsew")
        results.columnconfigure(0, weight=1)
        results.rowconfigure(1, weight=1)
        ttk.Label(results, textvariable=self.metrics, justify="left").grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.figure = Figure(figsize=(8, 5.8), dpi=96, constrained_layout=True)
        self.canvas = FigureCanvasTkAgg(self.figure, master=results)
        self.canvas.get_tk_widget().grid(row=1, column=0, sticky="nsew")
        toolbar = NavigationToolbar2Tk(self.canvas, results, pack_toolbar=False)
        toolbar.grid(row=2, column=0, sticky="ew")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after_idle(self.run)

    @staticmethod
    def _select(page, label, variable, choices):
        row = page.grid_size()[1]
        ttk.Label(page, text=label).grid(row=row, column=0, sticky="w", pady=4)
        ttk.Combobox(page, textvariable=variable, values=list(choices), state="readonly",
                     width=11).grid(row=row, column=1, padx=(8, 0))

    def _entries(self, page, config, fields):
        for name, label in fields:
            value = getattr(config, name)
            variable = tk.StringVar(value=str(value))
            row = page.grid_size()[1]
            ttk.Label(page, text=label).grid(row=row, column=0, sticky="w", pady=4)
            ttk.Entry(page, textvariable=variable, width=13).grid(row=row, column=1, padx=(8, 0))
            self.fields[name] = (variable, config.__dataclass_fields__[name].type, label)

    def run(self):
        if self.future is not None:
            return
        try:
            values = {}
            for name, (variable, convert, label) in self.fields.items():
                try:
                    values[name] = convert(variable.get())
                except ValueError:
                    raise ValueError(f"Enter a valid number for {label}.") from None
            link = replace(self.link, modulation=self.modulation.get(),
                           **{k: v for k, v in values.items() if hasattr(self.link, k)})
            receiver = replace(self.receiver, **{k: v for k, v in values.items() if hasattr(self.receiver, k)})
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.run_button.state(["disabled"])
        self.status.set("Simulating…")
        self.future = self.executor.submit(simulate, link, receiver, self.boards[self.board_name.get()],
                                           include_plots=True)
        self.root.after(40, self._finish)

    def _finish(self):
        if not self.future.done():
            self.root.after(40, self._finish)
            return
        try:
            result = self.future.result()
            self.draw(result)
            self.status.set(f"Completed {result['symbols_counted']:,} symbols.")
        except (ValueError, ArithmeticError, MemoryError, np.linalg.LinAlgError) as exc:
            self.status.set(f"Run failed. {exc}")
        finally:
            self.future = None
            self.run_button.state(["!disabled"])

    def draw(self, result):
        plots = result["plots"]
        self.figure.clear()
        (eye, hist), (budget, taps) = self.figure.subplots(2, 2)
        blue, teal = "#245781", "#197d75"
        eye.plot(plots["eye_time_ui"], np.asarray(plots["eye_voltage_v"]).T * 1000,
                 color=teal, alpha=0.12, linewidth=0.8)
        eye.axvline(0, color="#263448", linestyle=":", linewidth=1)
        eye.set(title="Analog eye at the ADC input", xlabel="Time from sample (UI)", ylabel="Voltage (mV)")
        edges = np.asarray(plots["decision_edges_v"]) * 1000
        hist.bar(edges[:-1], plots["decision_counts"], width=np.diff(edges), align="edge", color=blue)
        for threshold in plots["thresholds_v"]:
            hist.axvline(1000 * threshold, color="#9c4721", linewidth=0.9, linestyle=":")
        hist.set(title="FFE output and slicer thresholds", xlabel="Decision voltage (mV)", ylabel="Symbols")
        sources = ["ctle", "vga", "adc_thermal", "adc_aperture", "adc_quantization", "adc_clipping"]
        rows = [result["noise"][source] for source in sources]
        y = np.arange(len(rows))
        for offset, key, label, color in ((-0.19, "adc_rms_mv", "ADC", blue),
                                          (0.19, "decision_rms_mv", "After FFE", teal)):
            budget.barh(y + offset, [r[key] for r in rows], height=0.36, color=color, label=label)
        budget.set_yticks(y)
        budget.set_yticklabels(["CTLE", "VGA", "Thermal", "Aperture", "Quantization", "Clipping"])
        budget.invert_yaxis()
        budget.legend(frameon=False, fontsize=8)
        budget.set(title="Noise contribution", xlabel="RMS voltage (mV)")
        taps.bar(result["ffe_offsets_ui"], result["ffe_weights"], color=blue)
        taps.axhline(0, color="#263448", linewidth=0.8)
        taps.set(title="RX FFE coefficients", xlabel="Tap offset (UI)", ylabel="Weight (V/V)")
        for ax in self.figure.axes:
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.grid(axis="y", alpha=0.14)
            ax.set_axisbelow(True)
        link = result["link"]
        ber = "N/A (uncoded PAM6)" if result["observed_ber"] is None else f"{result['observed_ber']:.3g}"
        self.metrics.set(f"{link['modulation']}   ·   {link['baud_gbd']:g} GBd   ·   "
                         f"{result['nyquist_il_db']:.2f} dB loss at {result['nyquist_ghz']:g} GHz   ·   "
                         f"FFE white-noise penalty {result['ffe_white_penalty_db']:.2f} dB\n"
                         f"SER {result['observed_ser']:.3g}   ·   BER {ber}   ·   "
                         f"ADC clipping {result['adc_clip_fraction']:.2%}")
        self.canvas.draw_idle()

    def close(self):
        self.executor.shutdown(wait=False)
        self.root.destroy()


def launch(link, receiver, board, preset):
    root = tk.Tk()
    SimulatorWindow(root, link, receiver, board, preset)
    root.mainloop()
