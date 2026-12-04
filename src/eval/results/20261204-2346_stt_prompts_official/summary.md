# PR #19 part B: vocabulary prompt for speech recognition

The 10 official audio questions (data/*.wav) transcribed with faster-whisper large-v3-turbo (local, CPU int8), language forced to the case language as the app does, once with main's `stt_prompts.py` and once with the PR's. One run each: beam search with the same input gives the same text. Reproduce: `python -I compare_stt.py <repo> <folder with stt_prompts_main.py and stt_prompts_pr.py>`.

| Case | WER main | WER PR | Key items main | Key items PR | Same text |
|---|---|---|---|---|---|
| Q01 | 0.31 | 0.31 | 0.60 | 0.60 | yes |
| Q02 | 0.26 | 0.25 | 0.50 | 0.50 | no |
| Q03 | 0.19 | 0.19 | 1.00 | 1.00 | no |
| Q04 | 0.04 | 0.04 | 1.00 | 1.00 | yes |
| Q05 | 0.31 | 0.29 | 0.80 | 0.80 | no |
| Q06 | 0.21 | 0.21 | 0.80 | 0.80 | yes |
| Q07 | 0.28 | 0.28 | 0.60 | 0.60 | yes |
| Q08 | 0.17 | 0.17 | 1.00 | 1.00 | yes |
| Q09 | 0.22 | 0.22 | 1.00 | 1.00 | no |
| Q10 | 0.20 | 0.14 | 0.75 | 0.75 | no |
| **Mean** | **0.220** | **0.210** | **0.805** | **0.805** | |

No measurable difference: 5 of 10 transcripts are identical, the others differ in punctuation or one word. The added words (Police, Spitalbeitrag, myCSS, LAMal, polizza) do not occur in the official questions. Q02 is still heard as "Franchise ist 3,5 Franken" with both prompts.
