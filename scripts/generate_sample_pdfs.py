"""Generate two original, self-authored sample CSIT course PDFs using fpdf2.

These notes are written from scratch strictly for testing and demonstration.
No copyrighted textbooks or third-party lecture slides are used.
"""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

ROOT_DIR = Path(__file__).resolve().parent.parent
SAMPLES_DIR = ROOT_DIR / "samples"


OS_PAGES: list[tuple[str, list[str]]] = [
    (
        "Unit 1: Processes and Process Control Block (PCB)",
        [
            "A process is a program in execution. Unlike a passive executable file stored on disk, "
            "an active process owns a program counter, a stack for temporary data and function calls, "
            "a data section for global variables, and a heap for dynamically allocated memory.",
            "Every process moves through five classic states during its lifetime. In the New state, "
            "the process is being created. In the Ready state, it waits in the ready queue to be "
            "assigned to a CPU core. In the Running state, its instructions are executing. In the "
            "Waiting (or Blocked) state, it waits for an event such as disk I/O completion. In the "
            "Terminated state, execution has finished and the operating system reclaims resources.",
            "The operating system represents each process using a data structure called the Process "
            "Control Block (PCB). A PCB stores the process identifier (PID), current process state, "
            "program counter, CPU registers, scheduling priority, memory management pointers, "
            "accounting information, and a list of open files or I/O devices.",
            "Context switching occurs when the CPU switches from one process to another. The kernel "
            "saves the state of the outgoing process into its PCB and restores the saved state of the "
            "incoming process from its PCB. Because no useful user work happens during a switch, "
            "context-switch time is pure system overhead.",
        ],
    ),
    (
        "Unit 2: Threads, Concurrency, and Synchronization",
        [
            "A thread is the smallest unit of CPU execution inside a process. Multiple threads "
            "belonging to the same process share the code section, data section, heap, and open "
            "files, while each thread keeps its own thread ID, program counter, register set, and "
            "execution stack.",
            "User-level threads are managed by a user-space library without direct kernel awareness. "
            "Creating and switching them is fast because no system call is required, but if one "
            "thread executes a blocking system call, the entire process can block. Kernel-level "
            "threads are scheduled directly by the operating system kernel, allowing true parallel "
            "execution across multiple CPU cores at a slightly higher management cost.",
            "Common multithreading models map user threads to kernel threads in three ways: "
            "many-to-one (fast creation, no multicore parallelism), one-to-one (good concurrency, "
            "more kernel overhead), and many-to-many (flexible multiplexing onto a pool of kernel "
            "threads).",
            "When concurrent threads read and modify shared data without coordination, a race "
            "condition can corrupt program state. The section of code that accesses shared resources "
            "is called the critical section. Synchronization primitives such as mutex locks and "
            "semaphores enforce mutual exclusion so only one thread enters the critical section at "
            "a time.",
        ],
    ),
    (
        "Unit 3: CPU Scheduling Algorithms",
        [
            "The CPU scheduler selects one process from the ready queue and allocates the CPU to it. "
            "Scheduling performance is commonly measured using turnaround time (completion time minus "
            "arrival time), waiting time (total time spent waiting in the ready queue), response "
            "time (time until the first response), throughput, and CPU utilization.",
            "First-Come, First-Served (FCFS) is a non-preemptive algorithm that runs processes in "
            "arrival order. It is simple to implement with a FIFO queue, but it suffers from the "
            "convoy effect when short CPU-bound jobs get stuck behind a single long-running process.",
            "Shortest Job First (SJF) picks the process with the smallest next CPU burst and "
            "achieves minimum average waiting time for a known set of jobs. Its preemptive version, "
            "Shortest Remaining Time First (SRTF), interrupts the running job if a newly arrived job "
            "has a shorter remaining burst. In practice, exact burst lengths must be predicted using "
            "exponential averaging.",
            "Round Robin (RR) is designed for time-sharing systems. Each process receives a fixed "
            "time quantum (time slice). If it does not finish within the quantum, it is preempted "
            "and placed at the back of the ready queue. A very large quantum degrades RR into FCFS, "
            "while a very small quantum causes excessive context-switch overhead. Priority scheduling "
            "runs the highest-priority process first and prevents starvation using aging, which "
            "gradually increases the priority of waiting processes.",
        ],
    ),
    (
        "Unit 4: Deadlocks and Banker's Algorithm",
        [
            "A deadlock occurs when a set of processes is permanently blocked because each process "
            "holds at least one resource while waiting for another resource held by a different "
            "process in the same set.",
            "Deadlock can arise only if all four Coffman conditions hold simultaneously: "
            "(1) Mutual exclusion: at least one resource is held in a non-shareable mode; "
            "(2) Hold and wait: a process holds at least one resource and waits to acquire more; "
            "(3) No preemption: resources cannot be forcibly taken away and must be released "
            "voluntarily; and (4) Circular wait: a closed cycle of processes exists where each waits "
            "for a resource held by the next process in the cycle.",
            "Deadlock prevention breaks at least one Coffman condition, for example by enforcing a "
            "strict global ordering of resource locks to eliminate circular wait. Deadlock avoidance "
            "checks resource requests dynamically before granting them so the system never leaves "
            "a safe state.",
            "Dijkstra's Banker's algorithm is a classic deadlock avoidance algorithm. It tracks "
            "Available, Max, Allocation, and Need matrices (where Need = Max - Allocation) and "
            "simulates granting a request to verify whether a safe execution sequence still exists "
            "in which every process can complete and release its resources.",
        ],
    ),
    (
        "Unit 5: Memory Management and Paging",
        [
            "Operating systems separate logical (virtual) addresses generated by the CPU from "
            "physical addresses sent to RAM. The Memory Management Unit (MMU) translates logical "
            "addresses to physical addresses at runtime using base-and-limit registers or page "
            "tables.",
            "Paging avoids external fragmentation by dividing physical memory into fixed-size blocks "
            "called frames and dividing logical memory into blocks of the same size called pages. "
            "Each process has a page table that maps a page number (p) to a physical frame number "
            "(f), while the page offset (d) passes through unchanged. Paging removes external "
            "fragmentation, though the last page of a process can still waste a small amount of "
            "space through internal fragmentation.",
            "Because reading a page table stored in main memory adds an extra memory access per "
            "instruction, CPUs use a fast associative hardware cache called the Translation "
            "Lookaside Buffer (TLB). When a page number is found in the TLB (a TLB hit), translation "
            "happens rapidly. On a TLB miss, the hardware or OS walks the page table and caches the "
            "entry for future references.",
            "For large address spaces, a single flat page table consumes too much contiguous RAM. "
            "Multi-level (hierarchical) paging splits the page number across two or more levels so "
            "only active portions of the page table need to remain in memory.",
        ],
    ),
    (
        "Unit 6: Virtual Memory and Page Replacement",
        [
            "Virtual memory allows processes to execute even when only part of their address space "
            "is loaded in physical RAM. Demand paging loads a page from disk only when the program "
            "actually references it. If the page is marked invalid (not in RAM), the hardware raises "
            "a page fault trap, the OS fetches the missing page from backing store into a free "
            "frame, updates the page table, and restarts the interrupted instruction.",
            "When no free frame is available during a page fault, the OS invokes a page replacement "
            "algorithm to choose a victim page. First-In, First-Out (FIFO) evicts the oldest loaded "
            "page. FIFO is simple, but it can suffer from Belady's anomaly, where allocating more "
            "frames counterintuitively increases the number of page faults.",
            "The Optimal (Belady's MIN) algorithm evicts the page that will not be used for the "
            "longest time in the future. It achieves the lowest possible page-fault rate and serves "
            "as a theoretical benchmark, though it cannot be implemented directly in a real OS "
            "because future references are unknown. Least Recently Used (LRU) approximates Optimal "
            "by evicting the page that has gone unused for the longest time in the past.",
            "Thrashing occurs when processes do not have enough frames to hold their active working "
            "set. The system spends far more time swapping pages between RAM and disk than executing "
            "instructions, causing CPU utilization to collapse. Reducing the degree of "
            "multiprogramming or applying working-set allocation helps prevent thrashing.",
        ],
    ),
]


