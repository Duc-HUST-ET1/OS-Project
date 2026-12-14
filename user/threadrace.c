// Member B integration regression for Member C's PR #28 stack allocator fix.
// No test-side malloc/free: only thread_create/thread_join manage heap storage.
#include "kernel/types.h"
#include "kernel/stat.h"
#include "user/user.h"
#include "user/thread.h"

#define CREATORS       4
#define REUSE_ROUNDS   32
#define CANARY_WORDS   32
#define STACK_DISTANCE 4096
#define WATCHDOG_TICKS 3000
#define WORKER_RESULT  0x7654321000000000ULL
#define CREATOR_RESULT 0x6abcdef000000000ULL
#define REUSE_RESULT   0x7abcdef000000000ULL

struct observation {
  uint64 address;
  int ready;
  int done;
};

struct measurements {
  int creators;
  int rounds;
  int created;
  int joined;
  int peak_api;
  int mixed_observations;
  int stack_checks;
};

static struct observation observations[CREATORS];
static struct measurements measured;
static int failed;
static int start;
static int released;
static int first_join_generation;
static int active_api;
static int active_create;
static int active_join;

static int
load(int *value)
{
  return __atomic_load_n(value, __ATOMIC_ACQUIRE);
}

static void
publish(int *value, int next)
{
  __atomic_store_n(value, next, __ATOMIC_RELEASE);
}

static int
await(int *value, int minimum)
{
  while (load(value) < minimum) {
    if (load(&failed))
      return -1;
    pause(1);
  }
  return load(&failed) ? -1 : 0;
}

static void
enter_api(int creating)
{
  int current = __atomic_add_fetch(&active_api, 1, __ATOMIC_ACQ_REL);
  int peak = load(&measured.peak_api);
  while (current > peak &&
         !__atomic_compare_exchange_n(&measured.peak_api, &peak, current, 0,
                                      __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE))
    ;
  __atomic_add_fetch(creating ? &active_create : &active_join, 1,
                     __ATOMIC_ACQ_REL);
  if (load(creating ? &active_join : &active_create) > 0)
    __atomic_add_fetch(&measured.mixed_observations, 1, __ATOMIC_RELAXED);
}

static void
leave_api(int creating)
{
  __atomic_sub_fetch(creating ? &active_create : &active_join, 1,
                     __ATOMIC_ACQ_REL);
  __atomic_sub_fetch(&active_api, 1, __ATOMIC_ACQ_REL);
}

static int
create_checked(void *(*routine)(void *), uint64 argument)
{
  enter_api(1);
  int tid = thread_create(routine, (void *)argument);
  leave_api(1);
  if (tid < 0)
    publish(&failed, 1);
  else
    __atomic_add_fetch(&measured.created, 1, __ATOMIC_RELAXED);
  return tid;
}

static int
join_checked(int tid, uint64 expected, int generation)
{
  void *result = 0;
  enter_api(0);
  if (generation)
    publish(&first_join_generation, generation);
  int joined = thread_join(tid, &result);
  if (generation)
    publish(&first_join_generation, 0);
  leave_api(0);
  if (joined != tid || (uint64)result != expected) {
    publish(&failed, 1);
    return -1;
  }
  __atomic_add_fetch(&measured.joined, 1, __ATOMIC_RELAXED);
  return 0;
}

static void *
probe_worker(void *argument)
{
  uint64 token = (uint64)argument;
  int index = (token >> 32) & 3;
  int generation = token & 0xffffffff;
  volatile uint64 canary[CANARY_WORDS];
  for (int i = 0; i < CANARY_WORDS; i++)
    canary[i] = token ^ (0x9e3779b97f4a7c15ULL * (i + 1));

  observations[index].address = (uint64)&canary[0];
  publish(&observations[index].ready, generation);
  if (await(&released, generation) < 0)
    return 0;

  // Keep creator 0 joining while creator 1 creates the next worker. This
  // also detects a library that holds table_lock across a blocking join.
  if (index == 0 && generation < measured.rounds &&
      await(&observations[1].ready, generation + 1) < 0)
    return 0;

  for (int i = 0; i < CANARY_WORDS; i++) {
    if (canary[i] != (token ^ (0x9e3779b97f4a7c15ULL * (i + 1)))) {
      publish(&failed, 1);
      return 0;
    }
  }
  __atomic_add_fetch(&measured.stack_checks, 1, __ATOMIC_RELAXED);
  return argument;
}

static void *
creator(void *argument)
{
  int index = (uint64)argument;
  if (await(&start, 1) < 0)
    return 0;

  for (int generation = 1; generation <= measured.rounds; generation++) {
    if (index == 1 && generation > 1 &&
        await(&first_join_generation, generation - 1) < 0)
      break;
    uint64 token = WORKER_RESULT | ((uint64)index << 32) | generation;
    int tid = create_checked(probe_worker, token);
    if (tid < 0)
      break;

    if (index == 0) {
      for (int i = 0; i < CREATORS; i++) {
        if (await(&observations[i].ready, generation) < 0)
          break;
      }
      if (load(&failed))
        break;
      for (int i = 0; i < CREATORS; i++) {
        for (int j = i + 1; j < CREATORS; j++) {
          uint64 a = observations[i].address;
          uint64 b = observations[j].address;
          uint64 distance = a > b ? a - b : b - a;
          // Every probe runs the same function/frame on a 4096-byte stack.
          if (distance < STACK_DISTANCE)
            publish(&failed, 1);
        }
      }
      publish(&released, generation);
    }
    if (join_checked(tid, token, index == 0 ? generation : 0) < 0)
      break;
  }
  publish(&observations[index].done, 1);
  return (void *)(CREATOR_RESULT | index);
}

