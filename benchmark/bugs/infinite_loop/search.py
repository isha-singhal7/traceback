def find_index(items, target):
    i = 0
    while i < len(items):
        if items[i] == target:
            return i
    return -1
