# Reproducibility report

Stored artifact `reports/evaluation_summary.json` states the command `python -m backend.evaluation.run_all --steps 20 --seeds 1 2 3`, 132 runs, 126.767 s benchmark time, and 91 passed tests in 99.49 s. Those are prior recorded results, not independently reproduced in this follow-up. This audit inspected paired rows and verified 33 B/D keys and identical initial objects across all pairs. The Blackout prior audit recorded repeat-identical forecast hash evidence; the current follow-up did not rerun that pipeline.

A fresh full backend suite passed with local loopback enabled: 91 passed, 1 warning in 47.66 seconds. `python -m backend.evaluation.run_all --steps 20 --seeds 1 2 3` completed successfully in 230.156 seconds, including live HTTP smoke, 132 benchmark runs, 48 stress runs, and zero recorded constraint violations or execution failures. Frontend `npm test` passed 13/13 in 9.84 seconds; `npm run build` passed (Vite 5.54 seconds; MapLibre and Three chunks remain above 500 kB). Clean-machine and full network-disabled browser tests remain unverified.

Known reproducibility weaknesses: tests and older docs contain multiple historical result totals (44-test and 91-test reports); reconcile by exact environment/commit before claiming a definitive suite count.

The dedicated Blackout command was also run twice in this follow-up. Both returned exit 0; forecast CSV SHA-256 `6eec059e9b56cf3473a93055de212d0b988eff6a39157fb9ed7a0858cc347ea1` and dispatch-plan SHA-256 `cd0065f62e48c3e160c55cfb8f946a40938c0beb6d964d8a499097dc7eb93395` matched exactly across runs. Detailed durations and summaries are in `BLACKOUT_REPRO_RUN.json`.
