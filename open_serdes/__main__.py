import argparse
from dataclasses import replace
import json
from pathlib import Path

from . import BOARDS, Link, Receiver, simulate


def main():
    parser = argparse.ArgumentParser(description="Open_Serdes behavioral link simulator")
    parser.add_argument("--board", choices=BOARDS, default="fr4")
    parser.add_argument("--length-m", type=float, help="override channel length (metres)")
    parser.add_argument("--config", type=Path, help="JSON object with link, receiver and/or board overrides")
    parser.add_argument("--json", action="store_true", help="write full machine-readable results to stdout")
    args = parser.parse_args()
    try:
        cfg = json.loads(args.config.read_text(encoding="utf-8-sig")) if args.config else {}
        if not isinstance(cfg, dict) or set(cfg) - {"link", "receiver", "board"}:
            raise ValueError("expected config sections link, receiver and/or board")
        link = Link(**cfg.get("link", {}))
        if args.length_m is not None:
            link = replace(link, length_m=args.length_m)
        receiver = Receiver(**cfg.get("receiver", {}))
        board = replace(BOARDS[args.board], **cfg.get("board", {}))
        result = simulate(link, receiver, board)
    except (OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
        return
    print(f"{link.modulation}  {link.baud_gbd:g} GBd  {args.board}  {link.length_m:g} m")
    print(f"Channel IL at {result['nyquist_ghz']:g} GHz = {result['nyquist_il_db']:.2f} dB")
    print(f"FFE white-noise penalty = {result['ffe_white_penalty_db']:.2f} dB")
    print("Source             ADC mV rms    FFE mV rms    FFE predicted mV    penalty dB")
    for name, row in result["noise"].items():
        predicted = row.get("predicted_decision_rms_mv")
        penalty = row["measured_penalty_db"]
        print(f"{name:17} {row['adc_rms_mv']:10.3f} {row['decision_rms_mv']:13.3f}"
              f" {format(predicted, '.3f') if predicted is not None else '-':>19}"
              f" {format(penalty, '.2f') if penalty is not None else '-':>13}")
    print(f"ADC clipping = {result['adc_clip_fraction']:.3%}, residual ISI = {result['residual_isi_rms_mv']:.3f} mV rms")
    print(f"Observed bit errors = {result['bit_errors']} / {result['bits_counted']}")


if __name__ == "__main__":
    main()
