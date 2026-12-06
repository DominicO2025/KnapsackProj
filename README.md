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

### Set up

```bash
pip install requests flask
```

> **On Blue?** `requests` and `flask` are already installed there, so you can skip this step.

### Run the app

From the project root:

```bash
python -m steam.app
```

### Open it in your browser

Go to **http://127.0.0.1:5000**.

## Running on the Blue server

When the app runs on Blue, your browser can't reach it directly. Connect with SSH port forwarding from your **local machine**:

```bash
ssh -L 5000:localhost:5000 YOUR_USER@blue.cs.sonoma.edu
```

Replace `YOUR_USER` with your Blue username. Then, in that SSH session, start the app (`python -m steam.app`) and open **http://127.0.0.1:5000** in your local browser.