static void *
reuse_worker(void *argument)
{
  return argument;
}

static void
scenario(int output, int rounds)
{
  measured.creators = CREATORS;
  measured.rounds = rounds;
  int tids[CREATORS];
  for (int i = 0; i < CREATORS; i++) {
    tids[i] = create_checked(creator, i);
    if (tids[i] < 0)
      goto bad;
  }
  publish(&start, 1);
  for (int i = 0; i < CREATORS; i++) {
    if (await(&observations[i].done, 1) < 0)
      goto bad;
  }
  for (int i = 0; i < CREATORS; i++) {
    if (join_checked(tids[i], CREATOR_RESULT | i, 0) < 0)
      goto bad;
  }

  if (measured.peak_api < 2 || measured.peak_api > CREATORS ||
      measured.mixed_observations < 1 ||
      measured.stack_checks != CREATORS * rounds)
    goto bad;

  char *heap_before = sbrk(0);
  for (int i = 0; i < REUSE_ROUNDS; i++) {
    uint64 token = REUSE_RESULT | i;
    int tid = create_checked(reuse_worker, token);
    if (tid < 0 || join_checked(tid, token, 0) < 0)
      goto bad;
  }
  if (sbrk(0) != heap_before ||
      measured.created != CREATORS * rounds + CREATORS + REUSE_ROUNDS ||
      measured.joined != measured.created)
    goto bad;

  if (write(output, &measured, sizeof(measured)) != sizeof(measured))
    goto bad;
  close(output);
  printf("threadrace: PASS concurrent creators and joins\n");
  printf("threadrace: PASS live stack probes separated and canaries intact\n");
  printf("threadrace: PASS exact TIDs and 64-bit return values\n");
  printf("threadrace: PASS allocator reusable after stress\n");
  exit(0);

bad:
  printf("threadrace: FAIL scenario (created=%d joined=%d checks=%d)\n",
         load(&measured.created), load(&measured.joined),
         load(&measured.stack_checks));
  exit(1);
}

int
main(int argc, char **argv)
{
  int rounds = argc == 1 ? 100 : atoi(argv[1]);
  if (argc > 2 || rounds < 2 || rounds > 1000) {
    fprintf(2, "usage: threadrace [rounds: 2..1000]\n");
    exit(1);
  }
  printf("threadrace: BEGIN creators=%d rounds=%d\n", CREATORS, rounds);
  int before = freepages();
  int channel[2];
  if (pipe(channel) < 0) {
    printf("threadrace: FAIL create result pipe\n");
    exit(1);
  }
  int subject = fork();
  if (subject == 0) {
    close(channel[0]);
    scenario(channel[1], rounds);
  }
  close(channel[1]);
  if (subject < 0) {
    printf("threadrace: FAIL fork scenario\n");
    exit(1);
  }
  int watchdog = fork();
  if (watchdog == 0) {
    close(channel[0]);
    pause(WATCHDOG_TICKS);
    printf("threadrace: FAIL watchdog timeout\n");
    kill(subject);
    exit(1);
  }
  if (watchdog < 0) {
    kill(subject);
    wait(0);
    printf("threadrace: FAIL fork watchdog\n");
    exit(1);
  }

  int status = -1;
  int first = wait(&status);
  int success = first == subject && status == 0;
  if (first == watchdog) {
    kill(subject);
    wait(0);
  } else {
    int timeout_status = 0;
    int killed = kill(watchdog);
    int reaped = wait(&timeout_status);
    success =
      success && killed == 0 && reaped == watchdog && timeout_status == -1;
  }

  struct measurements result;
  int received = read(channel[0], &result, sizeof(result));
  close(channel[0]);
  int after = freepages();
  if (!success || received != sizeof(result)) {
    printf("threadrace: FAIL scenario process or result record (status=%d)\n",
           status);
    exit(1);
  }
  printf("threadrace: PASS scenario process exited status=0\n");
  if (after != before) {
    printf("threadrace: FAIL physical pages before=%d after=%d\n", before,
           after);
    exit(1);
  }
  printf("threadrace: PASS physical pages restored after process exit\n");
  printf("threadrace: METRICS creators=%d rounds=%d created=%d joined=%d "
         "peak_api=%d mixed_observations=%d stack_checks=%d "
         "pages_before=%d pages_after=%d\n",
         result.creators, result.rounds, result.created, result.joined,
         result.peak_api, result.mixed_observations, result.stack_checks,
         before, after);
  printf("threadrace: SUMMARY PASS (6 checks)\n");
  exit(0);
}
