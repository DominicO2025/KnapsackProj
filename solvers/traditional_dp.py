def traditional_approach(knapsack):
    """
    Task 1a: Dynamic Programming (traditional) approach

    Returns a tuple (optimal_value, optimal_subset, basic_ops)
    """
    basic_ops = 0

    # Create an (items x Capacity) table
    dp = [[0] * (knapsack.capacity + 1) for _ in range(len(knapsack.items) + 1)]

    # Fill the table
    for i in range(1, len(knapsack.items) + 1):
        cur_weight = knapsack.weights[i - 1]
        cur_val = knapsack.values[i - 1]

        for j in range(1, knapsack.capacity + 1):
            basic_ops += 1
            skip = dp[i - 1][j]

            # If the weight of this item is > than the
            # current capacity we can't take it
            if cur_weight > j:
                dp[i][j] = skip
                continue

            take = cur_val + dp[i - 1][j - cur_weight]
            dp[i][j] = max(skip, take)

    optimal_subset = []

    # Backtrack to get optimal subset
    cur_weight = knapsack.capacity
    for i in range(len(knapsack.items), 0, -1):
        basic_ops += 1
        
        if (dp[i - 1][cur_weight] == dp[i][cur_weight]):
            continue

        cur_weight -= knapsack.weights[i - 1]
        optimal_subset.append(i)


    optimal_value = dp[len(knapsack.items)][knapsack.capacity]

    return (optimal_value, optimal_subset[::-1], basic_ops)
