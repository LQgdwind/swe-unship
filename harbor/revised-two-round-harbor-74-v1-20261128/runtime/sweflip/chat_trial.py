"""Chat Completions transport for the unchanged isolated two-round controller.

Only this local process reads credentials. History is stored in the original
controller's item format, with reasoning_content retained on assistant items.
"""
import copy
import hashlib
import json
from pathlib import Path
import time
import urllib.error
import urllib.request

from .api_capacity import api_slot
from .two_round_trial import SYSTEM, TOOLS, load, save, stamp

RETURNED_MODEL_IDS = {
    'qwen3.8-max': {'qwen3.8-max', 'qwen/qwen3.8-max-0902'},
    'kimi-k3': {'kimi-k3'},
    'deepseek-v4.1-flash': {'deepseek-v4.1-flash'},
}


def chat_messages(history, defer_round_prompt=True, system=SYSTEM):
    messages = [{'role': 'system', 'content': system}]
    tool_ids = {}
    deferred_users = []
    pending_ids = set()
    for item in history:
        kind = item.get('type')
        if item.get('role') == 'user':
            message = {'role': 'user', 'content': item['content']}
            if pending_ids and defer_round_prompt:
                deferred_users.append(message)
            else:
                messages.append(message)
        elif kind == 'message' and item.get('role') == 'assistant':
            message = {'role': 'assistant', 'content': ''.join(
                x['text'] for x in item.get('content', []) if x.get('type') == 'output_text') or None}
            if 'chat_reasoning_content' in item:
                message['reasoning_content'] = item['chat_reasoning_content']
            messages.append(message)
        elif kind == 'function_call':
            if messages[-1]['role'] != 'assistant':
                messages.append({'role': 'assistant', 'content': None})
            wire_id = item.get('chat_tool_call_id', item['call_id'])
            tool_ids[item['call_id']] = wire_id
            pending_ids.add(item['call_id'])
            messages[-1].setdefault('tool_calls', []).append({
                'id': wire_id, 'type': 'function',
                'function': {'name': item['name'], 'arguments': item['arguments']}})
        elif kind == 'function_call_output':
            messages.append({'role': 'tool', 'tool_call_id': tool_ids[item['call_id']], 'content': item['output']})
            pending_ids.remove(item['call_id'])
            if not pending_ids and deferred_users:
                messages.extend(deferred_users)
                deferred_users = []
        else:
            raise ValueError('Unsupported history item: ' + str(kind))
    if pending_ids or deferred_users:
        raise ValueError('Cannot request a model turn with unresolved tools')
    return messages


def normalized_output(message, call_prefix='chat'):
    """Keep tool IDs, exact argument strings, and thinking across round boundaries."""
    text = message.get('content') or ''
    output = [{'type': 'message', 'role': 'assistant',
               'content': [{'type': 'output_text', 'text': text}] if text else []}]
    if message.get('reasoning_content') is not None:
        output[0]['chat_reasoning_content'] = message['reasoning_content']
    for index, tool in enumerate(message.get('tool_calls') or []):
        function = tool['function']
        if not tool.get('id'):
            raise ValueError('Tool call has no ID')
        output.append({'type': 'function_call', 'call_id': f'{call_prefix}-{index:02d}',
                       'chat_tool_call_id': tool['id'],
                       'name': function['name'], 'arguments': function['arguments']})
    return output


def earliest_saved_completion(folder, number):
    """Reuse the first completed provider turn, including invalid/empty output."""
    import io
    paths=sorted(folder.glob(f'{number:04d}.attempt-*.events.jsonl'),
                 key=lambda p:int(p.name.split('.attempt-')[1].split('.')[0]))
    for path in paths:
        try:
            with path.open(encoding='utf-8') as stream:
                first=json.loads(stream.readline())
            if first.get('choices') and 'message' in first['choices'][0]:
                if first['choices'][0].get('finish_reason') is not None:return first,path.name
                continue
            class SavedStream:
                headers={'Content-Type':'text/event-stream'}
                def __iter__(self):
                    with path.open(encoding='utf-8') as stream:
                        for line in stream:yield ('data: '+line).encode()
            return read_completion(SavedStream(),io.StringIO()),path.name
        except (ValueError,RuntimeError,KeyError):
            continue
    raw=folder/f'{number:04d}.chat-completion.json'
    return (load(raw),raw.name) if raw.exists() else (None,None)


