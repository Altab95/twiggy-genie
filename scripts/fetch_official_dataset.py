"""Download and safely unpack the organiser dataset when network access is available.
Run: python scripts/fetch_official_dataset.py
The script deliberately does not guess the organiser's internal schema.
"""
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile, BadZipFile
import io

URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"
OUT = Path("data/official")
MAX_BYTES = 100 * 1024 * 1024

def main():
    print("Downloading official Twiggy Genie dataset...")
    try:
        with urlopen(URL, timeout=30) as response:
            payload = response.read(MAX_BYTES + 1)
    except Exception as exc:
        raise SystemExit(f"Download failed: {exc}. Check network access and retry.")
    if len(payload) > MAX_BYTES:
        raise SystemExit("Dataset ZIP exceeds the 100 MB safety limit.")
    try:
        archive = ZipFile(io.BytesIO(payload))
    except BadZipFile:
        raise SystemExit("The dataset URL did not return a valid ZIP archive.")
    infos=archive.infolist()
    total_uncompressed=sum(info.file_size for info in infos)
    if total_uncompressed > 500 * 1024 * 1024 or any(info.file_size > 100 * 1024 * 1024 for info in infos):
        raise SystemExit("Dataset contents exceed the extraction safety limits (500 MB total / 100 MB per file).")
    OUT.mkdir(parents=True, exist_ok=True)
    written=[]
    for info in infos:
        target=(OUT/info.filename).resolve()
        if OUT.resolve() not in target.parents and target != OUT.resolve():
            raise SystemExit(f"Unsafe ZIP path rejected: {info.filename}")
        if info.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(archive.read(info))
        written.append((info.filename, info.file_size))
    print(f"Extracted {len(written)} files to {OUT}/")
    for name,size in written:
        print(f"- {name} ({size:,} bytes)")
    print("Next: inspect the extracted schema, then map the official fields into data/restaurants.json, data/dishes.json and data/intents.json. Do not submit synthetic fixtures as official data.")

if __name__ == "__main__": main()