DBMS_PAGES: list[tuple[str, list[str]]] = [
    (
        "Unit 1: Entity-Relationship (ER) Model and Keys",
        [
            "The Entity-Relationship (ER) model provides a conceptual blueprint for database design "
            "before creating physical SQL tables. An entity represents a distinguishable real-world "
            "object such as a Student or Course, while an entity set groups entities sharing the same "
            "attributes.",
            "Attributes describe properties of an entity. Attributes may be simple or composite "
            "(for example, FullName split into FirstName and LastName), single-valued or "
            "multi-valued (such as multiple phone numbers), and stored or derived (such as Age "
            "computed from DateOfBirth).",
            "Relationships connect entities and are described by cardinality ratios: one-to-one "
            "(1:1), one-to-many (1:N), many-to-one (N:1), and many-to-many (M:N). A weak entity "
            "lacks a sufficient primary key of its own and depends on an identifying owner entity "
            "through a total participation relationship, using a partial key (discriminator) to "
            "distinguish siblings.",
            "A primary key uniquely identifies each tuple in a relation and cannot contain NULL "
            "values. A candidate key is any minimal superkey eligible to become the primary key. "
            "A foreign key references a candidate key or primary key in another relation to enforce "
            "referential integrity between related tables.",
        ],
    ),
    (
        "Unit 2: Functional Dependencies and Normalization",
        [
            "Poorly structured database tables repeat facts unnecessarily and cause three classic "
            "anomalies: insertion anomalies (inability to add data without unrelated data), update "
            "anomalies (inconsistent copies after editing only one row), and deletion anomalies "
            "(losing unintended facts when deleting a row).",
            "Normalization decomposes tables using functional dependencies (FDs). A functional "
            "dependency X -> Y means that whenever two tuples agree on attribute set X, they must "
            "also agree on attribute set Y.",
            "First Normal Form (1NF) requires every attribute cell to contain only atomic, "
            "indivisible values with no repeating groups. Second Normal Form (2NF) requires the "
            "table to be in 1NF and have no partial dependency, meaning no non-prime attribute may "
            "depend on only a proper subset of a composite candidate key.",
            "Third Normal Form (3NF) requires 2NF and eliminates transitive dependencies, so no "
            "non-prime attribute depends on another non-prime attribute. Formally, for every "
            "non-trivial FD X -> Y, either X is a superkey or Y is a prime attribute. Boyce-Codd "
            "Normal Form (BCNF) is slightly stricter: for every non-trivial FD X -> Y, X must be "
            "a superkey.",
        ],
    ),
    (
        "Unit 3: Transactions and ACID Properties",
        [
            "A database transaction is a single logical unit of work consisting of one or more read "
            "and write operations. Databases preserve correctness despite crashes and concurrent "
            "users by enforcing the four ACID properties.",
            "Atomicity ensures all-or-nothing execution: either every operation in the transaction "
            "commits permanently, or all effects are rolled back if any failure occurs. Consistency "
            "guarantees that a transaction moves the database from one valid state satisfying all "
            "integrity constraints to another valid state.",
            "Isolation ensures that concurrent transactions appear to execute serially without "
            "exposing intermediate uncommitted updates to one another. Durability guarantees that "
            "once a transaction commits, its changes survive system crashes or power loss.",
            "To implement Atomicity and Durability, databases commonly use Write-Ahead Logging "
            "(WAL): log records describing changes are flushed to durable storage before modified "
            "data pages reach disk. To guarantee conflict serializability for Isolation, schedulers "
            "often apply Strict Two-Phase Locking (Strict 2PL), where transactions acquire locks in "
            "a growing phase and hold exclusive write locks until commit or abort.",
        ],
    ),
    (
        "Unit 4: Indexing and File Organization",
        [
            "Without an index, a database often has to perform a full sequential table scan, "
            "examining every data block on disk to locate matching rows. An index is an auxiliary "
            "data structure that speeds up lookups, range scans, and join operations at the cost "
            "of extra disk space and slower writes during INSERT, UPDATE, and DELETE statements.",
            "B+ Trees are the most widely used index structure in relational databases. Unlike a "
            "standard B-Tree, a B+ Tree stores all record pointers or row payloads in the leaf "
            "nodes and links leaf nodes together as a sorted doubly linked list. Internal nodes hold "
            "only routing keys, yielding a high branching factor, shallow tree height, and fast "
            "range queries such as BETWEEN.",
            "A clustered index orders the physical storage of table rows according to the index key, "
            "so a table can have only one clustered index. An unclustered (secondary) index stores "
            "sorted index entries separately with pointers back to the heap table rows, allowing "
            "many secondary indexes per table.",
            "Hash indexing maps search keys through a hash function directly to storage buckets, "
            "delivering O(1) average lookup time for exact equality predicates (=). However, hash "
            "indexes cannot efficiently answer range queries or ORDER BY scans because hashing "
            "destroys sort order.",
        ],
    ),
    (
        "Unit 5: SQL Joins, Grouping, and Subqueries",
        [
            "SQL joins combine rows from two or more tables based on a related condition, typically "
            "matching a foreign key to a primary key. An INNER JOIN returns only those rows that "
            "have a matching counterpart in both tables.",
            "Outer joins preserve unmatched rows by filling missing columns with NULL. A LEFT OUTER "
            "JOIN keeps all rows from the left table and attaches matching rows from the right "
            "table. A RIGHT OUTER JOIN keeps all rows from the right table. A FULL OUTER JOIN keeps "
            "every row from both tables whether or not a match exists.",
            "Aggregate functions such as COUNT, SUM, AVG, MIN, and MAX summarize groups of rows. "
            "The WHERE clause filters individual rows before grouping takes place, whereas the "
            "GROUP BY clause forms buckets of rows sharing the same column values, and the HAVING "
            "clause filters those aggregated groups afterward.",
            "A subquery is a SELECT query nested inside another SQL statement. A correlated "
            "subquery references a column from the outer query and therefore executes conceptually "
            "once per outer row, whereas an uncorrelated subquery executes independently once.",
        ],
    ),
]


