#This is the memory function implementation of the knapsack problem.
def dfs(i,j, knapsack, dp):
    if i <= 0 or j < 0: #return 0 if out of bounds
        return 0, []

    if dp[i][j] is not None:
        return dp[i][j]

    #calling functions
    if (j < knapsack.weights[i - 1]):  # skip current if the weight of the current item is greater then capacity
        dp[i][j] = dfs(i - 1, j, knapsack, dp)
        return dp[i][j]

    #grabbing vals from recurrsion
    item_above, op_sub1 = dfs(i-1, j, knapsack, dp)
    item_previous, op_sub2 = dfs(i-1, j - knapsack.weights[i - 1], knapsack, dp)

    #Have to do if statement, to know which val to put into current element with correct optimal subset
    if (item_above > (item_previous + knapsack.values[i-1])):
        dp[i][j] = (item_above, op_sub1)
        return dp[i][j]

    dp[i][j] = (item_previous + knapsack.values[i-1], op_sub2 + [i])

    return dp[i][j]

def memory_function(knapsack):
    """
    Task 1a: Dynamic Programming (memory function) approach

    Returns a tuple (optimal_value, optimal_subset)
    """
    # Create an (items x Capacity) table
    dp = [[None] * (knapsack.capacity + 1) for _ in range(len(knapsack.items) + 1)]

    optimal_value, optimal_subset = dfs(len(knapsack.items), knapsack.capacity, knapsack, dp)

    return (optimal_value, optimal_subset)
