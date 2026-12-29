#!/usr/bin/env python3
"""提交 ComfyUI API 提示词并等待其输出结果。"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any


SAMPLER_TYPES = {
    "KSampler",
    "KSamplerAdvanced",
    "SamplerCustom",
    "SamplerCustomAdvanced",
}


def node_links(node: dict[str, Any], prompt: dict[str, Any]) -> set[str]:
    """返回提示词节点直接引用的上游节点 ID 集合。"""
    links: set[str] = set()
    inputs = node.get("inputs", {})
    if not isinstance(inputs, dict):
        return links
    for value in inputs.values():
        if isinstance(value, list) and len(value) == 2:
            upstream = str(value[0])
            if upstream in prompt and isinstance(value[1], int):
                links.add(upstream)
    return links


def output_ancestors(prompt: dict[str, Any], output_nodes: set[str]) -> set[str]:
    """返回对本次历史记录中的任意输出有贡献的节点集合。"""
    ancestors: set[str] = set()
    pending = list(output_nodes)
    while pending:
        node_id = pending.pop()
        if node_id in ancestors:
            continue
        node = prompt.get(node_id)
        if not isinstance(node, dict):
            continue
        ancestors.add(node_id)
        pending.extend(node_links(node, prompt) - ancestors)
    return ancestors


def execution_events(messages: list[Any]) -> tuple[set[str], set[str]]:
    """提取缓存命中节点以及任何显式的逐节点执行证据。"""
    cached: set[str] = set()
    executed: set[str] = set()
    for event in messages:
        if not isinstance(event, list) or len(event) != 2 or not isinstance(event[1], dict):
            continue
        event_name, data = event
        if event_name == "execution_cached":
            cached.update(str(node_id) for node_id in data.get("nodes", []))
        elif event_name in {"executing", "executed"} and data.get("node") is not None:
            executed.add(str(data["node"]))
    return cached, executed


MEDIA_OUTPUT_KEYS = ("images", "gifs", "videos", "audio")


def safe_download_destination(root: Path, item: dict[str, Any]) -> Path:
    """为 ComfyUI 图像响应构建防止路径穿越的本地保存路径。"""
    filename = item.get("filename")
    subfolder = item.get("subfolder", "")
    if not isinstance(filename, str) or not filename:
        raise ValueError("image filename must be a non-empty string")
    if not isinstance(subfolder, str):
        raise ValueError("image subfolder must be a string")

    filename_posix = PurePosixPath(filename)
    filename_windows = PureWindowsPath(filename)
    if (
        filename_posix.is_absolute()
        or filename_windows.is_absolute()
        or filename_posix.name != filename
        or filename_windows.name != filename
        or filename in {".", ".."}
    ):
        raise ValueError(f"unsafe image filename: {filename!r}")

    subfolder_posix = PurePosixPath(subfolder)
    subfolder_windows = PureWindowsPath(subfolder)
    if (
        subfolder_posix.is_absolute()
        or subfolder_windows.is_absolute()
        or subfolder_windows.drive
        or any(part in {"..", ""} for part in subfolder_posix.parts)
        or any(part == ".." for part in subfolder_windows.parts)
    ):
        raise ValueError(f"unsafe image subfolder: {subfolder!r}")

    relative = Path(*subfolder_posix.parts, filename)
    resolved_root = root.resolve()
    destination = (resolved_root / relative).resolve()
    try:
        destination.relative_to(resolved_root)
    except ValueError as error:
        raise ValueError("image destination escapes download directory") from error
    return destination


def request_json(url: str, payload: dict[str, Any] | None = None) -> Any:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt_json", type=Path)
    parser.add_argument("--server", default="http://127.0.0.1:8188")
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--poll-interval", type=float, default=1)
    parser.add_argument("--download-dir", type=Path)
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="覆盖已存在的本地下载文件（默认禁用）",
    )
    parser.add_argument(
        "--require-execution",
        action="store_true",
        help="若所有关键生成节点均来自缓存则判定失败",
    )
    parser.add_argument(
        "--require-node",
        action="append",
        default=[],
        metavar="NODE_ID",
        help="必须实际执行的节点；可重复指定多个关键节点",
    )
    args = parser.parse_args()
    if args.overwrite and args.download_dir is None:
        parser.error("--overwrite requires --download-dir")

    base = args.server.rstrip("/")
    loaded = json.loads(args.prompt_json.read_text(encoding="utf-8-sig"))
    prompt = loaded.get("prompt", loaded) if isinstance(loaded, dict) else loaded
    if not isinstance(prompt, dict):
        raise ValueError("prompt JSON must be an API-format object or contain a prompt object")
    prompt = {str(node_id): node for node_id, node in prompt.items()}

    explicit_required_nodes = {str(node_id) for node_id in args.require_node}
    missing_required_nodes = sorted(explicit_required_nodes - prompt.keys())
    if missing_required_nodes:
        raise ValueError(
            "required node(s) not found in submitted prompt: "
            + ", ".join(missing_required_nodes)
        )
    require_execution = args.require_execution or bool(explicit_required_nodes)

    submitted = request_json(
        base + "/prompt", {"prompt": prompt, "client_id": str(uuid.uuid4())}
    )
    prompt_id = submitted["prompt_id"]
    deadline = time.monotonic() + args.timeout
    record: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        history = request_json(base + "/history/" + urllib.parse.quote(prompt_id))
        if prompt_id in history:
            record = history[prompt_id]
            if record.get("status", {}).get("completed"):
                break
        time.sleep(args.poll_interval)
    if record is None or not record.get("status", {}).get("completed"):
        raise TimeoutError(f"prompt {prompt_id} did not complete within {args.timeout}s")

    messages = record.get("status", {}).get("messages", [])
    cached_set, event_executed_nodes = execution_events(messages)
    output_nodes = {str(node_id) for node_id in record.get("outputs", {})}
    ancestors = output_ancestors(prompt, output_nodes)
    required_nodes = set(explicit_required_nodes)
    if require_execution and not explicit_required_nodes:
        required_nodes = {
            str(node_id)
            for node_id, node in prompt.items()
            if isinstance(node, dict) and node.get("class_type") in SAMPLER_TYPES
        } & ancestors
    unreachable_required_nodes = sorted(explicit_required_nodes - ancestors)
    if unreachable_required_nodes:
        raise ValueError(
            "required node(s) do not contribute to returned outputs: "
            + ", ".join(unreachable_required_nodes)
        )

    # 当历史记录 API 省略逐节点执行事件时，“返回了成功下游节点且未出现在权威缓存事件中”
    # 是可得的最强执行证据；若服务端提供了直接执行事件，则另行保留。
    successful = record.get("status", {}).get("status_str") == "success"
    inferred_executed_nodes = (ancestors - cached_set) if output_nodes and successful else set()
    evidenced_executed_nodes = (event_executed_nodes | inferred_executed_nodes) - cached_set
    executed_required_nodes = sorted(required_nodes & evidenced_executed_nodes)
    if not require_execution:
        execution_verified = True
    elif explicit_required_nodes:
        execution_verified = explicit_required_nodes <= evidenced_executed_nodes
    else:
        execution_verified = bool(required_nodes) and bool(executed_required_nodes)

    images = []
    media_outputs = []
    for node_id, output in record.get("outputs", {}).items():
        if not isinstance(output, dict):
            continue
        for media_key in MEDIA_OUTPUT_KEYS:
            entries = output.get(media_key, [])
            if not isinstance(entries, list):
                continue
            for asset in entries:
                if not isinstance(asset, dict) or not asset.get("filename"):
                    continue
                item = {"node_id": node_id, **asset}
                if media_key != "images":
                    item["media_key"] = media_key
                query = urllib.parse.urlencode(
                    {
                        "filename": asset["filename"],
                        "subfolder": asset.get("subfolder", ""),
                        "type": asset.get("type", "output"),
                    }
                )
                view_url = base + "/view?" + query
                try:
                    with urllib.request.urlopen(view_url, timeout=30) as response:
                        content = response.read()
                        item["http_status"] = response.status
                except urllib.error.HTTPError as error:
                    content = b""
                    item["http_status"] = error.code
                if args.download_dir and content:
                    destination = safe_download_destination(args.download_dir, asset)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    mode = "wb" if args.overwrite else "xb"
                    try:
                        with destination.open(mode) as output_file:
                            output_file.write(content)
                    except FileExistsError as error:
                        raise FileExistsError(
                            f"refusing to overwrite existing file: {destination}"
                        ) from error
                    item["downloaded_to"] = str(destination)
                if media_key == "images":
                    images.append(item)
                else:
                    media_outputs.append(item)

    all_outputs = [*images, *media_outputs]
    result = {
        "prompt_id": prompt_id,
        "status": record.get("status", {}).get("status_str"),
        "cached_nodes": sorted(cached_set),
        "required_execution_nodes": sorted(required_nodes),
        "executed_required_nodes": executed_required_nodes,
        "direct_execution_event_nodes": sorted(event_executed_nodes),
        "output_ancestor_nodes": sorted(ancestors),
        "execution_verified": execution_verified,
        "images": images,
        **({"media": media_outputs} if media_outputs else {}),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return (
        0
        if result["status"] == "success"
        and execution_verified
        and bool(all_outputs)
        and all(item.get("http_status") == 200 for item in all_outputs)
        else 1
    )


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TimeoutError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1)
