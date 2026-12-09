"""Parallel local runs; no GUI imports, shell wrappers or SWIF2 dependencies."""

from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import platform
import threading
import time

import local_RBHG as core
from .engine import build_engine, engine_path, namelist, runtime_source, is_bundled_template, BUILTIN_SOURCE
from .locations import select_spectrum, distribution_root
from .monitor import EventTail, Histograms
from .merge import merge_vectors, MergeCancelled
from .histogram_merge import merge_histograms


def job_plan(total, workers, seed):
    count = min(total, workers)
    base, extra = divmod(total, count)
    return [{"job": i, "seed": (seed - 1 + i) % 2147483647 + 1,
             "requested": base + (i < extra), "events": 0, "stage": "Queued", "returncode": None}
            for i in range(count)]


class RunSession:
    def __init__(self, config, workers, mass_max=1.0, bins=100, update=None, log=None):
        self.config = config.copy()
        core.validate(self.config)
        from .radiation import validate_radiation_source
        validate_radiation_source(self.config)
        if not self.config["ASCII_VECTOR_OUTPUT"]:
            raise ValueError("Live monitoring requires ASCII_VECTOR_OUTPUT True")
        self.custom_source = not is_bundled_template(self.config["FORTRAN_TEMPLATE"])
        if self.custom_source:
            runtime_source(self.config["FORTRAN_TEMPLATE"])
        if not 1 <= workers <= (os.cpu_count() or 1):
            raise ValueError(f"Choose 1–{os.cpu_count() or 1} workers")
        if not math.isfinite(mass_max) or mass_max <= 0 or not 20 <= bins <= 300:
            raise ValueError("Choose a positive mass range and 20–300 histogram bins")
        self.workers = workers
        self.config["NEVENTS_PERFILE"] = math.ceil(self.config["NEVENTS_TOTAL"] / min(workers, self.config["NEVENTS_TOTAL"]))
        self.histograms = Histograms(self.config, mass_max, bins)
        self.mass_max, self.bins = mass_max, bins
        self.update = update or (lambda snapshot: None)
        self.log = log or (lambda text: None)
        self.cancel = threading.Event()
        self.directory = None
        self.metadata = None
        self.jobs = []
        self.started = 0

    def save(self, durable=False):
        self.metadata["events"] = self.histograms.events
        self.metadata["jobs"] = self.jobs
        path = self.directory / "run.json"
        temporary = path.with_suffix(".json.tmp")
        with temporary.open("w") as stream:
            stream.write(json.dumps(self.metadata, indent=2) + "\n")
            if durable:
                stream.flush()
                os.fsync(stream.fileno())
        temporary.replace(path)

    def snapshot(self):
        self.update({"histograms": self.histograms.snapshot(), "jobs": [j.copy() for j in self.jobs],
                     "elapsed": time.monotonic() - self.started, "directory": str(self.directory),
                     "status": self.metadata["status"], "total": self.config["NEVENTS_TOTAL"],
                     "ascii_output": self.metadata.get("ascii_output")})

    def run(self):
        running = {}
        self.started = time.monotonic()
        try:
            spectrum = select_spectrum(self.config)
            executable = engine_path()
            if self.custom_source:
                source, _, _ = runtime_source(self.config["FORTRAN_TEMPLATE"])
                cache = Path(os.environ.get("RBHG_ENGINE_CACHE", str(Path.home() / "Library/Caches/RBHG/engines")))
                digest = hashlib.sha256((source + platform.machine()).encode()).hexdigest()
                executable = cache / digest / "rbhg-engine"
                manifest_path = executable.parent / "engine.json"
                try:
                    manifest = json.loads(manifest_path.read_text())
                except (OSError, ValueError):
                    manifest = {}
                if (not executable.is_file() or not (executable.parent / "local_engine.f").is_file()
                        or manifest.get("adapter_sha256") != hashlib.sha256(source.encode()).hexdigest()):
                    self.log("Checking and compiling the selected generator source…")
                    compiler = core.find_compiler(self.config["FORTRAN_COMPILER"])
                    build_engine(executable, compiler, self.config["FORTRAN_TEMPLATE"])
            elif not getattr(sys, "frozen", False) and self.config["FORTRAN_TEMPLATE"] != BUILTIN_SOURCE:
                source, _, _ = runtime_source(self.config["FORTRAN_TEMPLATE"])
                manifest_path = executable.parent / "engine.json"
                manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
                if not executable.is_file() or manifest.get("adapter_sha256") != hashlib.sha256(source.encode()).hexdigest():
                    self.log("Preparing the local generator executable…")
                    build_engine(template=self.config["FORTRAN_TEMPLATE"])
            if not executable.is_file():
                raise ValueError("The bundled generator executable is missing; rebuild the app")
            base = core.framework_path(self.config["OUTPUT_DIR"])
            self.directory = core.create_run_directory(base, self.config["STUDY_NAME"])
            seed = self.config["SEED"] or secrets.randbelow(2147483647) + 1
            self.jobs = job_plan(self.config["NEVENTS_TOTAL"], self.workers, seed)
            self.metadata = {"status": "running", "created": datetime.now().astimezone().isoformat(),
                             "config": self.config, "workers": self.workers, "seed": seed,
                             "mass_max": self.mass_max, "bins": self.bins,
                             "engine_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
                             "spectrum": str(spectrum[0]) if spectrum else None,
                             "observables": "From output dileptons after radiation; q2 is spatial, t is positive -t",
                             "events": 0, "jobs": self.jobs}
            engine_info = executable.parent / "engine.json"
            if getattr(sys, "frozen", False) and not self.custom_source:
                engine_info = Path(getattr(sys, "_MEIPASS", executable.parent)) / "engine.json"
            if engine_info.exists():
                self.metadata["engine"] = json.loads(engine_info.read_text())
            if self.custom_source:
                shutil.copyfile(executable.parent / "local_engine.f", self.directory / "generator.f")
            elif self.config["FORTRAN_TEMPLATE"] != BUILTIN_SOURCE:
                from .engine import resolve_template
                shutil.copyfile(resolve_template(self.config["FORTRAN_TEMPLATE"]), self.directory / "generator-template.f")
            self.save()
            self.log(f"Results: {self.directory}\n{len(self.jobs)} files, up to {self.workers} simultaneous workers.")
            self.log("Every worker performs its own cross-section initialization before generating events.")
            if self.config["LEPTON"] == "mu" and not self.config["HYPGEOM_RADIATION"]:
                self.log("The generator disables internal radiation for muons.")
            spectrum_text = "".join(" ".join(str(v) for v in row) + "\n" for row in spectrum[1]) if spectrum else ""
            pending = iter(self.jobs)
            waiting = next(pending, None)
            last_update = 0
            while waiting is not None or running:
                if self.cancel.is_set():
                    self.metadata["status"] = "stopped"
                    break
                while waiting is not None and len(running) < self.workers:
                    job = waiting
                    folder = self.directory / f"worker_{job['job']:03d}"
                    for name in ("vectors", "hists", "CobremsDistributions"):
                        (folder / name).mkdir(parents=True, exist_ok=True)
                    (folder / "settings.nml").write_text(namelist(self.config))
                    if spectrum:
                        (folder / "CobremsDistributions/spectrum.dat").write_text(spectrum_text)
                    log_stream = (folder / "generator.log").open("wb")
                    try:
                        command = [str(executable), str(job["seed"]), str(job["job"]), str(job["requested"])]
                        process = subprocess.Popen(command, cwd=folder, stdout=log_stream, stderr=subprocess.STDOUT,
                                                   env=dict(os.environ, GFORTRAN_UNBUFFERED_ALL="y"), start_new_session=True)
                    except BaseException:
                        log_stream.close()
                        raise
                    job["stage"] = "Initializing"
                    running[job["job"]] = {"process": process, "job": job, "stream": log_stream,
                                           "folder": folder, "log_offset": 0, "log_pending": b"",
                                           "tail": EventTail(folder / f"vectors/vectors_{job['job']}.txt")}
                    waiting = next(pending, None)
                for number, worker in list(running.items()):
                    self.poll_worker(worker)
                    code = worker["process"].poll()
                    if code is not None:
                        # Drain everything the process wrote, even for a high-rate producer.
                        while worker["tail"].path.exists() and worker["tail"].offset < worker["tail"].path.stat().st_size:
                            self.poll_worker(worker)
                        worker["stream"].close()
                        job = worker["job"]
                        job["returncode"] = code
                        if code or worker["tail"].pending or job["events"] != job["requested"]:
                            job["stage"] = "Failed"
                            raise RuntimeError(f"Worker {number} failed or produced an incomplete event file. See {worker['folder'] / 'generator.log'}")
                        job["stage"] = "Complete"
                        del running[number]
                if time.monotonic() - last_update >= 0.5:
                    self.save()
                    self.snapshot()
                    last_update = time.monotonic()
                self.cancel.wait(0.1)
            if self.metadata["status"] == "running":
                self.metadata["status"] = "merging"
                self.save()
                self.snapshot()
                self.log("Merging completed ASCII batches into vectors.txt…")
                output = merge_vectors(self.directory, self.jobs, cancelled=self.cancel.is_set)
                self.metadata["ascii_output"] = output
                self.log("Summing worker Fortran histograms…")
                hist_output = merge_histograms(self.directory, self.jobs, self.config, self.cancel.is_set)
                self.metadata["fortran_histograms"] = hist_output
                # Persist verified sums and seed/source provenance before cleanup.
                self.save(durable=True)
                for report, paths in (
                    (output, [part["interim_file"] for part in output["parts"]]),
                    (hist_output, [part["path"] for table in hist_output["tables"] for part in table["inputs"]]),
                ):
                    retained = []
                    for path in paths:
                        try:
                            (self.directory / path).unlink()
                        except OSError as error:
                            retained.append(path)
                            self.log(f"Merged output is safe; could not remove interim file: {error}")
                    report["worker_files_removed"] = not retained
                    report["retained_worker_files"] = retained
                if hist_output["unmerged_worker_files"]:
                    self.log("Unrecognized histogram tables retained in worker folders: " + ", ".join(hist_output["unmerged_worker_files"]))
                self.log(f"Summed {len(hist_output['tables'])} Fortran histogram tables into histograms/.")
                self.metadata["status"] = "complete"
                self.log(f"Final ASCII output: {self.directory / 'vectors.txt'} ({output['events']:,} events)")
        except MergeCancelled as error:
            self.metadata["status"] = "stopped"
            self.log(str(error))
        except Exception as error:
            if self.metadata:
                self.metadata.update(status="failed", error=str(error))
            raise
        finally:
            for worker in running.values():
                process = worker["process"]
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                worker["stream"].close()
                # A stop may interrupt one record. Retain complete records and leave
                # the incomplete suffix out of the live histogram.
                try:
                    while worker["tail"].path.exists() and worker["tail"].offset < worker["tail"].path.stat().st_size:
                        self.poll_worker(worker)
                except ValueError as error:
                    self.log(str(error))
                worker["job"]["returncode"] = process.returncode
                if worker["job"]["stage"] != "Failed":
                    worker["job"]["stage"] = "Stopped"
            if self.metadata:
                self.metadata["elapsed_seconds"] = time.monotonic() - self.started
                self.metadata["outside_plot_ranges"] = self.histograms.outside
                self.histograms.export(self.directory / "histograms")
                self.save()
                self.snapshot()
        return self.directory

    def poll_worker(self, worker):
        rows = worker["tail"].read()
        self.histograms.add(rows)
        job = worker["job"]
        job["events"] = worker["tail"].events
        if rows:
            job["stage"] = "Generating"
        path = worker["folder"] / "generator.log"
        with path.open("rb") as stream:
            stream.seek(worker["log_offset"])
            chunk = stream.read(256 * 1024)
            worker["log_offset"] = stream.tell()
        lines = (worker["log_pending"] + chunk).split(b"\n")
        worker["log_pending"] = lines.pop()
        for raw in lines:
            line = raw.decode(errors="replace").strip()
            if not line:
                continue
            if "Starting sampling iteration" in line:
                match = re.search(r"iteration\s+(\d+)", line)
                job["stage"] = f"Initializing {match[1]}/4" if match else "Initializing"
                if match:
                    job["sampling_iteration"] = int(match[1])
            maximum = re.search(r"(?:maximum xsctn\*Brem|CROSS_MAX FOUND:)\s*([\d.+\-EeDd]+)", line)
            if maximum:
                job["maximum_weight"] = float(maximum[1].replace("D", "E"))
            if "total cross section nb" in line:
                job["stage"] = "Integrating"
                integral = re.search(r"total cross section nb\s+([\d.+\-EeDd]+)", line)
                if integral:
                    job["cross_section_nb"] = float(integral[1].replace("D", "E"))
            if "Starting event generation" in line:
                job["stage"] = "Generating"
            self.log(f"[{job['job'] + 1:02d}] {line}")