def read_completion(response, log):
    if 'text/event-stream' not in response.headers.get('Content-Type', ''):
        completed = json.load(response)
        log.write(json.dumps(completed, ensure_ascii=False) + '\n')
        return completed
    content, reasoning, tools = [], [], {}
    completion_id = model = finish = None
    usage = {}
    for line in response:
        if not line.startswith(b'data:'):
            continue
        raw = line[5:].strip()
        if not raw or raw == b'[DONE]':
            continue
        event = json.loads(raw)
        log.write(json.dumps(event, ensure_ascii=False) + '\n')
        log.flush()
        if event.get('error'):
            raise RuntimeError('Provider stream error: ' + json.dumps(event['error']))
        completion_id = event.get('id') or completion_id
        model = event.get('model') or model
        if event.get('usage'):
            usage = event['usage']
        for choice in event.get('choices') or []:
            if choice.get('index', 0) != 0:
                continue
            delta = choice.get('delta') or {}
            if delta.get('content'):
                content.append(delta['content'])
            if delta.get('reasoning_content'):
                reasoning.append(delta['reasoning_content'])
            if choice.get('finish_reason') is not None:
                finish = choice['finish_reason']
            for fragment in delta.get('tool_calls') or []:
                tool = tools.setdefault(fragment['index'], {
                    'id': '', 'type': 'function', 'function': {'name': '', 'arguments': ''}})
                if fragment.get('id'):
                    tool['id'] = fragment['id']
                function = fragment.get('function') or {}
                for field in ['name', 'arguments']:
                    if function.get(field):
                        tool['function'][field] += function[field]
    if finish is None:
        raise RuntimeError('Chat stream ended before finish_reason')
    message = {'role': 'assistant', 'content': ''.join(content) or None}
    if reasoning:
        message['reasoning_content'] = ''.join(reasoning)
    if tools:
        message['tool_calls'] = [tools[i] for i in sorted(tools)]
    return {'id': completion_id, 'model': model, 'usage': usage,
            'choices': [{'index': 0, 'message': message, 'finish_reason': finish}]}


