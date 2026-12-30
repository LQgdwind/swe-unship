"""Persistent coding agent: model tool calls execute in a complete task directory."""
from copy import deepcopy
import json
import os
import re
from pathlib import Path
import subprocess
import time

from .bulk_review import save
from .model import extract_json
from .repair_evidence import digest
from .two_round_trial import request_model
from .windows_background import install

install()
TOOLS=[{'type':'function','name':'run_shell','strict':True,
    'description':'Execute PowerShell in the complete repair workspace. Read/search/edit real files, run Python or the native validation helper. Files persist between calls. Full output is archived under agent-rollouts/.',
    'parameters':{'type':'object','additionalProperties':False,'properties':{
        'command':{'type':'string'},'timeout_seconds':{'type':'integer','minimum':1,'maximum':900}},
        'required':['command','timeout_seconds']}}]


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))


def schema_errors(value,schema,path='$'):
    problems=[];kind=schema.get('type')
    if 'anyOf' in schema:
        alternatives=[schema_errors(value,choice,path) for choice in schema['anyOf']]
        if not any(not errors for errors in alternatives):
            return [path+' must match one allowed schema']+min(alternatives,key=len)
    if 'enum' in schema and value not in schema['enum']:
        problems.append(path+' must be one of '+json.dumps(schema['enum']))
    if isinstance(value,str) and 'pattern' in schema and not re.search(schema['pattern'],value):
        problems.append(path+' must match '+schema['pattern'])
    valid={'object':lambda:isinstance(value,dict),'array':lambda:isinstance(value,list),
           'string':lambda:isinstance(value,str),'boolean':lambda:type(value)is bool,
           'integer':lambda:type(value)is int,'null':lambda:value is None}
    if kind in valid and not valid[kind]():return [path+' must be '+kind]
    if kind=='object':
        fields=schema.get('properties',{})
        problems += [path+' missing '+key for key in schema.get('required',[]) if key not in value]
        if schema.get('additionalProperties') is False:
            problems += [path+' unknown field '+key for key in value if key not in fields]
        for key in value.keys() & fields.keys():problems+=schema_errors(value[key],fields[key],path+'.'+key)
    if kind=='array':
        if 'maxItems' in schema and len(value)>schema['maxItems']:
            problems.append(path+' has more than '+str(schema['maxItems'])+' items')
        for i,item in enumerate(value):problems+=schema_errors(item,schema['items'],path+f'[{i}]')
    return problems


