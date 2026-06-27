"""
01_extract_pdfs.py
==================
Step 1: Unzip all archives and extract text from PDFs.

Output structure:
  data/raw_texts/<source_name>/<play_id>_<title>.txt
  data/raw_texts/_metadata.csv   (play_id, title, source_name, source_code, pages)
"""

import zipfile
import os
import sys
import csv
import re
from pathlib import Path

# --- Paths ---
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_DIR = Path(__file__).resolve().parent  # scripts/
DATA_DIR = PROJECT_ROOT / "京剧剧本"
OUTPUT_DIR = PROJECT_ROOT / "data" / "raw_texts"

# Ensure PyMuPDF (fitz) is available; fall back to PyPDF2
try:
    import fitz  # PyMuPDF
    USE_FITZ = True
except ImportError:
    try:
        import PyPDF2
        USE_FITZ = False
    except ImportError:
        print("ERROR: Need either PyMuPDF (fitz) or PyPDF2 installed.")
        print("       Run: uv pip install PyMuPDF")
        sys.exit(1)


def extract_text_from_pdf(pdf_path: Path) -> str | None:
    """Extract all text from a PDF file. Returns None on failure."""
    try:
        data = pdf_path.read_bytes()
    except Exception as e:
        print(f"  [ERROR] Cannot read {pdf_path.name}: {e}")
        return None

    try:
        if USE_FITZ:
            doc = fitz.open(stream=data, filetype="pdf")
            pages = [page.get_text() for page in doc]
            doc.close()
        else:
            import io
            reader = PyPDF2.PdfReader(io.BytesIO(data))
            pages = []
            for page in reader.pages:
                t = page.extract_text()
                if t:
                    pages.append(t)
                else:
                    pages.append("")
        return "\n".join(pages)
    except Exception as e:
        print(f"  [ERROR] PDF parse failed for {pdf_path.name}: {e}")
        return None


def fix_zip_filename(zinfo) -> str:
    """Fix non-UTF-8 ZIP entry names that are encoded in GBK.

    Python's zipfile reads non-UTF-8 entry names using cp437 (ZIP default),
    but Chinese ZIP archives often use GBK. This function detects and fixes that.
    """
    name = zinfo.filename
    if not (zinfo.flag_bits & 0x800):
        # UTF-8 flag not set — likely GBK
        try:
            raw = name.encode("cp437")
            name = raw.decode("gbk")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass  # fallback to original name
    return name


def parse_filename(pdf_name: str) -> tuple[str, str]:
    """Extract play_id and title from a PDF filename.

    Examples:
        01001001_空城计.pdf  ->  ("01001001", "空城计")
        01002005_落花园.pdf  ->  ("01002005", "落花园")
    """
    stem = pdf_name.rsplit(".", 1)[0]
    # Convention: <play_id>_<title>
    m = re.match(r"^(\d{8})_(.+)", stem)
    if m:
        return m.group(1), m.group(2)
    # Fallback: use stem as-is
    return stem, stem


def extract_metadata_from_text(text: str, play_id: str, title: str) -> dict:
    """Extract basic metadata from the extracted text header."""
    meta = {
        "play_id": play_id,
        "title": title,
        "source_name": "",
        "num_pages_hint": "",
        "source_url": "",
    }
    lines = text.split("\n")[:20] if text else []
    for line in lines:
        line = line.strip()
        # Common header patterns in these PDFs:
        # "中国京剧戏考 空城计 1"
        # "http://scripts.xikao.com/play/01001001 2013-06-30"
        if "scripts.xikao.com" in line:
            meta["source_url"] = line.strip()
    return meta


def main():
    # Find all zip files
    zip_files = sorted(DATA_DIR.glob("*.zip"))
    if not zip_files:
        print(f"No zip files found in {DATA_DIR}")
        sys.exit(1)

    print(f"Found {len(zip_files)} zip files to process.")

    # Create output directory
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    all_metadata = []
    total_pdfs = 0
    success_pdfs = 0

    for zip_path in zip_files:
        source_code = zip_path.stem  # e.g. "01000000"
        print(f"\n{'='*60}")
        print(f"Processing: {zip_path.name} (code={source_code})")

        try:
            with zipfile.ZipFile(zip_path, "r") as z:
                pdf_infos = [
                    info for info in z.infolist()
                    if info.filename.lower().endswith(".pdf")
                ]
                if not pdf_infos:
                    print(f"  [SKIP] No PDFs found in {zip_path.name}")
                    continue

                print(f"  Contains {len(pdf_infos)} PDFs")

                for info in sorted(pdf_infos, key=lambda x: x.filename):
                    total_pdfs += 1
                    pdf_name = fix_zip_filename(info)
                    play_id, title = parse_filename(pdf_name)

                    # Read PDF bytes from zip
                    try:
                        pdf_bytes = z.read(info.filename)
                    except Exception as e:
                        print(f"  [SKIP] Cannot read {pdf_name} from zip: {e}")
                        continue

                    # Extract text
                    text = None
                    if USE_FITZ:
                        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
                        pages_text = [page.get_text() for page in doc]
                        text = "\n".join(pages_text)
                        doc.close()
                    else:
                        import io
                        reader = PyPDF2.PdfReader(io.BytesIO(pdf_bytes))
                        pages_text = []
                        for page in reader.pages:
                            t = page.extract_text()
                            pages_text.append(t if t else "")
                        text = "\n".join(pages_text)

                    if text is None or not text.strip():
                        print(f"  [WARN] Empty text: {pdf_name}")
                        continue

                    # Write text file
                    safe_title = re.sub(r'[\\/:*?"<>|]', '_', title)
                    out_name = f"{play_id}_{safe_title}.txt"
                    out_path = OUTPUT_DIR / out_name
                    out_path.write_text(text, encoding="utf-8")

                    # Collect metadata
                    meta = {
                        "play_id": play_id,
                        "title": title,
                        "source_code": source_code,
                        "filename_pdf": pdf_name,
                        "filename_txt": out_name,
                        "text_length": len(text),
                        "num_pages": len(pages_text),
                    }
                    all_metadata.append(meta)
                    success_pdfs += 1

                    if success_pdfs % 50 == 0:
                        print(f"  ... {success_pdfs} PDFs extracted so far")

        except zipfile.BadZipFile:
            print(f"  [ERROR] Bad zip file: {zip_path.name}")
        except Exception as e:
            print(f"  [ERROR] Unexpected error processing {zip_path.name}: {e}")

    # Write metadata CSV
    csv_path = OUTPUT_DIR / "_metadata.csv"
    if all_metadata:
        fieldnames = [
            "play_id", "title", "source_code", "filename_pdf",
            "filename_txt", "text_length", "num_pages"
        ]
        with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(all_metadata)
        print(f"\n{'='*60}")
        print(f"Metadata written to: {csv_path}")

    print(f"\nSummary: {success_pdfs}/{total_pdfs} PDFs successfully extracted.")
    print(f"Output directory: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
