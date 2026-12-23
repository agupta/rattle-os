/* Threads started as Rattle's runtime starts them, contending for a futex
 * mutex; joins by futex; timed waits; nanosleep; sched_yield. */
#include "sys.h"

#define THREADS 6
#define ROUNDS 3000
static u32 mutex, done, started;
static volatile u64 counter;

static void worker(void *arg) {
    __atomic_fetch_add(&started, 1, __ATOMIC_SEQ_CST);
    for (int i = 0; i < ROUNDS; i++) {
        lock(&mutex);
        u64 c = counter;              /* a long critical section, so preemption lands inside */
        for (volatile int k = 0; k < 50; k++) {}
        if (i % 100 == 0) sys(24, 0, 0, 0);   /* let the others find it held */
        counter = c + 1;
        unlock(&mutex);
        if (i % 500 == (int)(u64)arg) sys(24, 0, 0, 0);
    }
    __atomic_fetch_add(&done, 1, __ATOMIC_SEQ_CST);
    sys(202, &done, 129, 0x7fffffff);  /* wake_all */
}

int main(u64 *sp) {
    (void)sp;
    for (u64 i = 0; i < THREADS; i++) CHECK(spawn(worker, (void *)i));
    for (u32 d; (d = __atomic_load_n(&done, __ATOMIC_SEQ_CST)) < THREADS;) {
        i64 r = sys(202, &done, 128, d);
        CHECK(r == 0 || r == -11);
    }
    print("counter "); printn((i64)counter); print(", lock waits that slept "); printn((i64)slept); print("\n");
    CHECK(counter == THREADS * ROUNDS);
    CHECK(slept > 0);                 /* the mutex was contended, so futex wait and wake were used */

    /* a futex wait whose value differs returns EAGAIN at once */
    u32 word = 5;
    CHECK(sys(202, &word, 128, 4) == -11);
    /* a timed wait that nobody wakes times out, after at least its time */
    u64 ts[2] = {0, 30000000}, t0 = now_ns(1);
    CHECK(sys6(202, (i64)&word, 128, 5, (i64)ts, 0, 0) == -110);
    CHECK(now_ns(1) - t0 >= 30000000);
    /* a zero timeout only lets others run (futex.rt uses sched_yield then) */
    CHECK(sys(24, 0, 0, 0) == 0);
    t0 = now_ns(1);
    u64 nap[2] = {0, 20000000};
    CHECK(sys(35, nap, 0, 0) == 0);
    CHECK(now_ns(1) - t0 >= 20000000);
    /* waking an address nobody waits on wakes nobody */
    CHECK(sys(202, &word, 129, 1) == 0);
    /* the runtime refuses to ask for any other clone */
    CHECK(sys(56, 0x11, 0, 0) == -22);

    /* threads that finished gave their stacks back: spawn many more in turn */
    for (int round = 0; round < 40; round++) {
        u32 before = done;
        CHECK(spawn(worker, (void *)99));
        while (__atomic_load_n(&done, __ATOMIC_SEQ_CST) == before) sys(202, &done, 128, before);
    }
    print("threads ok\n");
    return 0;
}
