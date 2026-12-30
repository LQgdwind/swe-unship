"""Optional Harbor integration: preserve conversation and workspace across steps."""
import asyncio
import copy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

try:
    from sweflip.harbor_support.agent import SWEFlipAgent
    from harbor.models.agent.context import AgentContext
except ModuleNotFoundError:
    SWEFlipAgent = None


@unittest.skipIf(SWEFlipAgent is None, 'Harbor is an optional export dependency')
class HarborConversationTest(unittest.TestCase):
    def test_resume_preserves_both_history_and_own_code(self):
        async def scenario(directory):
            class Environment:
                content = ''
                async def exec(self, command, **kwargs):
                    if command == 'pwd':
                        return SimpleNamespace(return_code=0, stdout='/app', stderr='')
                    if command == 'write own implementation':
                        self.content = 'own round-one code'
                    elif command == 'remove old behavior':
                        assert self.content == 'own round-one code'
                        self.content = 'own round-two code'
                    return SimpleNamespace(return_code=0, stdout=self.content, stderr='')
            seen = []
            def response(history, folder, number, **kwargs):
                seen.append(copy.deepcopy(history))
                if len(seen) in [1, 3]:
                    return dict(output=[dict(type='function_call', name='run_shell',
                        call_id=str(number), arguments='{"command":"' +
                        ('write own implementation' if len(seen) == 1 else 'remove old behavior') +
                        '","timeout_seconds":60}')])
                return dict(output=[dict(type='message', role='assistant', content=[
                    dict(type='output_text', text='Round completed')])])
            agent = SWEFlipAgent(logs_dir=Path(directory), model_name='gpt-6-astra')
            environment = Environment()
            await agent.setup(environment)
            with patch('sweflip.harbor_support.agent.request_model', side_effect=response):
                await agent.run('Original benchmark prompt', environment, AgentContext())
                with self.assertRaisesRegex(RuntimeError, 'resume_trajectory'):
                    await agent.run('Deletion prompt', environment, AgentContext())
                await agent.resume('Deletion prompt', environment, AgentContext())
            self.assertEqual(environment.content, 'own round-two code')
            self.assertEqual([m['content'] for m in seen[2] if m.get('role') == 'user'],
                             ['Original benchmark prompt', 'Deletion prompt'])
            self.assertTrue(any(m.get('type') == 'function_call_output' for m in seen[2]))
            self.assertTrue(any(m.get('role') == 'assistant' for m in seen[2]))
            self.assertEqual(agent.phase, 2)
        with tempfile.TemporaryDirectory() as directory:
            asyncio.run(scenario(directory))


if __name__ == '__main__':
    unittest.main()