class ChatRequester:
    def __init__(self, model, config=None, provider='domestic', system=SYSTEM):
        self.model = model
        self.system = system
        config = config or Path.home() / '.config/opencode/opencode.json'
        entry = load(config)['provider'][provider]
        if model not in entry['models']:
            raise ValueError('Model not configured: ' + model)
        self.base = entry['options']['baseURL'].rstrip('/')
        value = entry['options']['apiKey']
        if value.startswith('{file:') and value.endswith('}'):
            path = Path(value[6:-1]).expanduser()
            if not path.is_absolute():
                path = Path(config).parent / path
            value = path.read_text(encoding='utf-8').strip()
        if not value or value.startswith('{'):
            raise ValueError('No resolved API credential')
        self.key = value

    def redact(self, value):
        return str(value).replace(self.key, '[REDACTED]')

    def __call__(self, history, folder, number):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        system = getattr(self, 'system', SYSTEM)
        body = {'model': self.model, 'messages': chat_messages(history, system=system),
                'tools': [{'type': 'function', 'function': {
                    k: copy.deepcopy(v) for k, v in tool.items() if k != 'type'}} for tool in TOOLS],
                'parallel_tool_calls': False, 'max_tokens': 32768,
                'stream': True, 'stream_options': {'include_usage': True}, 'store': False}
        identity = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        request_path = folder / f'{number:04d}.request.json'
        target = folder / f'{number:04d}.response.json'
        if target.exists():
            if load(request_path)['request_sha256'] != identity:
                raise RuntimeError('Refusing to reuse a chat response against changed history or settings')
            return load(target)
        if request_path.exists() and load(request_path)['request_sha256'] != identity:
            raise RuntimeError('Pending chat request identity changed')
        save(request_path, {'request_sha256': identity, 'model': self.model,
             'api_protocol': 'chat_completions', 'reasoning_effort': None,
             'input': history, 'instructions': system, 'tools': TOOLS, 'wire_request': body})
        # A prior controller rejected unknown tool names before recording a turn.
        # Recover that exact saved provider response, then let the tool dispatcher
        # return an unknown-tool error. Do not regenerate an answer or execute it.
        raw_path = folder / f'{number:04d}.chat-completion.json'
        errors = sorted(folder.glob(f'{number:04d}.attempt-*.error.json'))
        if raw_path.exists():
            raw, recovery_source = earliest_saved_completion(folder, number)
            if raw.get('model') not in RETURNED_MODEL_IDS.get(self.model, {self.model}):
                raise RuntimeError('Saved completion returned a different model')
            output = normalized_output(raw['choices'][0]['message'], f'chat-{number:04d}')
            usage = raw.get('usage') or {}
            normalized_usage = {'input_tokens': usage.get('prompt_tokens', 0),
                                'output_tokens': usage.get('completion_tokens', 0),
                                'total_tokens': usage.get('total_tokens', 0)}
            save(folder / f'{number:04d}.audit.json', {
                'requested_model': self.model, 'returned_model': raw.get('model'),
                'api_protocol': 'chat_completions', 'reasoning_effort': None,
                'reasoning_mode': 'provider_default', 'usage': normalized_usage,
                'provider_usage': usage, 'response_id': raw.get('id'),
                'finish_reason': raw['choices'][0]['finish_reason'], 'elapsed_seconds': 0,
                'elapsed_time_unavailable_after_recovery': True,
                'recovered_exact_saved_completion': True, 'updated_utc': stamp()})
            save(folder / f'{number:04d}.recovery.json',dict(source=recovery_source,
                earliest_completed_provider_turn=True,new_model_call=False))
            completed = {'id': raw.get('id'), 'model': self.model, 'status': 'completed',
                         'output': output, 'usage': normalized_usage,
                         'chat_finish_reason': raw['choices'][0]['finish_reason'],
                         'api_protocol': 'chat_completions'}
            save(target, completed)
            return completed
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        # Attempt numbers never overwrite evidence from an earlier interrupted process.
        start_attempt = 1
        while (folder / f'{number:04d}.attempt-{start_attempt}.events.jsonl').exists():
            start_attempt += 1
        for attempt in range(start_attempt, start_attempt + 3):
            start = time.time()
            req = urllib.request.Request(self.base + '/chat/completions',
                data=json.dumps(body, ensure_ascii=False).encode(), headers={
                    'Authorization': 'Bearer ' + self.key, 'Content-Type': 'application/json',
                    'User-Agent': 'opencode/1.19.5'})
            events = folder / f'{number:04d}.attempt-{attempt}.events.jsonl'
            try:
                with api_slot(), opener.open(req, timeout=600) as response, events.open('w', encoding='utf-8') as log:
                    raw = read_completion(response, log)
                save(folder / f'{number:04d}.chat-completion.json', raw)
                if raw.get('model') not in RETURNED_MODEL_IDS.get(self.model, {self.model}):
                    raise RuntimeError('Returned model differs: ' + str(raw.get('model')))
                choice = raw['choices'][0]
                finish = choice['finish_reason']
                if finish not in {'stop', 'tool_calls', 'length'}:
                    raise RuntimeError('Unexpected finish reason: ' + str(finish))
                output = normalized_output(choice['message'], f'chat-{number:04d}')
                usage = raw.get('usage') or {}
                normalized_usage = {'input_tokens': usage.get('prompt_tokens', 0),
                                    'output_tokens': usage.get('completion_tokens', 0),
                                    'total_tokens': usage.get('total_tokens', 0)}
                completed = {'id': raw.get('id'), 'model': self.model, 'status': 'completed',
                             'output': output, 'usage': normalized_usage,
                             'chat_finish_reason': finish, 'api_protocol': 'chat_completions'}
                # Audit is written before the reusable response so a resume has both.
                save(folder / f'{number:04d}.audit.json', {
                     'requested_model': self.model, 'returned_model': raw.get('model'),
                     'api_protocol': 'chat_completions', 'reasoning_effort': None,
                     'reasoning_mode': 'provider_default', 'usage': normalized_usage,
                     'provider_usage': usage, 'response_id': raw.get('id'),
                     'finish_reason': finish, 'elapsed_seconds': round(time.time() - start, 2),
                     'updated_utc': stamp()})
                save(target, completed)
                print(json.dumps({'event': 'model', 'task': folder.parent.name, 'call': number,
                      'model': self.model, 'usage': normalized_usage,
                      'elapsed_seconds': round(time.time() - start, 1)}), flush=True)
                return completed
            except Exception as error:
                detail, code = self.redact(error), None
                if isinstance(error, urllib.error.HTTPError):
                    code = error.code
                    detail += ' ' + self.redact(error.read(12000).decode(errors='replace'))
                save(folder / f'{number:04d}.attempt-{attempt}.error.json', {
                    'error': detail, 'http_status': code, 'may_have_been_charged': True,
                    'updated_utc': stamp()})
                print(json.dumps({'event': 'api_error', 'task': folder.parent.name,
                      'model': self.model, 'call': number, 'attempt': attempt, 'error': detail[:1500]}), flush=True)
                if code in {400, 401, 403, 404} or 'insufficient_quota' in detail or attempt == start_attempt + 2:
                    raise RuntimeError(detail) from None
                time.sleep(5 * (attempt - start_attempt + 1))
