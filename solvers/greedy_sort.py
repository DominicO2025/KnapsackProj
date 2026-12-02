def greedy_approach_with_sorting(knapsack):
    """
    Task 2a: Greedy approach using sorting

    Returns a tuple (optimal_value, optimal_subset, basic_ops)
    """

    basic_ops = 0

    value_to_weight = []

    def merge_sort(arr):
        """
        Sorts an array in place, in descending order, using merge sort.

        arr is an array of (item_number, ratio) tuples, where item_number is
                the item's 1-based index and ratio is its value/weight ratio.
                Tuples are compared on the ratio (arr[i][1]) only.
        """
        nonlocal basic_ops

        if len(arr) > 1:

            left = arr[:len(arr) // 2]
            right = arr[len(arr) // 2:]

            merge_sort(left)
            merge_sort(right)

            i, j, k = 0, 0, 0

            # Merge the subarrays
            while i < len(left) and j < len(right):
                basic_ops += 1 # Comparing ratios is one operation
                if left[i][1] >= right[j][1]:
                    arr[k] = left[i]
                    i += 1
                else:
                    arr[k] = right[j]
                    j += 1

                k += 1

            while i < len(left):
                arr[k] = left[i]
                i += 1
                k += 1

            while j < len(right):
                arr[k] = right[j]
                j += 1
                k += 1

    for i in range(len(knapsack.items)):
        item = knapsack.items[i]

        # Storing the item number and tuple will make it
        # easier to sort the value_to_weight array
        item_to_ratio_tuple = (i + 1, item[0] / item[1])
        value_to_weight.append(item_to_ratio_tuple)
        basic_ops += 1

    merge_sort(value_to_weight)

    cur_weight = 0
    optimal_value = 0

    # taken[i] is True if item i is in the knapsack
    taken = [False] * (len(knapsack.items) + 1)

    # Go through items from highest to lowest value/weight ratio
    for item_number, _ in value_to_weight:
        value, weight = knapsack.items[item_number - 1]

        # Stop at the first item that doesn't fit
        basic_ops += 1 # Checking whether the item fits is one operation
        if cur_weight + weight > knapsack.capacity:
            break

        cur_weight += weight
        optimal_value += value
        taken[item_number] = True
        basic_ops += 1 # Recording the item as taken is one operation

    optimal_subset = []
    for i in range(1, len(knapsack.items) + 1):
        basic_ops += 1 # Checking whether item i was taken is one operation
        if taken[i]:
            optimal_subset.append(i)

    return (optimal_value, optimal_subset, basic_ops)