def _build_pdf(
    output_path: Path,
    course_title: str,
    subtitle: str,
    pages: list[tuple[str, list[str]]],
) -> None:
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_margins(left=18, top=18, right=18)
    pdf.set_title(course_title)
    pdf.set_author("Self-authored sample notes for CSIT Study Assistant")

    for page_num, (heading, paragraphs) in enumerate(pages, start=1):
        pdf.add_page()
        # Running header
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(90, 98, 110)
        pdf.cell(0, 6, f"{course_title}  |  Page {page_num} of {len(pages)}", new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(200, 206, 214)
        pdf.line(18, 26, 192, 26)
        pdf.ln(5)

        if page_num == 1:
            pdf.set_font("Helvetica", "B", 18)
            pdf.set_text_color(20, 32, 48)
            pdf.cell(0, 10, course_title, new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "I", 10)
            pdf.set_text_color(90, 98, 110)
            pdf.cell(0, 6, subtitle, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(4)

        pdf.set_font("Helvetica", "B", 14)
        pdf.set_text_color(26, 62, 114)
        pdf.cell(0, 9, heading, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

        pdf.set_font("Helvetica", "", 11)
        pdf.set_text_color(32, 36, 42)
        for para in paragraphs:
            pdf.multi_cell(0, 6.2, para)
            pdf.ln(4)

        # Footer disclaimer (disable auto page break so footer stays on same page)
        pdf.set_auto_page_break(auto=False)
        pdf.set_y(-12)
        pdf.set_font("Helvetica", "I", 8)
        pdf.set_text_color(120, 126, 134)
        pdf.cell(
            0,
            5,
            "Original self-authored sample notes (non-copyrighted demonstration corpus).",
            align="C",
        )
        pdf.set_auto_page_break(auto=True, margin=18)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(output_path))


def generate_all(output_dir: Path = SAMPLES_DIR) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    os_path = output_dir / "OS_Notes_Sample.pdf"
    dbms_path = output_dir / "DBMS_Notes_Sample.pdf"

    _build_pdf(
        output_path=os_path,
        course_title="CSIT Operating Systems - Sample Notes",
        subtitle="Self-authored concise revision notes covering processes, threads, scheduling, deadlocks, and memory.",
        pages=OS_PAGES,
    )
    _build_pdf(
        output_path=dbms_path,
        course_title="CSIT Database Management Systems - Sample Notes",
        subtitle="Self-authored concise revision notes covering ER modeling, normalization, ACID, indexing, and SQL joins.",
        pages=DBMS_PAGES,
    )
    return [os_path, dbms_path]


if __name__ == "__main__":
    paths = generate_all()
    for p in paths:
        print(f"Generated {p} ({p.stat().st_size} bytes)")
