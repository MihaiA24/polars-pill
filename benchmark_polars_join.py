import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter


def main():
    parser = argparse.ArgumentParser(description="Measure a Polars streaming join under a fixed memory budget.")
    parser.add_argument("--rows", type=int, default=500_000, help="Rows per input (default: %(default)s).")
    parser.add_argument("--memory-mb", type=int, default=1, help="Polars spill budget in MB (default: %(default)s).")
    args = parser.parse_args()
    if args.rows < 1 or args.memory_mb < 1:
        parser.error("--rows and --memory-mb must be positive")

    with TemporaryDirectory(prefix="polars-join-") as directory:
        root = Path(directory)
        spill_dir = root / "spill"
        spill_dir.mkdir()
        os.environ["POLARS_OOC_MEMORY_BUDGET_MB"] = str(args.memory_mb)
        os.environ["POLARS_OOC_SPILL_DIR"] = str(spill_dir)

        # Polars reads its memory configuration on import.
        import polars as pl

        overlap_start = args.rows // 2
        for side, offset, factor in (("left", 0, 1), ("right", overlap_start, 2)):
            keys = pl.int_range(offset, offset + args.rows, eager=True).shuffle(seed=factor)
            pl.DataFrame({"key": keys, side: keys * factor + 1}).write_parquet(
                root / f"{side}.parquet", compression="snappy"
            )

        left = pl.scan_parquet(root / "left.parquet")
        right = pl.scan_parquet(root / "right.parquet")
        query = left.join(right, on="key").select(pl.len(), (pl.col("left") + pl.col("right")).sum())
        start = perf_counter()
        result = query.collect(engine="streaming")
        elapsed = perf_counter() - start

        matches = args.rows - overlap_start
        key_sum = (overlap_start + args.rows - 1) * matches // 2
        expected = (matches, 3 * key_sum + 2 * matches)
        if result.row(0) != expected:
            raise RuntimeError(f"Expected join count and checksum {expected}, got {result.row(0)}")

        # Polars 2.2 creates its PID directory on the first spill write and removes individual files on reuse.
        spilled = (spill_dir / str(os.getpid())).is_dir()
        print(
            f"polars={pl.__version__} rows_per_input={args.rows} memory_budget_mb={args.memory_mb} "
            f"matched_rows={matches} spilled={'yes' if spilled else 'no'} elapsed_seconds={elapsed:.6f}"
        )


if __name__ == "__main__":
    main()
