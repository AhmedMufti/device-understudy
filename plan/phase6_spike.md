# Stock QNX PTY spike, 7 December

## Contract fixed before fitting

Each query allocates a fresh openpty pair on the stock guest. The setup slave stays open in raw mode (VMIN=1, VTIME=0). One nonblocking reader opens a lab symlink. One controller writes a single ASCII A or B to its master. R reads one byte, F calls tcflush(TCIFLUSH), O closes the reader and opens the same alias fresh. Each operation reports return value, read byte or errno, and POLLIN. Writes synchronize with a positive input poll (2 s bound). All other readiness checks use poll with timeout zero. At most two bytes may be outstanding. A third write is outside the experiment. Words are limited to 32 operations. Rewind is pair disposal and allocation, independently of F.

The fit will group histories by initial readiness and two observed one-byte reads. These experiments can distinguish two readable bytes, including order. The transition table must obtain status, data and destination from stock queries. The native server may supply call routing and readiness reporting. The gate requires the identical client ELF and alias on a separate table process after the stock pair closes, with exact traces on unseen histories, including a fresh open with queued input both with and without flush. No claim about the full terminal API, arbitrary bytes, blocking wait delivery, terminal output, timing, hardware or multiple consumers.

## GO on the bounded input contract

The December 7 spike reached the substitution gate on the 1 GiB QNX 8.0.0 x86-64 guest. Stock devc-pty PID 155659 served fresh pairs. Seven distinct read signatures supported a partial table. After the stock query process exited and closed its last pair, the native table server served the same reader alias to the same client ELF (SHA-256 `6e38e3f75e6f9c67689ce6ed37ceb4798a8b1eba184468ddb599464a251108a0`). All eight held-out words matched in full. Exact training-prefix replay lacked all eight. AOBRROR returned A then B. AOFBROR returned B, then EAGAIN after reopening. Each stock scoring word ran twice. This gate establishes a working serial-input example on a stock pseudo-terminal. The consumer and workload are our own.

The first adapter attempt rejected additional poll flags accompanying POLLIN. The replacement initially rejected the native TCIFLUSH selector (0), and a relative controller path in the shell opened an ordinary file. The passing run accepted POLLIN with no error/hangup, decoded the actual selector and opened the absolute resource-manager path. Neither implementation encodes FIFO ordering in the response handlers. The table's source, destination, bytes, errors and readiness come from fresh queries.

The decision used the captured stock and replacement transcripts, native manager PIDs, client digest and table in [real_target](../evidence/real_target/). Proceed with judge integration and the separate release check.
