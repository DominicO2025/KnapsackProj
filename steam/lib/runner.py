"""Run the existing knapsack solvers (unchanged) on a data/pNN case.

python -m steam.lib.runner 20          # same stdout as `python main.py 20`
python -m steam.lib.runner 20 --json   # web JSON using data/p20_names.json
"""

import argparse
import json
import os
import sys
import threading

from models.knapsack import Knapsack
from solvers.traditional_dp import traditional_approach
from solvers.memory_function import memory_function
from solvers.memory_function_hash import memory_function_hash
from solvers.greedy_sort import greedy_approach_with_sorting
from solvers.greedy_heap import greedy_approach_with_heap

ALL_METHODS = ("dp", "memory", "hash", "sort_greedy", "heap_greedy")
DP_METHODS = ("dp", "memory", "hash")

THREAD_STACK_BYTES = 512 * 1024 * 1024


def load_case(number, data_dir="data"):
    """Load data/pNN_{c,v,w}.txt exactly the way main.py does."""
    knapsack = Knapsack()
    stem = os.path.join(data_dir, f"p{number:02d}")

    with open(f"{stem}_c.txt") as file:
        capacity = file.readline().strip()
        knapsack.capacity = int(capacity)

    with open(f"{stem}_v.txt") as file:
        for line in file:
            value = line.strip()
            if value != "":
                knapsack.values.append(int(value))

    with open(f"{stem}_w.txt") as file:
        for line in file:
            weight = line.strip()
            if weight != "":
                knapsack.weights.append(int(weight))

    for i in range(len(knapsack.weights)):
        knapsack.items.append((knapsack.values[i], knapsack.weights[i]))

    return knapsack


def hash_table_size(knapsack):
    """The k main.py passes to memory_function_hash: (C + 1) * (n + 1)."""
    return (knapsack.capacity + 1) * (len(knapsack.items) + 1)


def _call(method, knapsack):
    if method == "dp":
        return traditional_approach(knapsack)
    if method == "memory":
        return memory_function(knapsack)
    if method == "hash":
        return memory_function_hash(knapsack, hash_table_size(knapsack))
    if method == "sort_greedy":
        return greedy_approach_with_sorting(knapsack)
    if method == "heap_greedy":
        return greedy_approach_with_heap(knapsack)
    raise ValueError(f"unknown method {method!r}; expected one of {ALL_METHODS}")


def run_all(knapsack, methods=ALL_METHODS):
    """Run the requested solvers; returns {method: solver result tuple}.

    The memory-function solvers recurse to depth n, so the calls run in a
    worker thread with a large stack and a raised recursion limit.
    """
    methods = tuple(methods)
    for m in methods:
        if m not in ALL_METHODS:
            raise ValueError(f"unknown method {m!r}; expected one of {ALL_METHODS}")

    results = {}
    error = []

    def work():
        try:
            for m in methods:
                results[m] = _call(m, knapsack)
        except BaseException as e:  # re-raised in the caller's thread
            error.append(e)

    old_limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old_limit, 4 * len(knapsack.items) + 10_000))
    old_stack = threading.stack_size()
    try:
        threading.stack_size(THREAD_STACK_BYTES)
        t = threading.Thread(target=work, name="knapsack-solvers")
        t.start()
    finally:
        threading.stack_size(old_stack)
    try:
        t.join()
    finally:
        sys.setrecursionlimit(old_limit)

    if error:
        raise error[0]
    return {m: results[m] for m in methods}


