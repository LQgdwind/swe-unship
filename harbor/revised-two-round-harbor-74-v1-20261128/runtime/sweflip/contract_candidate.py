"""Distinguish rejected model proposals from retriable infrastructure failures."""


class ContractCandidateRejected(ValueError):
    """The cached proposal needs a new archived candidate, not a transport retry."""