def execute_tool(workspace,folder,call):
    key=call['call_id']
    if not key or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in key):
        raise ValueError('Unsafe model tool call identity')
    tools=folder/'tools';tools.mkdir(exist_ok=True)
    receipt=tools/(key+'.json')
    if receipt.exists():
        existing=read(receipt)
        if existing['arguments']!=call['arguments']:raise RuntimeError('Cached tool arguments differ')
        return existing['result']
    if call.get('name')!='run_shell':result={'exit_code':127,'output':'Only run_shell is available.'}
    else:
        args=json.loads(call['arguments']);timeout=args['timeout_seconds'];command=args['command']
        if type(timeout)is not int or not 1<=timeout<=900:raise ValueError('Tool timeout outside 1..900 seconds')
        (tools/(key+'.command.ps1')).write_text(command,encoding='utf-8')
        started=time.time()
        stdout='';stderr=''
        try:
            if '\x00' in command:
                raise ValueError('PowerShell command contains a literal U+0000 character')
            env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1';env['PYTHONUTF8']='1'
            # Read-only git status/diff in immutable snapshots must not refresh
            # index stat metadata as a side effect of an inspection.
            env['GIT_OPTIONAL_LOCKS']='0'
            process=subprocess.Popen(['powershell','-NoLogo','-NoProfile','-NonInteractive','-Command',
                "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "+command],
                cwd=workspace,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,
                start_new_session=os.name!='nt')
            processes=folder/'processes';processes.mkdir(exist_ok=True)
            save(processes/(key+'.json'),dict(pid=process.pid,started_unix=started,timeout_seconds=timeout))
            try:
                output,error_output=process.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                # Killing only PowerShell leaves Python/SSH holding inherited
                # pipes open, so communicate() can otherwise hang indefinitely.
                if os.name=='nt':
                    subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],
                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
                else:
                    import signal
                    os.killpg(process.pid,signal.SIGKILL)
                try:output,error_output=process.communicate(timeout=10)
                except subprocess.TimeoutExpired as unfinished:
                    output=unfinished.stdout or b'';error_output=unfinished.stderr or b''
                stdout=output.decode('utf-8',errors='replace');stderr=error_output.decode('utf-8',errors='replace')
                result={'exit_code':124,'output':stdout+'\n'+stderr+
                    '\nCommand timed out; its local process tree was stopped. Check any remote native job state before retrying.'}
            else:
                stdout=output.decode('utf-8',errors='replace');stderr=error_output.decode('utf-8',errors='replace')
                result={'exit_code':process.returncode,'output':stdout+'\n'+stderr}
            save(processes/(key+'.json'),dict(pid=process.pid,started_unix=started,
                finished_unix=time.time(),timeout_seconds=timeout,exit_code=result['exit_code']))
        except subprocess.TimeoutExpired as error:
            stdout=(error.stdout or b'').decode('utf-8',errors='replace')
            stderr=(error.stderr or b'').decode('utf-8',errors='replace')
            result={'exit_code':124,'output':stdout+'\n'+stderr+'\nCommand timed out. Check any native job state before retrying.'}
        except ValueError:
            if '\x00' not in command:raise
            stderr=('Command rejected before execution: a process command cannot contain literal U+0000. '
                    'Construct binary test inputs inside the script (for example Python chr(0) or bytes([0])) '
                    'instead of embedding a NUL in the process command. Correct the command and continue.')
            result={'exit_code':2,'output':stderr}
        (tools/(key+'.stdout.txt')).write_text(stdout,encoding='utf-8')
        (tools/(key+'.stderr.txt')).write_text(stderr,encoding='utf-8')
        result['elapsed_seconds']=round(time.time()-started,2)
        if len(result['output'])>12000:
            result['output']=result['output'][:12000]+'\n[Output truncated; complete stdout/stderr archived beside this tool receipt: '+str(receipt)+']'
    save(receipt,{'call_id':key,'arguments':call['arguments'],'result':result})
    print(json.dumps({'event':'agent_tool','name':call.get('name'),'receipt':str(receipt),
                      'exit_code':result['exit_code']},ensure_ascii=False),flush=True)
    return result


def request_history(state,folder):
    """Keep tool identities/order and archive repetitive older output bodies.

    Complete source and every actual output remain on disk for targeted reads.
    Old rollouts retain their original representation for exact cache resumption.
    """
    if state.get('history_policy')!='archive-old-tool-output-v1':return state['history']
    history=deepcopy(state['history'])
    positions=[i for i,item in enumerate(history) if item.get('type')=='function_call_output']
    for index in positions[:-3]:
        item=history[index]
        try:result=json.loads(item['output'])
        except (ValueError,TypeError):continue
        if len(result.get('output',''))<=4000:continue
        result['output']=result['output'][:1200]+'\n[Earlier output abbreviated in this request; complete original result remains at the archived receipt.]'
        result['complete_output_receipt']=str(folder/'tools'/(item['call_id']+'.json'))
        result['complete_stdout_file']=str(folder/'tools'/(item['call_id']+'.stdout.txt'))
        item['output']=json.dumps(result,ensure_ascii=False)
    return history


