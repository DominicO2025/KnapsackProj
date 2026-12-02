

def memory_function(knapsack):
    """
    Task 1b: Dynamic Programming (memory function) approach

    Returns a tuple (optimal_value, optimal_subset, basic_ops)
    """
    # Create an (items x Capacity) table
    dp = [[None] * (knapsack.capacity + 1) for _ in range(len(knapsack.items) + 1)]

    # Single-element list so the recursive calls can update the count
    # Python passes integers by value, but an array is passed by reference
    basic_ops = 0


    #This is the memory function implementation of the knapsack problem.
    def dfs(i,j, knapsack, dp, basic_ops):
        if i <= 0 or j < 0: #return 0 if out of bounds
            return 0, []

        if dp[i][j] is not None:
            return dp[i][j]

        basic_ops += 1

        #calling functions
        if (j < knapsack.weights[i - 1]):  # skip current if the weight of the current item is greater then capacity
            dp[i][j] = dfs(i - 1, j, knapsack, dp, basic_ops)
            return dp[i][j]

        #grabbing vals from recurrsion
        item_above, op_sub1 = dfs(i-1, j, knapsack, dp, basic_ops)
        item_previous, op_sub2 = dfs(i-1, j - knapsack.weights[i - 1], knapsack, dp, basic_ops)

        #Have to do if statement, to know which val to put into current element with correct optimal subset
        #On ties, skip the item (>=) so the subset matches the traditional approach's backtracking
        if (item_above >= (item_previous + knapsack.values[i-1])):
            dp[i][j] = (item_above, op_sub1)
            return dp[i][j]

        dp[i][j] = (item_previous + knapsack.values[i-1], op_sub2 + [i])

        return dp[i][j]

    optimal_value, optimal_subset = dfs(len(knapsack.items), knapsack.capacity, knapsack, dp, basic_ops)

    return (optimal_value, optimal_subset, basic_ops)
