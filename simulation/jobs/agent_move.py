#!/usr/bin/env python3
#SBATCH --job-name=policylab-agent
#SBATCH --gres=gpu:1
#SBATCH --time=00:02:00
#SBATCH --mem=8G
"""The job that writes one agent's move. Submitted with:

    sbatch agent_move.py <request.json> <result.json>

It runs on a cluster node, away from the web app, so it uses nothing from
Django. The request file holds the scenario round and which agent to be;
the result file is the move and its score.

generate() is the only part that would change for a real model: today it
returns the answer prepared for this round, after a pause that stands in
for loading a model and generating text.
"""
import json
import os
import sys
import time


def generate(request):
    time.sleep(float(request.get("stand_in_seconds", 3)))
    return request["prepared"]


def main():
    request_path, result_path = sys.argv[1], sys.argv[2]
    with open(request_path, encoding="utf-8") as file:
        request = json.load(file)
    print(f"job {os.environ.get('SLURM_JOB_ID', '?')} on {os.environ.get('SLURMD_NODENAME', '?')}, "
          f"GPU {os.environ.get('CUDA_VISIBLE_DEVICES', 'none')}")
    print(f"agent: {request['agent']} ({request['posture']})")
    print("model: stand-in (prepared answers)")
    started = time.time()
    result = generate(request)
    # Write to a temporary name first, so the web app never reads half a file.
    with open(result_path + ".part", "w", encoding="utf-8") as file:
        json.dump({"text": result["text"], "score": result["score"]}, file)
    os.replace(result_path + ".part", result_path)
    print(f"done in {time.time() - started:.1f}s")


if __name__ == "__main__":
    main()
