# Experiment pre-check and integrator-first parallelism

Decided by owner 2026-12-16 (adopted A and B from the waste audit).

## A. Pre-check before any experiment (3 lines at the top of the instruction)
1. Can static reading answer it? (If yes, do not run.)
2. Smoke test: 1 seed, short (1-3 years), confirm the flag/override actually takes effect.
3. Number of runs, time per run (measured, or marked "estimate"), and a stop condition.
Guide: a large difference (several x) needs 1-2 seeds; claim a small difference (few %) only with 10+ seeds and a static path explaining it.

## B. Integrator first
Decide the single integrating PR/thread before launching parallel work on a theme.
Threads whose policy is undecided push a branch only; no PR until the integrator takes it in.
When reversing an instruction, keep the finished work as a patch file.