def run_shell_agent(workspace,label,prompt,schema,requester=request_model):
    workspace=Path(workspace);folder=workspace/'agent-rollouts'/label;folder.mkdir(parents=True,exist_ok=True)
    system=('You are an autonomous coding agent with real filesystem and execution tools. '
        'Your shell is Windows PowerShell and starts in '+str(workspace)+'. '
        'Use run_shell to inspect actual files and implement/validate the task. Do not merely '
        'propose edits for another process. Preserve immutable evidence and follow AGENTS.md. '
        'You can read the entire repository directories named in the task. Work persists. '
        'Scope recursive searches to this task workspace or an explicitly named source directory. '
        'Never recursively glob the whole controller workspace containing historical runs, releases, and task copies. '
        'Run executable probes on scratch copies of immutable source trees, never directly in snapshots/. '
        'Even imports or git describe --dirty may rewrite Git index metadata in an immutable snapshot. '
        'Controller helpers are under the scripts/ directory named in workspace-config.json. '
        'Return exactly one final JSON object matching this schema when finished: '+json.dumps(schema))
    # Existing paid rollouts keep their exact system and input identity.
    if (folder/'state.json').exists() and (folder/'system.txt').exists():
        system=(folder/'system.txt').read_text(encoding='utf-8')
    identity=digest({'prompt':prompt,'system':system,'tools':TOOLS,'schema':schema})
    checkpoint=folder/'state.json';final=folder/'final.json'
    if checkpoint.exists():
        state=read(checkpoint)
        if state['input_identity']!=identity:raise RuntimeError('Agent prompt changed; use a new rollout label')
        if state.get('completed'):return read(final)
    else:
        state={'input_identity':identity,'history':[{'role':'user','content':prompt}],
               'pending_tools':[],'call_count':0,'tool_count':0,'invalid_finals':0,
               'started_unix':time.time(),'backend':'persistent-shell-agent','model':'gpt-6.1-sol','completed':False}
        state['history_policy']='archive-old-tool-output-v1'
        (folder/'prompt.txt').write_text(prompt,encoding='utf-8')
        (folder/'system.txt').write_text(system,encoding='utf-8');save(checkpoint,state)
    for _ in range(160):
        while state['pending_tools']:
            call=state['pending_tools'][0];result=execute_tool(workspace,folder,call)
            state['history'].append({'type':'function_call_output','call_id':call['call_id'],
                                     'output':json.dumps(result,ensure_ascii=False)})
            state['pending_tools'].pop(0);state['tool_count']+=1;save(checkpoint,state)
        number=state['call_count']+1
        response=requester(request_history(state,folder),folder/'turns',number,model='gpt-6.1-sol',effort='high',system=system,tools=TOOLS)
        state['call_count']=number;state['history']+=response.get('output',[])
        state['pending_tools']=[item for item in response.get('output',[]) if item.get('type')=='function_call']
        save(checkpoint,state)
        if state['pending_tools']:continue
        text='\n'.join(part.get('text','') for item in response.get('output',[]) if item.get('type')=='message'
                       for part in item.get('content',[]) if part.get('type')=='output_text')
        try:
            value=extract_json(text);errors=schema_errors(value,schema)
            if state['tool_count']==0:errors.append('No filesystem/execution tool was used; inspect actual files before claiming completion.')
        except (ValueError,TypeError) as error:value=None;errors=[str(error)]
        if errors:
            state['invalid_finals']+=1
            save(folder/f'invalid-final-{state["invalid_finals"]}.json',{'text':text,'errors':errors})
            if state['invalid_finals']>=3:raise RuntimeError('Agent returned three invalid or tool-free final reports')
            state['history'].append({'role':'user','content':'Your final report is invalid: '+json.dumps(errors)+
                '. Continue actual work if needed, then return valid final JSON.'});save(checkpoint,state);continue
        save(final,value);state['completed']=True;state['finished_unix']=time.time();save(checkpoint,state)
        save(folder/'process.json',{'backend':'persistent-shell-agent','exit_code':0,
            'model':'gpt-6.1-sol','model_turns':state['call_count'],'executed_tools':state['tool_count']})
        return value
    raise RuntimeError('Agent turn budget exhausted; state and every tool result retained')
