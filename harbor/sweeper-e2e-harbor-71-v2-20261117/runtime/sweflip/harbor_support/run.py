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


def main():
    install()
    from harbor.cli.main import app
    app()


if __name__ == '__main__':
    main()
