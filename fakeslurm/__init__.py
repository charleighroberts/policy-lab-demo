"""A stand-in for the SLURM job scheduler. See fakeslurm/core.py.

Use it like the real commands, through this Python:
    python -m fakeslurm sbatch job.py
    python -m fakeslurm squeue
    python -m fakeslurm sacct
    python -m fakeslurm scancel 1001
    python -m fakeslurm sinfo
"""
