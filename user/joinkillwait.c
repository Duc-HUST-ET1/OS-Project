#include "kernel/types.h"
#include "kernel/stat.h"
#include "user/user.h"
#include "user/thread.h"

#define JOIN_RESULT       0x76543210abcdef98UL
#define CHILD_LIFETIME    100
#define CONCURRENT_ROUNDS 10

static int wait_ready;
static int join_ready;
static int release_join_target;
static int join_check;
static int kill_check;

static void *
join_target(void *arg)
{
  while (!__atomic_load_n(&release_join_target, __ATOMIC_ACQUIRE))
    pause(1);
  return (void *)JOIN_RESULT;
}

static void *
child_worker(void *arg)
{
  while (pause(1) == 0)
    ;
  return 0;
}

static void *
joiner_worker(void *arg)
{
  int tid = (int)(uint64)arg;
  uint64 result = 0;

  __atomic_store_n(&join_ready, 1, __ATOMIC_RELEASE);
  int joined = thread_join(tid, (void **)&result);
  if (joined == tid && result == JOIN_RESULT)
    __atomic_store_n(&join_check, 1, __ATOMIC_RELEASE);
  return (void *)(uint64)(joined == tid);
}

static void *
killer_worker(void *arg)
{
  int child = (int)(uint64)arg;

  while (!__atomic_load_n(&wait_ready, __ATOMIC_ACQUIRE) ||
         !__atomic_load_n(&join_ready, __ATOMIC_ACQUIRE))
    pause(1);

  // Let the coordinator block in wait() and the joiner block on its target.
  pause(3);
  int killed = kill(child);
  if (killed == 0)
    __atomic_store_n(&kill_check, 1, __ATOMIC_RELEASE);
  __atomic_store_n(&release_join_target, 1, __ATOMIC_RELEASE);
  return (void *)(uint64)(killed == 0);
}

static void *
concurrent_join_kill_wait(void *arg)
{
  for (int round = 0; round < CONCURRENT_ROUNDS; round++) {
    __atomic_store_n(&wait_ready, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&join_ready, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&release_join_target, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&join_check, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&kill_check, 0, __ATOMIC_RELAXED);

    int child = fork();
    if (child < 0)
      return (void *)-1;
    if (child == 0) {
      if (thread_create(child_worker, 0) < 0)
        exit(41);
      for (int i = 0; i < CHILD_LIFETIME; i++)
        pause(1);
      exit(42); // Failsafe: the test must not hang if kill fails.
    }

    int target_tid = thread_create(join_target, 0);
    if (target_tid < 0) {
      kill(child);
      wait(0);
      return (void *)-1;
    }

    int joiner_tid = thread_create(joiner_worker, (void *)(uint64)target_tid);
    if (joiner_tid < 0) {
      __atomic_store_n(&release_join_target, 1, __ATOMIC_RELEASE);
      thread_join(target_tid, 0);
      kill(child);
      wait(0);
      return (void *)-1;
    }

    int killer_tid = thread_create(killer_worker, (void *)(uint64)child);
    if (killer_tid < 0) {
      __atomic_store_n(&release_join_target, 1, __ATOMIC_RELEASE);
      thread_join(joiner_tid, 0);
      kill(child);
      wait(0);
      return (void *)-1;
    }

    __atomic_store_n(&wait_ready, 1, __ATOMIC_RELEASE);
    int status = 0;
    int waited = wait(&status);

    void *joiner_result = 0;
    void *killer_result = 0;
    int joiner_reaped = thread_join(joiner_tid, &joiner_result);
    int killer_reaped = thread_join(killer_tid, &killer_result);

    if (waited != child || status != -1 ||
        !__atomic_load_n(&join_check, __ATOMIC_ACQUIRE) ||
        !__atomic_load_n(&kill_check, __ATOMIC_ACQUIRE) ||
        joiner_reaped != joiner_tid || killer_reaped != killer_tid ||
        joiner_result != (void *)1 || killer_result != (void *)1)
      return (void *)-1;
  }

  printf("joinkillwait: PASS %d concurrent join/kill/wait rounds\n",
         CONCURRENT_ROUNDS);
  printf(
    "joinkillwait: PASS wait reaped child while join reaped its exact TID and 64-bit retval\n");
  printf(
    "joinkillwait: PASS kill stopped each child process group including its worker\n");
  return (void *)1;
}

int
main(int argc, char *argv[])
{
  int coordinator = thread_create(concurrent_join_kill_wait, 0);
  if (coordinator < 0) {
    printf("joinkillwait: FAIL create coordinator\n");
    exit(1);
  }

  void *result = 0;
  if (thread_join(coordinator, &result) != coordinator || result != (void *)1) {
    printf("joinkillwait: FAIL concurrent lifecycle scenario\n");
    exit(1);
  }

  printf("joinkillwait: SUMMARY PASS (concurrent join/kill/wait)\n");
  exit(0);
}
