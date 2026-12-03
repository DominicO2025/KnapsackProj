# Signature Project 04: Knapsack

## Group Members

- Prasen Shakya
- Dominic Ortiz

## Requirements

- Python >= 3.12.7

## Usage

Run from the project root, since input files are read from `./data/`:

```
python main.py <input_file_number>
```

`<input_file_number>` selects which dataset to load. For example, `python main.py 1`
reads `data/p01_c.txt`, `data/p01_v.txt` and `data/p01_w.txt`.
are included.

### Example

```
$ python main.py 1
```

## Steam Sale Optimizer

A web page that picks the best set of well-known Steam sale games (the 1,000 best sellers) for a budget, using the knapsack solvers in `solvers/`. Each game's weight is its sale price and its value is its review quality times how many people are playing it.

```
pip install requests flask
python -m steam.fetch   # about 30 minutes; rerun to resume if stopped
python -m steam.app     # then open http://127.0.0.1:5000
```
