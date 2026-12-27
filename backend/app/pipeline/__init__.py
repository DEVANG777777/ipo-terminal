"""Modular staged IPO pipeline package:
  extract -> clean -> validate -> calculate -> render
Each stage saves its JSON artifact under backend/data/stages/<report_id>/ so HTML/PDF
design updates can re-render directly from calculate.json WITHOUT calling Gemini again!
"""
