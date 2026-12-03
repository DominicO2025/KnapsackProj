def memory_function(knapsack):
    """
    Task 1b: Dynamic Programming (memory function) approach

    Returns a tuple (optimal_value, optimal_subset, basic_ops)
    """
    # Create an (items x Capacity) table
    dp = [[None] * (knapsack.capacity + 1) for _ in range(len(knapsack.items) + 1)]

    for j in range(knapsack.capacity + 1):
        dp[0][j] = 0
    for i in range(len(knapsack.items) + 1):
        dp[i][0] = 0

    basic_ops = 0

    #This is the memory function implementation of the knapsack problem.
    def dfs(i, j):
        nonlocal basic_ops
        
        if dp[i][j] is not None:
            return dp[i][j]

        basic_ops += 1

        if j < knapsack.weights[i - 1]:  # item i doesn't fit, so skip it
            dp[i][j] = dfs(i - 1, j)
        else:
            dp[i][j] = max(dfs(i - 1, j), dfs(i - 1, j - knapsack.weights[i - 1]) + knapsack.values[i - 1])

        return dp[i][j]

    optimal_subset = []
    optimal_value = dfs(len(knapsack.items), knapsack.capacity)

    cur_weight = knapsack.capacity
    for i in range(len(knapsack.items), 0, -1):
        basic_ops += 1
    
        if (dp[i - 1][cur_weight] == dp[i][cur_weight]):
            continue
    
        cur_weight -= knapsack.weights[i - 1]
        optimal_subset.append(i)

    return (optimal_value, optimal_subset[::-1], basic_ops)
