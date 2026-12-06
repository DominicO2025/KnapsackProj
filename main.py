import argparse
from models.knapsack import Knapsack
from solvers.traditional_dp import traditional_approach
from solvers.memory_function import memory_function
from solvers.memory_function_hash import memory_function_hash
from solvers.greedy_sort import greedy_approach_with_sorting
from solvers.greedy_heap import greedy_approach_with_heap

parser = argparse.ArgumentParser()

parser.add_argument("input_file_number",
                    type=int,
                    help="Number of the text files to read the knapsack data from.")

args = parser.parse_args()


capacity_file_name = f"p{args.input_file_number:02d}_c.txt"
values_file_name = f"p{args.input_file_number:02d}_v.txt"
weights_file_name = f"p{args.input_file_number:02d}_w.txt"

knapsack = Knapsack()

try:
    with open(f"./data/{capacity_file_name}") as file:
        capacity = file.readline().strip()
        knapsack.capacity = int(capacity)

    with open(f"./data/{values_file_name}") as file:
        for line in file:
            value = line.strip()
            if value != "":
                knapsack.values.append(int(value))

    with open(f"./data/{weights_file_name}") as file:
        for line in file:
            weight = line.strip()
            if weight != "":
                knapsack.weights.append(int(weight))

    for i in range(len(knapsack.weights)):
        # knapsack.items consists of tuples, (j, k), where j is the value
        # of the ith item and k is the weight of the ith item
        knapsack.items.append((knapsack.values[i], knapsack.weights[i]))

except FileNotFoundError as e:
    print(f"Error: file not found: {e.filename}")
    exit(1)


#actual main function call
traditional_approach_results = traditional_approach(knapsack)
memory_function_results = memory_function(knapsack)
memory_function_hash_results = memory_function_hash(knapsack, (knapsack.capacity + 1)  * (len(knapsack.items) + 1)) # k value is arbitrary for now 
greedy_approach = greedy_approach_with_sorting(knapsack)
greedy_heap_approach = greedy_approach_with_heap(knapsack)

print()
print(f"File containing the capacity, weights, and values are: {capacity_file_name}, {weights_file_name}, and {values_file_name}")
print()
print(f"Knapsack capacity: {knapsack.capacity}. Total number of items = {len(knapsack.items)}")
print()
print(f"(1a) Traditional Dynamic Programming Optimal value: {traditional_approach_results[0]}")
print(f"(1a) Traditional Dynamic Programming Optimal subset: {traditional_approach_results[1]}")
print(f"(1a) Traditional Dynamic Programming Total Basic Ops: {traditional_approach_results[2]}")

print()
print(f"(1b) Memory Function Dynamic Programming Optimal value: {memory_function_results[0]}")
print(f"(1b) Memory Function Dynamic Programming Optimal subset: {memory_function_results[1]}")
print(f"(1b) Memory Function Dynamic Programming Total Basic Ops: {memory_function_results[2]}")

print()
print(f"(1c) Space-efficient Dynamic Programming Optimal value: {memory_function_hash_results[0]}")
print(f"(1c) Space-efficient Dynamic Programming Optimal subset: {memory_function_hash_results[1]}")
print(f"(1c) Space-efficient Dynamic Programming Total Basic Ops: {memory_function_hash_results[2]}")
print(f"(1c) Space-efficient Dynamic Programming Space Taken: {memory_function_hash_results[3]}")

print()
print(f"(2a) Greedy Approach Optimal value: {greedy_approach[0]}")
print(f"(2a) Greedy Approach Optimal subset: {greedy_approach[1]}")
print(f"(2a) Greedy Approach Total Basic Ops: {greedy_approach[2]}")

print()
print(f"(2b) Heap-based Greedy Approach Optimal value: {greedy_heap_approach[0]}")
print(f"(2b) Heap-based Greedy Approach Optimal subset: {greedy_heap_approach[1]}")
print(f"(2b) Heap-based Greedy Approach Total Basic Ops: {greedy_heap_approach[2]}")
