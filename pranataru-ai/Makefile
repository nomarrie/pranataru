.PHONY: setup train train-champion train-fast run dev evaluate clean

setup:
	python -c "from app.services.bootstrap import ensure_local_artifacts; ensure_local_artifacts()"

train:
	python3 training/generate_data.py
	python3 training/train_champion.py

train-champion:
	python3 training/train_champion.py

train-fast:
	AI_BOOTSTRAP_TRAINING_SAMPLES=5000 AI_BOOTSTRAP_RF_ESTIMATORS=60 python -c "from app.services.bootstrap import ensure_local_artifacts; ensure_local_artifacts()"

run:
	python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

dev:
	python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

evaluate:
	python3 training/evaluate.py

clean:
	rm -f data/*.csv app/models/*.pkl app/models/*.json
