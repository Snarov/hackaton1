"""Measure one complete solver in a fresh Python process, excluding uv startup."""
import argparse
import json
from pathlib import Path
import runpy
import sys
from time import perf_counter, process_time


def peak_mib():
    if sys.platform == "win32":
        import ctypes
        class Counters(ctypes.Structure):
            _fields_ = [("cb",ctypes.c_uint32), ("faults",ctypes.c_uint32),
                        ("peak",ctypes.c_size_t), ("rest",ctypes.c_size_t * 7)]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        ok = ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(-1), ctypes.byref(counters), counters.cb)
        if not ok:
            raise ctypes.WinError()
        return counters.peak / 1024**2
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024**2 if sys.platform=="darwin" else 1024)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--solver", type=Path, default=Path("solve.py"))
    parser.add_argument("--fast", action="store_true")
    args = parser.parse_args()
    sys.path[0] = str(args.solver.resolve().parent)
    sys.argv = [str(args.solver),str(args.pdf),"--out",str(args.out)]
    if args.fast:
        sys.argv.append("--fast")
    start, cpu = perf_counter(), process_time()
    runpy.run_path(str(args.solver),run_name="__main__")
    result = dict(seconds=round(perf_counter()-start,2), cpu=round(process_time()-cpu,2),
                  peak_mib=round(peak_mib(),1))
    print(result)
    (args.out/"perf.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")


if __name__ == "__main__":
    main()
