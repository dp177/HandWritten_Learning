"""Authored fixture content for the Notes After Midterms project.

Everything here is written for this repository. No textbook, notebook page or
course material from any real course is included. The unit is a generic
introductory data-structures unit so that the pipeline can be exercised with
shareable material; the design document requires synthetic or redacted
fixtures for development and demos.
"""

# ---------------------------------------------------------------------------
# Textbook: self-authored, selectable-text PDF.
# Blocks: (kind, text). kind in {"h2","h3","p","example"}
# ---------------------------------------------------------------------------

BOOK = {
    "title": "Unit 3 - Linear Structures and Trees",
    "author": "Notes After Midterms fixture author",
    "sections": [
        {
            "section_id": "2.1",
            "title": "Arrays and Lists",
            "half": "first",
            "new_page": True,
            "blocks": [
                ("h3", "2.1.1 Contiguous storage"),
                ("p", "An array stores its elements in one contiguous block of memory. Because every element has the same size, the address of element i is the base address plus i times the element size. This arithmetic is what makes direct indexing possible."),
                ("h3", "2.1.2 Cost of indexing"),
                ("p", "Reading or writing element i of an array costs O(1). The cost does not grow with the number of elements because no scanning is required."),
                ("h3", "2.1.3 Insertion and deletion"),
                ("p", "Inserting at the front of an array of n elements costs O(n), because every existing element must shift one position to the right. Inserting at the end costs O(1) when spare capacity exists. When the array is full, the array is reallocated and copied, which costs O(n) for that single insertion."),
                ("h3", "2.1.4 Linked lists"),
                ("p", "A singly linked list stores each element in a node that also holds a pointer to the next node. The nodes need not be contiguous. Access to the k-th element costs O(k) because the list must be walked from the head. Inserting or deleting a node at a position you already hold costs O(1), because only the neighbouring pointers change."),
                ("p", "A doubly linked list adds a previous pointer to each node. This makes deletion in O(1) possible when only the node itself is known, at the cost of one extra pointer per element."),
            ],
        },
        {
            "section_id": "2.2",
            "title": "Stacks and Queues",
            "half": "first",
            "new_page": True,
            "blocks": [
                ("h3", "2.2.1 Stack operations"),
                ("p", "A stack is a collection with last-in-first-out order. Push adds an element to the top and pop removes the most recently pushed element. Both operations cost O(1) when the stack is implemented over a dynamic array or a linked list."),
                ("h3", "2.2.2 Queue operations"),
                ("p", "A queue is a collection with first-in-first-out order. Enqueue adds at the rear and dequeue removes from the front. Both cost O(1) when the queue is implemented as a circular buffer or with head and tail pointers."),
                ("h3", "2.2.3 Applications"),
                ("p", "Stacks support depth-first search, expression evaluation and function call management. Queues support breadth-first search and scheduling. A deque generalises both by allowing insertion and removal at either end."),
            ],
        },
        {
            "section_id": "2.3",
            "title": "Recursion",
            "half": "first",
            "new_page": True,
            "blocks": [
                ("h3", "2.3.1 Base case and recursive case"),
                ("p", "A recursive procedure calls itself on a smaller input. Every correct recursive procedure has at least one base case, which is solved without a further call, and a recursive case that moves strictly closer to a base case. Omitting the base case causes unbounded recursion and, in practice, a stack overflow."),
                ("h3", "2.3.2 Growth of the call stack"),
                ("p", "Each active call occupies one frame on the call stack. If the recursion depth is d, the stack uses O(d) space. Recursion depth is therefore a space cost, not only a control-flow choice."),
                ("h3", "2.3.3 Divide and conquer"),
                ("p", "Divide-and-conquer algorithms split the input into subproblems, solve each recursively, and combine the results. The running time is described by a recurrence. When the input is halved at each level and combining costs O(n), the total cost is O(n log n)."),
                ("h3", "2.3.4 Worked example: merge sort"),
                ("example", "merge_sort(A): if length(A) <= 1 return A. Split A at the midpoint into L and R. Return merge(merge_sort(L), merge_sort(R))."),
                ("p", "Merge sort splits the array at the midpoint, so the recursion tree has log n levels. Merging two sorted halves costs O(n) per level. The total cost is O(n log n) in the best, average and worst case. Merge sort is stable and requires O(n) extra space."),
                ("h3", "2.3.5 Tail recursion"),
                ("p", "A call is tail recursive when it is the last operation of the procedure. Some compilers reuse the caller frame for a tail call, which reduces stack space to O(1). This optimisation is not guaranteed by the language in most general-purpose implementations."),
            ],
        },
        {
            "section_id": "3.1",
            "title": "Binary Trees",
            "half": "second",
            "new_page": True,
            "blocks": [
                ("h3", "3.1.1 Definitions"),
                ("p", "A binary tree is a tree in which each node has at most two children, called the left child and the right child. A leaf is a node with no children. The height of a tree is the number of edges on the longest path from the root to a leaf. A single-node tree has height 0."),
                ("h3", "3.1.2 Traversals"),
                ("p", "In-order traversal visits the left subtree, then the node, then the right subtree. Pre-order visits the node first and post-order visits it last. Each traversal visits every node exactly once and costs O(n). In a binary search tree, in-order traversal lists the keys in sorted order."),
                ("h3", "3.1.3 Height and balance"),
                ("p", "A binary tree with n nodes has height at least floor(log2 n) and at most n minus one. The upper bound is reached when every node has only one child, which is a degenerate chain. A tree is height balanced when, at every node, the heights of the two subtrees differ by at most one."),
            ],
        },
        {
            "section_id": "3.2",
            "title": "Balanced Search Trees",
            "half": "second",
            "new_page": True,
            "blocks": [
                ("h3", "3.2.1 The search tree invariant"),
                ("p", "A binary search tree stores keys so that every key in the left subtree of a node is smaller than the key of that node, and every key in the right subtree is larger. Searching compares the target with the current node and descends one level, so the number of comparisons equals the depth of the node found or the depth of the leaf where the search fails."),
                ("h3", "3.2.2 Cost of search"),
                ("p", "In a balanced binary search tree, search, insertion and deletion each cost O(log n). In the worst case, when the tree degenerates into a chain of height n minus one, search costs O(n). The logarithmic bound therefore holds only while the tree remains balanced."),
                ("h3", "3.2.3 AVL rotations"),
                ("p", "An AVL tree is a binary search tree that keeps the balance factor of every node in the set minus one, zero and one. After an insertion, at most one rotation restores the invariant. A single rotation handles an outside imbalance and a double rotation handles an inside imbalance. Rotations cost O(1) and change no key ordering. The height of an AVL tree is at most about 1.44 times log2 n."),
                ("h3", "3.2.4 Red-black trees"),
                ("p", "A red-black tree marks each node red or black and enforces that no red node has a red child and that every root-to-leaf path passes the same number of black nodes. Its height is at most twice log2 of n plus one, so search stays O(log n). Insertion and deletion may require recolouring and at most a constant number of rotations."),
            ],
        },
        {
            "section_id": "3.3",
            "title": "Hash Tables",
            "half": "second",
            "new_page": True,
            "blocks": [
                ("h3", "3.3.1 Hash functions"),
                ("p", "A hash table maps a key to a bucket index with a hash function. A good hash function distributes keys evenly across buckets and is cheap to compute. A collision occurs when two distinct keys map to the same bucket index."),
                ("h3", "3.3.2 Collision resolution"),
                ("p", "Separate chaining stores colliding entries in a list per bucket. Open addressing stores them in the table itself and probes the next slot according to a probe sequence. Linear probing probes consecutive slots; it is simple but produces clustering, which lengthens probe sequences."),
                ("h3", "3.3.3 Load factor and cost"),
                ("p", "The load factor is the number of stored entries divided by the number of buckets. Under separate chaining with a good hash function, the expected cost of a lookup is O(1) plus the load factor. When the load factor exceeds a threshold, typically 0.75, the table is resized and all entries are rehashed, which costs O(n) for that single operation."),
                ("p", "In the worst case, when all keys collide, lookup in a hash table costs O(n). The O(1) bound is therefore an average-case bound that depends on the hash function and on the load factor."),
            ],
        },
    ],
}

