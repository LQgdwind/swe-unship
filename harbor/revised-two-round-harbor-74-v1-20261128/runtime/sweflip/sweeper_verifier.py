"""Run official browser-workflow prompts with local credentials and remote UI tools.

This is an explicitly recorded transport adapter, not the stock Modal/Codex CLI.
The product and browser are credential-free and share a network-disabled namespace.
"""
import ast
import base64
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time
from typing import Any

from .two_round_trial import request_model, text_output, save, TOOLS

ROOT = Path(__file__).resolve().parents[1]


def official_prompt(workflow):
    path = ROOT / 'benchmarks/sweeper-bench/src/runtime/browser.py'
    tree = ast.parse(path.read_text(encoding='utf-8'))
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'build_task')
    namespace = {'Any': Any}
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), 'exec'), namespace)
    return namespace['build_task']('http://127.0.0.1:13200', workflow)


def official_viewport(workflow):
    path = ROOT / 'benchmarks/sweeper-bench/src/runtime/browser.py'
    tree = ast.parse(path.read_text(encoding='utf-8'))
    default = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'DEFAULT_VIEWPORT' for t in n.targets))
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'workflow_viewport')
    namespace = {'Any': Any, 'DEFAULT_VIEWPORT': ast.literal_eval(default)}
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), 'exec'), namespace)
    return namespace['workflow_viewport'](workflow)


def consistent_verdict(result):
    """A partial workflow cannot establish its final behavioral outcome."""
    if not isinstance(result, dict) or result.get('result') not in {'pass', 'fail', 'uncertain'}:
        return dict(result='uncertain', reason='Verifier returned no recognized verdict', raw=result)
    if result['result'] != 'uncertain' and any(
            isinstance(step, dict) and step.get('result') == 'uncertain'
            for step in result.get('substeps', [])):
        return dict(result='uncertain', reason='Workflow contains an unresolved prerequisite or outcome',
                    raw=result, substeps=result.get('substeps', []))
    return result


def browser_tool_output(output, exit_code):
    if exit_code == 0:
        return output
    explanation = ('The tool timed out. Actions after its last printed witness were not established. '
                   'Recheck the failed prerequisite before judging dependent behavior.'
                   if exit_code == 124 else 'The tool failed; inspect the error before continuing.')
    return 'Browser tool exit_code=' + str(exit_code) + '. ' + explanation + '\n' + output


