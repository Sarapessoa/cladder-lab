import argparse
from pathlib import Path

from .dataset import prepare, verify_outputs


def main():
    parser = argparse.ArgumentParser(description="Preparação da etapa 1 do CLadder")
    parser.add_argument("command", choices=["prepare", "verify", "audit-provided"])
    parser.add_argument("--config", type=Path, default=Path("config/dataset.json"))
    parser.add_argument("--output", type=Path, default=Path("data/processed"))
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--offline", action="store_true", help="Exigir fontes locais verificadas")
    args = parser.parse_args()
    if args.command == "prepare":
        result = prepare(args.config, args.raw, args.output, args.reports, args.offline)
    elif args.command == "verify":
        result = verify_outputs(args.output, args.config)
    else:
        from .audit import audit_provided
        result = audit_provided(args.config, args.raw, args.reports)
    print(result)


if __name__ == "__main__":
    main()