# ---------------------------------------------------------------------------
# Syllabus: 20 required outcomes.
# ---------------------------------------------------------------------------

SYLLABUS = {
    "course": "Fixture course - Data Structures (unit 3 excerpt)",
    "unit": "Unit 3",
    "outcomes": [
        ("O01", "first", "2.1", "Explain why array indexing costs O(1) from the address formula."),
        ("O02", "first", "2.1", "Give the cost of inserting at the front of an array and say why."),
        ("O03", "first", "2.1", "Compare k-th element access in an array and a linked list."),
        ("O04", "first", "2.2", "Describe stack push and pop and their cost."),
        ("O05", "first", "2.2", "Describe queue enqueue and dequeue and their cost."),
        ("O06", "first", "2.2", "Match stacks and queues to their applications."),
        ("O07", "first", "2.3", "State why a recursive procedure needs a base case."),
        ("O08", "first", "2.3", "Relate recursion depth to call stack space."),
        ("O09", "first", "2.3", "Derive O(n log n) for a halving recurrence with O(n) combine."),
        ("O10", "first", "2.3", "State merge sort cost, stability and space."),
        ("O11", "second", "3.1", "Define binary tree height and give its lower and upper bounds."),
        ("O12", "second", "3.1", "Describe the three traversals and the cost of each."),
        ("O13", "second", "3.1", "Define height balance at a node."),
        ("O14", "second", "3.2", "State the binary search tree invariant."),
        ("O15", "second", "3.2", "Give the search cost of a BST and the condition it depends on."),
        ("O16", "second", "3.2", "Explain the AVL balance factor and which rotation fixes which imbalance."),
        ("O17", "second", "3.2", "State the AVL height bound."),
        ("O18", "second", "3.2", "State the red-black properties and the resulting height bound."),
        ("O19", "second", "3.3", "Define a hash function, a good hash function and a collision."),
        ("O20", "second", "3.3", "Explain load factor, resizing and the average versus worst case lookup cost."),
    ],
}

