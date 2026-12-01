def greedy_approach_with_heap(knapsack):
    """
    Task 2b: Greedy approach using a max-heap

    Returns a tuple (optimal_value, optimal_subset, basic_ops)
    """

    basic_ops = 0

    # An array of (item_number, ratio) tuples, where item_number is
    # the item's 1-based index and ratio is its value/weight ratio.
    heap = []
    for i in range(len(knapsack.items)):
        value, weight = knapsack.items[i]
        heap.append((i + 1, value / weight))

    def sift_down(k):
        nonlocal basic_ops

        while 2 * k + 1 < len(heap):
            left = 2 * k + 1
            right = left + 1

            child_to_swap = left

            # Get the largest child 
            if right < len(heap):
                basic_ops += 1 # Comparing ratios is one operation
                right_ratio, left_ratio = heap[right][1], heap[left][1]

                # Choose either the larger ratio, or if they're equal choose the smaller item number
                if right_ratio > left_ratio or (right_ratio == left_ratio and heap[right][0] < heap[child_to_swap][0]):
                    child_to_swap = right

            basic_ops += 1 # Comparing ratios is one operation
            child_ratio, parent_ratio = heap[child_to_swap][1], heap[k][1]

            if child_ratio < parent_ratio or (child_ratio == parent_ratio and heap[child_to_swap][0] > heap[k][0]):
                break

            heap[k], heap[child_to_swap] = heap[child_to_swap], heap[k]
            k = child_to_swap
    
    def delete_max():
        heap[0], heap[-1] = heap[-1], heap[0] # Swap the top with the last element
        max_item = heap.pop() # Remove the last element
        sift_down(0) # Sift down that value
        return max_item

    # Build the heap bottom-up
    for k in range(len(heap) // 2 - 1, -1, -1):
        sift_down(k)

    cur_weight = 0
    optimal_value = 0
    optimal_subset = []

    # Take items from highest to lowest value/weight ratio
    while len(heap) > 0:
        item_number, _ = delete_max()
        value, weight = knapsack.items[item_number - 1]

        basic_ops += 1
        if cur_weight + weight > knapsack.capacity:
            break

        cur_weight += weight
        optimal_value += value
        optimal_subset.append(item_number)

    return (optimal_value, sorted(optimal_subset), basic_ops)
