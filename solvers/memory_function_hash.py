from typing import Optional
import math

class HashTableBucket:
    def __init__(self, key=(-1, -1), value=-1):
        self.key = key
        self.value = value
        self.next: Optional["HashTableBucket"] = None

def memory_function_hash(knapsack, k: int, hash_function: str = "hash"):
    """
    Task 1c: memory function with a hash table of k buckets.

    hash_function picks the hash: "hash" (the vanilla one) or "custom_hash" (the bit-concatenation one).
    """
    if hash_function not in ("hash", "custom_hash"):
        raise ValueError(f"unknown hash_function: {hash_function!r}")

    hash_table: list[Optional[HashTableBucket]] = [None] * k

    basic_ops = 0
    space_taken = 0

    def hash(i, j):
        return ((i - 1) * knapsack.capacity + j) % k

    def custom_hash(i, j):
        # bit lengths for custom_hash, computed once
        bn = math.ceil(math.log2(len(knapsack.items) + 1))
        bw = math.ceil(math.log2(knapsack.capacity + 1))

        ri = f"{i:0{bn}b}"
        rj = f"{j:0{bw}b}"

        rij = "1" + ri + rj

        return int(rij, 2) % k

    hash_index = hash if hash_function == "hash" else custom_hash

    def look_up(i, j):
        nonlocal basic_ops
        node = hash_table[hash_index(i, j)]

        while node is not None:
            if node.key == (i, j):
                return node.value
            basic_ops += 1  # Count basic operation if there is a collisoon in look up
            node = node.next
        return None

    def insert(i, j, value):
        nonlocal space_taken
        space_taken += 1

        index = hash_index(i, j)
        node = hash_table[index]

        if node is None:
            hash_table[index] = HashTableBucket((i, j), value)
            return

        while node.next is not None:
            node = node.next

        node.next = HashTableBucket((i, j), value)

    def get_optimal_value(i, j):
        nonlocal basic_ops

        if i == 0 or j == 0:
            return 0

        cache = look_up(i, j)

        if cache is not None:
            return cache

        basic_ops += 1

        weight = knapsack.weights[i - 1]
        value = knapsack.values[i - 1]

        if j < weight:
            # Item i doesn't fit, skip it
            result = get_optimal_value(i - 1, j)
        else:
            result = max(
                get_optimal_value(i - 1, j),
                value + get_optimal_value(i - 1, j - weight),
            )

        insert(i, j, result)
        return result

    def get_optimal_subset():
        optimal_subset = []
        cur_weight = knapsack.capacity

        nonlocal basic_ops

        for i in range(len(knapsack.items), 0, -1):
            basic_ops += 1

            # get_optimal_value handles the i == 0 and j == 0 base cases
            # since everything was already calculated, this will return from the cache
            if get_optimal_value(i - 1, cur_weight) == get_optimal_value(i, cur_weight):
                continue
        
            cur_weight -= knapsack.weights[i - 1]
            optimal_subset.append(i)

        return optimal_subset

    optimal_value = get_optimal_value(len(knapsack.items), knapsack.capacity)
    optimal_subset = get_optimal_subset()

    return (optimal_value, optimal_subset[::-1], basic_ops, space_taken)
    