#!/usr/bin/env python3
"""将本地 TraeX 用户活动提取为私有审阅草稿；绝不执行上传。

优先使用界面历史投影；仅在无投影时回退至显式类型的用户事件或带原始 create_time 的 user.text，绝不按原始角色计数。
"""
import argparse
import collections
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from import_records import private_write
from trae_archives import archive_thread

_FALLBACK_ZONES = {
    'UTC': dt.timezone.utc,
    'Etc/UTC': dt.timezone.utc,
    'Asia/Shanghai': dt.timezone(dt.timedelta(hours=8)),
    'Asia/Chongqing': dt.timezone(dt.timedelta(hours=8)),
    'Asia/Hong_Kong': dt.timezone(dt.timedelta(hours=8)),
    'Asia/Taipei': dt.timezone(dt.timedelta(hours=8)),
    'Asia/Singapore': dt.timezone(dt.timedelta(hours=8)),
    'Asia/Tokyo': dt.timezone(dt.timedelta(hours=9)),
}


def resolve_timezone(name):
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        if name in _FALLBACK_ZONES:
            return _FALLBACK_ZONES[name]
        raise ValueError(
            f'Timezone {name!r} unavailable (missing tzdata package on Windows); '
            f'run with `uv run --no-project --with tzdata python ...` or use UTC/Asia/Shanghai'
        ) from exc


def connect(path):
    connection = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA query_only=ON')
    return connection


def text_content(item):
    content = item.get('content', [])
    if isinstance(content, str):
        return content
    return '\n'.join(part.get('text', '') for part in content if isinstance(part, dict) and part.get('type') in ('text', 'input_text'))


def timestamp(value):
    if isinstance(value, (int, float)):
        if value > 10**11:
            value /= 1000
        return dt.datetime.fromtimestamp(value, dt.timezone.utc)
    return dt.datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(dt.timezone.utc)


def fallback(path):
    messages = {}
    revision = False
    malformed = 0
    with path.open(encoding='utf-8', errors='replace') as stream:
        for line in stream:
            try:
                record = json.loads(line)
            except ValueError:
                malformed += 1
                continue
            payload = record.get('payload', {})
            kind = record.get('type')
            if not isinstance(payload, dict):
                continue
            revision |= kind == 'compacted' or payload.get('type') == 'thread_rolled_back' or (kind == 'history_mutation' and payload.get('operation') == 'replace')
            candidates = []
            if kind == 'event_msg' and payload.get('type') == 'user_message':
                candidates.append((record.get('timestamp'), payload.get('message', ''), 'legacy_user_event'))
            if kind == 'history_mutation':
                for item in payload.get('items', []):
                    if not isinstance(item, dict) or item.get('role') != 'user':
                        continue
                    metadata = item.get('internal_chat_message_metadata_passthrough') or {}
                    if 'user.text' in metadata.get('content_item_kinds', []) and metadata.get('create_time') is not None:
                        candidates.append((metadata['create_time'], text_content(item), 'original_user_text'))
            for created, text, method in candidates:
                if created is None:
                    continue
                try:
                    when = timestamp(created)
                except (ValueError, TypeError, OSError):
                    continue
                # 上下文压缩可能会为同一条原始消息分配新的 item ID。
                key = (round(when.timestamp(), 3), hashlib.sha256(text.encode()).hexdigest())
                messages.setdefault(key, (when, text, method))
    return list(messages.values()), revision, malformed


def legacy_review_candidates(path, max_snippets, snippet_chars):
    """缺少归属信息的旧版 append 消息需要人工/代理复核，不得自动计数。"""
    candidates = []
    with path.open(encoding='utf-8', errors='replace') as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                record = json.loads(line)
            except ValueError:
                continue
            payload = record.get('payload', {})
            if record.get('type') != 'history_mutation' or not isinstance(payload, dict) or payload.get('operation') != 'append':
                continue
            for item in payload.get('items', []):
                if not isinstance(item, dict) or item.get('role') != 'user':
                    continue
                metadata = item.get('internal_chat_message_metadata_passthrough') or {}
                if metadata.get('turn_id') and not metadata.get('content_item_kinds'):
                    candidates.append({'line_1based': line_number, 'item_id': item.get('id'), 'logged_at': record.get('timestamp'), 'text': text_content(item)[:snippet_chars]})
    return {'candidate_count': len(candidates), 'candidates': candidates[:max_snippets]}


