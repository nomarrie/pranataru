"""
Compatibility entrypoint.

The project now trains a champion tabular scorer by comparing multiple
scikit-learn candidates. This file remains so old docs/commands that run
`python training/train.py` still work.
"""

from train_champion import train_champion


if __name__ == "__main__":
    train_champion()
