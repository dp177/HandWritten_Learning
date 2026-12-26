# One command a stranger can run. Needs only Python 3.10+ and pip.
PY := PYTHONPATH=src:. python3

.PHONY: reproduce install test ingest eval probes gate

reproduce: install test eval probes

install:
	pip install -r requirements.txt

test:
	PYTHONPATH=src python3 -m pytest -q

ingest:
	$(PY) -m notes_after_midterms ingest

eval: ingest
	$(PY) -m notes_after_midterms eval

gate: ingest
	NOTES_REQUIRE_GATE=1 PYTHONPATH=src python3 -m notes_after_midterms eval

probes: ingest
	$(PY) -m eval.contrastive_probe
	$(PY) -m eval.answerability_probe
	$(PY) -m eval.emphasis_compare