# ---------------------------------------------------------------------------
# Notebook: synthetic handwritten-style pages.
# Line types: heading, subheading, bullet, numbered, prose, example, symbol, uncertain
# (type, indent_level, text)
# ---------------------------------------------------------------------------

NOTES = {
    "pages": [
        {
            "page_id": "n01",
            "section_hint": "2.1",
            "lines": [
                ("heading", 0, "2.1 Arrays & Lists"),
                ("bullet", 0, "array = contiguous block, same size elems"),
                ("bullet", 0, "addr(i) = base + i*size -> direct index"),
                ("bullet", 0, "read/write A[i] = O(1)"),
                ("subheading", 0, "insert / delete"),
                ("bullet", 0, "insert front = O(n), shift all right"),
                ("bullet", 0, "insert end = O(1) if spare capacity"),
                ("bullet", 0, "full array -> realloc + copy = O(n) once"),
            ],
        },
        {
            "page_id": "n02",
            "section_hint": "2.1",
            "lines": [
                ("subheading", 0, "linked lists"),
                ("bullet", 0, "node = value + next ptr, not contiguous"),
                ("bullet", 0, "access k-th = O(k), walk from head"),
                ("bullet", 0, "insert/delete at held node = O(1)"),
                ("bullet", 0, "doubly linked -> delete O(1) without prev search"),
                ("example", 0, "ex: insert front LL = O(1) vs array O(n)"),
                ("bullet", 0, "trade: 1 extra ptr per elem for doubly"),
            ],
        },
        {
            "page_id": "n03",
            "section_hint": "2.2",
            "lines": [
                ("heading", 0, "2.2 Stacks & Queues"),
                ("bullet", 0, "stack = LIFO, push/pop O(1)"),
                ("bullet", 0, "queue = FIFO, enqueue/dequeue O(1) w/ head+tail"),
                ("bullet", 0, "stack -> DFS, expr eval, call frames"),
                ("bullet", 0, "queue -> BFS, scheduling"),
            ],
        },
        {
            "page_id": "n04",
            "section_hint": "2.3",
            "lines": [
                ("heading", 0, "2.3 Recursion"),
                ("subheading", 1, "base + recursive case"),
                ("bullet", 1, "must have base case, else stack overflow"),
                ("bullet", 1, "recursive case must shrink toward base"),
                ("subheading", 1, "call stack"),
                ("bullet", 1, "depth d -> O(d) space, 1 frame per call"),
                ("subheading", 1, "divide & conquer"),
                ("bullet", 1, "split, solve, combine"),
                ("bullet", 1, "T(n) = 2T(n/2) + O(n) -> O(n log n)"),
                ("subheading", 1, "merge sort"),
                ("example", 1, "merge_sort(A): len<=1 -> A; split mid; merge(ms(L), ms(R))"),
                ("bullet", 1, "log n levels, O(n) merge per level"),
                ("bullet", 1, "O(n log n) best/avg/worst"),
                ("bullet", 1, "stable, O(n) extra space"),
            ],
        },
        {
            "page_id": "n05",
            "section_hint": "2.3",
            "lines": [
                ("subheading", 0, "tail recursion"),
                ("bullet", 0, "last op = recursive call -> frame reuse"),
                ("bullet", 0, "-> O(1) stack, not guaranteed in most langs"),
                ("symbol", 0, "T(n) = 2T(n/2) + Theta(n) => T(n) = Theta(n log n)"),
                ("symbol", 0, "depth d => space O(d)"),
                ("bullet", 0, "recursion depth is a space cost, not just control flow"),
            ],
        },
        {
            "page_id": "n07",
            "section_hint": "2.1",
            "lines": [
                ("subheading", 0, "linked lists"),
                ("bullet", 0, "doubly linked: prev ptr -> delete known node O(1)"),
                ("bullet", 0, "trade: one extra pointer per element"),
                ("bullet", 0, "access k-th still O(k), no random access"),
                ("subheading", 0, "insert / delete"),
                ("bullet", 0, "array insert end O(1) when spare capacity"),
                ("bullet", 0, "full -> realloc + copy O(n) for that one insert"),
            ],
        },
        {
            "page_id": "n08",
            "section_hint": "2.2",
            "lines": [
                ("subheading", 0, "queue ops"),
                ("bullet", 0, "circular buffer -> enqueue/dequeue O(1)"),
                ("bullet", 0, "head + tail pointers, no shifting"),
                ("subheading", 0, "applications"),
                ("bullet", 0, "stack -> DFS, expr eval, call frames"),
                ("bullet", 0, "queue -> BFS, scheduling"),
                ("bullet", 0, "deque = insert + remove at either end"),
            ],
        },
        {
            "page_id": "n09",
            "section_hint": "2.3",
            "lines": [
                ("subheading", 0, "merge sort"),
                ("bullet", 0, "merge two sorted halves = O(n) per level"),
                ("bullet", 0, "log n levels -> O(n log n)"),
                ("bullet", 0, "stable, O(n) extra space"),
                ("bullet", 0, "not in place"),
            ],
        },
        {
            "page_id": "n06",
            "section_hint": "2.1",
            "messy": True,
            "lines": [
                ("heading", 0, "revision"),
                ("bullet", 0, "array insert front O(n)"),
                ("uncertain", 0, "queue dequeue = O(1) with circular buffer?"),
                ("bullet", 0, "merge sort not in place"),
                ("prose", 0, "check: is AVL height 1.44 log n? later"),
                ("bullet", 0, "hash lookup O(1) avg only"),
            ],
        },
    ]
}

