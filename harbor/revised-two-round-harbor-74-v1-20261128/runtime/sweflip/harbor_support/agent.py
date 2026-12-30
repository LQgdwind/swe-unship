"""Host-side Responses agent for original, network-disabled task images.

Inference and conversation remain in the Harbor process. Only run_shell reaches
the sandbox; neither provider credentials nor private verifier output do.
"""
import asyncio
import json
from pathlib import Path

from harbor.agents.base import BaseAgent
from harbor.agents.capabilities import AgentCapabilities
from sweflip.two_round_trial import request_model, text_output, TOOLS, save

SYSTEM = '''You are a coding agent solving the user's task in an isolated Linux environment.
Use run_shell to inspect and edit the product and run appropriate local checks. Files persist.
The product workspace is {workspace}. Network access is disabled; use installed dependencies.
For /workspace/product tasks, run product commands through /workspace/task-shell bash -lc 'command'.
Playwright and Chromium run directly in the agent container; the product UI is http://127.0.0.1:13200.
Do not access external solutions or change existing tests. Do not use Docker or host services.
There are two rounds: implement the original task first; the second user request continues your own
first-round code and complete conversation. Hidden tests and reference solutions are unavailable.
Proceed with necessary work and finish each round with a concise explanation.'''


class SWEFlipAgent(BaseAgent):
    capabilities = AgentCapabilities(resume=True, reasoning_effort=True)
    system_prompt = SYSTEM

    @staticmethod
    def name():
        return 'sweflip-responses'

    def version(self):
        return '1.0.0'

    @staticmethod
    def install_rewards():
        from sweflip.harbor_support.run import install
        install()

    def __init__(self, *args, reasoning_effort='medium', max_turns=600, **kwargs):
        self.install_rewards()
        kwargs.setdefault('skip_model_parsing', True)
        super().__init__(*args, reasoning_effort=reasoning_effort, **kwargs)
        self.effort = reasoning_effort
        self.max_turns = int(max_turns)
        self.history = []
        self.number = 0
        self.phase = 0

    async def setup(self, environment):
        location = await environment.exec('pwd', timeout_sec=30)
        if location.return_code:
            raise RuntimeError('Cannot determine the original workspace')
        self.workspace = location.stdout.strip()

    async def run(self, instruction, environment, context):
        if self.phase:
            raise RuntimeError('Second step must call resume; enable resume_trajectory')
        await self._solve(instruction, environment, context)

    async def resume(self, instruction, environment, context):
        if self.phase != 1 or not self.history:
            raise RuntimeError('Cannot resume without the first-round conversation')
        await self._solve(instruction, environment, context)

    async def _solve(self, instruction, environment, context):
        self.phase += 1
        self.history.append(dict(role='user', content=instruction))
        system = self.system_prompt.format(workspace=self.workspace)
        calls = Path(self.logs_dir) / ('round' + str(self.phase)) / 'calls'
        for _ in range(self.max_turns):
            self.number += 1
            response = await asyncio.to_thread(request_model, self.history, calls,
                self.number, model=self.model_name or 'gpt-6-astra', effort=self.effort,
                system=system, tools=TOOLS)
            self.history.extend(response.get('output', []))
            usage = response.get('usage', {})
            context.n_input_tokens = (context.n_input_tokens or 0) + usage.get('input_tokens', 0)
            context.n_output_tokens = (context.n_output_tokens or 0) + usage.get('output_tokens', 0)
            pending = [c for c in response.get('output', []) if c.get('type') == 'function_call']
            if not pending:
                save(Path(self.logs_dir) / 'conversation.json', self.history)
                (Path(self.logs_dir) / 'final.txt').write_text(text_output(response), encoding='utf-8')
                context.metadata = dict(phase=self.phase, total_model_calls=self.number,
                    own_completion_continued=True, private_evaluation_feedback_in_history=False)
                return
            for call in pending:
                try:
                    if call.get('name') != 'run_shell':
                        raise ValueError('Unknown tool')
                    args = json.loads(call['arguments'])
                    if not isinstance(args.get('command'), str):
                        raise ValueError('Expected command string')
                    timeout = max(1, min(120, int(args['timeout_seconds'])))
                    result = await environment.exec(args['command'], cwd=self.workspace, timeout_sec=timeout)
                    output = (result.stdout or '') + '\n' + (result.stderr or '')
                    if len(output) > 24000:
                        output = output[:16000] + '\n[output truncated]\n' + output[-8000:]
                    value = dict(exit_code=result.return_code, output=output)
                except Exception as error:
                    value = dict(exit_code=125, output=str(error))
                self.history.append(dict(type='function_call_output', call_id=call['call_id'],
                                         output=json.dumps(value, ensure_ascii=False)))
            save(Path(self.logs_dir) / 'conversation.json', self.history)
        raise RuntimeError('Agent reached the per-round model turn limit')
