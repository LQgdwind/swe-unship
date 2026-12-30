"""Fail-closed aggregation for any number of milestone stages."""


def strict_rewards(records, names, exception=None):
    records = list(records or [])
    complete = (bool(names) and len(records) == len(names) and not exception and
                [r.step_name for r in records] == list(names))
    values = [({} if r.exception_info or r.verifier_result is None else
               (r.verifier_result.rewards or {})) for r in records]
    return {key: int(complete and all(r.get(key) == 1 for r in values))
            for key in ['reward', 'stage_passed']}


def install():
    from harbor.trial.trial import Trial
    from harbor.models.verifier.result import VerifierResult
    original = Trial._aggregate_step_rewards
    if getattr(Trial, '_sweflip_milestone_rewards_installed', False):
        return

    def aggregate(self):
        if not str(self.task.config.metadata.get('protocol', '')).startswith('milestone-'):
            return original(self)
        return VerifierResult(rewards=strict_rewards(self.result.step_results,
            [s.name for s in self.task.config.steps], self.result.exception_info))

    aggregate._sweflip_milestone = True
    Trial._aggregate_step_rewards = aggregate
    original_validate = Trial._validate_agent_capabilities

    def validate(self):
        if (str(self.task.config.metadata.get('protocol', '')).startswith('milestone-')
                and not self.config.agent.resume_trajectory):
            raise ValueError('Milestone tasks require --resume-trajectory')
        return original_validate(self)

    Trial._validate_agent_capabilities = validate
    Trial._sweflip_milestone_rewards_installed = True


def main():
    install()
    from harbor.cli.main import app
    app()


if __name__ == '__main__':
    main()