# ---------------------------------------------------------------------------
# Held-out emphasis labels. Authored for the fixture; these stand in for the
# notebook owner's own judgement and are NOT a measure of any real lecture.
# band in {brief, standard, deep, dont_know}
# ---------------------------------------------------------------------------

EMPHASIS_LABELS = [
    ("T01", "Arrays and Lists", "2.1", "deep", "two notebook pages, worked comparison, nested subheading"),
    ("T02", "Stacks and Queues", "2.2", "brief", "five lines on one page, no examples"),
    ("T03", "Recursion", "2.3", "deep", "two pages, four nested subheadings, two worked examples"),
    ("T04", "Merge sort", "2.3", "deep", "worked example plus cost and stability claims"),
    ("T05", "Tail recursion", "2.3", "standard", "two bullets, no example"),
    ("T06", "Divide and conquer", "2.3", "standard", "recurrence stated, no worked trace"),
    ("T07", "Linked lists", "2.1", "standard", "four bullets plus one comparison example"),
    ("T08", "Call stack growth", "2.3", "standard", "one subheading, one bullet"),
    ("T09", "Array insertion cost", "2.1", "deep", "three bullets including the realloc case"),
    ("T10", "Queue applications", "2.2", "brief", "single bullet listing uses"),
    ("T11", "Base case", "2.3", "standard", "two bullets, no example"),
    ("T12", "Doubly linked lists", "2.1", "standard", "two bullets on the trade-off"),
    ("T13", "Deque", None, "dont_know", "not recorded in the first half"),
    ("T14", "Expression evaluation", "2.2", "dont_know", "mentioned only as an application"),
]

