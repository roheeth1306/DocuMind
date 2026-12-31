# Table regression check

The adaptive pipeline answered 16 of 17 table questions correctly after the parsing changes. The original run scored 4 of 17. All 17 final retrievals included the designated page within the first five passages.

| Document | Original | After header and caption changes | After subsection fix |
| --- | ---: | ---: | ---: |
| Economic projections | 1/9 | 8/9 | 8/9 |
| ResNet | 1/4 | 4/4 | 4/4 |
| YOLO | 2/4 | 3/4 | 4/4 |
| Total | 4/17 | 15/17 | 16/17 |

The reports use the same three PDFs verified against their frozen hashes, questions, five-passage budget, adaptive routing, Qwen 3.5 4B, temperature 0.2 and seed 42. The questions guided development. This is a regression check and cannot estimate accuracy on unseen documents. Timings in these logs include cold calls and competing local jobs, so they are unsuitable for a latency comparison.

## What changed

- The parser recovered the rotated year grid and distinguished the previous forecast from the report date. It kept missing cells in their original positions.
- Research-paper rows now carry the table caption. A standalone subsection such as Less Than Real-Time labels the following numeric records. The model recovered both 66.4 mAP and 21 FPS for YOLO VGG-16 after this correction.
- Projections question 5 still failed. The model gave 3.9% for December but omitted the September figure of 3.4%. Finding the right page did not guarantee both rows reached the answer.

## Scoring and evidence

I checked requested values against the frozen answer key using the original final-answer rubric. This review was unblinded. It does not certify the reasoning or every citation. For example, projections question 10 gives the correct 2.1 to 3.2 percent range while adding an inconsistent reading of a figure.

[Question bank](../bench_formats/questions.json) | [Original reviews](../bench_formats/reviewed.jsonl) | [Intermediate answers](before-subheadings.jsonl) | [Final answers](table-replay.jsonl) | [Replay script](../benchmark_tables.py)
