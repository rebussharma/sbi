# AI usage

## Tools used
- Claude for VS Code

## What I delegated
- Review codes I wrote
- Critique designs, decision and architecture
- Code skeleton/scaffold for some files
- AI helped me find the name match term "jaccard similarity"
- AI wrote the test files, I reviewed
- Wrote ~50% of the graph.py file
- Reworte ~80% of docstring in graph.py file
- Updated all three methods for answers.py with bug fixes
- Wrote 100% of method write_answers in answers.py
    - Which also means answers.md is 100% AI generated

## Where the tool was wrong (at least two)
<!-- What it produced, how you caught it, what you changed. -->
- AI suggested "Vertex Analytics" and "Vertex Analytica" is a nearly identical name and should score higly
    - But these are two different companies and should NOT match
- AI assumed an empty contract auto_renew box meant 'no'.
    - It could mean either, so should be 'unknown'
- While testing the example, AI ran git checkout -- output, which restored the stale output/resolutions.
    - Agent was asked to review `grammar and formattigns` not create a branch