# ---------------------------------------------------------------------------
# Hand-labelled claim/citation audit pairs. label in {supported, contradicted,
# insufficient}. These check the automated evidence checker against a human
# standard; they are authored, not collected from a real study session.
# ---------------------------------------------------------------------------

CLAIM_AUDIT = [
    {
        "audit_id": "A01",
        "section_id": "2.1",
        "claim": "Array element access costs O(1).",
        "quote": "Reading or writing element i of an array costs O(1).",
        "label": "supported",
        "note": "Exact restatement of the cited sentence.",
    },
    {
        "audit_id": "A02",
        "section_id": "2.1",
        "claim": "Array element access always costs O(1) regardless of size.",
        "quote": "Reading or writing element i of an array costs O(1). The cost does not grow with the number of elements because no scanning is required.",
        "label": "supported",
        "note": "The quote does state the cost does not grow with size.",
    },
    {
        "audit_id": "A03",
        "section_id": "2.1",
        "claim": "Inserting at the front of an array costs O(1).",
        "quote": "Inserting at the front of an array of n elements costs O(n), because every existing element must shift one position to the right.",
        "label": "contradicted",
        "note": "The claim reverses the cited complexity.",
    },
    {
        "audit_id": "A04",
        "section_id": "2.1",
        "claim": "Inserting at the end of an array costs O(1).",
        "quote": "Inserting at the end costs O(1) when spare capacity exists.",
        "label": "insufficient",
        "note": "The quote makes the cost conditional on spare capacity; the claim drops the condition.",
    },
    {
        "audit_id": "A05",
        "section_id": "2.2",
        "claim": "Stack push and pop both cost O(1).",
        "quote": "Both operations cost O(1) when the stack is implemented over a dynamic array or a linked list.",
        "label": "supported",
        "note": "Implementation condition is preserved by the cited sentence.",
    },
    {
        "audit_id": "A06",
        "section_id": "2.3",
        "claim": "Merge sort runs in O(n log n) in the worst case.",
        "quote": "The total cost is O(n log n) in the best, average and worst case.",
        "label": "supported",
        "note": "Direct.",
    },
    {
        "audit_id": "A07",
        "section_id": "2.3",
        "claim": "Merge sort sorts in place.",
        "quote": "Merge sort is stable and requires O(n) extra space.",
        "label": "contradicted",
        "note": "O(n) extra space contradicts in-place sorting.",
    },
    {
        "audit_id": "A08",
        "section_id": "2.3",
        "claim": "Tail recursion always uses O(1) stack space.",
        "quote": "This optimisation is not guaranteed by the language in most general-purpose implementations.",
        "label": "contradicted",
        "note": "The claim asserts the guarantee the quote denies.",
    },
    {
        "audit_id": "A09",
        "section_id": "3.2",
        "claim": "Search in a binary search tree costs O(log n).",
        "quote": "In a balanced binary search tree, search, insertion and deletion each cost O(log n).",
        "label": "insufficient",
        "note": "The bound is conditional on balance; the claim states it unconditionally.",
    },
    {
        "audit_id": "A10",
        "section_id": "3.2",
        "claim": "A balanced binary search tree supports search in O(log n).",
        "quote": "In a balanced binary search tree, search, insertion and deletion each cost O(log n).",
        "label": "supported",
        "note": "Condition preserved.",
    },
    {
        "audit_id": "A11",
        "section_id": "3.3",
        "claim": "Hash table lookup costs O(1) on average.",
        "quote": "Under separate chaining with a good hash function, the expected cost of a lookup is O(1) plus the load factor.",
        "label": "supported",
        "note": "Average-case reading matches the cited expected cost.",
    },
    {
        "audit_id": "A12",
        "section_id": "3.3",
        "claim": "Hash table lookup is always O(1).",
        "quote": "In the worst case, when all keys collide, lookup in a hash table costs O(n).",
        "label": "contradicted",
        "note": "The quote gives an O(n) worst case.",
    },
]

