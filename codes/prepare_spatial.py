"""Prepare a small local pasture overview from the public Zenodo COG."""
import hashlib
import io
import json
from functools import lru_cache
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT / "vendor" if (ROOT / "vendor").is_dir() else ROOT.parents[2]
DATA = WORKSPACE / "shared/forage_environment"
URL = "https://zenodo.org/records/13890417/files/gpw_grassland_rf.savgol.bthr_c_30m_20220101_20221231_go_epsg.4326_v1.tif?download=1"
LENGTH = 14861417134
BLOCK = 262144


@lru_cache(maxsize=96)
def block(index):
    start = index * BLOCK
    end = min(start + BLOCK, LENGTH) - 1
    req = Request(URL + f"&range={start}-{end}", headers={"Range": f"bytes={start}-{end}"})
    with urlopen(req, timeout=35) as response:
        if response.status != 206 or not response.headers.get("Content-Range", "").startswith(f"bytes {start}-"):
            raise OSError("The public archive did not honor the requested byte range")
        return response.read()


class RemoteFile(io.RawIOBase):
    def __init__(self):
        super().__init__()
        self.pos = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = offset if whence == 0 else self.pos + offset if whence == 1 else LENGTH + offset
        return self.pos

    def read(self, size=-1):
        if size < 0:
            raise OSError("Whole-file download is deliberately disabled")
        remaining = min(size, LENGTH - self.pos)
        output = []
        while remaining > 0:
            index, inside = divmod(self.pos, BLOCK)
            data = block(index)
            part = data[inside:inside + remaining]
            if not part:
                break
            output.append(part)
            self.pos += len(part)
            remaining -= len(part)
        return b"".join(output)


def opener(path, mode="rb"):
    if str(path) != "pasture.tif":
        raise FileNotFoundError(path)
    return RemoteFile()


OVERVIEW_LEVEL = 5  # 0.016 degrees, about 1.8 km: a 10 km cell center stays inside its own cell.


def main():
    target = DATA / "outputs/gpw_2022_overview_0016deg.tif"
    if target.exists():
        print("Existing pasture overview retained")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".partial.tif")
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
        with rasterio.open("pasture.tif", opener=opener, overview_level=OVERVIEW_LEVEL) as source:
            counts = np.zeros(256, dtype="int64")
            profile = dict(driver="GTiff", width=source.width, height=source.height, count=1, dtype="uint8", crs=source.crs, transform=source.transform, nodata=255, compress="deflate", tiled=True, blockxsize=512, blockysize=512)
            with rasterio.open(partial, "w", **profile) as dest:
                for _, window in source.block_windows(1):
                    array = source.read(1, window=window)
                    counts += np.bincount(array.ravel(), minlength=256)
                    dest.write(array, 1, window=window)
            resolution = [abs(source.transform.a), abs(source.transform.e)]
            print("Classes", {int(k): int(counts[k]) for k in np.flatnonzero(counts)}, "bytes requested", block.cache_info().misses * BLOCK, flush=True)
    partial.replace(target)
    (DATA / "outputs/pasture_provenance_0016deg.json").write_text(json.dumps({"source": URL, "year": 2022, "source_doi": "10.5281/zenodo.13890417", "method": f"provider overview level {OVERVIEW_LEVEL}, copied without resampling; categorical screening only, not area-preserving", "resolution_degrees": resolution, "source_resolution_degrees": 0.00025, "sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "license": "CC BY 4.0", "checked_at": "2026-12-26"}, indent=2) + "\n")


if __name__ == "__main__":
    main()
