"""Pinned Harbor launcher with fail-closed two-round scoring."""


def strict_rewards(step_results, names, exception=None):
    """Missing/duplicate/exceptional rounds cannot earn a strict success."""
    records = list(step_results or [])
    complete = (len(records) == len(names) == 2 and not exception and
                [r.step_name for r in records] == list(names))
    values = []
    for record in records:
        verifier = record.verifier_result
        values.append({} if verifier is None or record.exception_info else (verifier.rewards or {}))
    keys = {'reward', 'round_passed', 'flip_side_passed'} | {k for r in values for k in r}
    return {key: int(complete and all(r.get(key) == 1 for r in values)) for key in keys}


def install():
    from contextlib import asynccontextmanager
    from harbor.trial.trial import Trial
    from harbor.models.verifier.result import VerifierResult

    original = Trial._aggregate_step_rewards
    if getattr(original, '_sweflip_strict', False):
        return

    def aggregate(self):
        if self.task.config.metadata.get('protocol') != 'two-round-own-completion':
            return original(self)
        return VerifierResult(rewards=strict_rewards(self.result.step_results,
            [s.name for s in self.task.config.steps], self.result.exception_info))

    aggregate._sweflip_strict = True
    Trial._aggregate_step_rewards = aggregate

    separate = Trial._separate_verifier_env

    @asynccontextmanager
    async def paired_environment(self, definition, *, key, plan):
        async with separate(self, definition, key=key, plan=plan) as environment:
            if (self.task.config.metadata.get('evaluation_protocol_version') in {5, 6}
                    and key == 'round2'):
                # Per-step host artifacts are frozen before the next solver
                # turn. Never trust an old /tmp file still in the sandbox.
                prior = self.paths.step_artifacts_dir('round1') / 'tmp/sweflip-round1'
                for name in ['workspace.tar', 'workspace.tar.sha256']:
                    if not (prior / name).is_file():
                        raise RuntimeError('Missing trusted first-round artifact: ' + name)
                result = await environment.exec('mkdir -p /trusted/round1', timeout_sec=30)
                if result.return_code:
                    raise RuntimeError('Cannot prepare trusted first-round artifact directory')
                for name in ['workspace.tar', 'workspace.tar.sha256']:
                    await environment.upload_file(prior / name, '/trusted/round1/' + name)
            yield environment

    Trial._separate_verifier_env = paired_environment


def main():
    install()
    from harbor.cli.main import app
    app()


if __name__ == '__main__':
    main()
