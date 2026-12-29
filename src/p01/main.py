"""Console entry point for raw retail ingestion."""

from p01.ingest.load_raw import main as ingest_main


def main() -> int:
    return ingest_main()


if __name__ == "__main__":
    raise SystemExit(main())