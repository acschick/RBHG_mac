"""Concatenate completed worker ASCII files without changing event records."""

import hashlib
import os
from pathlib import Path


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class MergeCancelled(Exception):
    pass


def merge_vectors(directory, jobs, cancelled=None):
    """Publish one verified file; leave input files intact for the caller.

    Sorting by numeric job number makes output order independent of completion
    order. Byte and one-based event ranges retain the connection to each seed.
    """
    directory = Path(directory)
    destination = directory / "vectors.txt"
    temporary = directory / ".vectors.txt.merging"
    if destination.exists():
        raise FileExistsError(f"Merged output already exists: {destination}")
    ordered = sorted(jobs, key=lambda job: job["job"])
    if not ordered or len({job["job"] for job in ordered}) != len(ordered):
        raise ValueError("Expected a nonempty list of distinct worker batches")
    combined = hashlib.sha256()
    parts = []
    total_events = total_bytes = 0
    created = False
    def check_cancelled():
        if cancelled is not None and cancelled():
            raise MergeCancelled("ASCII merge stopped; interim files retained")
    try:
        with temporary.open("xb") as output:
            created = True
            for job in ordered:
                check_cancelled()
                if job["stage"] != "Complete" or job["events"] != job["requested"]:
                    raise ValueError(f"Worker {job['job']} is incomplete; its output will not be merged")
                relative = Path(f"worker_{job['job']:03d}/vectors/vectors_{job['job']}.txt")
                source = directory / relative
                digest = hashlib.sha256()
                size = lines = 0
                last = b""
                with source.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        check_cancelled()
                        output.write(chunk)
                        digest.update(chunk)
                        combined.update(chunk)
                        size += len(chunk)
                        lines += chunk.count(b"\n")
                        last = chunk[-1:]
                if last != b"\n" or lines != job["events"] or size != source.stat().st_size:
                    raise ValueError(f"Worker {job['job']} has an incomplete or unexpected ASCII file; originals retained")
                parts.append({"job": job["job"], "seed": job["seed"], "events": lines,
                              "first_event": total_events + 1, "last_event": total_events + lines,
                              "byte_offset": total_bytes, "byte_length": size,
                              "sha256": digest.hexdigest(), "interim_file": str(relative)})
                total_events += lines
                total_bytes += size
            output.flush()
            os.fsync(output.fileno())
        if temporary.stat().st_size != total_bytes or file_sha256(temporary) != combined.hexdigest():
            raise IOError("Merged ASCII verification failed; originals retained")
        check_cancelled()
        temporary.replace(destination)
        return {"path": "vectors.txt", "events": total_events, "bytes": total_bytes,
                "sha256": combined.hexdigest(), "ordering": "ascending numeric job number",
                "event_numbering": "one-based inclusive line ranges", "parts": parts,
                "worker_files_removed": False}
    finally:
        if created and temporary.exists():
            temporary.unlink()
