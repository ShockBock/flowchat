## Group node rename
1. Nodes in the group take the group's name, then are listed numerically, as follows:
    Group name: Greeting.
    Node name: Greeting_1
    Next sequencial node name: Greeting_2
    ...and so on.
2. Where a node has more than one option, the following nodes use letters to determine the identity of each fork. e.g.
    Greeting_1 has two options. These lead to:
    Greeting_2a
    Greeting_2b
    Only options that lead to another node are counted. END options and unlinked options are not. e.g.
    Greeting_1 has two options. One leads to another node, the other is an END. The next node is:
    Greeting_2
3. Compound names have their suffixes broken into clusters of two, as follows:
    Greeting_3b_4a_1