def extract(args):
    home = Path(args.cli_home).expanduser().resolve()
    source_db = home / 'state_5.sqlite'
    if not source_db.exists():
        raise ValueError('Expected TraeX state_5.sqlite is missing; inspect this version instead of guessing its schema')
    state = connect(source_db)
    history_path = home / 'thread_history_1.sqlite'
    history = connect(history_path) if history_path.exists() else None
    zone = resolve_timezone(args.timezone)
    start = dt.date.fromisoformat(args.start)
    end = dt.date.fromisoformat(args.end)
    if start > end:
        raise ValueError('Start date must not exceed end date')
    sessions_root = (home / 'sessions').resolve()
    report = collections.Counter()
    records, contexts, archives = [], [], []
    archive_directory = args.archive_out_dir or str(Path(args.out).expanduser().parent / "archives")
    unresolved = []
    for thread in state.execute('SELECT id,source,title,name,rollout_path FROM threads'):
        report['threads_seen'] += 1
        if thread['source'] != 'cli':
            report['noninteractive_or_subagent_skipped'] += 1
            continue
        path = Path(thread['rollout_path']).expanduser().resolve()
        # 仅读取实际会话目录下的文件，不信任数据库行中的任意路径。
        if not path.is_relative_to(sessions_root):
            report['external_rollout_skipped'] += 1
            continue
        if not path.is_file():
            path = None
            report['missing_rollout'] += 1
        messages = []
        method = 'history_projection'
        count_quality = 'observed'
        if history is not None:
            try:
                rows = list(history.execute("SELECT i.*,t.started_at AS turn_started_at FROM thread_items i LEFT JOIN thread_turns t ON i.thread_id=t.thread_id AND i.turn_id=t.turn_id WHERE i.thread_id=? AND i.item_type='userMessage' ORDER BY i.rollout_ordinal", (thread['id'],)))
                invalid_time = [row for row in rows if not row['created_at_ms'] or row['created_at_ms'] <= 0]
                if invalid_time and len(invalid_time) == len(rows) and path is not None:
                    # 旧版投影可能只包含后半段且使用零值时间。此时用显式原始事件
                    # 替换整份投影，绝不将两套表示相加。
                    messages, revision, malformed = fallback(path)
                    report['malformed_or_unfinished_lines'] += malformed
                    if messages:
                        method = 'legacy_explicit_user_events'
                        count_quality = 'estimated'
                        report['legacy_zero_time_projection_replaced'] += len(rows)
                for row in ([] if messages else rows):
                    item = json.loads(row['item_json'])
                    if row['created_at_ms'] and row['created_at_ms'] > 0:
                        messages.append((timestamp(row['created_at_ms']), text_content(item), 'projected_user_message'))
                    elif row['turn_started_at'] and row['turn_started_at'] > 0:
                        # 轮次开始时间只能提供日期，不能代表确切的发送时间。
                        messages.append((timestamp(row['turn_started_at']), text_content(item), 'projected_turn_date'))
                        report['user_messages_with_turn_date_only'] += 1
                        method = 'history_projection_turn_date'
                    else:
                        raise ValueError(f"User message has no recoverable date: {thread['id']}/{row['item_id']}")
                projection = history.execute('SELECT has_revision_controls FROM thread_history_projection_state WHERE thread_id=?', (thread['id'],)).fetchone()
                if projection and projection['has_revision_controls']:
                    count_quality = 'estimated'
            except (sqlite3.OperationalError, ValueError, TypeError) as error:
                raise ValueError('History projection schema or timestamps changed; review before importing') from error
        if not messages:
            method = 'explicit_user_event_fallback'
            messages, revision, malformed = fallback(path) if path else ([], False, 0)
            report['malformed_or_unfinished_lines'] += malformed
            count_quality = 'estimated'
            if not messages:
                report['no_recoverable_user_messages'] += 1
                if path:
                    candidates = legacy_review_candidates(path, args.max_snippets, args.snippet_chars)
                    if candidates['candidate_count']:
                        report['legacy_threads_require_manual_review'] += 1
                        unresolved.append({'conversation_id': thread['id'], 'rollout': str(path), 'title': thread['name'] or thread['title'], **candidates})
                continue
        report[method + '_threads'] += 1
        days = collections.defaultdict(list)
        # 消息 ID 可能被重新生成，因此按原始时间戳与内容指纹去重。
        seen = set()
        for when, text, origin in messages:
            # 缺少确切时间的独立投影行必须各自保留，即使文本与轮次开始时间恰好相同。
            key = ('date_only', len(seen)) if origin == 'projected_turn_date' else (round(when.timestamp(), 3), hashlib.sha256(text.encode()).hexdigest())
            if key in seen:
                continue
            seen.add(key)
            day = when.astimezone(zone).date()
            if start <= day <= end:
                days[day.isoformat()].append((when, text, origin))
        if days and not args.summary_only:
            archives.extend(archive_thread(thread, path, history, args.source, archive_directory, args.source_label))
        for day, rows in sorted(days.items()):
            rows.sort(key=lambda r: r[0])
            existing_title = (thread['name'] or thread['title'] or '').strip()
            if not existing_title:
                existing_title = '待整理的 AI 会话'
            external_id = thread['id'] + '/' + day
            date_only = any(r[2] == 'projected_turn_date' for r in rows)
            record = {
                'source': args.source, 'external_id': external_id, 'conversation_id': thread['id'],
                'activity_date': day, 'timezone': args.timezone,
                'first_activity_at': None if date_only else rows[0][0].isoformat(), 'last_activity_at': None if date_only else rows[-1][0].isoformat(),
                'user_message_count': len(rows), 'title': existing_title[:160], 'summary': '', 'tags': [], 'spans': [],
                'quality': {'count': count_quality, 'time': 'date_only' if date_only else 'observed_timestamps', 'topic': 'source_title'},
                'provenance': {'method': 'trae_' + method, 'producer': 'ai-calendar-import', 'source_ref': thread['id'], 'produced_at': dt.datetime.now(dt.timezone.utc).isoformat()},
                'record_state': 'partial' if day >= dt.datetime.now(zone).date().isoformat() else 'final',
            }
            if args.source_label: record['source_label'] = args.source_label
            records.append(record)
            contexts.append({'source': args.source, 'external_id': external_id, 'title': record['title'], 'count_quality': count_quality, 'user_messages': [{'at': when.isoformat(), 'text': text[:args.snippet_chars]} for when, text, _ in rows[:args.max_snippets]], 'total_user_messages': len(rows), 'needs_topic_review': True})
    state.close()
    if history:
        history.close()
    payload = {'schema_version': 1, 'mode': 'insert_only', 'records': records, 'coverage': [{'source': args.source, 'from': args.start, 'to': args.end, 'status': 'partial', 'note': '按本地可恢复历史整理；投影、回退与平台历史保留可能影响完整性。'}]}
    private_write(args.out, payload)
    private_write(args.context_out, {'review_context': contexts, 'unresolved_legacy_threads': unresolved, 'diagnostics': dict(report), 'note': 'Local sensitive excerpts for topic review; never send this file to the calendar API or commit it.'})
    archive_index = None
    if not args.summary_only:
        archive_index = str(Path(archive_directory) / 'index.json')
        private_write(archive_index, {'archives': archives})
    return {'archive_index': archive_index, 'archives': len(archives), 'draft': str(Path(args.out).expanduser()), 'review_context': str(Path(args.context_out).expanduser()), 'records': len(records), 'recoverable_user_messages': sum(r['user_message_count'] for r in records), 'requires_manual_review': len(unresolved), 'diagnostics': dict(report), 'upload_performed': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    root = os.environ.get('TRAECLI_HOME') or str(Path(os.environ.get('TRAE_HOME', str(Path.home() / '.trae'))) / 'cli')
    parser.add_argument('--cli-home', default=root)
    parser.add_argument('--from', dest='start', required=True)
    parser.add_argument('--to', dest='end', required=True)
    parser.add_argument('--source', default='trae-personal')
    parser.add_argument('--source-label', help='用户提供的显示标签，例如 Trae · 工作电脑')
    parser.add_argument('--timezone', default='Asia/Shanghai')
    parser.add_argument('--out', required=True)
    parser.add_argument('--context-out', required=True)
    parser.add_argument('--archive-out-dir')
    parser.add_argument('--summary-only', action='store_true', help='显式跳过完整对话存档')
    parser.add_argument('--max-snippets', type=int, default=8)
    parser.add_argument('--snippet-chars', type=int, default=800)
    try:
        print(json.dumps(extract(parser.parse_args()), ensure_ascii=False, indent=2))
    except (ValueError, OSError, sqlite3.Error) as error:
        print(str(error), file=__import__('sys').stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