# ---------------------------------------------------------------------------
# Retrieval prompts. gold_sections resolve to page ranges at build time.
# kind in {single, cross}
# ---------------------------------------------------------------------------

RETRIEVAL_PROMPTS = [
    ("R01", "single", "Why does reading an array element cost constant time?", ["2.1"]),
    ("R02", "single", "What does inserting at the front of an array cost?", ["2.1"]),
    ("R03", "single", "How expensive is reaching the k-th node of a linked list?", ["2.1"]),
    ("R04", "single", "What does a doubly linked list add?", ["2.1"]),
    ("R05", "single", "What are the costs of push and pop on a stack?", ["2.2"]),
    ("R06", "single", "How is a queue implemented so dequeue is constant time?", ["2.2"]),
    ("R07", "single", "Which applications use a stack?", ["2.2"]),
    ("R08", "single", "Why does a recursive procedure need a base case?", ["2.3"]),
    ("R09", "single", "How much stack space does recursion depth d use?", ["2.3"]),
    ("R10", "single", "What is the recurrence for merge sort and its solution?", ["2.3"]),
    ("R11", "single", "Is merge sort stable and does it sort in place?", ["2.3"]),
    ("R12", "single", "When does tail call optimisation apply?", ["2.3"]),
    ("R13", "single", "What are the height bounds of a binary tree with n nodes?", ["3.1"]),
    ("R14", "single", "Which traversal lists binary search tree keys in sorted order?", ["3.1"]),
    ("R15", "single", "What does height balanced mean at a node?", ["3.1"]),
    ("R16", "single", "What is the binary search tree ordering invariant?", ["3.2"]),
    ("R17", "single", "What is the balance factor kept by an AVL tree?", ["3.2"]),
    ("R18", "single", "What height can a red-black tree reach?", ["3.2"]),
    ("R19", "single", "What makes a hash function good?", ["3.3"]),
    ("R20", "single", "What happens when the load factor passes 0.75?", ["3.3"]),
    ("R21", "cross", "How does the recursion depth cost relate to the height of a tree?", ["2.3", "3.1"]),
    ("R22", "cross", "Why is binary search tree search only logarithmic while the tree stays balanced?", ["3.1", "3.2"]),
    ("R23", "cross", "Compare the average cost of a hash lookup with the worst case and the reason for each.", ["3.3", "3.1"]),
    ("R24", "cross", "How does the call stack cost of a recursive traversal compare with the traversal cost itself?", ["2.3", "3.1"]),
    ("R25", "cross", "How can a stack push in constant time when inserting at the front of an array is linear?", ["2.1", "2.2"]),
    ("R26", "cross", "Why does a queue built on a circular buffer dequeue in constant time when deleting from the front of an array is linear?", ["2.1", "2.2"]),
    ("R27", "cross", "What does a deque allow at both ends that an array does not allow at its front?", ["2.1", "2.2"]),
    ("R28", "cross", "How does the call stack that function calls use relate to the space a recursive procedure costs?", ["2.2", "2.3"]),
    ("R29", "cross", "Why is a stack the structure that supports depth-first search, and how does that relate to recursion?", ["2.2", "2.3"]),
    ("R30", "cross", "Why does merge sort need O(n) extra space, and how does that compare with what reallocating a full array costs?", ["2.1", "2.3"]),
    ("R31", "cross", "How deep does a recursive search in a balanced tree go, and what space does that depth cost on the call stack?", ["2.3", "3.2"]),
    ("R32", "cross", "Why does in-order traversal of a binary search tree list the keys in sorted order?", ["3.1", "3.2"]),
    ("R33", "cross", "How does the height bound of an AVL tree compare with the general height bound of a binary tree with n nodes?", ["3.1", "3.2"]),
    ("R34", "cross", "Why is a hash lookup expected to be constant time while a search tree costs logarithmic time, and when does the tree win?", ["3.2", "3.3"]),
    ("R35", "cross", "Why must a full array be copied to grow, and what plays the same role for a hash table as the load factor rises?", ["2.1", "3.3"]),
    ("R36", "cross", "Why can a queue support breadth-first search when a stack cannot, and what does that say about traversal order?", ["2.2", "3.1"]),
]
