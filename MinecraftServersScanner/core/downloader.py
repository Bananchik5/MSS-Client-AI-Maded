"""Parallel mod download queue."""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import requests

from core.mod_search import ModSearchEngine

USER_AGENT = "MinecraftToolkitUltimate/1.0"


@dataclass
class DownloadItem:
    query: str
    status: str = "pending"  # pending, searching, downloading, done, failed, skipped
    title: str = ""
    source: str = ""
    path: str = ""
    error: str = ""


class DownloadQueue:
    def __init__(
        self,
        output_dir: str | Path,
        version: str = "1.20.1",
        loader: str = "fabric",
        threads: int = 5,
        duplicate_action: str = "skip",
        on_update: Callable[[DownloadItem], None] | None = None,
        dl_config: dict | None = None,
    ) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        dl = dl_config or {}
        self.engine = ModSearchEngine(
            version,
            loader,
            sources=dl.get("sources"),
            fuzzy_threshold=float(dl.get("fuzzy_threshold", 0.35)),
            custom_sources=dl.get("custom_sources", []),
        )
        self.install_deps = bool(dl.get("install_deps", True))
        self.retry_downloads = int(dl.get("retry_downloads", 3))
        self.threads = max(1, min(threads, 20))
        self.duplicate_action = duplicate_action
        self.on_update = on_update
        self.items: list[DownloadItem] = []
        self._stop = threading.Event()
        self._pause = threading.Event()
        self._pause.set()
        self._speed_bps = 0.0
        self.failed: list[DownloadItem] = []

    @property
    def speed_mb_s(self) -> float:
        return self._speed_bps / (1024 * 1024)

    def stop(self) -> None:
        self._stop.set()
        self._pause.set()

    def pause(self) -> None:
        self._pause.clear()

    def resume(self) -> None:
        self._pause.set()

    def add_queries(self, names: list[str]) -> None:
        for n in names:
            self.items.append(DownloadItem(query=n))

    def _notify(self, item: DownloadItem) -> None:
        if self.on_update:
            self.on_update(item)

    def run(self, install_deps: bool = True) -> None:
        self._stop.clear()
        self._pause.set()
        self.failed = []
        pending = [i for i in self.items if i.status in ("pending", "failed")]

        def process(item: DownloadItem) -> None:
            if self._stop.is_set():
                return
            while not self._pause.is_set() and not self._stop.is_set():
                time.sleep(0.2)
            item.status = "searching"
            self._notify(item)
            hits = self.engine.search(item.query, limit=1)
            if not hits:
                item.status = "failed"
                item.error = "Not found"
                self.failed.append(item)
                self._notify(item)
                return
            hit = hits[0]
            item.title = hit["title"]
            item.source = hit["source"]
            project_id = hit["project_id"]

            if install_deps and self.install_deps:
                for dep_slug in self.engine.get_version_dependencies(project_id):
                    dep_path = self.output_dir / f"{dep_slug}.jar"
                    if not dep_path.exists():
                        dep_proj = self.engine.find_project_by_slug(dep_slug)
                        if dep_proj:
                            url_info = self.engine.get_download_url(dep_proj["id"])
                            if url_info:
                                self._download_file(url_info[0], url_info[1], dep_path)

            url_info = self.engine.get_download_url(project_id, hit)
            if not url_info:
                item.status = "failed"
                item.error = "No compatible version"
                self.failed.append(item)
                self._notify(item)
                return

            filename, url = url_info
            dest = self.output_dir / filename
            if dest.exists():
                if self.duplicate_action == "skip":
                    item.status = "skipped"
                    item.path = str(dest)
                    self._notify(item)
                    return
                if self.duplicate_action == "rename":
                    stem, suffix = dest.stem, dest.suffix
                    n = 1
                    while dest.exists():
                        dest = self.output_dir / f"{stem}_{n}{suffix}"
                        n += 1

            item.status = "downloading"
            self._notify(item)
            ok = self._download_file(filename, url, dest)
            if ok:
                item.status = "done"
                item.path = str(dest)
            else:
                item.status = "failed"
                item.error = "Download error"
                self.failed.append(item)
            self._notify(item)

        with ThreadPoolExecutor(max_workers=self.threads) as pool:
            futures = [pool.submit(process, item) for item in pending]
            for fut in as_completed(futures):
                if self._stop.is_set():
                    break
                try:
                    fut.result()
                except Exception as e:
                    pass

    def _download_file(self, filename: str, url: str, dest: Path, retries: int | None = None) -> bool:
        retries = retries if retries is not None else self.retry_downloads
        for attempt in range(retries):
            if self._stop.is_set():
                return False
            try:
                start = time.time()
                r = requests.get(url, stream=True, timeout=60, headers={"User-Agent": USER_AGENT})
                r.raise_for_status()
                total = 0
                with open(dest, "wb") as f:
                    for chunk in r.iter_content(8192):
                        if self._stop.is_set():
                            return False
                        if chunk:
                            f.write(chunk)
                            total += len(chunk)
                elapsed = max(time.time() - start, 0.001)
                self._speed_bps = total / elapsed
                return True
            except requests.RequestException:
                time.sleep(1)
        return False
