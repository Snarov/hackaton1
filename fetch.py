"""Only this installer accesses the network. Run before moving to offline host."""
import argparse
from urllib.request import urlopen

from weights import MODELS, ROOT, files, sha256

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("keys", choices=MODELS, nargs="+")
    ROOT.mkdir(exist_ok=True)
    for key in ap.parse_args().keys:
        for path, digest, url in files(key):
            if not path.exists() or sha256(path.read_bytes()).hexdigest() != digest:
                with urlopen(url, timeout=150) as response:
                    data = response.read()
                if sha256(data).hexdigest() != digest:
                    raise RuntimeError(f"Checksum mismatch for {url}")
                temp = path.with_suffix(".tmp")
                temp.write_bytes(data)
                temp.replace(path)
            print(key, path.name, "OK")