def format_main_output(knapsack, results):
    """Exactly the text `python main.py NN` prints (all five methods needed)."""
    t = results["dp"]
    m = results["memory"]
    h = results["hash"]
    g = results["sort_greedy"]
    hp = results["heap_greedy"]
    lines = [
        f"Knapsack capacity: {knapsack.capacity}. Total number of items = {len(knapsack.items)}",
        "",
        f"(1a) Traditional Dynamic Programming Optimal value: {t[0]}",
        f"(1a) Traditional Dynamic Programming Optimal subset: {t[1]}",
        f"(1a) Traditional Dynamic Programming Total Basic Ops: {t[2]}",
        "",
        f"(1b) Memory Function Dynamic Programming Optimal value: {m[0]}",
        f"(1b) Memory Function Dynamic Programming Optimal subset: {m[1]}",
        f"(1b) Memory Function Dynamic Programming Total Basic Ops: {m[2]}",
        "",
        f"(1c) Space-efficient Dynamic Programming Optimal value: {h[0]}",
        f"(1c) Space-efficient Dynamic Programming Optimal subset: {h[1]}",
        f"(1c) Space-efficient Dynamic Programming Total Basic Ops: {h[2]}",
        f"(1c) Space-efficient Dynamic Programming Space Taken: {h[3]}",
        "",
        f"(2a) Greedy Approach Optimal value: {g[0]}",
        f"(2a) Greedy Approach Optimal subset: {g[1]}",
        f"(2a) Greedy Approach Total Basic Ops: {g[2]}",
        "",
        f"(2b) Heap-based Greedy Approach Optimal value: {hp[0]}",
        f"(2b) Heap-based Greedy Approach Optimal subset: {hp[1]}",
        f"(2b) Heap-based Greedy Approach Total Basic Ops: {hp[2]}",
    ]
    return "\n".join(lines) + "\n"


_NAME_FIELDS = ("index", "name", "appid", "price_cents", "original_cents",
                "discount_pct", "review_pct", "review_count", "review_label",
                "header_image", "players_now", "score")


def _item_info(knapsack, names, index):
    entry = names[index - 1] if names and index - 1 < len(names) else {}
    info = {f: entry.get(f) for f in _NAME_FIELDS}
    info["index"] = index
    if info["price_cents"] is None:
        info["price_cents"] = knapsack.weights[index - 1]
    if info["score"] is None:
        info["score"] = knapsack.values[index - 1]
    return info


def solve_json(knapsack, names, methods=ALL_METHODS):
    """Run the solvers and build the web-facing result dict."""
    results = run_all(knapsack, methods)

    dp_run = [m for m in DP_METHODS if m in results]
    if dp_run:
        best = results[dp_run[0]]
    else:
        best = results.get("sort_greedy") or results.get("heap_greedy")
    chosen_idx = list(best[1]) if best else []

    out = {
        "budget_cents": knapsack.capacity,
        "n_items": len(knapsack.items),
        "chosen": [_item_info(knapsack, names, i) for i in chosen_idx],
        "spent_cents": sum(knapsack.weights[i - 1] for i in chosen_idx),
        "total_score": best[0] if best else 0,
    }
    if "sort_greedy" in results:
        out["greedy_total_score"] = results["sort_greedy"][0]
        out["greedy_chosen_indexes"] = list(results["sort_greedy"][1])
    out["ops"] = {m: results[m][2] for m in ALL_METHODS if m in results}
    if "hash" in results:
        out["hash_space"] = results["hash"][3]
    out["hash_table_size"] = hash_table_size(knapsack)
    out["dp_table_cells"] = hash_table_size(knapsack)
    out["agree"] = len({results[m][0] for m in dp_run}) <= 1
    return out


def load_names(number, data_dir="data"):
    path = os.path.join(data_dir, f"p{number:02d}_names.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("number", type=int)
    parser.add_argument("--json", action="store_true",
                        help="print solve_json output (needs data/pNN_names.json)")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--methods", default=",".join(ALL_METHODS),
                        help="comma-separated subset of " + ",".join(ALL_METHODS))
    args = parser.parse_args(argv)

    try:
        knapsack = load_case(args.number, args.data_dir)
    except FileNotFoundError as e:
        print(f"Error: file not found: {e.filename}")
        sys.exit(1)

    if args.json:
        methods = tuple(m for m in args.methods.split(",") if m)
        try:
            names = load_names(args.number, args.data_dir)
        except FileNotFoundError:
            names = []
        print(json.dumps(solve_json(knapsack, names, methods), indent=1))
    else:
        sys.stdout.write(format_main_output(knapsack, run_all(knapsack)))


if __name__ == "__main__":
    main()
