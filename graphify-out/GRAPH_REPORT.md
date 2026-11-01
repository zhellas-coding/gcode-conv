# Graph Report - gcode-conv  (2026-10-31)

## Corpus Check
- Corpus is ~1,030 words - fits in a single context window. You may not need a graph.

## Summary
- 18 nodes · 24 edges · 5 communities (2 shown, 3 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 1 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Orquestacion de conversion
- Transformacion de coordenadas
- Analisis de temperaturas y area

## God Nodes (most connected - your core abstractions)
1. `convert()` - 8 edges
2. `transform()` - 4 edges
3. `fmt()` - 3 edges
4. `split_body()` - 3 edges
5. `scan()` - 3 edges
6. `sub()` - 2 edges
7. `main()` - 2 edges
8. `Convierte G-code de Cookie Cutters Slicer (Artillery Genius) a Bambu Lab A1…` - 1 edges
9. `Devuelve (inicio, fin) del cuerpo: sin el start/end G-code de la Genius.` - 1 edges
10. `Temperaturas iniciales (las últimas fijadas antes de la primera extrusión) y…` - 1 edges

## Surprising Connections (you probably didn't know these)
- `convert()` --calls--> `fmt()`  [EXTRACTED]
  convert.py → convert.py  _Bridges community 2 → community 1_
- `convert()` --calls--> `scan()`  [EXTRACTED]
  convert.py → convert.py  _Bridges community 3 → community 1_

## Import Cycles
- None detected.

## Communities (5 total, 3 thin omitted)

### Community 1 - "Orquestacion de conversion"
Cohesion: 0.40
Nodes (3): convert(), main(), split_body()

### Community 2 - "Transformacion de coordenadas"
Cohesion: 0.50
Nodes (3): fmt(), transform(), sub()

## Knowledge Gaps
- **3 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `convert()` connect `Orquestacion de conversion` to `Modulo e imports`, `Transformacion de coordenadas`, `Analisis de temperaturas y area`, `Test del conversor`?**
  _High betweenness centrality (0.292) - this node is a cross-community bridge._
- **Why does `transform()` connect `Transformacion de coordenadas` to `Modulo e imports`, `Orquestacion de conversion`?**
  _High betweenness centrality (0.169) - this node is a cross-community bridge._
- **Why does `split_body()` connect `Orquestacion de conversion` to `Modulo e imports`?**
  _High betweenness centrality (0.118) - this node is a cross-community bridge._