"""TraeX 可用历史快照打包器；不写入源文件，不调用模型摘要。"""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import tempfile
from archive_conversations import snapshot, json_bytes
from archive_volumes import pack_conversation


def stamp(value):
    if value is None or isinstance(value, (int, float)) and value <= 0: return None
    try:
        if isinstance(value, (int, float)):
            return dt.datetime.fromtimestamp(value / 1000 if value > 10**11 else value, dt.timezone.utc).isoformat()
        return dt.datetime.fromisoformat(value.replace('Z', '+00:00')).isoformat()
    except (ValueError, TypeError, OSError): return None


def readable(item):
    if isinstance(item.get('text'), str): return item['text']
    content = item.get('content')
    if isinstance(content, str): return content
    if isinstance(content, list) and all(isinstance(p,dict) and p.get('type') in ('text','input_text','output_text') and isinstance(p.get('text'),str) for p in content):
        return '\n'.join(p['text'] for p in content)
    # 多模态块、工具参数/结果与未知字段以 JSON 形式保留可见，
    # 同时原始源文件也按字节保留其精确结构。
    return json.dumps(item, ensure_ascii=False, indent=2)


def projection_messages(path):
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line); item = json.loads(row['item_json'])
            kind = item.get('type') or row['item_type']
            role = 'user' if kind == 'userMessage' else 'assistant' if kind in ('agentMessage','reasoning') else 'system' if kind in ('contextCompaction','taskNotification') else 'tool'
            identifier = hashlib.sha256(json_bytes([row['turn_id'],row['item_id']])).hexdigest()
            yield {'id': identifier, 'role': role, 'at': stamp(row['created_at_ms']), 'content': readable(item), 'attributes': {'platform_type': kind, 'turn_id': row['turn_id'], 'item_id':row['item_id']}}


def rollout_messages(path):
    seen = set()
    with path.open(encoding='utf-8', errors='replace') as stream:
        for line in stream:
            try: record = json.loads(line)
            except ValueError: continue  # 未写完或格式损坏的原始字节仍完整保留在源文件产物中。
            kind = record.get('type'); payload = record.get('payload',{})
            if not isinstance(payload, dict): continue
            if kind == 'response_item': items = [payload]
            elif kind == 'history_mutation': items = payload.get('items',[])
            elif kind == 'event_msg' and payload.get('type') in ('user_message','agent_message'):
                items = [{'role':'user' if payload['type']=='user_message' else 'assistant','content':payload.get('message','')}]
            else: continue
            for item in items:
                if not isinstance(item,dict): continue
                metadata=item.get('internal_chat_message_metadata_passthrough') or {}
                at=stamp(metadata.get('create_time') or record.get('timestamp'))
                identifier=hashlib.sha256(json_bytes([item,at])).hexdigest()
                if identifier in seen: continue
                seen.add(identifier)
                role=item.get('role') or ('tool' if item.get('type') in ('function_call','function_call_output') else 'unknown')
                if role not in ('user','assistant','tool','system','developer'): role='unknown'
                yield {'id':identifier,'role':role,'at':at,'content':readable(item),'attributes':{'platform_type':item.get('type','message'),'source_event':kind}}


def archive_thread(thread, rollout, history, source, directory, source_label=None):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    with tempfile.TemporaryDirectory(prefix='snapshot-',dir=directory) as temp:
        sources=[];names=[]
        raw=Path(temp)/'trae-rollout.jsonl'
        if rollout is not None:
            snapshot(rollout,raw);sources.append(raw);names.append(Path(rollout).name)
        projection=Path(temp)/'trae-projection.jsonl';count=0
        with projection.open('x', encoding='utf-8') as output:
            os.chmod(projection, 0o600)
            if history is not None:
                for row in history.execute('SELECT * FROM thread_items WHERE thread_id=? ORDER BY rollout_ordinal,item_id',(thread['id'],)):
                    output.write(json.dumps(dict(row),ensure_ascii=False)+'\n');count+=1
        # 使用投影生成可读对话，同时保留两份原始数据，便于后续恢复修订、压缩与额外字段。
        sources.append(projection);names.append('thread-items.jsonl')
        turns=Path(temp)/'trae-turns.jsonl'
        with turns.open('x', encoding='utf-8') as output:
            os.chmod(turns,0o600)
            if history is not None:
                for row in history.execute('SELECT * FROM thread_turns WHERE thread_id=? ORDER BY rollout_ordinal',(thread['id'],)):
                    output.write(json.dumps(dict(row),ensure_ascii=False)+'\n')
        sources.append(turns);names.append('thread-turns.jsonl')
        messages=projection_messages(projection) if count else (rollout_messages(raw) if rollout is not None else [])
        header={'source':source,'conversation_id':thread['id'],'title':(thread['name'] or thread['title'] or 'AI 会话')[:160],'coverage':'partial','note':'保存该会话当前可取得的全部日志和投影，包含所选日期以外的上下文；源平台已删除的内容和仅有引用的附件不能保证恢复。原始文件保留压缩、重放和未完成末行，可供后续重新解析。'}
        if source_label: header['source_label']=source_label
        if rollout is None: header['note'] += ' 本机原始 rollout 已缺失，仅保存仍可取得的消息投影和轮次元数据；零值时间显示为未知。'
        return pack_conversation(header,messages,sources,directory/(thread['id']+'.jsonl.gz'), source_names=names)
