import argparse

import uvicorn

from .app import create_app
from .config import load_config


def main() -> None:
    parser = argparse.ArgumentParser(prog="llm-gateway")
    parser.add_argument("--config", default="gateway.json")
    parser.add_argument("--db", default="gateway.db")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9000)
    args = parser.parse_args()
    uvicorn.run(create_app(load_config(args.config), ledger_path=args.db),
                host=args.host, port=args.port)


if __name__ == "__main__":
    main()
