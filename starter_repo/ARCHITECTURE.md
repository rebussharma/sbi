# Architecture questions (Part C) — max 200 words each

## 1. Knowledge fabric vs data fabric vs vector RAG
- Data Fabric - Focuses on infratstucrue issues of getting data from multiple sources to the right dstination. It's a great tool for data governance but it does not help in deciding the data relationship like "which accounts have expansion talk".
- Knowledge Fabric: Makes the data understanable. Helps in deciding data relationing. It does NOT aggreate data for questions like 'what was the total sales for X months'. A query would be simpler
- Vector RAG - Does a similariy search of data. Questions like "What did person X say about product Y" is easily answered. But is is NOT reliable medium for arthemetic operation like which contracts expire next week

## 2. Guardrails in the engineering layer
- Permision: Agent never reads the graph direclty, it calls tools. Server verifies user's identity and tools drio records the user cannot see. Prevents data leaks.
- Verification on answer: Every claim in the answer must have a real record to cite. Else rejected. Prevents hallucinated answers.
- Confidence adhrence: Refuse to follow links below 0.8 confidence unless explicitly asked. Prevents weak answers.

## 3. Ontology without context bloat
### Give AI enough knowlegde to answer hard question without bloating context and making it slow
- Ontology: Nodes and thier edges. Rich ontology adds more edges.
- Everything stays in the graph: reocrds, links,
- What agents get: Only a small set of picked releavnt fact.
- How to pick: code walks the graph from the deal to its account and that account's recent calls, tickets, etc.
    - Ranks them and send the top few.
## 4. Swarm vs one agent
- One agent: For this project one agent sufficies, all 3 question use same graph and persionnsion. Multi-agent can result in ahnd-off errors.
- Swarm agent: Ideal when the tasks differ. Like have a separate agent to read call transctipt and return strucuture info, separate agent to do complex aritgeitic operation on zendesk tickets etc

- Handoff:
    - Handoff between agents should carry the user's permisison scope.
    - All info about resolved entities so nothing is unresolved
    - Today (as of) date specified by the brief. NOt some datetime.today.
    - constraints and specifics to each agent's purpose

