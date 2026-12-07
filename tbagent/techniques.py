from xml.etree.ElementTree import Comment


TECHNIQUES = {
    "follow_the_trace": "Read the error from the bottom up. The last line says WHAT broke; the lines above say WHERE. If nothing crashed, the bug is in code the test called.",
    "trace_by_hand": "Pick a small input and work through each line on paper, writing down every variable. The first line where the actual value differs from what you expected is your bug.",
    "check_edge_cases": "Try the weird inputs: empty list, zero, one item, negative numbers, the last element. Bugs love the edges.",
    "check_off_by_one": "Look at loop bounds and indexes. Should it be < or <=? Start at 0 or 1? Does it include the last item?",
    "check_units_and_types": "Is that a percent or a fraction? A string or a number? Integer or float division? Mismatched units cause silently wrong answers.",
    "read_the_error_type": "The error name is a clue: KeyError = missing dict key, IndexError = past the end of a list, TypeError = wrong kind of value.",
    "print_values": "Add print statements to see what variables actually hold at each step.",
    "isolate_the_problem": "Comment out or simplify code until the bug disappears. The last thing you removed is the suspect."
}