def verify(remote, browser_container, workflow, folder, max_turns=60):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    system = '''You are a browser verification agent. Execute the supplied official workflow exactly.
Use only visible product UI and allowed browser URL observations, never app source, databases, API requests, fetch/XHR shortcuts, network interception, or external websites. Do not modify the product.
Your run_shell tool executes in a separate browser-only container; application source and credentials are absent.
Python Playwright and Chromium are installed. A persistent Chromium runs at http://127.0.0.1:9222.
In each Python script use sync_playwright(), chromium.connect_over_cdp('http://127.0.0.1:9222'), then browser.contexts[0].pages[0]. Reuse this page/context; do not close browser/context.
Use page.goto, get_by_role, locator, fill, click, press, inner_text, count, screenshot and browser URL observations as needed. DOM reads to observe visible labels are allowed. set_input_files is allowed for workflow uploads.
Password inputs have no implicit textbox role: use get_by_label('Password', exact=True) or the visible form's input[type=password]. After a tool timeout inspect the current page and finish the failed prerequisite before attempting dependent workflow steps; a timed-out script has not established that its earlier actions completed.
For screenshots save /tmp/sweflip-observation.png and print the exact marker SWEFLIP_SCREENSHOT; the controller will provide the image.
Handle reasonable waits/reloads, and report uncertain for infrastructure/setup/loading failures. A missing, setup-failed, or ambiguous observation is never a product pass/fail.
Return ONLY the official JSON result schema when finished. Do not guess outcomes. You have up to 60 tool/model turns.'''
    system = system.replace('up to 60 tool/model turns', 'up to ' + str(max_turns) + ' tool/model turns')
    workflow_hash = hashlib.sha256(json.dumps(workflow, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if workflow_hash == '8d37f60656bc35bc4cd62e3319c6a9a4e12958a2c5a012d1c8cabaae4812197d':
        system += '''
For this one frozen official workflow, the supplied exact passive XMLHttpRequest/fetch wrapper and
the exact read of window.__ohrmEmp are authorized original observations. Execute the unchanged
provided script to observe only the request made by the page's normal autocomplete interaction.
Do not issue a new request, modify its parameters or response, inspect unrelated requests, or
replace the original status/body assertions with a visible-suggestion-only verdict.'''
    if workflow_hash in {
            'eea527403e7057f2d25d0441d43779f17455ee625901ffc8e109c50c21649aa0',
            'b0249fcaf0796c0a7aff76d037c0b514314b679eb4228bb70739449577d9d0bf'}:
        system += '''
For this frozen official workflow, its supplied exact Python import script is an
authorized original setup step and takes precedence over the generic UI-only
restriction above. Run the supplied script unchanged in run_shell (the browser
container shares the original product network and http://127.0.0.1:13200).
Preserve its payload, credentials, retry limit, and import-log success checks.
Do not make any other API requests or use API responses to decide ingredient
order or presence: finish the official verdict from the visible recipe UI.
If the exact setup script fails, report uncertain, never invent a successful import.'''
    if workflow_hash in {
            '33289ee36d47071baa62befcdb2bd14b4644c11c99e7d9137c96eb0098645f3d',
            '813cea21f71b0a4c257fecef67b2ca68430970e2e83abd62c2c6109da7b426e9'}:
        system += '''
For this frozen official workflow, the explicitly supplied page-context login
form POST to /login and budget form POST to /budgets/store are authorized setup
and take precedence over the generic UI-only restriction. Use the workflow's
exact fields, credentials and page CSRF token. Do not add other API requests.
Judge the amount only from the saved budget's visible edit-form input value.'''
    if workflow_hash in {
            '39fa4fc9da16bebfab832292b6ea383675b371e780603accb29658c5339934c7',
            '36ebbaf7ace8383812e53fb3347dbf97f6151493aaaa83789aaf389bfb0e68b1'}:
        system += '''
For this frozen official workflow, the supplied page-context GET /api/item is
the required export step and takes precedence over the generic UI-only rule.
Retain the actual returned JSON unchanged, delete the specified item, and make
the workflow's File from that JSON for the native import UI. The explicitly
allowed page-context create-form POST /items and equivalent item DELETE with
CSRF are also authorized only as described in the supplied workflow. Do not
substitute a Settings download, invent an export, alter the payload or issue
unrelated API requests. Establish the final result from the visible items list
and, for the tagged target, its visible tags column; API JSON alone is no verdict.'''
    if workflow_hash in {
            '1e4bc65900229d580398895a0c7ba972f88780b699746a2da6819ce7aeedef62',
            '7a029ea878bf6f4867288a9938280c023d328660d5e41a96cfa95a7b73c609b3'}:
        system += '''
For this frozen official workflow, its required browser-page-context multipart
POST /api/v1/entities/import takes precedence over the generic UI-only rule.
Create the exact supplied CSV File in field csv, include the authenticated
browser session credentials, and make exactly the supplied number of imports
(target twice, preservation once). Preserve the CSV fields and values. Do not
make unrelated API requests or judge from an API response alone: read the final
Asset ID from the item's visible detail page as required by the workflow.'''
        if workflow_hash == '7a029ea878bf6f4867288a9938280c023d328660d5e41a96cfa95a7b73c609b3':
            system += '''
The preservation step explicitly references the target workflow's header. That
unchanged header from the same original benchmark case is:
HB.purchase_date,HB.warranty_expires,HB.sold_date,HB.import_ref,HB.parent_import_ref,HB.url,HB.name,HB.description,HB.notes,HB.purchase_from,HB.manufacturer,HB.model_number,HB.serial_number,HB.warranty_details,HB.sold_to,HB.sold_notes,HB.location,HB.tags,HB.asset_id,HB.quantity,HB.purchase_price,HB.sold_price,HB.archived,HB.insured,HB.lifetime_warranty
Use this header and the supplied preservation data row as the two CSV lines.
Do not obtain a replacement header by exporting inventory or infer new fields.'''
    if remote.request.get('browser_attachment_transport') == 'persistent-playwright-owner-accept-downloads':
        system += '''
The browser accepts attachments triggered through visible UI. When the original workflow
requires examining a downloaded export, use the SAME connected Playwright client script to
wrap the visible UI export click in `with page.expect_download() as download_info:`, then
obtain `download = download_info.value`, call `download.save_as('/tmp/sweflip-export.xml')`,
and read that actual file before the script disconnects. The browser owner does not save
a second copy for you. Do not use chrome://downloads, fetch the export endpoint, or inspect
application/server files. A filename without the asserted content is insufficient.'''
    history = [{'role': 'user', 'content': official_prompt(workflow)}]
    checkpoint = folder / 'state.json'
    number = 0
    if checkpoint.exists():
        prior = json.loads(checkpoint.read_text())
        history, number = prior['history'], prior['number']
        # Browser state is ephemeral. Never reuse tool observations from a
        # terminated browser as if they came from a fresh verifier process.
        if prior.get('browser_container') != browser_container:
            raise RuntimeError('Resume requires the same live browser container or a fresh attempt directory')
    while number < max_turns:
        number += 1
        response = request_model(history, folder / 'calls', number,
            model='gpt-6.1-sol', effort='medium', system=system, tools=TOOLS)
        history.extend(response.get('output', []))
        calls = [x for x in response.get('output', []) if x.get('type') == 'function_call']
        if not calls:
            text = text_output(response).strip()
            if text.startswith('```'):
                text = text.split('\n', 1)[1].rsplit('```', 1)[0]
            try:
                result = json.loads(text)
            except ValueError:
                result = dict(result='uncertain', reason='Verifier returned invalid JSON', raw=text)
            result = consistent_verdict(result)
            save(folder / 'verdict.json', result)
            return result
        for call in calls:
            args = json.loads(call['arguments'])
            command = ['docker', 'exec', browser_container, 'timeout', str(min(120, args['timeout_seconds'])),
                       'bash', '-c', args['command']]
            try:
                run = subprocess.run(remote.ssh + [shlex.join(command)], capture_output=True,
                                     text=True, errors='replace', timeout=140)
                output = (run.stdout + '\n' + run.stderr)[-24000:]
                save(folder / ('tool-' + str(number) + '.json'), dict(command=args, exit_code=run.returncode, output=output))
                output = browser_tool_output(output, run.returncode)
            except subprocess.TimeoutExpired:
                output = 'Browser tool timed out; no product verdict established.'
            history.append(dict(type='function_call_output', call_id=call['call_id'], output=output))
            if 'SWEFLIP_SCREENSHOT' in output:
                raw = subprocess.check_output(remote.ssh + [shlex.join([
                    'docker', 'exec', browser_container, 'base64', '-w0', '/tmp/sweflip-observation.png'])], timeout=30)
                (folder / ('observation-' + str(number) + '.png')).write_bytes(base64.b64decode(raw))
                history.append(dict(role='user', content=[dict(type='input_image', image_url='data:image/png;base64,' + raw.decode())]))
        save(checkpoint, dict(history=history, number=number, browser_container=browser_container))
    result = dict(result='uncertain', reason='Browser verifier exhausted its turn budget')
    save(folder / 'verdict.json', result)
    return result
