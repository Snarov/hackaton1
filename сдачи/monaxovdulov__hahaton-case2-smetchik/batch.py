"""Sequential local processing with shared ONNX sessions and isolated PDF state."""
import argparse
import json
from pathlib import Path
from time import perf_counter

from solve import load_readers, solve


def run(inputs, out, fast=False):
    destinations = [out / pdf.stem for pdf in inputs]
    if len(set(path.resolve() for path in destinations)) != len(inputs):
        raise ValueError("PDF names must be unique so results cannot overwrite one another")
    start = perf_counter()
    readers = load_readers(fast)
    failed = 0
    out.mkdir(parents=True,exist_ok=True)
    with (out/"batch.jsonl").open("w",encoding="utf8") as report:
        for i,(pdf,destination) in enumerate(zip(inputs,destinations,strict=True), 1):
            t = perf_counter()
            record = {"index":i, "file":pdf.name}
            try:
                solve(pdf,destination,readers=readers)
            except (OSError, RuntimeError, ValueError) as error:
                failed += 1
                record.update(ok=False, error=type(error).__name__, detail=str(error))
                print(i, "failed", type(error).__name__, flush=True)
            else:
                record.update(ok=True)
            record["seconds"] = round(perf_counter()-t,2)
            report.write(json.dumps(record,ensure_ascii=False)+"\n")
            report.flush()
    print("Documents",len(inputs),"failed",failed,"seconds",round(perf_counter()-start,2))
    return int(bool(failed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path,nargs="+")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--fast",action="store_true")
    args = parser.parse_args()
    raise SystemExit(run(args.pdf,args.out,args.fast))
