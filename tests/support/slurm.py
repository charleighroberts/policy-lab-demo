"""Stand-in for the GPU cluster. STUB: not written yet.

The application has no SLURM code yet, and the team has not decided how the
SLURM service will reach the cluster. A fake can only copy a real thing, so
this file stays empty of behaviour until that code exists.

When the real SLURM service is added, replace this stub with a fake that has
the same methods as the real one and lets a test choose the answers.
"""


class FakeSlurm:
    """Placeholder. Using it is an error until the real SLURM service exists."""

    def __init__(self, *args, **kwargs):
        raise NotImplementedError(
            "FakeSlurm is a stub. Write it to match the real SLURM service once that exists."
        )
